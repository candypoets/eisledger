from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

import pytest


ROOT = Path(__file__).resolve().parents[1]
SERVICE_PATH = (
    ROOT
    / "odoo_addons"
    / "eisledger_lu_payroll"
    / "services"
    / "employment_cases.py"
)
D = Decimal


def _load_service() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "eisledger_lu_employment_cases", SERVICE_PATH
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def service() -> ModuleType:
    return _load_service()


def _assert_decimal_result(result: Any) -> None:
    assert isinstance(result, dict)
    assert result
    assert all(isinstance(value, Decimal) for value in result.values())


def test_provenance_uses_official_luxembourg_sources(service: ModuleType) -> None:
    assert set(service.PROVENANCE) == {
        "overtime",
        "sunday_holiday",
        "adolescent_sunday_holiday",
        "severance",
        "annual_leave",
        "meal_voucher",
        "mde",
        "paternity",
        "carer",
        "force_majeure",
    }
    assert all(url.startswith("https://") for url in service.PROVENANCE.values())
    assert all(
        any(
            domain in url
            for domain in (
                "itm.public.lu",
                "impotsdirects.public.lu",
                "guichet.public.lu",
            )
        )
        for url in service.PROVENANCE.values()
    )


def test_hourly_rate_uses_the_statutory_173_hour_divisor(
    service: ModuleType,
) -> None:
    result = service.hourly_rate("3500.00")
    _assert_decimal_result(result)
    assert result == {
        "monthly_salary": D("3500.00"),
        "monthly_hours": D("173"),
        "hourly_rate": D("20.2312"),
    }


def test_overtime_cash_matches_the_official_3500_euro_example(
    service: ModuleType,
) -> None:
    result = service.overtime_cash("3500.00", "10", "0.40")
    _assert_decimal_result(result)
    assert result == {
        "overtime_hours": D("10.0000"),
        "hourly_rate": D("20.2312"),
        "premium_rate": D("0.40"),
        "base_amount": D("202.31"),
        "premium_amount": D("80.92"),
        "cash_amount": D("283.23"),
    }


def test_overtime_accepts_a_more_favourable_contractual_premium(
    service: ModuleType,
) -> None:
    result = service.overtime_cash("3500.00", "10", "0.50")
    assert result["base_amount"] == D("202.31")
    assert result["premium_amount"] == D("101.16")
    assert result["cash_amount"] == D("303.47")


def test_overtime_rejects_a_premium_below_40_percent(
    service: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="40 percent"):
        service.overtime_cash("3500", "1", "0.3999")


def test_overtime_compensatory_leave_is_one_and_a_half_hours(
    service: ModuleType,
) -> None:
    result = service.overtime_compensatory_leave("10")
    _assert_decimal_result(result)
    assert result == {
        "overtime_hours": D("10.0000"),
        "leave_factor": D("1.5"),
        "compensatory_leave_hours": D("15.0000"),
    }


@pytest.mark.parametrize(
    ("adolescent", "expected_rate", "expected_amount"),
    [(False, "0.70", "113.30"), (True, "1.00", "161.85")],
)
def test_sunday_premium_depends_on_explicit_adolescent_status(
    service: ModuleType,
    adolescent: bool,
    expected_rate: str,
    expected_amount: str,
) -> None:
    result = service.cumulative_work_premiums(
        "3500.00",
        "8",
        is_sunday=True,
        is_public_holiday=False,
        is_overtime=False,
        is_adolescent=adolescent,
    )
    assert result["sunday_rate"] == D(expected_rate)
    assert result["sunday_premium"] == D(expected_amount)
    assert result["holiday_premium"] == D("0.00")
    assert result["overtime_premium"] == D("0.00")


def test_holiday_sunday_and_overtime_premiums_are_explicitly_cumulative(
    service: ModuleType,
) -> None:
    result = service.cumulative_work_premiums(
        "3500.00",
        "8",
        is_sunday=True,
        is_public_holiday=True,
        is_overtime=True,
        is_adolescent=False,
        overtime_premium_rate="0.40",
    )
    _assert_decimal_result(result)
    assert result["reference_base"] == D("161.85")
    assert result["sunday_premium"] == D("113.30")
    assert result["holiday_premium"] == D("161.85")
    assert result["overtime_premium"] == D("64.74")
    assert result["cumulative_rate"] == D("2.10")
    assert result["total_premium"] == D("339.89")


def test_work_premium_flags_must_be_explicit_booleans(service: ModuleType) -> None:
    with pytest.raises(TypeError, match="is_sunday"):
        service.cumulative_work_premiums(
            "3500",
            "8",
            is_sunday=1,
            is_public_holiday=False,
            is_overtime=False,
            is_adolescent=False,
        )


@pytest.mark.parametrize(
    ("years", "months"),
    [
        ("0", "0"),
        ("4", "0"),
        ("5", "1"),
        ("9", "1"),
        ("10", "2"),
        ("14", "2"),
        ("15", "3"),
        ("19", "3"),
        ("20", "6"),
        ("24", "6"),
        ("25", "9"),
        ("29", "9"),
        ("30", "12"),
        ("45", "12"),
    ],
)
def test_statutory_severance_month_thresholds(
    service: ModuleType, years: str, months: str
) -> None:
    result = service.severance_months(years)
    _assert_decimal_result(result)
    assert result["severance_months"] == D(months)


def test_severance_amount_uses_a_validated_twelve_month_average(
    service: ModuleType,
) -> None:
    result = service.severance_amount(
        "20",
        "4500.00",
        reference_period_months="12",
        reference_validated=True,
    )
    _assert_decimal_result(result)
    assert result == {
        "completed_service_years": D("20"),
        "reference_period_months": D("12"),
        "eligible_monthly_average": D("4500.00"),
        "severance_months": D("6"),
        "severance_amount": D("27000.00"),
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"reference_period_months": "3", "reference_validated": True},
        {"reference_period_months": "12", "reference_validated": False},
    ],
)
def test_severance_rejects_an_unvalidated_or_wrong_reference_period(
    service: ModuleType, kwargs: dict[str, Any]
) -> None:
    with pytest.raises(ValueError, match="12-month|confirmed"):
        service.severance_amount("10", "4000", **kwargs)


def test_annual_leave_entitlement_and_one_twelfth_accrual(
    service: ModuleType,
) -> None:
    full_year = service.annual_leave_entitlement("26", "8", "12")
    assert full_year["annual_entitlement_hours"] == D("208.0000")
    assert full_year["accrued_days"] == D("26.0000")
    assert full_year["accrued_hours"] == D("208.0000")

    five_months = service.annual_leave_entitlement("26", "8", "5")
    assert five_months["accrued_days"] == D("10.8333")
    assert five_months["accrued_hours"] == D("86.6667")

    part_time = service.annual_leave_entitlement("26", "4", "12")
    assert part_time["annual_entitlement_days"] == D("26.0000")
    assert part_time["annual_entitlement_hours"] == D("104.0000")


def test_annual_leave_rejects_less_than_26_days_or_more_than_12_months(
    service: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="below 26"):
        service.annual_leave_entitlement("25.99", "8", "12")
    with pytest.raises(ValueError, match="exceed 12"):
        service.annual_leave_entitlement("26", "8", "13")


@pytest.mark.parametrize("reference_months", ["3", "12"])
def test_annual_leave_pay_uses_caller_validated_reference_average(
    service: ModuleType, reference_months: str
) -> None:
    result = service.annual_leave_pay(
        "3460.00",
        "16",
        reference_period_months=reference_months,
        reference_validated=True,
    )
    _assert_decimal_result(result)
    assert result["hourly_leave_rate"] == D("20.0000")
    assert result["leave_pay"] == D("320.00")


def test_annual_leave_pay_rejects_unvalidated_or_invalid_reference(
    service: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="confirmed"):
        service.annual_leave_pay(
            "3460",
            "8",
            reference_period_months="3",
            reference_validated=False,
        )
    with pytest.raises(ValueError, match="3 or 12"):
        service.annual_leave_pay(
            "3460",
            "8",
            reference_period_months="6",
            reference_validated=True,
        )


def test_meal_voucher_maximum_exemption_per_actually_worked_day(
    service: ModuleType,
) -> None:
    result = service.meal_voucher_exemption(
        "15.00", "2.80", "20", eligibility_confirmed=True
    )
    _assert_decimal_result(result)
    assert result == {
        "actually_worked_days": D("20"),
        "face_value_per_day": D("15.00"),
        "employee_contribution_per_day": D("2.80"),
        "employer_contribution_per_day": D("12.20"),
        "exempt_employer_amount_per_day": D("12.20"),
        "total_face_value": D("300.00"),
        "total_employee_contribution": D("56.00"),
        "total_employer_contribution": D("244.00"),
        "total_exempt_employer_amount": D("244.00"),
        "total_nonexempt_employer_amount": D("0.00"),
    }


@pytest.mark.parametrize(
    ("face", "employee", "days", "match"),
    [
        ("15.01", "2.80", "1", "EUR 15"),
        ("15.00", "2.79", "1", "EUR 2.80"),
        ("2.80", "2.81", "1", "exceed"),
        ("15.00", "2.80", "1.5", "whole number"),
    ],
)
def test_meal_voucher_rejects_values_outside_the_exempt_regime(
    service: ModuleType, face: str, employee: str, days: str, match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        service.meal_voucher_exemption(
            face, employee, days, eligibility_confirmed=True
        )


def test_meal_voucher_requires_caller_confirmed_eligibility(
    service: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="confirmed"):
        service.meal_voucher_exemption(
            "15", "2.80", "20", eligibility_confirmed=False
        )


@pytest.mark.parametrize(
    ("kind", "rate", "expected"),
    [
        ("standard_80", "0.80", "897.60"),
        ("full_100", "1.00", "1122.00"),
    ],
)
def test_mde_estimate_uses_only_official_base_a_components(
    service: ModuleType, kind: str, rate: str, expected: str
) -> None:
    result = service.mde_reimbursement_estimate(
        "4000.00",
        "122.00",
        "340.00",
        "26.00",
        "40",
        "160",
        reimbursement_kind=kind,
        absence_validated=True,
    )
    _assert_decimal_result(result)
    assert result["reimbursement_base_a"] == D("4488.00")
    assert result["absence_ratio"] == D("0.2500")
    assert result["reimbursable_absence_base"] == D("1122.00")
    assert result["reimbursement_rate"] == D(rate)
    assert result["reimbursement_estimate"] == D(expected)


def test_mde_rejects_unknown_kind_unvalidated_hours_and_bad_divisors(
    service: ModuleType,
) -> None:
    common = ("4000", "122", "340", "26", "40", "160")
    with pytest.raises(ValueError, match="reimbursement_kind"):
        service.mde_reimbursement_estimate(
            *common, reimbursement_kind="maybe", absence_validated=True
        )
    with pytest.raises(ValueError, match="confirmed"):
        service.mde_reimbursement_estimate(
            *common, reimbursement_kind="standard_80", absence_validated=False
        )
    with pytest.raises(ValueError, match="greater than zero"):
        service.mde_reimbursement_estimate(
            "4000",
            "122",
            "340",
            "26",
            "0",
            "0",
            reimbursement_kind="standard_80",
            absence_validated=True,
        )
    with pytest.raises(ValueError, match="cannot exceed"):
        service.mde_reimbursement_estimate(
            "4000",
            "122",
            "340",
            "26",
            "161",
            "160",
            reimbursement_kind="standard_80",
            absence_validated=True,
        )


def test_paternity_state_reimbursement_starts_after_first_16_hours(
    service: ModuleType,
) -> None:
    result = service.paternity_state_reimbursement(
        "5000.00", "80", "2771.33", eligibility_confirmed=True
    )
    _assert_decimal_result(result)
    assert result["employer_borne_hours"] == D("16.0000")
    assert result["state_reimbursable_hours"] == D("64.0000")
    assert result["capped_hourly_base_salary"] == D("28.9017")
    assert result["salary_reimbursement"] == D("1849.71")

    no_state_hours = service.paternity_state_reimbursement(
        "5000.00", "16", "2771.33", eligibility_confirmed=True
    )
    assert no_state_hours["state_reimbursable_hours"] == D("0.0000")
    assert no_state_hours["salary_reimbursement"] == D("0.00")


def test_paternity_reimbursement_caps_salary_at_five_times_ssm(
    service: ModuleType,
) -> None:
    result = service.paternity_state_reimbursement(
        "20000.00", "80", "2771.33", eligibility_confirmed=True
    )
    assert result["monthly_salary_cap"] == D("13856.65")
    assert result["capped_monthly_base_salary"] == D("13856.65")
    assert result["capped_hourly_base_salary"] == D("80.0962")
    assert result["salary_reimbursement"] == D("5126.16")


def test_half_rate_state_reimbursement_applies_cap_after_caller_validation(
    service: ModuleType,
) -> None:
    capped = service.half_rate_state_reimbursement(
        "1000", "800", eligibility_confirmed=True
    )
    assert capped == {
        "eligible_cost": D("1000.00"),
        "statutory_cap": D("800.00"),
        "capped_eligible_cost": D("800.00"),
        "reimbursement_rate": D("0.50"),
        "state_reimbursement": D("400.00"),
    }

    below_cap = service.half_rate_state_reimbursement(
        "600", "800", eligibility_confirmed=True
    )
    assert below_cap["state_reimbursement"] == D("300.00")


@pytest.mark.parametrize(
    "call",
    [
        lambda service: service.hourly_rate("-0.01"),
        lambda service: service.overtime_cash("3000", "-1", "0.40"),
        lambda service: service.overtime_compensatory_leave("-1"),
        lambda service: service.severance_months("5.5"),
        lambda service: service.annual_leave_entitlement("26", "0", "12"),
        lambda service: service.annual_leave_pay(
            "3000",
            "-1",
            reference_period_months="3",
            reference_validated=True,
        ),
        lambda service: service.half_rate_state_reimbursement(
            "100", "-1", eligibility_confirmed=True
        ),
        lambda service: service.paternity_state_reimbursement(
            "5000", "80", "0", eligibility_confirmed=True
        ),
    ],
)
def test_negative_fractional_or_zero_domain_inputs_fail_closed(
    service: ModuleType, call: Callable[[ModuleType], Any]
) -> None:
    with pytest.raises((TypeError, ValueError)):
        call(service)


def test_confirmation_flags_reject_truthy_non_booleans(service: ModuleType) -> None:
    with pytest.raises(TypeError, match="explicit boolean"):
        service.half_rate_state_reimbursement(
            "100", "100", eligibility_confirmed=1
        )


@pytest.mark.parametrize("bad", [True, "NaN", "Infinity", "not-a-number"])
def test_decimal_inputs_reject_booleans_nonfinite_and_invalid_text(
    service: ModuleType, bad: Any
) -> None:
    with pytest.raises((TypeError, ValueError)):
        service.hourly_rate(bad)
