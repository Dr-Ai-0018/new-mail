"""用户账户管理相关 schema"""

import nh3
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ALLOWED_SIGNATURE_HTML_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s",
    "ul", "ol", "li", "blockquote", "a", "img",
}
ALLOWED_SIGNATURE_HTML_ATTRIBUTES = {
    "a": {"href", "rel", "target"},
    "img": {"src", "alt"},
}
ALLOWED_SIGNATURE_URL_SCHEMES = {"http", "https", "mailto"}
ACCENT_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
QUIET_HOURS_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _contains_control_chars(value: str) -> bool:
    return any(char in "\r\n" or ord(char) < 32 for char in value)


def _contains_disallowed_signature_chars(value: str) -> bool:
    return any((ord(char) < 32 and char not in "\n\r\t") for char in value)


def sanitize_html_signature(value: str) -> str:
    if not value:
        return value
    return nh3.clean(
        value,
        tags=ALLOWED_SIGNATURE_HTML_TAGS,
        attributes=ALLOWED_SIGNATURE_HTML_ATTRIBUTES,
        url_schemes=ALLOWED_SIGNATURE_URL_SCHEMES,
        link_rel=None,
        clean_content_tags={"script", "style"},
    )


class UserSettingsBase(BaseModel):
    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
    }

    @staticmethod
    def _validate_optional_control_chars(value: str | None) -> str | None:
        if value is not None and _contains_control_chars(value):
            raise ValueError("设置字段不能包含控制字符")
        return value

    @staticmethod
    def _validate_optional_signature_chars(value: str | None) -> str | None:
        if value is not None and _contains_disallowed_signature_chars(value):
            raise ValueError("签名包含非法控制字符")
        return value

    @staticmethod
    def _validate_optional_accent_color(value: str | None) -> str | None:
        if value is not None and not ACCENT_COLOR_RE.fullmatch(value):
            raise ValueError("accentColor 必须是 #rrggbb 格式")
        return value

    @staticmethod
    def _validate_optional_quiet_hours(value: str | None) -> str | None:
        if value is not None and not QUIET_HOURS_RE.fullmatch(value):
            raise ValueError("quietHours 必须是 HH:MM 24 小时制格式")
        return value

    @staticmethod
    def _validate_quiet_hours_pair(start: str | None, end: str | None) -> None:
        if (start is None) != (end is None):
            raise ValueError("勿扰起止时间必须同时设置")


class UserSettings(UserSettingsBase):
    language: str = Field(default="zh-CN", max_length=16)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    emails_per_page: int = Field(default=50, alias="emailsPerPage", ge=10, le=100)
    signature_enabled: bool = Field(default=False, alias="signatureEnabled")
    text_signature: str = Field(default="", alias="textSignature", max_length=5000)
    html_signature: str = Field(default="", alias="htmlSignature", max_length=20000)
    theme: Literal["light", "dark", "system"] = "system"
    nav_mode: Literal["dock", "sidebar"] = Field(default="dock", alias="navMode")
    density: Literal["compact", "comfortable"] = "comfortable"
    accent_color: str | None = Field(default=None, alias="accentColor")
    reduce_motion: bool = Field(default=False, alias="reduceMotion")
    date_format: Literal["auto", "iso", "us", "eu"] = Field(default="auto", alias="dateFormat")
    first_day_of_week: Literal[0, 1] = Field(default=1, alias="firstDayOfWeek")
    threading_enabled: bool = Field(default=True, alias="threadingEnabled")
    mark_read_delay_ms: int = Field(default=1500, alias="markReadDelayMs", ge=0, le=10000)
    send_delay_seconds: int = Field(default=5, alias="sendDelaySeconds", ge=0, le=60)
    shortcuts_enabled: bool = Field(default=True, alias="shortcutsEnabled")
    signature_on_reply: bool = Field(default=True, alias="signatureOnReply")
    default_compose_format: Literal["html", "plain"] = Field(default="html", alias="defaultComposeFormat")
    quote_style: Literal["prefix", "collapsed", "none"] = Field(default="prefix", alias="quoteStyle")
    desktop_notify_enabled: bool = Field(default=False, alias="desktopNotifyEnabled")
    notify_sound_enabled: bool = Field(default=True, alias="notifySoundEnabled")
    quiet_hours_start: str | None = Field(default=None, alias="quietHoursStart")
    quiet_hours_end: str | None = Field(default=None, alias="quietHoursEnd")
    remote_images: Literal["always", "never", "prompt"] = Field(default="prompt", alias="remoteImages")
    session_timeout_minutes: int = Field(default=0, alias="sessionTimeoutMinutes", ge=0, le=1440)

    @field_validator("language", "timezone")
    @classmethod
    def no_control_chars(cls, value: str) -> str:
        return cls._validate_optional_control_chars(value) or ""

    @field_validator("text_signature", "html_signature")
    @classmethod
    def validate_signature_chars(cls, value: str) -> str:
        return cls._validate_optional_signature_chars(value) or ""

    @field_validator("html_signature")
    @classmethod
    def sanitize_html_signature_value(cls, value: str) -> str:
        return sanitize_html_signature(value)

    @field_validator("accent_color")
    @classmethod
    def validate_accent_color(cls, value: str | None) -> str | None:
        return cls._validate_optional_accent_color(value)

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def validate_quiet_hours(cls, value: str | None) -> str | None:
        return cls._validate_optional_quiet_hours(value)

    @model_validator(mode="after")
    def validate_quiet_hours_pair(self):
        self._validate_quiet_hours_pair(self.quiet_hours_start, self.quiet_hours_end)
        return self


class UpdateUserSettingsRequest(UserSettingsBase):
    language: str | None = Field(default=None, max_length=16)
    timezone: str | None = Field(default=None, max_length=64)
    emails_per_page: int | None = Field(default=None, alias="emailsPerPage", ge=10, le=100)
    signature_enabled: bool | None = Field(default=None, alias="signatureEnabled")
    text_signature: str | None = Field(default=None, alias="textSignature", max_length=5000)
    html_signature: str | None = Field(default=None, alias="htmlSignature", max_length=20000)
    theme: Literal["light", "dark", "system"] | None = None
    nav_mode: Literal["dock", "sidebar"] | None = Field(default=None, alias="navMode")
    density: Literal["compact", "comfortable"] | None = None
    accent_color: str | None = Field(default=None, alias="accentColor")
    reduce_motion: bool | None = Field(default=None, alias="reduceMotion")
    date_format: Literal["auto", "iso", "us", "eu"] | None = Field(default=None, alias="dateFormat")
    first_day_of_week: Literal[0, 1] | None = Field(default=None, alias="firstDayOfWeek")
    threading_enabled: bool | None = Field(default=None, alias="threadingEnabled")
    mark_read_delay_ms: int | None = Field(default=None, alias="markReadDelayMs", ge=0, le=10000)
    send_delay_seconds: int | None = Field(default=None, alias="sendDelaySeconds", ge=0, le=60)
    shortcuts_enabled: bool | None = Field(default=None, alias="shortcutsEnabled")
    signature_on_reply: bool | None = Field(default=None, alias="signatureOnReply")
    default_compose_format: Literal["html", "plain"] | None = Field(default=None, alias="defaultComposeFormat")
    quote_style: Literal["prefix", "collapsed", "none"] | None = Field(default=None, alias="quoteStyle")
    desktop_notify_enabled: bool | None = Field(default=None, alias="desktopNotifyEnabled")
    notify_sound_enabled: bool | None = Field(default=None, alias="notifySoundEnabled")
    quiet_hours_start: str | None = Field(default=None, alias="quietHoursStart")
    quiet_hours_end: str | None = Field(default=None, alias="quietHoursEnd")
    remote_images: Literal["always", "never", "prompt"] | None = Field(default=None, alias="remoteImages")
    session_timeout_minutes: int | None = Field(default=None, alias="sessionTimeoutMinutes", ge=0, le=1440)

    @field_validator("language", "timezone")
    @classmethod
    def optional_no_control_chars(cls, value: str | None) -> str | None:
        return cls._validate_optional_control_chars(value)

    @field_validator("text_signature", "html_signature")
    @classmethod
    def optional_signature_chars(cls, value: str | None) -> str | None:
        return cls._validate_optional_signature_chars(value)

    @field_validator("html_signature")
    @classmethod
    def sanitize_optional_html_signature(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return sanitize_html_signature(value)

    @field_validator("accent_color")
    @classmethod
    def validate_optional_accent_color(cls, value: str | None) -> str | None:
        return cls._validate_optional_accent_color(value)

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def validate_optional_quiet_hours(cls, value: str | None) -> str | None:
        return cls._validate_optional_quiet_hours(value)

    @model_validator(mode="after")
    def validate_optional_quiet_hours_pair(self):
        provided_fields = self.model_fields_set
        if "quiet_hours_start" in provided_fields and "quiet_hours_end" in provided_fields:
            self._validate_quiet_hours_pair(self.quiet_hours_start, self.quiet_hours_end)
        return self


class UserSettingsResponse(UserSettingsBase):
    settings: UserSettings


class UserProfile(UserSettingsBase):
    id: int
    username: str
    email: str
    display_name: str = Field(alias="displayName")
    is_active: bool = Field(alias="isActive")
    is_admin: bool = Field(alias="isAdmin")

    model_config = {
        "from_attributes": True,
        "populate_by_name": True,
        "extra": "ignore",
    }


class UpdateProfileRequest(UserSettingsBase):
    display_name: str = Field(alias="displayName", min_length=1, max_length=128)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        if _contains_control_chars(value):
            raise ValueError("显示名称不能包含控制字符")
        return value


class UserProfileResponse(UserSettingsBase):
    user: UserProfile


class ChangePasswordRequest(UserSettingsBase):
    old_password: str = Field(alias="oldPassword", min_length=8, max_length=128)
    new_password: str = Field(alias="newPassword", min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(char.isupper() for char in value):
            raise ValueError("密码必须包含至少一个大写字母")
        if not any(char.islower() for char in value):
            raise ValueError("密码必须包含至少一个小写字母")
        if not any(char.isdigit() for char in value):
            raise ValueError("密码必须包含至少一个数字")
        return value


class DeleteAccountRequest(UserSettingsBase):
    password: str = Field(min_length=8, max_length=128)


class UserActionResponse(UserSettingsBase):
    status: str
