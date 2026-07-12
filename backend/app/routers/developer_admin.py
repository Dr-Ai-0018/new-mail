"""Administrator review endpoints for developer applications."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_admin_user
from app.middleware.rate_limit import rate_limit
from app.models.developer import DeveloperApplication, DeveloperProfile
from app.models.user import User
from app.schemas.developer import (
    ApplicationStatus,
    DeveloperApplicationListResponse,
    DeveloperApprovalRequest,
    DeveloperApprovalResponse,
    DeveloperRejectionRequest,
)
from app.services.audit import safe_log_audit

router = APIRouter(prefix="/admin/developer", tags=["admin-developer"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/applications", response_model=DeveloperApplicationListResponse)
async def list_developer_applications(
    application_status: ApplicationStatus | None = Query(default=None, alias="status"),
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-developer-applications", 60, 60, scope="user"),
):
    stmt = select(DeveloperApplication)
    if application_status is not None:
        stmt = stmt.where(DeveloperApplication.status == application_status)
    applications = (
        await db.execute(stmt.order_by(desc(DeveloperApplication.created_at), desc(DeveloperApplication.id)))
    ).scalars().all()
    return {"applications": applications}


async def _get_pending_application(db: AsyncSession, application_id: int) -> DeveloperApplication:
    application = (
        await db.execute(
            select(DeveloperApplication)
            .where(DeveloperApplication.id == application_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if application is None:
        raise HTTPException(status_code=404, detail="Developer application not found")
    if application.status != "pending":
        raise HTTPException(status_code=409, detail="Developer application already reviewed")
    return application


@router.post("/applications/{application_id}/approve", response_model=DeveloperApprovalResponse)
async def approve_developer_application(
    application_id: int,
    req: DeveloperApprovalRequest,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-developer-approve", 30, 60, scope="user", fail_closed=True),
):
    application = await _get_pending_application(db, application_id)
    existing = (
        await db.execute(select(DeveloperProfile).where(DeveloperProfile.user_id == application.user_id))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Developer profile already exists")

    now = datetime.now(timezone.utc)
    application.status = "approved"
    application.reviewed_by = admin.id
    application.reviewed_at = now
    application.review_note = req.note
    profile = DeveloperProfile(
        user_id=application.user_id,
        status="active",
        mailbox_quota=req.quota,
        approved_by=admin.id,
        approved_at=now,
        note=req.note,
    )
    db.add(profile)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Developer application approval conflict") from exc
    await db.refresh(application)
    await db.refresh(profile)
    await safe_log_audit(
        db,
        action="dev.approve",
        detail={"application_id": application.id, "target_user_id": application.user_id, "quota": req.quota},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"application": application, "profile": profile}


@router.post("/applications/{application_id}/reject", response_model=DeveloperApprovalResponse)
async def reject_developer_application(
    application_id: int,
    req: DeveloperRejectionRequest,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    _: None = rate_limit("admin-developer-reject", 30, 60, scope="user", fail_closed=True),
):
    application = await _get_pending_application(db, application_id)
    application.status = "rejected"
    application.reviewed_by = admin.id
    application.reviewed_at = datetime.now(timezone.utc)
    application.review_note = req.note
    await db.commit()
    await db.refresh(application)
    await safe_log_audit(
        db,
        action="dev.reject",
        detail={"application_id": application.id, "target_user_id": application.user_id, "note": req.note},
        user_id=admin.id,
        ip=_client_ip(request),
        commit=True,
    )
    return {"application": application, "profile": None}
