"""User session management wire contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class UserSessionBase(BaseModel):
    model_config = {
        "populate_by_name": True,
        "from_attributes": True,
        "extra": "ignore",
    }


class UserSessionInfo(UserSessionBase):
    id: str
    device_label: str = Field(alias="deviceLabel")
    ip: str
    created_at: datetime = Field(alias="createdAt")
    last_seen_at: datetime = Field(alias="lastSeenAt")
    is_current: bool = Field(alias="isCurrent")


class UserSessionListResponse(UserSessionBase):
    sessions: list[UserSessionInfo]


class UserSessionDeleteResponse(UserSessionBase):
    status: Literal["ok"]


class UserSessionsDeleteResponse(UserSessionBase):
    status: Literal["ok"]
    revoked: int
