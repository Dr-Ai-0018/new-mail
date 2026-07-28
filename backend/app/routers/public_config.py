"""Unauthenticated runtime configuration safe for browser clients."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings

router = APIRouter(prefix="/config", tags=["config"])


class PublicConfigResponse(BaseModel):
    app_name: str
    mail_domain: str


@router.get("/public", response_model=PublicConfigResponse)
async def get_public_config() -> PublicConfigResponse:
    return PublicConfigResponse(
        app_name=settings.app_name,
        mail_domain=settings.mail_domain,
    )
