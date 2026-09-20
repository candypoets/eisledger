from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any


def _canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _canonical(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        # Odoo stores payroll amounts and rates as floats. Converting through
        # str avoids platform-specific binary float representations in the
        # durable calculation fingerprint.
        return format(Decimal(str(value)), "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if value is None or isinstance(value, (bool, int, str)):
        return value
    raise TypeError(f"Unsupported fingerprint value: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    return json.dumps(
        _canonical(value),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def canonical_digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def canonical_snapshot(value: Any) -> Any:
    """Use the immutable payload representation at RPC boundaries too.

    In particular, Odoo's RPC encoder otherwise serializes datetime objects
    differently from the ISO representation in a signed/digested package.
    """
    return json.loads(canonical_json(value))
