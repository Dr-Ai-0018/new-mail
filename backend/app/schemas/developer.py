"""Developer platform request and response contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

DEV_SCOPES = {
    "mailboxes:read",
    "mailboxes:write",
    "messages:read",
    "messages:send",
    "messages:write",
}
DeveloperStatus = Literal["active", "suspended"]
ApplicationStatus = Literal["pending", "approved", "rejected"]


class DeveloperBaseModel(BaseModel):
    model_config = {
        "populate_by_name": True,
        "extra": "forbid",
        "from_attributes": True,
    }


class DeveloperApplicationCreate(DeveloperBaseModel):
    reason: str = Field(min_length=1, max_length=5000)
    requested_quota: int = Field(default=10, alias="requestedQuota", ge=1, le=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("申请用途不能为空")
        return value


class DeveloperApplicationInfo(DeveloperBaseModel):
    id: int
    user_id: int = Field(alias="userId")
    reason: str
    requested_quota: int = Field(alias="requestedQuota")
    status: ApplicationStatus
    reviewed_by: int | None = Field(alias="reviewedBy")
    reviewed_at: datetime | None = Field(alias="reviewedAt")
    review_note: str = Field(alias="reviewNote")
    created_at: datetime = Field(alias="createdAt")


class DeveloperApplicationResponse(DeveloperBaseModel):
    application: DeveloperApplicationInfo | None


class DeveloperApplicationListResponse(DeveloperBaseModel):
    applications: list[DeveloperApplicationInfo]


class DeveloperApprovalRequest(DeveloperBaseModel):
    quota: int = Field(default=10, ge=1, le=1000)
    note: str = Field(default="", max_length=5000)


class DeveloperRejectionRequest(DeveloperBaseModel):
    note: str = Field(min_length=1, max_length=5000)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("驳回理由不能为空")
        return value


class DeveloperProfileInfo(DeveloperBaseModel):
    id: int
    user_id: int = Field(alias="userId")
    status: DeveloperStatus
    mailbox_quota: int = Field(alias="mailboxQuota")
    approved_by: int = Field(alias="approvedBy")
    approved_at: datetime = Field(alias="approvedAt")
    note: str


class DeveloperApprovalResponse(DeveloperBaseModel):
    application: DeveloperApplicationInfo
    profile: DeveloperProfileInfo | None = None


class ApiTokenCreate(DeveloperBaseModel):
    name: str = Field(min_length=1, max_length=128)
    scopes: list[str] = Field(default_factory=list)
    expires_in_days: int | None = Field(default=None, alias="expiresInDays", ge=1, le=3650)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("令牌名称不能为空")
        return value

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, value: list[str]) -> list[str]:
        deduped = list(dict.fromkeys(value))
        invalid = sorted(set(deduped) - DEV_SCOPES)
        if invalid:
            raise ValueError(f"未知 scope: {', '.join(invalid)}")
        return deduped


class ApiTokenInfo(DeveloperBaseModel):
    id: int
    name: str
    prefix: str
    scopes: list[str]
    last_used_at: datetime | None = Field(alias="lastUsedAt")
    expires_at: datetime | None = Field(alias="expiresAt")
    revoked_at: datetime | None = Field(alias="revokedAt")
    created_at: datetime = Field(alias="createdAt")


class ApiTokenCreateResponse(DeveloperBaseModel):
    token: str
    api_token: ApiTokenInfo = Field(alias="apiToken")


class ApiTokenListResponse(DeveloperBaseModel):
    tokens: list[ApiTokenInfo]


class ApiTokenRevokeResponse(DeveloperBaseModel):
    status: Literal["revoked"]


class DevPingResponse(DeveloperBaseModel):
    status: Literal["ok"]
    developer_id: int = Field(alias="developerId")
    user_id: int = Field(alias="userId")
