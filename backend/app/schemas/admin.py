"""管理员系统相关 schema"""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.user import _contains_control_chars


class AdminBaseModel(BaseModel):
    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
        "from_attributes": True,
    }


class AdminUserSummary(AdminBaseModel):
    id: int
    username: str
    email: str
    display_name: str = Field(alias="displayName")
    is_active: bool = Field(alias="isActive")
    is_admin: bool = Field(alias="isAdmin")
    is_developer: bool = Field(default=False, alias="isDeveloper")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class AdminUserDetail(AdminUserSummary):
    settings: dict
    stalwart_username: str = Field(alias="stalwartUsername")
    token_version: int = Field(alias="tokenVersion")


class AdminUserListResponse(AdminBaseModel):
    users: list[AdminUserSummary]
    total: int
    limit: int
    offset: int


class AdminUserDetailResponse(AdminBaseModel):
    user: AdminUserDetail


class AdminUserUpdate(AdminBaseModel):
    display_name: str | None = Field(default=None, alias="displayName", min_length=1, max_length=128)
    is_active: bool | None = Field(default=None, alias="isActive")
    is_admin: bool | None = Field(default=None, alias="isAdmin")

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str | None:
        if value is not None and _contains_control_chars(value):
            raise ValueError("显示名称不能包含控制字符")
        return value


class AdminPasswordResetResponse(AdminBaseModel):
    status: str
    temporary_password: str = Field(alias="temporaryPassword")


class SystemConfigEntry(AdminBaseModel):
    key: str
    value: bool | int | float
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    updated_by: int | None = Field(default=None, alias="updatedBy")


class SystemConfigResponse(AdminBaseModel):
    config: dict[str, SystemConfigEntry]


class SystemConfigUpdateRequest(AdminBaseModel):
    model_config = {
        **AdminBaseModel.model_config,
        "extra": "forbid",
    }

    registration_enabled: bool | None = Field(default=None, alias="registrationEnabled")
    rate_limit_multiplier: float | None = Field(default=None, alias="rateLimitMultiplier", ge=0.1, le=10.0)
    developer_application_cooldown_days: int | None = Field(
        default=None,
        alias="developerApplicationCooldownDays",
        ge=0,
        le=365,
    )


class DashboardResponse(AdminBaseModel):
    total_users: int = Field(alias="totalUsers")
    active_users: int = Field(alias="activeUsers")
    today_registered: int = Field(alias="todayRegistered")
    total_emails_sent: int = Field(alias="totalEmailsSent")
    db_size_mb: float | None = Field(default=None, alias="dbSizeMb")


class ServiceHealth(AdminBaseModel):
    status: str
    detail: str | None = None


class AdminHealthResponse(AdminBaseModel):
    status: str
    services: dict[str, ServiceHealth]


class AuditLogEntry(AdminBaseModel):
    id: int
    user_id: int | None = Field(alias="userId")
    action: str
    detail: dict
    ip: str | None = None
    created_at: datetime = Field(alias="createdAt")


class AuditLogListResponse(AdminBaseModel):
    logs: list[AuditLogEntry]
    total: int
    limit: int
    offset: int
