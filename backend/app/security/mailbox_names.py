"""Shared mailbox localpart validation rules."""

from __future__ import annotations

import re

RESERVED_MAILBOX_LOCALPARTS = frozenset(
    {
        "abuse",
        "admin",
        "hostmaster",
        "noreply",
        "postmaster",
        "root",
        "security",
        "support",
        "webmaster",
    }
)
MAILBOX_LOCALPART_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")


def validate_mailbox_localpart(value: str, *, min_length: int = 3, max_length: int = 32) -> str:
    normalized = value.strip().lower()
    if not min_length <= len(normalized) <= max_length:
        raise ValueError(f"邮箱名称长度必须为 {min_length}-{max_length} 个字符")
    if not MAILBOX_LOCALPART_PATTERN.fullmatch(normalized):
        raise ValueError("邮箱名称只能包含字母、数字、下划线和连字符")
    if normalized in RESERVED_MAILBOX_LOCALPARTS:
        raise ValueError("该邮箱名称为系统保留名称")
    return normalized
