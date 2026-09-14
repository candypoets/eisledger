from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from .odoo import OdooClient, OdooCredentials


def _json_array(value: str) -> list[Any]:
    parsed = json.loads(value)
    if not isinstance(parsed, list):
        raise argparse.ArgumentTypeError("value must be a JSON array")
    return parsed


def _json_object(value: str) -> dict[str, Any]:
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise argparse.ArgumentTypeError("value must be a JSON object")
    return parsed


def _client() -> OdooClient:
    path = Path(os.environ.get("EISLEDGER_ODOO_SECRET", "/run/secrets/odoo.json"))
    credentials = OdooCredentials.from_file(
        path,
        expected_tenant_id=os.environ.get("EISLEDGER_TENANT_ID"),
        expected_database=os.environ.get("EISLEDGER_ODOO_DATABASE"),
    )
    return OdooClient(credentials)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Call the Odoo database bound to this Eisledger tenant"
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("context", help="Show the verified tenant company context")
    knowledge = subcommands.add_parser(
        "knowledge", help="List installed localization guidance or read one topic"
    )
    knowledge.add_argument("topic", nargs="?")
    call = subcommands.add_parser("call", help="Execute an Odoo model method")
    call.add_argument("model")
    call.add_argument("method")
    call.add_argument("--args-json", type=_json_array, default=[])
    call.add_argument("--kwargs-json", type=_json_object, default={})
    args = parser.parse_args()

    client = _client()
    if args.command == "context":
        result = client.company_context()
    elif args.command == "knowledge":
        result = client.execute_kw(
            "eisledger.accounting.knowledge", "describe",
            [args.topic] if args.topic is not None else [], {},
        )
    else:
        result = client.execute_kw(args.model, args.method, args.args_json, args.kwargs_json)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
