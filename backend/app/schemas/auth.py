"""认证相关的请求/响应模型"""

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.security.mailbox_names import validate_mailbox_localpart


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        return validate_mailbox_localpart(value)

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(char.isupper() for char in value):
            raise ValueError("密码必须包含至少一个大写字母")
        if not any(char.islower() for char in value):
            raise ValueError("密码必须包含至少一个小写字母")
        if not any(char.isdigit() for char in value):
            raise ValueError("密码必须包含至少一个数字")
        return value

    @field_validator("display_name")
    @classmethod
    def no_control_chars(cls, value: str) -> str:
        if any(ord(char) < 32 for char in value):
            raise ValueError("显示名称不能包含控制字符")
        return value


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    display_name: str
    is_active: bool
    is_admin: bool

    model_config = {"from_attributes": True}
