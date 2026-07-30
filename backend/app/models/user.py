"""用户模型"""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.ext.mutable import MutableDict

from app.database import Base

CREDENTIAL_SOURCE_MANAGED = "managed"
CREDENTIAL_SOURCE_EXTERNAL_BIND = "external_bind"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    hashed_password: Mapped[str] = mapped_column(Text, nullable=False)

    # Stalwart 对接
    stalwart_username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    encrypted_app_password: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    credential_source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CREDENTIAL_SOURCE_MANAGED,
        server_default=CREDENTIAL_SOURCE_MANAGED,
    )

    # 状态
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    settings: Mapped[dict] = mapped_column(MutableDict.as_mutable(JSON), default=dict, nullable=False)

    # 时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
