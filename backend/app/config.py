"""应用配置 — 从环境变量加载"""

import json
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # App
    app_name: str = "KB Mail"
    debug: bool = False
    secret_key: str = "change-me-in-production"
    kbmail_backend_host: str = "127.0.0.1"
    kbmail_backend_port: int = 8200

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/kbmail"
    auto_migrate_on_startup: bool = True
    allow_legacy_db_bootstrap: bool = True

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret: str = "change-me-jwt-secret-at-least-32-bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    refresh_token_ttl_seconds: int = 7 * 24 * 60 * 60

    # Stalwart
    stalwart_url: str = "https://mail.example.com"
    stalwart_admin_user: str = ""
    stalwart_admin_pass: str = ""
    mail_domain: str = "example.com"
    stalwart_management_mode: Literal["legacy", "auto", "modern"] = "legacy"

    # Developer API documentation
    dev_api_error_docs_url: str = "https://docs.example.com/api/errors"

    # AES encryption for app-passwords
    aes_key: str = "change-me-32-byte-aes-key-here!!"  # 必须32字节

    # Admin
    admin_username: str = ""  # 已弃用；公网注册/登录不再按用户名自动提权

    # CORS
    cors_origins: list[str] = ["http://127.0.0.1:5200", "http://localhost:5200"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS 必须是字符串数组")
                return parsed
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value


settings = Settings()

_INSECURE_DEFAULTS = {
    "change-me-in-production",
    "change-me-jwt-secret-at-least-32-bytes",
    "change-me-32-byte-aes-key-here!!",
}

if not settings.debug:
    for key in ("secret_key", "jwt_secret", "aes_key"):
        if getattr(settings, key) in _INSECURE_DEFAULTS:
            raise RuntimeError(f"生产环境必须配置 {key.upper()}，不能使用默认值")
