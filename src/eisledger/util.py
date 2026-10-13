from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from email.utils import parseaddr

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_.-]+")


def utcnow() -> str:
    return datetime.now(UTC).isoformat()


def review_now() -> str:
    """Fixed-width UTC timestamp used by review expiry columns (string-comparable)."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def normalize_email(value: str) -> str:
    _, address = parseaddr(value)
    address = address.strip().lower()
    if not EMAIL_RE.match(address):
        raise ValueError("A valid email address is required")
    return address


def safe_component(value: str, fallback: str = "item") -> str:
    cleaned = SAFE_ID_RE.sub("-", value).strip(".-")
    return cleaned[:120] or fallback

