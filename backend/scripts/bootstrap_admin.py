"""Promote an existing verified user as the initial KB Mail administrator."""

from __future__ import annotations

import argparse
import asyncio

from app.database import get_session_factory
from app.services.admin_bootstrap import AdminBootstrapError, bootstrap_admin


async def _run(username: str) -> int:
    async with get_session_factory()() as db:
        try:
            user = await bootstrap_admin(db, username)
        except AdminBootstrapError as exc:
            print(f"Bootstrap refused: {exc}")
            return 1
    print(f"Administrator ready: {user.username} (id={user.id})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True, help="Existing active user to promote")
    args = parser.parse_args()
    return asyncio.run(_run(args.username))


if __name__ == "__main__":
    raise SystemExit(main())
