"""Read-only KB Mail deployment preflight and Stalwart account inspection."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections.abc import Sequence

from app.services.account_reconcile import AccountReconcileService, ReconcileResult, exit_code_for


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight = subparsers.add_parser("preflight", help="Read-only infrastructure preflight")
    preflight.add_argument("--json", action="store_true", dest="as_json")
    inspect = subparsers.add_parser("inspect", help="Read-only local/Stalwart account inspection")
    inspect.add_argument("--username", required=True, help="KB Mail local username")
    inspect.add_argument("--stalwart-username", help="Optional explicit Stalwart principal name")
    inspect.add_argument("--json", action="store_true", dest="as_json")
    return parser


def render_text(result: ReconcileResult) -> str:
    payload = result.as_dict()
    targets = payload["targets"]
    lines = [
        f"environment: {payload['environment']}",
        f"database_target: {targets['database']['host']}/{targets['database']['database']}",
        f"redis_target: {targets['redis']['host']}/{targets['redis']['db']}",
        "stalwart_target: "
        f"{targets['stalwart']['origin']} domain={targets['stalwart']['domain']} "
        f"mode={targets['stalwart']['management_mode']}",
    ]
    if "account" in targets:
        account = targets["account"]
        lines.append(f"account_target: {account['username']} -> {account['stalwart_username']}")
    for component, state in payload["service_status"].items():
        lines.append(f"{component}: {state}")
    if payload["mapping_state"] is not None:
        lines.append(f"mapping_state: {payload['mapping_state']}")
    lines.append(f"jmap_status: {payload['jmap_status']}")
    for error in payload["errors"]:
        lines.append(f"error: {error['component']}.{error['code']}")
    return "\n".join(lines)


async def run(args: argparse.Namespace, service: AccountReconcileService) -> ReconcileResult:
    if args.command == "preflight":
        return await service.preflight()
    return await service.inspect(args.username, args.stalwart_username)


def main(argv: Sequence[str] | None = None, *, service: AccountReconcileService | None = None) -> int:
    args = build_parser().parse_args(argv)
    previous_logging_disable = logging.root.manager.disable
    if args.as_json:
        # JSON is a script contract: SQL echo or HTTP diagnostics must not prefix it.
        logging.disable(logging.CRITICAL)
    try:
        result = asyncio.run(run(args, service or AccountReconcileService()))
    finally:
        if args.as_json:
            logging.disable(previous_logging_disable)
    print(json.dumps(result.as_dict(), ensure_ascii=False, sort_keys=True) if args.as_json else render_text(result))
    return exit_code_for(result)


if __name__ == "__main__":
    raise SystemExit(main())
