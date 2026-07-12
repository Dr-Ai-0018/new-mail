"""Developer platform request and response contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.security.mailbox_names import validate_mailbox_localpart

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


class ManagedMailboxCreate(DeveloperBaseModel):
    localpart: str
    label: str = Field(default="", max_length=128)

    @field_validator("localpart")
    @classmethod
    def validate_localpart(cls, value: str) -> str:
        return validate_mailbox_localpart(value)


class ManagedMailboxInfo(DeveloperBaseModel):
    id: int
    address: str
    localpart: str
    label: str
    status: Literal["active", "suspended"]
    created_at: datetime = Field(alias="createdAt")


class ManagedMailboxCreateResponse(DeveloperBaseModel):
    mailbox: ManagedMailboxInfo


class ManagedMailboxListResponse(DeveloperBaseModel):
    mailboxes: list[ManagedMailboxInfo]
    quota_used: int = Field(alias="quotaUsed")
    quota_limit: int = Field(alias="quotaLimit")


class ManagedMailboxDeleteResponse(DeveloperBaseModel):
    status: Literal["deleted"]


class DevMessageListResponse(DeveloperBaseModel):
    messages: list[dict]
    total: int
    next_cursor: str | None = Field(alias="nextCursor")


class DevMessageDetailResponse(DeveloperBaseModel):
    message: dict


class DevMessageSendRequest(DeveloperBaseModel):
    to: list[EmailStr] = Field(min_length=1, max_length=100)
    cc: list[EmailStr] = Field(default_factory=list, max_length=100)
    subject: str = Field(default="", max_length=998)
    text_body: str = Field(default="", max_length=2_000_000)
    html_body: str = Field(default="", max_length=2_000_000)

    @model_validator(mode="after")
    def require_body(self):
        if not self.text_body and not self.html_body:
            raise ValueError("text_body or html_body is required")
        return self


class DevMessageSendResponse(DeveloperBaseModel):
    status: Literal["sent"]
    message_id: str | None = Field(alias="messageId")


class DevMessageDeleteResponse(DeveloperBaseModel):
    status: Literal["deleted"]


class DevMessageBatchRequest(DeveloperBaseModel):
    action: Literal["read", "unread", "delete", "move"]
    ids: list[str] = Field(min_length=1, max_length=1000)
    folder: str | None = None

    @model_validator(mode="after")
    def require_move_folder(self):
        if self.action == "move" and not self.folder:
            raise ValueError("folder is required for move")
        return self


class DevMessageBatchResponse(DeveloperBaseModel):
    success: int
    failed: int
    errors: list | dict | None = None
