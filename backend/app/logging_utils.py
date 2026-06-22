"""Structured-ish log helpers."""

from __future__ import annotations


def format_log_fields(**fields: object) -> str:
    parts: list[str] = []
    for key, value in fields.items():
        if value is None:
            continue
        rendered = str(value).replace("\n", "\\n")
        parts.append(f"{key}={rendered}")
    return " ".join(parts)
