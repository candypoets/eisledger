from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path
from types import ModuleType

import pytest


ROOT = Path(__file__).resolve().parents[1]
DECSAL_PATH = (
    ROOT
    / "odoo_addons"
    / "eisledger_lu_payroll"
    / "services"
    / "decsal.py"
)

D = Decimal


def _load_decsal() -> ModuleType:
    """Load the exporter without importing the addon package or Odoo."""

    assert DECSAL_PATH.is_file(), f"The DECSAL exporter is missing: {DECSAL_PATH}"
    spec = importlib.util.spec_from_file_location("eisledger_lu_decsal", DECSAL_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def decsal() -> ModuleType:
    return _load_decsal()


def _record(decsal: ModuleType, **overrides: object):
    values: dict[str, object] = {
        "employer_matricule": "1234567890123",
        "employee_matricule": "1990010112345",
        "period": "202606",
        "base_remuneration": D("3200.10"),
        "paid_base_hours": 176,
        "monthly_accessories": D("123.45"),
        "overtime_base": D("64.00"),
        "overtime_hours": 4,
        "gratuities_and_benefits": D("250.00"),
        "unemployment_compensation": D("0"),
        "unemployment_hours": 0,
        "public_sector_nonpensionable": D("0"),
        "internal_reference": "PAY-002",
    }
    values.update(overrides)
    return decsal.DecsalRecord(**values)


def test_export_matches_the_official_trace_as_exact_ascii_bytes(
    decsal: ModuleType,
) -> None:
    later_employee = _record(decsal)
    earlier_employee = _record(
        decsal,
        employee_matricule="1988122412345",
        base_remuneration=D("2771.33"),
        paid_base_hours=168,
        monthly_accessories=D("0.00"),
        overtime_base=D("0.00"),
        overtime_hours=0,
        gratuities_and_benefits=D("12.30"),
        unemployment_compensation=D("101.05"),
        unemployment_hours=8,
        public_sector_nonpensionable=D("7.00"),
        start_day=1,
        end_day=30,
        capped_at_7ssm=True,
        internal_reference="PAY-001",
    )

    result = decsal.export_decsal(
        "1234567890123", "ABC123", [later_employee, earlier_employee]
    )

    assert result == (
        b"0;1234567890123;ABC123\r\n"
        b"1;1234567890123;1988122412345;202606;277133;168;0;0;0;"
        b"1230;10105;8;700;01;30;Y;;;;PAY-001\r\n"
        b"1;1234567890123;1990010112345;202606;320010;176;12345;"
        b"6400;4;25000;0;0;0;;;;;;;PAY-002\r\n"
    )
    assert result.isascii()
    assert result.endswith(b"\r\n")

    lines = result.removesuffix(b"\r\n").split(b"\r\n")
    assert len(lines[0].split(b";")) == 3
    assert all(len(line.split(b";")) == 20 for line in lines[1:])


def test_export_order_does_not_depend_on_input_iteration_order(
    decsal: ModuleType,
) -> None:
    first = _record(decsal, employee_matricule="1111111111111")
    second = _record(decsal, employee_matricule="2222222222222")

    forward = decsal.export_decsal(
        "1234567890123", "000001", iter([first, second])
    )
    reverse = decsal.export_decsal(
        "1234567890123", "000001", iter([second, first])
    )

    assert forward == reverse


@pytest.mark.parametrize(
    ("header_employer", "seculine_id", "record_changes", "message"),
    [
        ("123", "000001", {}, "13 digits"),
        ("123456789012A", "000001", {}, "13 digits"),
        ("1234567890123", "12345", {}, "6 ASCII"),
        ("1234567890123", "12;456", {}, "6 ASCII"),
        (
            "1234567890123",
            "000001",
            {"employer_matricule": "123456789012"},
            "13 digits",
        ),
        (
            "1234567890123",
            "000001",
            {"employee_matricule": "123456789012X"},
            "13 digits",
        ),
    ],
)
def test_export_rejects_malformed_identifiers(
    decsal: ModuleType,
    header_employer: str,
    seculine_id: str,
    record_changes: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(decsal.DecsalValidationError, match=message):
        decsal.export_decsal(
            header_employer,
            seculine_id,
            [_record(decsal, **record_changes)],
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("base_remuneration", "100.00", "Decimal"),
        ("base_remuneration", 100.0, "Decimal"),
        ("base_remuneration", D("-0.01"), "negative"),
        ("base_remuneration", D("1.001"), "fractions of a cent"),
        ("base_remuneration", D("10000000.00"), "9-digit"),
        ("base_remuneration", D("NaN"), "finite"),
        ("monthly_accessories", D("Infinity"), "finite"),
        ("overtime_base", D("-1"), "negative"),
        ("gratuities_and_benefits", D("0.009"), "fractions"),
        ("unemployment_compensation", D("-1"), "negative"),
        ("public_sector_nonpensionable", D("999999.991"), "fractions"),
    ],
)
def test_export_rejects_nonrepresentable_money(
    decsal: ModuleType, field: str, value: object, message: str
) -> None:
    with pytest.raises(decsal.DecsalValidationError, match=message):
        decsal.export_decsal(
            "1234567890123", "000001", [_record(decsal, **{field: value})]
        )


@pytest.mark.parametrize("period", ["201912", "202600", "202613", "2026-06", 202606])
def test_export_rejects_bad_periods(decsal: ModuleType, period: object) -> None:
    with pytest.raises(decsal.DecsalValidationError, match="period"):
        decsal.export_decsal(
            "1234567890123", "000001", [_record(decsal, period=period)]
        )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"paid_base_hours": -1}, "paid_base_hours"),
        ({"paid_base_hours": 1.5}, "paid_base_hours"),
        ({"paid_base_hours": True}, "paid_base_hours"),
        ({"paid_base_hours": 1000}, "paid_base_hours"),
        ({"overtime_hours": -1}, "overtime_hours"),
        ({"overtime_hours": 1, "overtime_base": D("0")}, "overtime_base"),
        ({"unemployment_hours": 1}, "unemployment_compensation"),
        (
            {
                "paid_base_hours": 365,
                "unemployment_hours": 8,
                "unemployment_compensation": D("10"),
            },
            "372",
        ),
    ],
)
def test_export_rejects_bad_hours(
    decsal: ModuleType, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(decsal.DecsalValidationError, match=message):
        decsal.export_decsal(
            "1234567890123", "000001", [_record(decsal, **changes)]
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"start_day": 1},
        {"end_day": 30},
        {"start_day": 0, "end_day": 30},
        {"start_day": 20, "end_day": 19},
        {"start_day": 1, "end_day": 31},
        {"start_day": "01", "end_day": 30},
    ],
)
def test_export_rejects_bad_day_ranges(
    decsal: ModuleType, changes: dict[str, object]
) -> None:
    with pytest.raises(decsal.DecsalValidationError, match="day|start_day"):
        decsal.export_decsal(
            "1234567890123", "000001", [_record(decsal, **changes)]
        )


@pytest.mark.parametrize(
    "reference",
    ["A;B", "A\nB", "A\rB", "A\tB", "é", "X" * 31],
)
def test_export_rejects_unsafe_internal_references(
    decsal: ModuleType, reference: str
) -> None:
    with pytest.raises(decsal.DecsalValidationError, match="internal_reference"):
        decsal.export_decsal(
            "1234567890123",
            "000001",
            [_record(decsal, internal_reference=reference)],
        )


def test_multiple_records_for_a_triplet_require_nonoverlapping_day_ranges(
    decsal: ModuleType,
) -> None:
    first = _record(
        decsal,
        start_day=1,
        end_day=15,
        internal_reference="STUDENT",
    )
    second = _record(
        decsal,
        start_day=16,
        end_day=30,
        internal_reference="EMPLOYEE",
    )
    result = decsal.export_decsal(
        "1234567890123", "000001", [second, first]
    )
    details = result.removesuffix(b"\r\n").split(b"\r\n")[1:]
    assert b";01;15;" in details[0]
    assert b";16;30;" in details[1]

    with pytest.raises(decsal.DecsalValidationError, match="overlap"):
        decsal.export_decsal(
            "1234567890123",
            "000001",
            [first, _record(decsal, start_day=15, end_day=30)],
        )

    with pytest.raises(decsal.DecsalValidationError, match="explicit day ranges"):
        decsal.export_decsal(
            "1234567890123", "000001", [first, _record(decsal)]
        )


def test_export_requires_records_and_a_boolean_cap_indicator(
    decsal: ModuleType,
) -> None:
    with pytest.raises(decsal.DecsalValidationError, match="at least one"):
        decsal.export_decsal("1234567890123", "000001", [])

    with pytest.raises(decsal.DecsalValidationError, match="boolean"):
        decsal.export_decsal(
            "1234567890123",
            "000001",
            [_record(decsal, capped_at_7ssm="Y")],
        )


def test_format_provenance_points_to_the_ccss_trace(decsal: ModuleType) -> None:
    assert decsal.DECSAL_FORMAT_VERSION == "18.02.2026"
    assert decsal.DECSAL_SOURCE_URL.startswith("https://ccss.public.lu/")
    assert decsal.DECSAL_SOURCE_URL.endswith("ccss-seculine-trace-DECSAL.pdf")
    assert decsal.DECSAL_RECORD_TERMINATOR == b"\r\n"
