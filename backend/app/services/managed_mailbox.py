"""Credential handling for developer-managed mailboxes."""

from __future__ import annotations

import logging
import time

from app.http import get_http_client
from app.models.developer import ManagedMailbox
from app.security.crypto import decrypt
from app.services.jmap_client import JMAPClient

logger = logging.getLogger(__name__)
PWD_CACHE_TTL = 600
_managed_pwd_cache: dict[int, tuple[bytes, str, float]] = {}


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
