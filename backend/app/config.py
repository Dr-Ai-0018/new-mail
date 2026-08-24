"""应用配置 — 从环境变量加载"""

import json
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_INSECURE_DEFAULTS = {
    "change-me-in-production",
    "change-me-jwt-secret-at-least-32-bytes",
    "change-me-32-byte-aes-key-here!!",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # App
    app_name: str = "KB Mail"
    kbmail_env: Literal["development", "production"] = "development"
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
    # NoDecode 关掉 pydantic-settings 对复合类型的「进验证器之前先 json.loads 一遍」。
    # 不加这个注解，下面 mode="before" 的验证器对环境变量来源的值永远走不到，
    # 裸字符串与逗号分隔写法会在 EnvSettingsSource 里直接抛 SettingsError。
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://127.0.0.1:5200",
        "http://localhost:5200",
    ]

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

    @property
    def is_production(self) -> bool:
        return self.kbmail_env == "production"

    @model_validator(mode="after")
    def validate_production_contract(self):
        """Fail closed when a production data environment enables dev-only behavior."""
        if not self.is_production:
            return self

        invalid: list[str] = []
        if self.debug:
            invalid.append("DEBUG must be false")
        if self.auto_migrate_on_startup:
            invalid.append("AUTO_MIGRATE_ON_STARTUP must be false")
        if self.allow_legacy_db_bootstrap:
            invalid.append("ALLOW_LEGACY_DB_BOOTSTRAP must be false")
        for key in ("secret_key", "jwt_secret", "aes_key"):
            if getattr(self, key) in _INSECURE_DEFAULTS:
                invalid.append(f"{key.upper()} must not use a placeholder")
        if invalid:
            raise ValueError("KBMAIL_ENV=production requires: " + "; ".join(invalid))
        return self


settings = Settings()
