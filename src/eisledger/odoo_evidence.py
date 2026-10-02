"""Typed CLI inputs for the ordinary tenant-bound atomic evidence operation."""
from __future__ import annotations

import json
from pathlib import Path
import re


MAX_JSON_BYTES = 4 * 1024 * 1024


def read_json_bytes(raw: bytes, expected: type):
    """Validate bounded input without disclosing accounting contents."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    try:
        if len(raw) > MAX_JSON_BYTES:
            raise ValueError("JSON input exceeds limit")
        value = json.loads(raw, object_pairs_hook=unique_object)
        json.dumps(value, allow_nan=False)
        if not isinstance(value, expected):
            raise ValueError("Wrong JSON container")
    except (OSError, ValueError, UnicodeError, RecursionError):
        kind = "object" if expected is dict else "array"
        raise ValueError(f"Input file must be readable finite JSON ({kind}), with unique keys and at most 4 MiB; contents suppressed") from None
    return value


def read_json_file(path: Path, expected: type):
    """Fail before connection; never echo file contents in validation errors."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_JSON_BYTES + 1)
    except (OSError, ValueError, UnicodeError, RecursionError):
        kind = "object" if expected is dict else "array"
        raise ValueError(f"Input file must be readable finite JSON ({kind}), with unique keys and at most 4 MiB; contents suppressed") from None
    return read_json_bytes(raw, expected)


def application_step(evidence_ids: list[int], model: str, values: dict,
                     record_ids: list[int] | None) -> dict:
    """Only compose arguments; Odoo retains ACLs, validation and all calculations."""
    for ids in (evidence_ids,) if record_ids is None else (evidence_ids, record_ids):
        if (not ids or any(type(value) is not int or value <= 0 for value in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("Supply distinct positive evidence and target record IDs")
    if not re.fullmatch(r"[A-Za-z_][\w.]*", model) or not isinstance(values, dict):
        raise ValueError("Supply an Odoo model and a values object")
    args = [evidence_ids, model, values]
    if record_ids is not None:
        args.append(record_ids)
    return {"id": "apply", "model": "eisledger.authority.document",
            "method": "record_and_apply", "args": args, "kwargs": {}}
