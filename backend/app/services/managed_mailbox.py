"""Credential handling for developer-managed mailboxes."""

from __future__ import annotations

import logging
import time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.http import get_http_client
from app.models.developer import DeveloperProfile, ManagedMailbox
from app.security.crypto import decrypt, encrypt
from app.services.jmap_client import JMAPClient
from app.services.stalwart_admin import stalwart_admin

logger = logging.getLogger(__name__)
PWD_CACHE_TTL = 600
_managed_pwd_cache: dict[int, tuple[bytes, str, float]] = {}


class ManagedMailboxOperationError(Exception):
    def __init__(self, code: str, message: str, status_code: int):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def invalidate_managed_mailbox_password(mailbox_id: int) -> None:
    _managed_pwd_cache.pop(mailbox_id, None)


def _get_password(mailbox: ManagedMailbox) -> str:
    now = time.monotonic()
    encrypted = mailbox.encrypted_app_password
    cached = _managed_pwd_cache.get(mailbox.id)
    if cached is not None:
        cached_encrypted, password, expires_at = cached
        if cached_encrypted == encrypted and now < expires_at:
            return password
    password = decrypt(encrypted)
    _managed_pwd_cache[mailbox.id] = (encrypted, password, now + PWD_CACHE_TTL)
    return password


def build_managed_jmap_client(mailbox: ManagedMailbox) -> JMAPClient:
    return JMAPClient(
        username=mailbox.stalwart_username,
        app_password=_get_password(mailbox),
        http_client=get_http_client(),
    )


def mailbox_info(mailbox: ManagedMailbox) -> dict:
    return {
        "id": mailbox.id,
        "address": mailbox.address,
        "localpart": mailbox.stalwart_username,
        "label": mailbox.label,
        "status": mailbox.status,
        "createdAt": mailbox.created_at,
    }


async def list_owned_mailboxes(db: AsyncSession, owner_user_id: int) -> list[ManagedMailbox]:
    return list(
        (
            await db.execute(
                select(ManagedMailbox)
                .where(ManagedMailbox.owner_user_id == owner_user_id)
                .order_by(ManagedMailbox.id)
            )
        ).scalars().all()
    )


async def create_managed_mailbox(
    db: AsyncSession,
    *,
    owner_user_id: int,
    profile_id: int,
    localpart: str,
    label: str,
    created_via: str,
) -> ManagedMailbox:
    profile = (
        await db.execute(
            select(DeveloperProfile).where(DeveloperProfile.id == profile_id).with_for_update()
        )
    ).scalar_one_or_none()
    if profile is None or profile.user_id != owner_user_id or profile.status != "active":
        raise ManagedMailboxOperationError("unauthorized", "Active developer profile required", 401)

    used = (
        await db.execute(
            select(func.count()).select_from(ManagedMailbox).where(
                ManagedMailbox.owner_user_id == owner_user_id
            )
        )
    ).scalar_one()
    if used >= profile.mailbox_quota:
        raise ManagedMailboxOperationError(
            "quota_exceeded",
            f"Mailbox quota exhausted ({used}/{profile.mailbox_quota})",
            403,
        )

    existing = (
        await db.execute(select(ManagedMailbox.id).where(ManagedMailbox.stalwart_username == localpart))
    ).scalar_one_or_none()
    if existing is not None:
        raise ManagedMailboxOperationError("validation_error", "Mailbox localpart is already taken", 409)

    try:
        app_password = await stalwart_admin.create_account(localpart, label or localpart)
    except Exception as exc:
        logger.exception("Managed mailbox Stalwart create failed for %s", localpart)
        raise ManagedMailboxOperationError("upstream_error", "Failed to create mailbox", 502) from exc

    mailbox = ManagedMailbox(
        owner_user_id=owner_user_id,
        address=f"{localpart}@{settings.mail_domain}",
        stalwart_username=localpart,
        encrypted_app_password=encrypt(app_password),
        label=label,
        status="active",
        created_via=created_via,
    )
    try:
        db.add(mailbox)
        await db.commit()
        await db.refresh(mailbox)
    except Exception as exc:
        await db.rollback()
        try:
            await stalwart_admin.delete_account(localpart)
        except Exception:
            logger.exception("Managed mailbox create compensation failed for %s", localpart)
        if isinstance(exc, IntegrityError):
            raise ManagedMailboxOperationError(
                "validation_error", "Mailbox localpart is already taken", 409
            ) from exc
        raise ManagedMailboxOperationError("upstream_error", "Failed to persist mailbox", 502) from exc
    return mailbox


async def delete_managed_mailbox(db: AsyncSession, mailbox: ManagedMailbox) -> None:
    mailbox_id = mailbox.id
    username = mailbox.stalwart_username
    label = mailbox.label
    try:
        await stalwart_admin.delete_account(username)
    except Exception as exc:
        logger.exception("Managed mailbox Stalwart delete failed for %s", username)
        raise ManagedMailboxOperationError("upstream_error", "Failed to delete mailbox", 502) from exc

    await db.delete(mailbox)
    try:
        await db.commit()
    except Exception as exc:
        await db.rollback()
        try:
            recreated_password = await stalwart_admin.create_account(username, label or username)
            restored = await db.get(ManagedMailbox, mailbox_id)
            if restored is None:
                raise RuntimeError(f"Mailbox row vanished during compensation: {mailbox_id}")
            restored.encrypted_app_password = encrypt(recreated_password)
            await db.commit()
        except Exception:
            await db.rollback()
            logger.exception("Managed mailbox delete compensation failed for %s", username)
        raise ManagedMailboxOperationError(
            "upstream_error", "Failed to persist mailbox deletion", 502
        ) from exc
    invalidate_managed_mailbox_password(mailbox_id)
