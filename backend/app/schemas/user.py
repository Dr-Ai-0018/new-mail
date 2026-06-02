"""用户账户管理相关 schema"""

import nh3
from pydantic import BaseModel, Field, field_validator

ALLOWED_SIGNATURE_HTML_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s",
    "ul", "ol", "li", "blockquote", "a", "img",
}
ALLOWED_SIGNATURE_HTML_ATTRIBUTES = {
    "a": {"href", "rel", "target"},
    "img": {"src", "alt"},
}
ALLOWED_SIGNATURE_URL_SCHEMES = {"http", "https", "mailto"}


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


class UserSettings(UserSettingsBase):
    language: str = Field(default="zh-CN", max_length=16)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    emails_per_page: int = Field(default=50, alias="emailsPerPage", ge=10, le=100)
    signature_enabled: bool = Field(default=False, alias="signatureEnabled")
    text_signature: str = Field(default="", alias="textSignature", max_length=5000)
    html_signature: str = Field(default="", alias="htmlSignature", max_length=20000)

    @field_validator("language", "timezone")
    @classmethod
    def no_control_chars(cls, value: str) -> str:
        if _contains_control_chars(value):
            raise ValueError("设置字段不能包含控制字符")
        return value

    @field_validator("text_signature", "html_signature")
    @classmethod
    def validate_signature_chars(cls, value: str) -> str:
        if _contains_disallowed_signature_chars(value):
            raise ValueError("签名包含非法控制字符")
        return value

    @field_validator("html_signature")
    @classmethod
    def sanitize_html_signature_value(cls, value: str) -> str:
        return sanitize_html_signature(value)


class UpdateUserSettingsRequest(UserSettingsBase):
    language: str | None = Field(default=None, max_length=16)
    timezone: str | None = Field(default=None, max_length=64)
    emails_per_page: int | None = Field(default=None, alias="emailsPerPage", ge=10, le=100)
    signature_enabled: bool | None = Field(default=None, alias="signatureEnabled")
    text_signature: str | None = Field(default=None, alias="textSignature", max_length=5000)
    html_signature: str | None = Field(default=None, alias="htmlSignature", max_length=20000)

    @field_validator("language", "timezone")
    @classmethod
    def optional_no_control_chars(cls, value: str | None) -> str | None:
        if value is not None and _contains_control_chars(value):
            raise ValueError("设置字段不能包含控制字符")
        return value

    @field_validator("text_signature", "html_signature")
    @classmethod
    def optional_signature_chars(cls, value: str | None) -> str | None:
        if value is not None and _contains_disallowed_signature_chars(value):
            raise ValueError("签名包含非法控制字符")
        return value

    @field_validator("html_signature")
    @classmethod
    def sanitize_optional_html_signature(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return sanitize_html_signature(value)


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
