from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[1]
CALCULATOR_PATH = (
    ROOT
    / "odoo_addons"
    / "eisledger_lu_payroll"
    / "services"
    / "calculator.py"
)

D = Decimal
ZERO = D("0")

REQUIRED_AMOUNT_CODES = {
    "GROSS",
    "EE_HEALTH",
    "EE_PENSION",
    "EE_DEPENDENCY",
    "TAX_GROSS",
    "CIS",
    "CI_CO2",
    "CISSM",
    "CIM",
    "TAX_NET",
    "NET",
    "ER_HEALTH",
    "ER_PENSION",
    "ER_ACCIDENT",
    "ER_MUTUALITY",
    "ER_OCC_HEALTH",
    "EMPLOYER_COST",
}


def _load_calculator() -> ModuleType:
    """Load the pure engine without importing Odoo or the addon package."""
    assert CALCULATOR_PATH.is_file(), (
        "The Luxembourg payroll engine is missing: " f"{CALCULATOR_PATH}"
    )
    spec = importlib.util.spec_from_file_location(
        "eisledger_lu_payroll_calculator", CALCULATOR_PATH
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Registering before execution also supports dataclasses and other standard
    # library code which resolves annotations through sys.modules.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def calculator() -> ModuleType:
    return _load_calculator()


def _component(
    amount: str,
    *,
    tax: str = "ordinary",
    social: str = "regular",
    cash: bool = True,
) -> dict[str, Any]:
    return {"amount": amount, "tax": tax, "social": social, "cash": cash}


def _payload(
    components: list[dict[str, Any]],
    *,
    payroll_date: str = "2025-01-31",
    paid_hours: str = "173",
    theoretical_hours: str = "173",
    scheduled_hours: str | None = None,
    mode: str = "main",
    tax_class: str = "2",
    rate: str = "0",
    deduction: str = "0",
    cim: str = "0",
    cis: bool = False,
    co2: bool = False,
    cissm: bool = False,
    accident_factor: str = "1.00",
    mde_class: str = "1",
) -> dict[str, Any]:
    # The public payload contract deliberately uses JSON-compatible decimal
    # strings.  Credit flags use lower-case JSON keys even though result codes
    # retain their statutory upper-case acronyms.
    payload = {
        "date": payroll_date,
        "paid_hours": paid_hours,
        "theoretical_hours": theoretical_hours,
        "components": components,
        "tax_card": {
            "mode": mode,
            "tax_class": tax_class,
            "rate": rate,
            "deduction": deduction,
            "cim": cim,
            "cis": cis,
            "co2": co2,
            "cissm": cissm,
        },
        "employer": {
            "accident_factor": accident_factor,
            "mde_class": mde_class,
        },
    }
    if scheduled_hours is not None:
        payload["contract_scheduled_hours"] = scheduled_hours
    return payload


def _assert_decimal_mapping(mapping: Any) -> None:
    assert isinstance(mapping, dict)
    assert mapping
    assert all(isinstance(value, Decimal) for value in mapping.values())


def _assert_result_contract(result: dict[str, Any]) -> None:
    assert set(result) >= {"amounts", "bases", "parameters", "warnings"}
    assert REQUIRED_AMOUNT_CODES <= set(result["amounts"])
    _assert_decimal_mapping(result["amounts"])
    _assert_decimal_mapping(result["bases"])
    assert isinstance(result["parameters"], dict)
    for key in (
        "index",
        "social_minimum_wage",
        "social_ceiling",
        "dependency_allowance",
        "employee_health_care_rate",
        "employee_health_cash_rate",
        "employee_pension_rate",
        "dependency_rate",
    ):
        assert isinstance(result["parameters"][key], Decimal), key
    assert isinstance(result["warnings"], list)
    assert all(isinstance(warning, str) for warning in result["warnings"])


def _assert_amounts(result: dict[str, Any], expected: dict[str, str]) -> None:
    for code, amount in expected.items():
        assert result["amounts"][code] == D(amount), code


def test_parameters_are_effective_dated_at_the_june_2026_index_change(
    calculator: ModuleType,
) -> None:
    before = calculator.parameters_for("2026-05-31")
    after = calculator.parameters_for("2026-06-01")

    assert before.index == D("968.04")
    assert before.social_minimum_wage == D("2703.74")
    assert before.social_ceiling == D("13518.68")
    assert before.dependency_allowance == D("675.93")
    assert after.index == D("992.24")
    assert after.social_minimum_wage == D("2771.33")
    assert after.social_ceiling == D("13856.63")
    assert after.dependency_allowance == D("692.83")
    assert before != after


def test_parameters_are_effective_dated_at_the_may_2025_index_change(
    calculator: ModuleType,
) -> None:
    before = calculator.parameters_for("2025-04-30")
    after = calculator.parameters_for("2025-05-01")

    assert (
        before.index,
        before.social_minimum_wage,
        before.social_ceiling,
        before.dependency_allowance,
    ) == (D("944.43"), D("2637.79"), D("13188.96"), D("659.45"))
    assert (
        after.index,
        after.social_minimum_wage,
        after.social_ceiling,
        after.dependency_allowance,
    ) == (D("968.04"), D("2703.74"), D("13518.68"), D("675.93"))

    with pytest.raises(ValueError, match="parameters"):
        calculator.parameters_for("2024-12-31")


def test_newest_parameters_are_open_ended_but_unconfirmed_after_2026(
    calculator: ModuleType,
) -> None:
    newest = calculator.parameters_for("2026-12-31")
    later = calculator.parameters_for("2027-01-31")

    # The newest record carries forward unchanged; only confirmation differs.
    assert later is newest
    assert newest.valid_to is None
    assert newest.payload()["valid_to"] is None
    assert (newest.index, newest.social_minimum_wage) == (D("992.24"), D("2771.33"))
    assert calculator.PARAMETERS_CONFIRMED_TO.isoformat() == "2026-12-31"
    assert calculator.parameters_confirmed("2026-12-31")
    assert not calculator.parameters_confirmed("2027-01-01")


def test_a_month_after_the_confirmed_date_still_computes_a_draft(
    calculator: ModuleType,
) -> None:
    december = calculator.calculate_payroll(
        _payload([_component("3500.00")], payroll_date="2026-12-31", cis=True, co2=True)
    )
    january = calculator.calculate_payroll(
        _payload([_component("3500.00")], payroll_date="2027-01-31", cis=True, co2=True)
    )

    assert january["amounts"] == december["amounts"]
    assert january["parameters"] == december["parameters"]
    assert calculator.employee_tax_credits(D("3500.00"), 2027) == (
        calculator.employee_tax_credits(D("3500.00"), 2026)
    )


@pytest.mark.parametrize(
    ("payroll_date", "status", "expected"),
    [
        ("2026-05-31", "adult_unqualified", "2703.74"),
        ("2026-05-31", "adult_qualified", "3244.48"),
        ("2026-05-31", "youth_17_18", "2162.99"),
        ("2026-05-31", "youth_15_17", "2027.80"),
        ("2026-06-01", "adult_unqualified", "2771.33"),
        ("2026-06-01", "adult_qualified", "3325.59"),
        ("2026-06-01", "youth_17_18", "2217.06"),
        ("2026-06-01", "youth_15_17", "2078.49"),
    ],
)
def test_official_minimum_monthly_wages(
    calculator: ModuleType, payroll_date: str, status: str, expected: str
) -> None:
    assert calculator.minimum_monthly_wage(payroll_date, status) == D(expected)


def test_minimum_wage_rejects_an_unknown_status(calculator: ModuleType) -> None:
    with pytest.raises(ValueError, match="status|minimum wage"):
        calculator.minimum_monthly_wage("2026-06-01", "executive")


def test_monthly_withholding_tax_matches_both_acd_examples_and_five_euro_floor(
    calculator: ModuleType,
) -> None:
    # ACD examples applicable 1 January 2025.  The public function owns the
    # statutory downward rounding of semi-net pay to a multiple of EUR 5.
    assert calculator.monthly_withholding_tax(D("2998.25"), "2") == D("63.80")
    assert calculator.monthly_withholding_tax(D("2995.00"), "2") == D("63.80")
    assert calculator.monthly_withholding_tax(D("2999.99"), "2") == D("63.80")

    assert calculator.monthly_withholding_tax(D("3520.32"), "1") == D("407.20")
    assert calculator.monthly_withholding_tax(D("3524.99"), "1") == D("407.20")


def test_monthly_withholding_tax_supports_every_tax_class(
    calculator: ModuleType,
) -> None:
    taxes = {
        tax_class: calculator.monthly_withholding_tax(D("4000.00"), tax_class)
        for tax_class in ("1", "1a", "2")
    }
    assert taxes == {
        "1": D("562.40"),
        "1a": D("351.30"),
        "2": D("180.10"),
    }
    assert D("0") <= taxes["2"] <= taxes["1a"] <= taxes["1"]

    with pytest.raises(ValueError, match="class"):
        calculator.monthly_withholding_tax(D("4000.00"), "3")


def test_employee_tax_credits_match_the_2025_acd_golden_case(
    calculator: ModuleType,
) -> None:
    credits = calculator.employee_tax_credits(D("3500.00"), 2025)
    assert credits == {
        "CIS": D("47.50"),
        "CI_CO2": D("15.20"),
    }


@pytest.mark.parametrize(
    ("monthly_gross", "cis", "co2"),
    [
        ("77.99", "0.00", "0.00"),
        ("78.00", "25.00", "18.00"),
        ("1000.00", "50.00", "18.00"),
        ("1800.00", "50.00", "18.00"),
        ("3000.00", "50.00", "18.00"),
        ("3500.00", "47.50", "17.10"),
        ("3600.00", "46.00", "16.56"),
        ("4000.00", "40.00", "14.40"),
        ("6667.00", "0.00", "0.00"),
    ],
)
def test_2026_employee_credit_thresholds(
    calculator: ModuleType,
    monthly_gross: str,
    cis: str,
    co2: str,
) -> None:
    # ACD applies the explicit monthly EUR 78 / EUR 6,667 cut-offs.
    assert calculator.employee_tax_credits(D(monthly_gross), 2026) == {
        "CIS": D(cis),
        "CI_CO2": D(co2),
    }


def test_employee_tax_credits_reject_an_unsupported_year(
    calculator: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="2024"):
        calculator.employee_tax_credits(D("3500.00"), 2024)


@pytest.mark.parametrize(
    ("monthly_gross", "expected"),
    [
        ("1799.99", "0.00"),
        ("1800.00", "81.00"),
        ("3000.00", "81.00"),
        ("3500.00", "13.50"),
        ("3600.00", "0.00"),
        ("3600.01", "0.00"),
    ],
)
def test_cissm_full_month_thresholds(
    calculator: ModuleType, monthly_gross: str, expected: str
) -> None:
    # CISSM needs hours, benefits and non-periodic-pay history, so it belongs to
    # calculate_payroll rather than the simpler CIS/CI-CO2 helper.
    result = calculator.calculate_payroll(
        _payload(
            [_component(monthly_gross)],
            cis=False,
            co2=False,
            cissm=True,
        )
    )
    assert result["amounts"]["CISSM"] == D(expected)


def test_cissm_is_prorated_for_part_time_work_from_the_acd_example(
    calculator: ModuleType,
) -> None:
    # ACD CISSM example 3: January 2025, EUR 1,318.90 for 92 of 184 hours.
    result = calculator.calculate_payroll(
        _payload(
            [_component("1318.90")],
            paid_hours="92",
            theoretical_hours="184",
            cis=False,
            co2=False,
            cissm=True,
        )
    )
    assert result["amounts"]["CISSM"] == D("40.50")


def test_acd_january_2025_ordinary_salary_golden_result(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("3500.00")],
            deduction="115.00",
            cis=True,
            co2=True,
            cissm=True,
        )
    )

    _assert_result_contract(result)
    _assert_amounts(
        result,
        {
            "GROSS": "3500.00",
            "EE_HEALTH": "106.75",
            "EE_PENSION": "280.00",
            "EE_DEPENDENCY": "39.77",
            "TAX_GROSS": "63.80",
            "CIS": "47.50",
            "CI_CO2": "15.20",
            "CISSM": "13.50",
            "CIM": "0.00",
            "TAX_NET": "-12.40",
            "NET": "3085.88",
            "ER_HEALTH": "106.75",
            "ER_PENSION": "280.00",
            "ER_ACCIDENT": "24.50",
            "ER_MUTUALITY": "2.45",
            "ER_OCC_HEALTH": "4.90",
            "EMPLOYER_COST": "3918.60",
        },
    )
    assert result["bases"]["ordinary_tax"] == D("2998.25")
    assert result["warnings"] == []


def test_acd_january_2025_overtime_holiday_and_car_golden_result(
    calculator: ModuleType,
) -> None:
    # Exact component split from ACD's published overtime example.  The
    # overtime base bears health-care only; the overtime premium bears no social
    # contribution; both are tax exempt.  The holiday base is ordinary while
    # its premium is tax exempt but remains fully social.  The car is non-cash.
    result = calculator.calculate_payroll(
        _payload(
            [
                _component("3500.00"),
                _component("202.31", tax="exempt", social="overtime_base"),
                _component("80.92", tax="exempt", social="none"),
                _component("161.85"),
                _component("161.85", tax="exempt"),
                _component("500.00", social="benefit", cash=False),
            ],
            tax_class="1",
            deduction="165.00",
            cis=True,
            co2=True,
        )
    )

    _assert_result_contract(result)
    _assert_amounts(
        result,
        {
            "GROSS": "4606.93",
            "EE_HEALTH": "136.29",
            "EE_PENSION": "345.90",
            "EE_DEPENDENCY": "54.13",
            "TAX_GROSS": "407.20",
            "CIS": "30.90",
            "CI_CO2": "9.89",
            "CISSM": "0.00",
            "CIM": "0.00",
            "TAX_NET": "366.41",
            "NET": "3204.20",
        },
    )
    assert result["bases"]["ordinary_tax"] == D("3520.32")
    assert result["warnings"] == []


def test_acd_december_2025_gratification_golden_result(
    calculator: ModuleType,
) -> None:
    # ACD's non-periodic-pay example: ordinary gross EUR 3,500, a EUR 2,000
    # gratification, annual ordinary semi-net EUR 36,864 and class 2.  The
    # official gratification tax is EUR 186.90 in addition to EUR 71.50 on the
    # month's ordinary remuneration.
    payload = _payload(
        [
            _component("3500.00"),
            _component("2000.00", tax="nonperiodic", social="gratuity"),
        ],
        payroll_date="2025-12-31",
        deduction="41.25",
    )
    payload["annual_ordinary_semi_net"] = "36864.00"
    result = calculator.calculate_payroll(payload)

    _assert_amounts(
        result,
        {
            "GROSS": "5500.00",
            "EE_HEALTH": "162.75",
            "EE_PENSION": "440.00",
            "EE_DEPENDENCY": "67.54",
            "TAX_GROSS": "258.40",
            "TAX_NET": "258.40",
            "NET": "4571.31",
        },
    )
    assert result["amounts"]["TAX_PERIODIC"] == D("71.50")
    assert result["amounts"]["TAX_NONPERIODIC"] == D("186.90")
    assert result["bases"]["ordinary_tax"] == D("3072.00")
    assert result["bases"]["nonperiodic_tax"] == D("1784.00")
    assert result["warnings"] == []


@pytest.mark.parametrize(
    ("ordinary", "gratuity", "tax_class", "expected"),
    [
        ("70000", "10000", "1", "4173"),
        ("70000", "10000", "1a", "4173"),
        ("70000", "10000", "2", "2577"),
        ("60000", "5599.99", "1", "2321.9"),
        ("60000.01", "5599.99", "1", "2337"),
        ("60000", "5600", "1", "2337"),
    ],
)
def test_article_141_selects_the_exact_annual_difference_at_high_boundaries(
    calculator: ModuleType,
    ordinary: str,
    gratuity: str,
    tax_class: str,
    expected: str,
) -> None:
    assert calculator.nonperiodic_withholding_tax(
        gratuity, ordinary, tax_class
    ) == D(expected)


@pytest.mark.parametrize("prior_nonperiodic", ["0", "249.99", "250.00"])
def test_prior_nonperiodic_semi_net_at_or_below_250_is_disregarded(
    calculator: ModuleType,
    prior_nonperiodic: str,
) -> None:
    payload = _payload(
        [
            _component("3000.00"),
            _component("1000.00", tax="nonperiodic", social="none"),
        ],
        tax_class="1",
    )
    payload["annual_ordinary_semi_net"] = "36000.00"
    payload["prior_nonperiodic_semi_net"] = prior_nonperiodic

    result = calculator.calculate_payroll(payload)

    assert result["bases"]["nonperiodic_tax"] == D("1000.00")
    assert result["amounts"]["TAX_NONPERIODIC"] == D("240.00")


def test_prior_nonperiodic_semi_net_above_250_enters_annual_reference_once(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [
            _component("3000.00"),
            _component("1000.00", tax="nonperiodic", social="none"),
        ],
        tax_class="1",
    )
    payload["annual_ordinary_semi_net"] = "36000.00"
    payload["prior_nonperiodic_semi_net"] = "1200.00"

    result = calculator.calculate_payroll(payload)

    assert result["amounts"]["TAX_NONPERIODIC"] == D("255.00")


def test_prior_nonperiodic_semi_net_cannot_be_negative(
    calculator: ModuleType,
) -> None:
    payload = _payload([_component("3000.00")], tax_class="1")
    payload["prior_nonperiodic_semi_net"] = "-0.01"

    with pytest.raises(ValueError, match="cannot be negative"):
        calculator.calculate_payroll(payload)


def test_main_card_applies_the_recorded_refundable_cim_amount(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("3500.00")],
            deduction="115.00",
            cim="100.00",
        )
    )
    _assert_amounts(
        result,
        {
            "TAX_GROSS": "63.80",
            "CIM": "100.00",
            "TAX_NET": "-36.20",
            "NET": "3109.68",
        },
    )


def test_main_percentage_card_retains_primary_card_credits(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("4000.00")],
            mode="main_rate",
            rate="15.00",
            cim="100.00",
            cis=True,
            co2=True,
            cissm=True,
        )
    )

    _assert_amounts(
        result,
        {
            "TAX_GROSS": "533.70",
            "CIS": "40.00",
            "CI_CO2": "12.80",
            "CISSM": "0.00",
            "CIM": "100.00",
            "TAX_NET": "380.90",
            "NET": "3130.33",
        },
    )


def test_main_percentage_card_handles_nonperiodic_pay_deductions_and_amvp(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [
            _component("4000.00"),
            _component("1000.00", tax="nonperiodic", social="gratuity"),
        ],
        payroll_date="2026-06-30",
        paid_hours="176",
        theoretical_hours="176",
        scheduled_hours="176",
        mode="main_rate",
        rate="13.333",
        deduction="100.00",
    )
    payload["tax_card"]["amvp"] = "750.00"

    result = calculator.calculate_payroll(payload)

    assert result["bases"]["ordinary_tax"] == D("2688.00")
    assert result["bases"]["nonperiodic_tax"] == D("887.00")
    assert result["amounts"]["TAX_PERIODIC"] == D("358.30")
    assert result["amounts"]["TAX_NONPERIODIC"] == D("118.20")
    assert result["amounts"]["TAX_GROSS"] == D("476.50")
    assert result["amounts"]["AMVP"] == D("750.00")


def test_zero_percent_main_rate_card_is_not_invented_as_a_positive_rate(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("3000.00")],
            mode="main_rate",
            rate="0",
        )
    )

    assert result["amounts"]["TAX_GROSS"] == D("0.00")


def test_2026_amvp_reduces_taxable_semi_net_instead_of_tax_euro_for_euro(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("4000.00")],
        payroll_date="2026-01-31",
        tax_class="1",
    )
    payload["tax_card"]["amvp"] = "750.00"
    result = calculator.calculate_payroll(payload)

    _assert_amounts(
        result,
        {
            "AMVP": "750.00",
            "TAX_GROSS": "218.90",
            "TAX_NET": "218.90",
            "NET": "3272.56",
        },
    )
    assert result["bases"]["ordinary_tax"] == D("2788.00")


def test_2026_contribution_cap_and_new_pension_rate(calculator: ModuleType) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("20000.00")],
            payroll_date="2026-06-30",
            paid_hours="176",
            theoretical_hours="176",
            mode="exempt",
        )
    )

    _assert_result_contract(result)
    _assert_amounts(
        result,
        {
            "GROSS": "20000.00",
            "EE_HEALTH": "422.63",
            "EE_PENSION": "1177.81",
            "EE_DEPENDENCY": "270.30",
            "TAX_NET": "0.00",
            "NET": "18129.26",
            "ER_HEALTH": "422.63",
            "ER_PENSION": "1177.81",
            "ER_ACCIDENT": "90.07",
            "ER_MUTUALITY": "31.87",
            "ER_OCC_HEALTH": "19.40",
            "EMPLOYER_COST": "21741.78",
        },
    )
    assert D("13856.63") in result["bases"].values()


@pytest.mark.parametrize(
    ("paid_hours", "expected_dependency"),
    [("100", "36.39"), ("150", "32.30")],
)
def test_dependency_allowance_is_prorated_below_150_hours_only(
    calculator: ModuleType, paid_hours: str, expected_dependency: str
) -> None:
    # CCSS June 2026 examples: 100 hours produces an allowance of EUR 400.48;
    # at 150 hours the full EUR 692.83 allowance applies.
    result = calculator.calculate_payroll(
        _payload(
            [_component("3000.00")],
            payroll_date="2026-06-30",
            paid_hours=paid_hours,
            theoretical_hours="173",
            mode="exempt",
        )
    )
    assert result["amounts"]["EE_DEPENDENCY"] == D(expected_dependency)


def test_full_time_short_month_keeps_the_full_ccss_minimum_base(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("1000.00")],
            payroll_date="2026-02-28",
            paid_hours="160",
            theoretical_hours="160",
            scheduled_hours="160",
            mode="exempt",
        )
    )

    assert result["bases"]["minimum_contribution"] == D("2703.74")
    assert result["bases"]["health_care"] == D("2703.74")


def test_part_time_ccss_minimum_uses_contractual_occupation_ratio(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("1000.00")],
            payroll_date="2026-02-28",
            paid_hours="80",
            theoretical_hours="160",
            scheduled_hours="80",
            mode="exempt",
        )
    )

    assert result["bases"]["minimum_contribution"] == D("1351.87")
    assert result["bases"]["health_care"] == D("1351.87")


def test_contract_schedule_cannot_exceed_full_time_hours(
    calculator: ModuleType,
) -> None:
    with pytest.raises(ValueError, match="cannot exceed"):
        calculator.calculate_payroll(
            _payload(
                [_component("3000.00")],
                paid_hours="174",
                theoretical_hours="173",
                scheduled_hours="174",
            )
        )


def test_tax_credit_context_counts_bonus_once_in_presumed_annual_gross(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [
            _component("3500.00"),
            _component("2000.00", tax="nonperiodic", social="gratuity"),
        ],
        payroll_date="2025-06-30",
        cis=True,
        co2=True,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "17500.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "237.50",
        "ci_co2_granted_ytd_before": "76.00",
        "monthly_allocations_before": 5,
        "cis_eligible_months_before": 5,
        "ci_co2_eligible_months_before": 5,
    }

    result = calculator.calculate_payroll(payload)

    assert result["credit_reconciliation"]["presumed_annual_gross"] == D("44000")
    assert result["amounts"]["CIS"] == D("45.00")
    assert result["amounts"]["CI_CO2"] == D("14.40")


def test_final_tax_credit_allocation_can_recover_prior_overgrant(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("3500.00")],
        payroll_date="2025-12-31",
        cis=True,
        co2=True,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "38500.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "600.00",
        "ci_co2_granted_ytd_before": "192.00",
        "monthly_allocations_before": 11,
        "cis_eligible_months_before": 11,
        "ci_co2_eligible_months_before": 11,
        "final_allocation_of_year": True,
    }

    result = calculator.calculate_payroll(payload)

    assert result["amounts"]["CIS"] == D("-30.00")
    assert result["amounts"]["CI_CO2"] == D("-9.60")
    assert (
        result["credit_reconciliation"]["method"]
        == "final_cumulative_annualised_reconciliation"
    )


def test_final_tax_credit_recovers_prior_grants_when_current_card_flags_are_false(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("3500.00")],
        payroll_date="2025-12-31",
        cis=False,
        co2=False,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "38500.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "600.00",
        "ci_co2_granted_ytd_before": "192.00",
        "monthly_allocations_before": 11,
        "cis_eligible_months_before": 11,
        "ci_co2_eligible_months_before": 11,
        "final_allocation_of_year": True,
    }

    result = calculator.calculate_payroll(payload)

    assert result["amounts"]["CIS"] == D("-77.50")
    assert result["amounts"]["CI_CO2"] == D("-24.80")


def test_final_tax_credit_does_not_grant_credit_never_marked_eligible(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("3500.00")],
        payroll_date="2025-12-31",
        cis=False,
        co2=False,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "38500.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "0.00",
        "ci_co2_granted_ytd_before": "0.00",
        "monthly_allocations_before": 11,
        "cis_eligible_months_before": 0,
        "ci_co2_eligible_months_before": 0,
        "final_allocation_of_year": True,
    }

    result = calculator.calculate_payroll(payload)

    assert result["credit_reconciliation"]["annual_cis"] == D("570.00")
    assert result["credit_reconciliation"]["annual_ci_co2"] == D("182.40")
    assert result["amounts"]["CIS"] == ZERO
    assert result["amounts"]["CI_CO2"] == ZERO


def test_reviewed_presumed_credit_gross_cannot_be_below_actual_ytd(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("5000.00")],
        payroll_date="2025-06-30",
        cis=True,
        co2=True,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "25000.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "237.50",
        "ci_co2_granted_ytd_before": "76.00",
        "monthly_allocations_before": 5,
        "cis_eligible_months_before": 5,
        "ci_co2_eligible_months_before": 5,
        "presumed_annual_gross": "29999.99",
    }

    with pytest.raises(ValueError, match="lower than cumulative actual"):
        calculator.calculate_payroll(payload)


def test_final_part_year_credit_is_limited_to_eligible_salary_months(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("3000.00")],
        payroll_date="2025-06-30",
        cis=True,
        co2=True,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "15000.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "250.00",
        "ci_co2_granted_ytd_before": "80.00",
        "salary_monthly_allocations_before": 5,
        "cis_eligible_months_before": 5,
        "ci_co2_eligible_months_before": 5,
        "final_allocation_of_year": True,
    }

    result = calculator.calculate_payroll(payload)
    trace = result["credit_reconciliation"]

    assert trace["presumed_annual_gross"] == D("36000")
    assert trace["salary_monthly_allocations"] == 6
    assert trace["cis_eligible_months"] == 6
    assert trace["ci_co2_eligible_months"] == 6
    assert trace["final_target_cis"] == D("300.00")
    assert trace["final_target_ci_co2"] == D("96.00")
    assert result["amounts"]["CIS"] == D("50.00")
    assert result["amounts"]["CI_CO2"] == D("16.00")


def test_final_noneligible_month_reconciles_prior_eligible_months_only(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("10000.00")],
        payroll_date="2025-06-30",
        cis=False,
        co2=False,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "15000.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "150.00",
        "ci_co2_granted_ytd_before": "48.00",
        "salary_monthly_allocations_before": 5,
        "cis_eligible_months_before": 3,
        "ci_co2_eligible_months_before": 3,
        "final_allocation_of_year": True,
    }

    result = calculator.calculate_payroll(payload)
    trace = result["credit_reconciliation"]

    # The CIS-NON salary month still enters annualisation but does not add an
    # eligible credit fraction.  Final allocation can therefore recover prior
    # OUI-month grants even though the current card says NON.
    assert trace["presumed_annual_gross"] == D("50000")
    assert trace["salary_monthly_allocations"] == 6
    assert trace["cis_eligible_months"] == 3
    assert trace["ci_co2_eligible_months"] == 3
    assert trace["final_target_cis"] == D("112.50")
    assert trace["final_target_ci_co2"] == D("36.00")
    assert result["amounts"]["CIS"] == D("-37.50")
    assert result["amounts"]["CI_CO2"] == D("-12.00")


@pytest.mark.parametrize(
    "context_update",
    [
        {"cis_eligible_months_before": 6, "ci_co2_eligible_months_before": 5},
        {"cis_eligible_months_before": 5, "ci_co2_eligible_months_before": 6},
    ],
)
def test_credit_eligible_month_counts_cannot_exceed_salary_months(
    calculator: ModuleType,
    context_update: dict[str, int],
) -> None:
    payload = _payload(
        [_component("3000.00")],
        payroll_date="2025-06-30",
        cis=True,
        co2=True,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "15000.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "0.00",
        "ci_co2_granted_ytd_before": "0.00",
        "salary_monthly_allocations_before": 5,
        **context_update,
    }

    with pytest.raises(ValueError, match="cannot exceed prior salary months"):
        calculator.calculate_payroll(payload)


def test_credit_eligible_month_counts_are_required_with_prior_salary(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("3000.00")],
        payroll_date="2025-06-30",
        cis=True,
        co2=True,
    )
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "15000.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "0.00",
        "ci_co2_granted_ytd_before": "0.00",
        "salary_monthly_allocations_before": 5,
    }

    with pytest.raises(ValueError, match="CIS-eligible month count is required"):
        calculator.calculate_payroll(payload)


def test_final_credit_allocation_flag_must_be_boolean(
    calculator: ModuleType,
) -> None:
    payload = _payload([_component("3000.00")], cis=True, co2=True)
    payload["credit_context"] = {
        "ordinary_gross_ytd_before": "0.00",
        "nonperiodic_gross_ytd_before": "0.00",
        "cis_granted_ytd_before": "0.00",
        "ci_co2_granted_ytd_before": "0.00",
        "salary_monthly_allocations_before": 0,
        "cis_eligible_months_before": 0,
        "ci_co2_eligible_months_before": 0,
        "final_allocation_of_year": "false",
    }

    with pytest.raises(TypeError, match="must be boolean"):
        calculator.calculate_payroll(payload)


def test_ccss_cumulative_ceiling_catches_up_after_a_capped_month(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("1000.00")],
        payroll_date="2025-06-30",
        mode="exempt",
    )
    payload["social_cumulative"] = {
        risk: {
            "unplafonded_ytd_before": "20000.00",
            "assessed_ytd_before": "13518.68",
            "ceiling_ytd_before": "13518.68",
        }
        for risk in (
            "health_care",
            "health_cash",
            "mutuality",
            "pension",
            "accident",
            "occupational_health",
        )
    }

    result = calculator.calculate_payroll(payload)

    assert result["bases"]["pension"] == D("9185.06")
    assert result["social_cumulative"]["pension"] == {
        "prior_unplafonded": D("20000.00"),
        "prior_assessed": D("13518.68"),
        "prior_ceiling": D("13518.68"),
        "current_unplafonded": D("2703.74"),
        "current_assessed": D("9185.06"),
        "current_ceiling": D("13518.68"),
        "unplafonded_ytd": D("22703.74"),
        "assessed_ytd": D("22703.74"),
        "ceiling_ytd": D("27037.36"),
    }


@pytest.mark.parametrize(
    ("legacy_flag", "risk"),
    [
        ("health_care_applicable", "health_care"),
        ("health_cash_applicable", "health_cash"),
        ("pension_applicable", "pension"),
    ],
)
def test_disabled_capped_risk_does_not_build_base_or_ceiling_for_reactivation(
    calculator: ModuleType,
    legacy_flag: str,
    risk: str,
) -> None:
    first_payload = _payload(
        [_component("20000.00")],
        payroll_date="2025-01-31",
        mode="exempt",
    )
    first_payload[legacy_flag] = False
    first = calculator.calculate_payroll(first_payload)

    assert first["bases"][risk] == ZERO
    assert first["social_risk_applicability"][risk] is False
    assert first["social_cumulative"][risk]["current_unplafonded"] == ZERO
    assert first["social_cumulative"][risk]["current_assessed"] == ZERO
    assert first["social_cumulative"][risk]["current_ceiling"] == ZERO

    second_payload = _payload(
        [_component("1000.00")],
        payroll_date="2025-02-28",
        mode="exempt",
    )
    second_payload["social_cumulative"] = {
        context_risk: {
            "unplafonded_ytd_before": values["unplafonded_ytd"],
            "assessed_ytd_before": values["assessed_ytd"],
            "ceiling_ytd_before": values["ceiling_ytd"],
        }
        for context_risk, values in first["social_cumulative"].items()
    }
    second = calculator.calculate_payroll(second_payload)

    assert second["bases"][risk] == second["bases"]["minimum_contribution"]
    assert second["social_cumulative"][risk]["prior_ceiling"] == ZERO


def test_social_risk_applicability_controls_all_capped_risks(
    calculator: ModuleType,
) -> None:
    payload = _payload(
        [_component("3000.00")],
        payroll_date="2025-01-31",
        mode="exempt",
    )
    payload["social_risk_applicability"] = {
        "health_care": True,
        "health_cash": True,
        "mutuality": False,
        "pension": True,
        "accident": False,
        "occupational_health": False,
    }

    result = calculator.calculate_payroll(payload)

    assert result["social_risk_applicability"] == payload[
        "social_risk_applicability"
    ]
    for risk in ("mutuality", "accident", "occupational_health"):
        assert result["bases"][risk] == ZERO
        assert result["social_cumulative"][risk]["current_unplafonded"] == ZERO
        assert result["social_cumulative"][risk]["current_assessed"] == ZERO
        assert result["social_cumulative"][risk]["current_ceiling"] == ZERO


def test_social_component_matrix_and_non_cash_net_invariant(
    calculator: ModuleType,
) -> None:
    # CCSS contribution matrix: gratuities/benefits omit sickness-cash and MDE;
    # overtime base bears health-care and dependency only; social=none models an
    # overtime premium.  A tax-exempt card isolates this social-security case.
    result = calculator.calculate_payroll(
        _payload(
            [
                _component("5000.00"),
                _component("1000.00", tax="nonperiodic", social="gratuity"),
                _component("500.00", social="benefit", cash=False),
                _component("200.00", tax="exempt", social="overtime_base"),
                _component("100.00", tax="exempt", social="none"),
            ],
            payroll_date="2026-06-30",
            mode="exempt",
        )
    )
    _assert_amounts(
        result,
        {
            "GROSS": "6800.00",
            "EE_HEALTH": "200.10",
            "EE_PENSION": "552.50",
            "EE_DEPENDENCY": "84.10",
            "TAX_NET": "0.00",
            "NET": "5463.30",
            "ER_HEALTH": "200.10",
            "ER_PENSION": "552.50",
            "ER_ACCIDENT": "42.25",
            "ER_MUTUALITY": "11.50",
            "ER_OCC_HEALTH": "9.10",
            "EMPLOYER_COST": "7615.45",
        },
    )


@pytest.mark.parametrize(
    ("accident_factor", "mde_class", "accident", "mutuality"),
    [
        ("0.85", "1", "16.58", "6.90"),
        ("1.00", "2", "19.50", "28.50"),
        ("1.10", "3", "21.45", "46.80"),
        ("1.50", "4", "29.25", "79.80"),
    ],
)
def test_2026_accident_factors_and_all_mutuality_classes(
    calculator: ModuleType,
    accident_factor: str,
    mde_class: str,
    accident: str,
    mutuality: str,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("3000.00")],
            payroll_date="2026-06-30",
            mode="exempt",
            accident_factor=accident_factor,
            mde_class=mde_class,
        )
    )
    assert result["amounts"]["ER_ACCIDENT"] == D(accident)
    assert result["amounts"]["ER_MUTUALITY"] == D(mutuality)


def test_additional_card_uses_its_fixed_rate_and_no_credits(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("4000.00")],
            mode="additional",
            rate="15.00",
            cis=True,
            co2=True,
            cissm=True,
            cim="100.00",
        )
    )

    _assert_amounts(
        result,
        {
            "TAX_GROSS": "533.70",
            "TAX_NET": "533.70",
            "CIS": "0.00",
            "CI_CO2": "0.00",
            "CISSM": "0.00",
            "CIM": "0.00",
            "NET": "2977.53",
        },
    )


def test_missing_card_applies_class_one_with_a_33_percent_floor_and_warns(
    calculator: ModuleType,
) -> None:
    result = calculator.calculate_payroll(
        _payload(
            [_component("4000.00")],
            mode="missing",
            tax_class="2",
            cis=True,
            co2=True,
            cissm=True,
            cim="100.00",
        )
    )

    _assert_amounts(
        result,
        {
            "TAX_GROSS": "1174.10",
            "TAX_NET": "1174.10",
            "CIS": "0.00",
            "CI_CO2": "0.00",
            "CISSM": "0.00",
            "CIM": "0.00",
            "NET": "2337.13",
        },
    )
    # Withholding is rounded down to the statutory EUR 0.10 unit: 33% of
    # EUR 3,558 is EUR 1,174.14 and therefore becomes EUR 1,174.10.
    assert any("card_missing" in warning.lower() for warning in result["warnings"])


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload.update({"paid_hours": "-1"}),
        lambda payload: payload.update({"theoretical_hours": "0"}),
        lambda payload: payload["components"][0].update({"amount": "-0.01"}),
        lambda payload: payload["components"][0].update({"tax": "guess"}),
        lambda payload: payload["components"][0].update({"social": "guess"}),
        lambda payload: payload["tax_card"].update({"mode": "guess"}),
        lambda payload: payload["employer"].update({"accident_factor": "0"}),
        lambda payload: payload["employer"].update({"mde_class": "5"}),
    ],
)
def test_invalid_inputs_fail_closed(calculator: ModuleType, mutate: Any) -> None:
    payload = _payload([_component("3000.00")])
    mutate(payload)
    with pytest.raises((TypeError, ValueError)):
        calculator.calculate_payroll(payload)
