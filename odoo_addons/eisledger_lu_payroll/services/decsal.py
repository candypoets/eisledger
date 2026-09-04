"""Pure-Python serializer for the Luxembourg CCSS ``DECSAL.dta`` trace.

The serializer intentionally does not import Odoo.  Monetary inputs are euro
amounts represented by :class:`~decimal.Decimal`; they are converted to
integer cents without rounding.  The resulting file is ASCII, semicolon
delimited, and terminates every record (including the last one) with CRLF.

Only the CCSS-published trace is authoritative.  Its source and version are
kept as constants so an exported artifact can retain its format provenance.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable


DECSAL_FORMAT_VERSION = "18.02.2026"
DECSAL_SOURCE_URL = (
    "https://ccss.public.lu/dam-assets/seculine/traces/"
    "ccss-seculine-trace-DECSAL.pdf"
)
DECSAL_SOURCE_RETRIEVED_ON = "2026-09-04"
DECSAL_ENCODING = "ascii"
DECSAL_RECORD_TERMINATOR = b"\r\n"

_MATRICULE_RE = re.compile(r"^[0-9]{13}$")
_SECULINE_RE = re.compile(r"^[A-Za-z0-9]{6}$")
_PERIOD_RE = re.compile(r"^(?P<year>[0-9]{4})(?P<month>[0-9]{2})$")
_MAX_CENTS = 999_999_999
_MAX_EUROS = Decimal("9999999.99")
_MAX_HOURS = 999


class DecsalValidationError(ValueError):
    """Raised when a value cannot be represented by the official trace."""


@dataclass(frozen=True, slots=True)
class DecsalRecord:
    """One type-1 monthly salary declaration.

    Amounts are expressed in euros and must be finite ``Decimal`` values with
    no fraction smaller than one cent.  ``start_day`` and ``end_day`` are only
    used together when a change of affiliation status requires more than one
    record for the same employee and period.
    """

    employer_matricule: str
    employee_matricule: str
    period: str
    base_remuneration: Decimal
    paid_base_hours: int
    monthly_accessories: Decimal = Decimal("0")
    overtime_base: Decimal = Decimal("0")
    overtime_hours: int = 0
    gratuities_and_benefits: Decimal = Decimal("0")
    unemployment_compensation: Decimal = Decimal("0")
    unemployment_hours: int = 0
    public_sector_nonpensionable: Decimal = Decimal("0")
    start_day: int | None = None
    end_day: int | None = None
    capped_at_7ssm: bool = False
    internal_reference: str = ""


def _identifier(value: object, field: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        if field == "seculine_id":
            expected = "exactly 6 ASCII alphanumeric characters"
        else:
            expected = "exactly 13 digits"
        raise DecsalValidationError(f"{field} must contain {expected}")
    return value


def _period(value: object) -> tuple[str, int, int]:
    if not isinstance(value, str):
        raise DecsalValidationError("period must be a YYYYMM string")
    match = _PERIOD_RE.fullmatch(value)
    if match is None:
        raise DecsalValidationError("period must be a valid YYYYMM value")
    year = int(match.group("year"))
    month = int(match.group("month"))
    if year < 2020 or not 1 <= month <= 12:
        raise DecsalValidationError(
            "period must be January 2020 or later and contain a valid month"
        )
    return value, year, month


def _cents(value: object, field: str) -> str:
    if not isinstance(value, Decimal):
        raise DecsalValidationError(f"{field} must be a Decimal euro amount")
    if not value.is_finite():
        raise DecsalValidationError(f"{field} must be finite")
    if value < 0:
        raise DecsalValidationError(f"{field} cannot be negative")
    if value > _MAX_EUROS:
        raise DecsalValidationError(f"{field} exceeds the 9-digit cents field")

    cents = value * 100
    integral_cents = cents.to_integral_value()
    if cents != integral_cents:
        raise DecsalValidationError(f"{field} cannot contain fractions of a cent")
    integer_cents = int(integral_cents)
    if integer_cents > _MAX_CENTS:  # Defensive if the constants ever diverge.
        raise DecsalValidationError(f"{field} exceeds the 9-digit cents field")
    return str(integer_cents)


def _hours(value: object, field: str) -> str:
    if type(value) is not int or not 0 <= value <= _MAX_HOURS:
        raise DecsalValidationError(
            f"{field} must be an integer between 0 and {_MAX_HOURS}"
        )
    return str(value)


def _days(
    start_day: object, end_day: object, *, year: int, month: int
) -> tuple[str, str]:
    if start_day is None and end_day is None:
        return "", ""
    if start_day is None or end_day is None:
        raise DecsalValidationError("start_day and end_day must be supplied together")
    if type(start_day) is not int or type(end_day) is not int:
        raise DecsalValidationError("start_day and end_day must be integers")

    last_day = calendar.monthrange(year, month)[1]
    if not 1 <= start_day <= end_day <= last_day:
        raise DecsalValidationError(
            f"day range must be ordered and fall within {year:04d}-{month:02d}"
        )
    return f"{start_day:02d}", f"{end_day:02d}"


def _reference(value: object) -> str:
    if not isinstance(value, str):
        raise DecsalValidationError("internal_reference must be a string")
    if len(value) > 30:
        raise DecsalValidationError("internal_reference cannot exceed 30 characters")
    if ";" in value or "\r" in value or "\n" in value:
        raise DecsalValidationError(
            "internal_reference cannot contain semicolons or line breaks"
        )
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise DecsalValidationError(
            "internal_reference cannot contain ASCII control characters"
        )
    try:
        value.encode(DECSAL_ENCODING)
    except UnicodeEncodeError as exc:
        raise DecsalValidationError(
            "internal_reference must contain ASCII characters only"
        ) from exc
    return value


def _record_fields(record: DecsalRecord) -> tuple[str, ...]:
    if not isinstance(record, DecsalRecord):
        raise DecsalValidationError("records must contain DecsalRecord instances")

    employer = _identifier(
        record.employer_matricule, "employer_matricule", _MATRICULE_RE
    )
    employee = _identifier(
        record.employee_matricule, "employee_matricule", _MATRICULE_RE
    )
    period, year, month = _period(record.period)
    base = _cents(record.base_remuneration, "base_remuneration")
    paid_hours = _hours(record.paid_base_hours, "paid_base_hours")
    accessories = _cents(record.monthly_accessories, "monthly_accessories")
    overtime_base = _cents(record.overtime_base, "overtime_base")
    overtime_hours = _hours(record.overtime_hours, "overtime_hours")
    gratuities = _cents(
        record.gratuities_and_benefits, "gratuities_and_benefits"
    )
    unemployment = _cents(
        record.unemployment_compensation, "unemployment_compensation"
    )
    unemployment_hours = _hours(
        record.unemployment_hours, "unemployment_hours"
    )
    nonpensionable = _cents(
        record.public_sector_nonpensionable, "public_sector_nonpensionable"
    )
    start_day, end_day = _days(
        record.start_day, record.end_day, year=year, month=month
    )

    if record.paid_base_hours + record.unemployment_hours > 372:
        raise DecsalValidationError(
            "paid_base_hours plus unemployment_hours cannot exceed 372"
        )
    if record.overtime_hours and record.overtime_base == 0:
        raise DecsalValidationError(
            "overtime_base must be positive when overtime_hours is positive"
        )
    if record.unemployment_hours and record.unemployment_compensation == 0:
        raise DecsalValidationError(
            "unemployment_compensation must be positive when "
            "unemployment_hours is positive"
        )
    if type(record.capped_at_7ssm) is not bool:
        raise DecsalValidationError("capped_at_7ssm must be a boolean")

    fields = (
        "1",
        employer,
        employee,
        period,
        base,
        paid_hours,
        accessories,
        overtime_base,
        overtime_hours,
        gratuities,
        unemployment,
        unemployment_hours,
        nonpensionable,
        start_day,
        end_day,
        "Y" if record.capped_at_7ssm else "",
        "",
        "",
        "",
        _reference(record.internal_reference),
    )
    assert len(fields) == 20
    return fields


def _reject_duplicate_or_overlapping_ranges(
    records: list[tuple[str, ...]],
) -> None:
    """Enforce the CCSS one-record rule and its status-change exception."""

    by_key: dict[tuple[str, str, str], list[tuple[str, ...]]] = {}
    for fields in records:
        by_key.setdefault((fields[1], fields[2], fields[3]), []).append(fields)

    for key, group in by_key.items():
        if len(group) == 1:
            continue
        if any(not fields[13] or not fields[14] for fields in group):
            raise DecsalValidationError(
                "multiple records for one employer, employee, and period require "
                "explicit day ranges"
            )
        ordered = sorted(group, key=lambda fields: (int(fields[13]), int(fields[14])))
        previous_end = 0
        for fields in ordered:
            start = int(fields[13])
            end = int(fields[14])
            if start <= previous_end:
                raise DecsalValidationError(
                    "day ranges overlap for employer/employee/period " + "/".join(key)
                )
            previous_end = end


def export_decsal(
    employer_matricule: str,
    seculine_id: str,
    records: Iterable[DecsalRecord],
) -> bytes:
    """Serialize a complete ``DECSAL.dta`` transfer as deterministic bytes.

    Records are ordered by employer, employee, reference period, day range,
    internal reference, and finally their complete field content.  This gives
    identical bytes for identical records regardless of caller iteration order.
    """

    header_employer = _identifier(
        employer_matricule, "employer_matricule", _MATRICULE_RE
    )
    header_seculine = _identifier(seculine_id, "seculine_id", _SECULINE_RE)

    try:
        details = [_record_fields(record) for record in records]
    except TypeError as exc:
        raise DecsalValidationError("records must be an iterable") from exc
    if not details:
        raise DecsalValidationError("at least one salary record is required")

    _reject_duplicate_or_overlapping_ranges(details)
    details.sort(
        key=lambda fields: (
            fields[1],
            fields[2],
            fields[3],
            int(fields[13]) if fields[13] else 0,
            int(fields[14]) if fields[14] else 0,
            fields[19],
            fields,
        )
    )

    lines = [";".join(("0", header_employer, header_seculine))]
    lines.extend(";".join(fields) for fields in details)
    text = "\r\n".join(lines) + "\r\n"
    return text.encode(DECSAL_ENCODING)


__all__ = [
    "DECSAL_ENCODING",
    "DECSAL_FORMAT_VERSION",
    "DECSAL_RECORD_TERMINATOR",
    "DECSAL_SOURCE_RETRIEVED_ON",
    "DECSAL_SOURCE_URL",
    "DecsalRecord",
    "DecsalValidationError",
    "export_decsal",
]
