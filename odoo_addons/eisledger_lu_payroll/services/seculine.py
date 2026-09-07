"""Shared wire validation for CCSS serializers; no transport or credentials."""

from datetime import date
import re


def text(value, field, maximum, *, blank=False):
    if not isinstance(value, str) or (not value and not blank):
        raise ValueError(f"{field}: text is required")
    if len(value) > maximum or value != value.strip():
        raise ValueError(f"{field}: maximum {maximum} characters, no surrounding whitespace")
    if any(ord(c) < 32 or ord(c) > 126 or c == ";" for c in value):
        raise ValueError(f"{field}: CCSS requires ASCII without separators/control characters")
    return value


def digits(value, field, length):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{%d}" % length, value):
        raise ValueError(f"{field}: exactly {length} digits required")
    return value


def day(value, field, *, blank=False):
    if value == "" and blank:
        return ""
    digits(value, field, 8)
    try:
        date(int(value[:4]), int(value[4:6]), int(value[6:]))
    except ValueError as exc:
        raise ValueError(f"{field}: invalid YYYYMMDD date") from exc
    return value


def integer(value, field, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"{field}: integer between 0 and {maximum} required")
    return str(value)


def flag(value, field):
    if type(value) is not bool:
        raise ValueError(f"{field}: explicit true or false required")
    return "Y" if value else ""


def header(payload):
    subscriber = digits(payload.get("subscriber_matricule"), "subscriber_matricule", 13)
    number = text(payload.get("seculine_id"), "seculine_id", 6)
    if not re.fullmatch(r"[A-Za-z0-9]{6}", number):
        raise ValueError("seculine_id: exactly six ASCII alphanumeric characters required")
    return ["0", subscriber, number]


def records(payload):
    rows = payload.get("records")
    if not isinstance(rows, list) or not rows or len(rows) > 10000:
        raise ValueError("records: between 1 and 10000 records required")
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError("records: each record must be an object")
    return rows


def wire(rows):
    return ("\r\n".join(";".join(row) for row in rows) + "\r\n").encode("ascii")
