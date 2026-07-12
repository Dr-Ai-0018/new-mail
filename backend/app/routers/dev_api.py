"""Developer API v1 foundation and authentication probe."""

from fastapi import APIRouter, Depends

from app.schemas.developer import DevPingResponse
from app.services.dev_auth import DevAuthContext, get_dev_auth_context, require_dev_scope

router = APIRouter(
    prefix="/api/dev/v1",
    tags=["dev-api"],
    dependencies=[Depends(get_dev_auth_context)],
)


@router.get("/ping", response_model=DevPingResponse)
async def dev_api_ping(context: DevAuthContext = Depends(require_dev_scope("mailboxes:read"))):
    return {"status": "ok", "developerId": context.profile_id, "userId": context.user_id}
