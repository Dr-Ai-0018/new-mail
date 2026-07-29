"""Minimal S15 Dev API flow. Set KBM_TOKEN and optionally KBM_API_BASE."""

from __future__ import annotations

import os
import time

import httpx

from app.services.environment_guard import require_development


def main() -> None:
    require_development("the Dev API demo")
    base = os.getenv("KBM_API_BASE", "http://127.0.0.1:8200/api/dev/v1")
    headers = {"Authorization": f"Bearer {os.environ['KBM_TOKEN']}"}

    mailbox = httpx.post(
        f"{base}/mailboxes",
        headers=headers,
        json={"localpart": f"demo-{int(time.time())}", "label": "S15 demo"},
        timeout=30,
    ).json()["mailbox"]
    mailbox_id = mailbox["id"]

    messages = httpx.get(
        f"{base}/mailboxes/{mailbox_id}/messages", headers=headers, params={"limit": 3}, timeout=30
    ).json()["messages"]
    if messages:
        detail = httpx.get(
            f"{base}/mailboxes/{mailbox_id}/messages/{messages[0]['id']}", headers=headers, timeout=30
        ).json()["message"]
        httpx.post(
            f"{base}/mailboxes/{mailbox_id}/messages/send",
            headers=headers,
            json={"to": [detail["from"][0]["email"]], "subject": f"Re: {detail['subject']}", "text_body": "收到"},
            timeout=30,
        ).raise_for_status()
        httpx.post(
            f"{base}/mailboxes/{mailbox_id}/messages/batch",
            headers=headers,
            json={"action": "read", "ids": [item["id"] for item in messages]},
            timeout=30,
        ).raise_for_status()

    httpx.delete(f"{base}/mailboxes/{mailbox_id}", headers=headers, timeout=30).raise_for_status()
    print("S15 Dev API flow completed")


if __name__ == "__main__":
    main()
