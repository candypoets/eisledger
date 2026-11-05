"""Deterministic Luxembourg payroll calculations for 2025 and 2026.

The functions in this module deliberately have no Odoo dependency.  Monetary
inputs are accepted as strings/Decimals and every statutory rounding operation
is explicit.  Odoo models are adapters around this calculator; this file is
also the executable specification used by the golden-vector tests.

Primary references (retrieved 2026-09-04):

* CCSS social parameters and contribution bases:
  https://ccss.public.lu/fr/parametres-sociaux.html
  https://ccss.public.lu/fr/employeurs/secteur-prive/remuneration.html
  https://ccss.public.lu/fr/assiettes-cotisation.html
* ACD tax scales and worked examples:
  https://impotsdirects.public.lu/fr/baremes.html
  https://impotsdirects.public.lu/fr/salpens/calcul_rem.html
  https://impotsdirects.public.lu/fr/salpens/calcul_heures_suppl.html
  https://impotsdirects.public.lu/fr/salpens/charg_grat.html
* ITM statutory minimum remuneration:
  https://itm.public.lu/fr/questions-reponses/droit-travail/remuneration/a/a3.html

Only the published text is authoritative.  New effective dates must be added
as new parameter records; historical records must never be edited in place.
"""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterable, Mapping, NamedTuple


CALCULATOR_VERSION = "2026.11.1"
CALCULATOR_SOURCE_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

ZERO = Decimal("0")
CENT = Decimal("0.01")
TENTH = Decimal("0.1")
ONE = Decimal("1")
FIVE = Decimal("5")
FIFTY = Decimal("50")


def _d(value: Any, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise TypeError("Boolean values are not monetary or rate values")
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Payroll numbers must be finite")
    return result


def _date(value: date | str) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def _round_cent(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _round_cent_up(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_CEILING)


def _floor_to(value: Decimal, quantum: Decimal) -> Decimal:
    return (value / quantum).to_integral_value(rounding=ROUND_FLOOR) * quantum


def _clamp(value: Decimal, low: Decimal = ZERO, high: Decimal | None = None) -> Decimal:
    value = max(low, value)
    return min(high, value) if high is not None else value


class StatutoryParameters(NamedTuple):
    valid_from: date
    valid_to: date | None
    index_number: Decimal
    social_minimum_wage: Decimal
    contributable_ceiling: Decimal
    employee_health_care_rate: Decimal
    employer_health_care_rate: Decimal
    employee_health_cash_rate: Decimal
    employer_health_cash_rate: Decimal
    employee_pension_rate: Decimal
    employer_pension_rate: Decimal
    dependency_rate: Decimal
    dependency_abatement: Decimal
    accident_base_rate: Decimal
    mutuality_rates: tuple[Decimal, Decimal, Decimal, Decimal]
    occupational_health_rate: Decimal
    co2_credit_annual_maximum: Decimal
    minimum_wages: Mapping[str, Decimal]

    # Stable public aliases used by exports and test/reference tooling.  The
    # longer field names above remain deliberately explicit inside the engine.
    @property
    def index(self) -> Decimal:
        return self.index_number

    @property
    def social_ceiling(self) -> Decimal:
        return self.contributable_ceiling

    @property
    def dependency_allowance(self) -> Decimal:
        return self.dependency_abatement

    def payload(self) -> dict[str, Any]:
        result = dict(self._asdict())
        result["valid_from"] = self.valid_from.isoformat()
        result["valid_to"] = self.valid_to.isoformat() if self.valid_to else None
        result["minimum_wages"] = dict(self.minimum_wages)
        result.update(
            {
                "index": self.index_number,
                "social_ceiling": self.contributable_ceiling,
                "dependency_allowance": self.dependency_abatement,
            }
        )
        return result


def _minimum_wages(
    unqualified: str,
    qualified: str,
    youth_17_18: str,
    youth_15_17: str,
) -> dict[str, Decimal]:
    unq = Decimal(unqualified)
    qual = Decimal(qualified)
    y17 = Decimal(youth_17_18)
    y15 = Decimal(youth_15_17)
    return {
        "adult_unqualified": unq,
        "adult_qualified": qual,
        "youth_17_18": y17,
        "youth_15_17": y15,
        # A pupil/student contract is paid at 80% of the otherwise applicable
        # SSM.  Exact cents are retained rather than recomputed from a rounded
        # displayed SSM.
        "student_adult": _round_cent(unq * Decimal("0.80")),
        "student_17_18": _round_cent(y17 * Decimal("0.80")),
        "student_15_17": _round_cent(y15 * Decimal("0.80")),
    }


_PARAMETERS = (
    StatutoryParameters(
        valid_from=date(2025, 1, 1),
        valid_to=date(2025, 4, 30),
        index_number=Decimal("944.43"),
        social_minimum_wage=Decimal("2637.79"),
        contributable_ceiling=Decimal("13188.96"),
        employee_health_care_rate=Decimal("0.028"),
        employer_health_care_rate=Decimal("0.028"),
        employee_health_cash_rate=Decimal("0.0025"),
        employer_health_cash_rate=Decimal("0.0025"),
        employee_pension_rate=Decimal("0.08"),
        employer_pension_rate=Decimal("0.08"),
        dependency_rate=Decimal("0.014"),
        dependency_abatement=Decimal("659.45"),
        accident_base_rate=Decimal("0.007"),
        mutuality_rates=tuple(map(Decimal, ("0.0007", "0.0099", "0.0148", "0.0264"))),
        occupational_health_rate=Decimal("0.0014"),
        co2_credit_annual_maximum=Decimal("192"),
        minimum_wages=_minimum_wages("2637.79", "3165.35", "2110.23", "1978.34"),
    ),
    StatutoryParameters(
        valid_from=date(2025, 5, 1),
        valid_to=date(2025, 12, 31),
        index_number=Decimal("968.04"),
        social_minimum_wage=Decimal("2703.74"),
        contributable_ceiling=Decimal("13518.68"),
        employee_health_care_rate=Decimal("0.028"),
        employer_health_care_rate=Decimal("0.028"),
        employee_health_cash_rate=Decimal("0.0025"),
        employer_health_cash_rate=Decimal("0.0025"),
        employee_pension_rate=Decimal("0.08"),
        employer_pension_rate=Decimal("0.08"),
        dependency_rate=Decimal("0.014"),
        dependency_abatement=Decimal("675.93"),
        accident_base_rate=Decimal("0.007"),
        mutuality_rates=tuple(map(Decimal, ("0.0007", "0.0099", "0.0148", "0.0264"))),
        occupational_health_rate=Decimal("0.0014"),
        co2_credit_annual_maximum=Decimal("192"),
        minimum_wages=_minimum_wages("2703.74", "3244.48", "2162.99", "2027.80"),
    ),
    StatutoryParameters(
        valid_from=date(2026, 1, 1),
        valid_to=date(2026, 5, 31),
        index_number=Decimal("968.04"),
        social_minimum_wage=Decimal("2703.74"),
        contributable_ceiling=Decimal("13518.68"),
        employee_health_care_rate=Decimal("0.028"),
        employer_health_care_rate=Decimal("0.028"),
        employee_health_cash_rate=Decimal("0.0025"),
        employer_health_cash_rate=Decimal("0.0025"),
        employee_pension_rate=Decimal("0.085"),
        employer_pension_rate=Decimal("0.085"),
        dependency_rate=Decimal("0.014"),
        dependency_abatement=Decimal("675.93"),
        accident_base_rate=Decimal("0.0065"),
        mutuality_rates=tuple(map(Decimal, ("0.0023", "0.0095", "0.0156", "0.0266"))),
        occupational_health_rate=Decimal("0.0014"),
        co2_credit_annual_maximum=Decimal("216"),
        minimum_wages=_minimum_wages("2703.74", "3244.48", "2162.99", "2027.80"),
    ),
    StatutoryParameters(
        valid_from=date(2026, 6, 1),
        # The newest record is open-ended: a later month still computes as a
        # draft, but past PARAMETERS_CONFIRMED_TO it carries a blocking issue
        # until the CCSS / ACD publications for that month are added here.
        valid_to=None,
        index_number=Decimal("992.24"),
        social_minimum_wage=Decimal("2771.33"),
        contributable_ceiling=Decimal("13856.63"),
        employee_health_care_rate=Decimal("0.028"),
        employer_health_care_rate=Decimal("0.028"),
        employee_health_cash_rate=Decimal("0.0025"),
        employer_health_cash_rate=Decimal("0.0025"),
        employee_pension_rate=Decimal("0.085"),
        employer_pension_rate=Decimal("0.085"),
        dependency_rate=Decimal("0.014"),
        dependency_abatement=Decimal("692.83"),
        accident_base_rate=Decimal("0.0065"),
        mutuality_rates=tuple(map(Decimal, ("0.0023", "0.0095", "0.0156", "0.0266"))),
        occupational_health_rate=Decimal("0.0014"),
        co2_credit_annual_maximum=Decimal("216"),
        minimum_wages={
            "adult_unqualified": Decimal("2771.33"),
            "adult_qualified": Decimal("3325.59"),
            "youth_17_18": Decimal("2217.06"),
            "youth_15_17": Decimal("2078.49"),
            "student_adult": Decimal("2217.06"),
            "student_17_18": Decimal("1773.65"),
            "student_15_17": Decimal("1662.80"),
        },
    ),
)


# Last day for which every parameter record and tax table above has been
# checked against the official CCSS / ACD / ITM publications.  Months after
# this date are calculated with the newest (open-ended) record, as a draft
# that must not be finalized, declared or paid on unverified law.
PARAMETERS_CONFIRMED_TO = date(2026, 12, 31)


def parameters_confirmed(value: date | str) -> bool:
    """True when the official parameters are confirmed for this date."""
    return _date(value) <= PARAMETERS_CONFIRMED_TO


def parameters_for(value: date | str) -> StatutoryParameters:
    effective_date = _date(value)
    for parameters in reversed(_PARAMETERS):
        if parameters.valid_from <= effective_date and (
            not parameters.valid_to or effective_date <= parameters.valid_to
        ):
            return parameters
    raise ValueError(f"No Luxembourg payroll parameters for {effective_date.isoformat()}")


def minimum_monthly_wage(value: date | str, status: str) -> Decimal:
    try:
        return parameters_for(value).minimum_wages[status]
    except KeyError as exc:
        raise ValueError(f"Unsupported Luxembourg minimum-wage status: {status}") from exc


# Official 2025 monthly withholding formula tables.  They remain the current
# tariff in 2026.  Each item is (lower inclusive, rate, deduction).  The input
# remuneration is first rounded down to a multiple of EUR 5.
_MONTHLY_TAX_BRACKETS: Mapping[str, tuple[tuple[str, str, str], ...]] = {
    "1": (
        ("0", "0", "0"), ("1190", ".08", "95"),
        ("1375", ".09", "108.7125"), ("1560", ".10", "124.2625"),
        ("1740", ".11", "141.65"), ("1925", ".12", "160.875"),
        ("2110", ".14", "203"), ("2300", ".16", "248.95"),
        ("2490", ".18", "298.725"), ("2685", ".20", "352.325"),
        ("2875", ".22", "409.75"), ("3065", ".24", "471"),
        ("3255", ".26", "536.075"), ("3450", ".28", "604.975"),
        ("3640", ".30", "677.7"), ("3830", ".32", "754.25"),
        ("4020", ".34", "834.625"), ("4215", ".36", "918.825"),
        ("4405", ".38", "1006.85"), ("4595", ".39", "1052.775"),
        ("9875", ".40", "1151.5"), ("14770", ".41", "1299.15"),
        ("19660", ".42", "1495.725"),
    ),
    "1a": (
        ("0", "0", "0"), ("2295", ".10", "229"),
        ("2440", ".1125", "259.4625"), ("2585", ".125", "291.7625"),
        ("2735", ".1375", "325.9"), ("2880", ".15", "361.875"),
        ("3030", ".175", "437.5"), ("3180", ".20", "516.95"),
        ("3335", ".225", "600.225"), ("3485", ".25", "687.325"),
        ("3640", ".275", "778.25"), ("3795", ".30", "873"),
        ("3945", ".325", "971.575"), ("4100", ".35", "1073.975"),
        ("4250", ".375", "1180.2"), ("4405", ".39", "1246.23"),
        ("9875", ".40", "1344.955"), ("14770", ".41", "1492.605"),
        ("19660", ".42", "1689.18"),
    ),
    "2": (
        ("0", "0", "0"), ("2295", ".08", "183.2"),
        ("2660", ".09", "209.775"), ("3030", ".10", "240.025"),
        ("3395", ".11", "273.95"), ("3765", ".12", "311.55"),
        ("4130", ".14", "394.1"), ("4515", ".16", "484.3"),
        ("4895", ".18", "582.15"), ("5280", ".20", "687.65"),
        ("5660", ".22", "800.8"), ("6045", ".24", "921.6"),
        ("6425", ".26", "1050.05"), ("6810", ".28", "1186.15"),
        ("7190", ".30", "1329.9"), ("7575", ".32", "1481.3"),
        ("7955", ".34", "1640.35"), ("8340", ".36", "1807.05"),
        ("8720", ".38", "1981.4"), ("9105", ".39", "2072.4"),
        ("19665", ".40", "2269"), ("29450", ".41", "2563.45"),
        ("39235", ".42", "2955.75"),
    ),
}

_MONTHLY_HIGH_SURCHARGE = {
    "1": (Decimal("12585"), Decimal("77.65")),
    "1a": (Decimal("12585"), Decimal("73.78")),
    "2": (Decimal("25085"), Decimal("155.30")),
}


def _bracket_amount(
    value: Decimal, brackets: Iterable[tuple[str, str, str]]
) -> Decimal:
    selected = ("0", "0", "0")
    for bracket in brackets:
        if value < Decimal(bracket[0]):
            break
        selected = bracket
    _lower, rate, deduction = selected
    return max(ZERO, value * Decimal(rate) - Decimal(deduction))


def monthly_withholding_tax(semi_net: Any, tax_class: str) -> Decimal:
    """Return official monthly withholding, including employment-fund surcharge."""

    if tax_class not in _MONTHLY_TAX_BRACKETS:
        raise ValueError(f"Unsupported Luxembourg tax class: {tax_class}")
    remuneration = _floor_to(max(ZERO, _d(semi_net)), FIVE)
    income_tax = _floor_to(
        _bracket_amount(remuneration, _MONTHLY_TAX_BRACKETS[tax_class]), TENTH
    )
    threshold, deduction = _MONTHLY_HIGH_SURCHARGE[tax_class]
    if remuneration <= threshold:
        result = income_tax * Decimal("1.07")
    else:
        result = income_tax + max(ZERO, income_tax * Decimal("0.09") - deduction)
    return _floor_to(result, TENTH)


_ANNUAL_SALARY_BRACKETS: Mapping[str, tuple[tuple[str, str, str], ...]] = {
    "1": (
        ("0", "0", "0"), ("14300", ".08", "1140"),
        ("16500", ".09", "1304.55"), ("18700", ".10", "1491.15"),
        ("20900", ".11", "1699.8"), ("23100", ".12", "1930.5"),
        ("25300", ".14", "2436"), ("27600", ".16", "2987.4"),
        ("29900", ".18", "3584.7"), ("32200", ".20", "4227.9"),
        ("34500", ".22", "4917"), ("36800", ".24", "5652"),
        ("39050", ".26", "6432.9"), ("41350", ".28", "7259.7"),
        ("43650", ".30", "8132.4"), ("45950", ".32", "9051"),
        ("48250", ".34", "10015.5"), ("50550", ".36", "11025.9"),
        ("52850", ".38", "12082.2"), ("55150", ".39", "12633.3"),
        ("118500", ".40", "13818"), ("177200", ".41", "15589.8"),
        ("235900", ".42", "17948.7"),
    ),
    "1a": (
        ("0", "0", "0"), ("27500", ".10", "2748"),
        ("29250", ".1125", "3113.55"), ("31050", ".125", "3501.15"),
        ("32800", ".1375", "3910.8"), ("34550", ".15", "4342.5"),
        ("36350", ".175", "5250"), ("38150", ".20", "6203.4"),
        ("40000", ".225", "7202.7"), ("41850", ".25", "8247.9"),
        ("43650", ".275", "9339"), ("45500", ".30", "10476"),
        ("47350", ".325", "11658.9"), ("49200", ".35", "12887.7"),
        ("51000", ".375", "14162.4"), ("52850", ".39", "14954.76"),
        ("118500", ".40", "16139.46"), ("177200", ".41", "17911.26"),
        ("235900", ".42", "20270.16"),
    ),
    "2": (
        ("0", "0", "0"), ("27500", ".08", "2198.4"),
        ("31900", ".09", "2517.3"), ("36350", ".10", "2880.3"),
        ("40750", ".11", "3287.4"), ("45150", ".12", "3738.6"),
        ("49550", ".14", "4729.2"), ("54150", ".16", "5811.6"),
        ("58750", ".18", "6985.8"), ("63350", ".20", "8251.8"),
        ("67900", ".22", "9609.6"), ("72500", ".24", "11059.2"),
        ("77100", ".26", "12600.6"), ("81700", ".28", "14233.8"),
        ("86300", ".30", "15958.8"), ("90850", ".32", "17775.6"),
        ("95450", ".34", "19684.2"), ("100050", ".36", "21684.6"),
        ("104650", ".38", "23776.8"), ("109250", ".39", "24868.8"),
        ("235950", ".40", "27228"), ("353350", ".41", "30761.4"),
        ("470800", ".42", "35469"),
    ),
}

_ANNUAL_HIGH_SURCHARGE = {
    "1": (Decimal("151020"), Decimal("931.80")),
    "1a": (Decimal("151020"), Decimal("885.36")),
    "2": (Decimal("301020"), Decimal("1863.60")),
}


def annual_salary_withholding_tax(semi_net: Any, tax_class: str) -> Decimal:
    if tax_class not in _ANNUAL_SALARY_BRACKETS:
        raise ValueError(f"Unsupported Luxembourg tax class: {tax_class}")
    remuneration = _floor_to(max(ZERO, _d(semi_net)), FIFTY)
    income_tax = _floor_to(
        _bracket_amount(remuneration, _ANNUAL_SALARY_BRACKETS[tax_class]), ONE
    )
    threshold, deduction = _ANNUAL_HIGH_SURCHARGE[tax_class]
    if remuneration <= threshold:
        result = income_tax * Decimal("1.07")
    else:
        result = income_tax + max(ZERO, income_tax * Decimal("0.09") - deduction)
    return _floor_to(result, ONE)


def nonperiodic_withholding_tax(
    semi_net: Any, annual_ordinary_semi_net: Any, tax_class: str
) -> Decimal:
    """Withholding on non-periodic pay under the Article 141 methods."""

    gratuity = max(ZERO, _d(semi_net))
    if not gratuity:
        return ZERO
    ordinary = max(ZERO, _d(annual_ordinary_semi_net))
    if ordinary > Decimal("60000") or gratuity >= Decimal("5600"):
        return max(
            ZERO,
            annual_salary_withholding_tax(ordinary + gratuity, tax_class)
            - annual_salary_withholding_tax(ordinary, tax_class),
        )

    ordinary_step = _floor_to(ordinary, Decimal("1200"))
    gratuity_step = _floor_to(gratuity, Decimal("200"))
    if not gratuity_step:
        return ZERO
    difference = max(
        ZERO,
        annual_salary_withholding_tax(ordinary_step + gratuity_step, tax_class)
        - annual_salary_withholding_tax(ordinary_step, tax_class),
    )
    rate_percent = _floor_to(difference / gratuity_step * Decimal("100"), Decimal("0.5"))
    return _floor_to(_floor_to(gratuity, FIVE) * rate_percent / Decimal("100"), TENTH)


def employee_tax_credits(monthly_gross: Any, year: int) -> dict[str, Decimal]:
    """Return the monthly CIS and CI-CO2 amounts for a monthly pay period."""

    monthly = max(ZERO, _d(monthly_gross))
    if monthly < Decimal("78") or monthly >= Decimal("6667"):
        return {"CIS": ZERO, "CI_CO2": ZERO}
    annual_credits = _annual_employee_tax_credits(monthly * Decimal("12"), year)
    return {
        code: _round_cent_up(amount / Decimal("12"))
        for code, amount in annual_credits.items()
    }


def _annual_employee_tax_credits(
    presumed_annual_gross: Any, year: int
) -> dict[str, Decimal]:
    """Return annual CIS/CI-CO2 after the statutory whole-euro gross floor."""

    # 2026 is the newest credit record and stays open-ended, like the newest
    # statutory parameter record; later years are drafts flagged by
    # ``parameters_confirmed``.
    if year < 2025:
        raise ValueError(f"No employee tax-credit parameters for {year}")
    annual = _floor_to(max(ZERO, _d(presumed_annual_gross)), ONE)
    if annual < Decimal("936") or annual >= Decimal("80000"):
        return {"CIS": ZERO, "CI_CO2": ZERO}
    if annual <= Decimal("11265"):
        cis_annual = Decimal("300") + (annual - Decimal("936")) * Decimal("0.029")
    elif annual <= Decimal("40000"):
        cis_annual = Decimal("600")
    elif annual < Decimal("80000"):
        cis_annual = Decimal("600") - (annual - Decimal("40000")) * Decimal("0.015")
    else:
        cis_annual = ZERO
    co2_max = Decimal("192") if year == 2025 else Decimal("216")
    if annual <= Decimal("40000"):
        co2_annual = co2_max
    elif annual < Decimal("80000"):
        rate = Decimal("0.0048") if year == 2025 else Decimal("0.0054")
        co2_annual = co2_max - (annual - Decimal("40000")) * rate
    else:
        co2_annual = ZERO
    return {
        "CIS": _round_cent_up(max(ZERO, cis_annual)),
        "CI_CO2": _round_cent_up(max(ZERO, co2_annual)),
    }


def _credit_context_result(
    *,
    context: Mapping[str, Any],
    current_ordinary_gross: Decimal,
    current_nonperiodic_gross: Decimal,
    current_cis_eligible: bool,
    current_ci_co2_eligible: bool,
    year: int,
) -> tuple[dict[str, Decimal], dict[str, Any]]:
    """Apply the ACD presumed-annual/YTD credit method.

    Regular allocations grant one twelfth of the annual credit calculated from
    cumulative ordinary remuneration annualised over completed allocations,
    plus non-periodic remuneration counted once.  A final allocation reconciles
    the period-limited monthly fractions against credits already granted.
    """

    def month_count(key: str, label: str, *, default: Any = None) -> int:
        raw = context.get(key, default)
        if raw is None:
            raise ValueError(f"{label} is required")
        if isinstance(raw, bool):
            raise TypeError(f"{label} must be an integer")
        try:
            value = int(raw)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{label} must be an integer") from error
        if str(value) != str(raw).strip():
            raise ValueError(f"{label} must be an integer")
        if value < 0:
            raise ValueError(f"{label} cannot be negative")
        return value

    if not isinstance(current_cis_eligible, bool) or not isinstance(
        current_ci_co2_eligible, bool
    ):
        raise TypeError("Current employee tax-credit eligibility must be boolean")
    prior_ordinary = _d(context.get("ordinary_gross_ytd_before"))
    prior_nonperiodic = _d(context.get("nonperiodic_gross_ytd_before"))
    prior_cis = _d(context.get("cis_granted_ytd_before"))
    prior_co2 = _d(context.get("ci_co2_granted_ytd_before"))
    if "salary_monthly_allocations_before" in context:
        salary_allocations_before = month_count(
            "salary_monthly_allocations_before",
            "Prior salary-month count",
        )
        if "monthly_allocations_before" in context:
            legacy_allocations_before = month_count(
                "monthly_allocations_before",
                "Prior monthly allocation count",
            )
            if legacy_allocations_before != salary_allocations_before:
                raise ValueError(
                    "Prior salary-month count conflicts with the legacy "
                    "monthly-allocation count"
                )
    else:
        salary_allocations_before = month_count(
            "monthly_allocations_before",
            "Prior salary-month count",
            default=0,
        )
    if salary_allocations_before > 11:
        raise ValueError("Prior salary-month count cannot exceed 11")

    def eligible_months(key: str, label: str) -> int:
        if key not in context:
            if salary_allocations_before:
                raise ValueError(
                    f"{label} is required when prior salary months exist"
                )
            return 0
        value = month_count(key, label)
        if value > salary_allocations_before:
            raise ValueError(f"{label} cannot exceed prior salary months")
        return value

    prior_cis_eligible_months = eligible_months(
        "cis_eligible_months_before", "Prior CIS-eligible month count"
    )
    prior_co2_eligible_months = eligible_months(
        "ci_co2_eligible_months_before", "Prior CI-CO2-eligible month count"
    )
    if min(prior_ordinary, prior_nonperiodic) < ZERO:
        raise ValueError("Prior cumulative credit remuneration cannot be negative")
    if min(prior_cis, prior_co2) < ZERO:
        raise ValueError("Prior cumulative employee tax credits cannot be negative")

    cumulative_ordinary = prior_ordinary + current_ordinary_gross
    cumulative_nonperiodic = prior_nonperiodic + current_nonperiodic_gross
    cumulative_actual = cumulative_ordinary + cumulative_nonperiodic
    salary_allocations = salary_allocations_before + 1
    annualised = (
        cumulative_ordinary
        * Decimal("12")
        / Decimal(salary_allocations)
        + cumulative_nonperiodic
    )
    final_allocation = context.get("final_allocation_of_year", False)
    if not isinstance(final_allocation, bool):
        raise TypeError("Final employee tax-credit allocation flag must be boolean")
    reviewed_presumed = context.get("presumed_annual_gross")
    if final_allocation:
        presumed = annualised
        method = "final_cumulative_annualised_reconciliation"
    elif reviewed_presumed not in (None, ""):
        presumed = _d(reviewed_presumed)
        if presumed < ZERO:
            raise ValueError("Reviewed presumed annual credit gross cannot be negative")
        if presumed < cumulative_actual:
            raise ValueError(
                "Reviewed presumed annual credit gross cannot be lower than "
                "cumulative actual credit gross"
            )
        method = "reviewed_presumed_annual"
    else:
        presumed = annualised
        method = "cumulative_annualised"
    presumed = _floor_to(presumed, ONE)
    annual = _annual_employee_tax_credits(presumed, year)
    monthly = {
        code: _round_cent_up(amount / Decimal("12"))
        for code, amount in annual.items()
    }
    cis_eligible_months = prior_cis_eligible_months + int(current_cis_eligible)
    co2_eligible_months = prior_co2_eligible_months + int(current_ci_co2_eligible)
    final_target_cis = monthly["CIS"] * cis_eligible_months
    final_target_co2 = monthly["CI_CO2"] * co2_eligible_months
    if final_allocation:
        current = {
            "CIS": final_target_cis - prior_cis,
            "CI_CO2": final_target_co2 - prior_co2,
        }
    else:
        current = {
            "CIS": monthly["CIS"] if current_cis_eligible else ZERO,
            "CI_CO2": monthly["CI_CO2"] if current_ci_co2_eligible else ZERO,
        }
    return current, {
        "method": method,
        "presumed_annual_gross": presumed,
        "ordinary_gross_ytd": cumulative_ordinary,
        "nonperiodic_gross_ytd": cumulative_nonperiodic,
        "monthly_allocations": salary_allocations,
        "salary_monthly_allocations_before": salary_allocations_before,
        "salary_monthly_allocations": salary_allocations,
        "cis_eligible_months_before": prior_cis_eligible_months,
        "cis_eligible_months": cis_eligible_months,
        "ci_co2_eligible_months_before": prior_co2_eligible_months,
        "ci_co2_eligible_months": co2_eligible_months,
        "annual_cis": annual["CIS"],
        "annual_ci_co2": annual["CI_CO2"],
        "monthly_cis": monthly["CIS"],
        "monthly_ci_co2": monthly["CI_CO2"],
        "final_target_cis": final_target_cis if final_allocation else None,
        "final_target_ci_co2": final_target_co2 if final_allocation else None,
        "prior_cis_granted": prior_cis,
        "prior_ci_co2_granted": prior_co2,
        "final_allocation_of_year": final_allocation,
    }


_RISK_MATRIX: Mapping[str, frozenset[str]] = {
    "regular": frozenset(
        {"health_care", "health_cash", "mutuality", "pension", "accident", "dependency", "occupational_health"}
    ),
    "overtime_base": frozenset({"health_care", "dependency"}),
    "gratuity": frozenset({"health_care", "pension", "accident", "dependency", "occupational_health"}),
    "benefit": frozenset({"health_care", "pension", "accident", "dependency", "occupational_health"}),
    "unemployment": frozenset({"health_care", "health_cash", "mutuality", "pension", "dependency"}),
    "none": frozenset(),
}


def _risk_set(component: Mapping[str, Any]) -> frozenset[str]:
    if "risks" in component:
        risks = frozenset(str(item) for item in component["risks"])
        unknown = risks.difference(
            {"health_care", "health_cash", "mutuality", "pension", "accident", "dependency", "occupational_health"}
        )
        if unknown:
            raise ValueError(f"Unknown social-insurance risks: {', '.join(sorted(unknown))}")
        return risks
    treatment = str(component.get("social", "regular"))
    try:
        return _RISK_MATRIX[treatment]
    except KeyError as exc:
        raise ValueError(f"Unsupported social treatment: {treatment}") from exc


def _cissm(
    components: list[dict[str, Any]],
    paid_hours: Decimal,
    theoretical_hours: Decimal,
    prior_nonperiodic: Decimal,
) -> Decimal:
    if paid_hours <= ZERO or theoretical_hours <= ZERO:
        return ZERO
    overtime_hours = sum(
        (_d(component.get("hours")) for component in components if component.get("social") == "overtime_base"),
        ZERO,
    )
    current_nonperiodic = sum(
        (_d(component["amount"]) for component in components if component.get("tax") == "nonperiodic"),
        ZERO,
    )
    nonperiodic_total = prior_nonperiodic + current_nonperiodic
    included_nonperiodic = nonperiodic_total if nonperiodic_total > Decimal("3000") else ZERO
    benefit = sum(
        (
            _d(component["amount"])
            for component in components
            if not component.get("cash", True) and component.get("gross", True)
        ),
        ZERO,
    )
    scalable = sum(
        (
            _d(component["amount"])
            for component in components
            if component.get("gross", True)
            and component.get("tax") != "nonperiodic"
            and component.get("cash", True)
        ),
        ZERO,
    )
    hours_paid = paid_hours + overtime_hours
    hours_full = theoretical_hours + overtime_hours
    fictitious_gross = scalable * hours_full / hours_paid + benefit + included_nonperiodic
    if fictitious_gross < Decimal("1800") or fictitious_gross > Decimal("3600"):
        theoretical_credit = ZERO
    elif fictitious_gross <= Decimal("3000"):
        theoretical_credit = Decimal("81")
    else:
        theoretical_credit = Decimal("81") / Decimal("600") * (
            Decimal("3600") - fictitious_gross
        )
    return _round_cent_up(max(ZERO, theoretical_credit) * hours_paid / hours_full)


def calculate_payroll(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Calculate a monthly private-sector payroll result.

    The caller classifies every pay component.  This is intentional: a label
    such as "bonus" or "allowance" is insufficient evidence of its tax and
    social treatment.  Unsupported bespoke/CBA/treaty facts stay explicit in
    the caller's review workflow instead of being guessed here.
    """

    effective_date = _date(payload["date"])
    params = parameters_for(effective_date)
    components = [dict(component) for component in payload.get("components", ())]
    if not components:
        raise ValueError("At least one payroll component is required")
    for component in components:
        component["amount"] = _d(component.get("amount"))
        if component["amount"] < ZERO:
            raise ValueError("Payroll component amounts cannot be negative")
        component.setdefault("tax", "ordinary")
        component.setdefault("social", "regular")
        component.setdefault("cash", True)
        component.setdefault("gross", True)
        if component["tax"] not in {"ordinary", "nonperiodic", "exempt"}:
            raise ValueError(f"Unsupported tax treatment: {component['tax']}")
        _risk_set(component)

    paid_hours = _d(payload.get("paid_hours"), "173")
    theoretical_hours = _d(payload.get("theoretical_hours"), "173")
    if paid_hours < ZERO:
        raise ValueError("Paid hours cannot be negative")
    if theoretical_hours <= ZERO:
        raise ValueError("Theoretical monthly hours must be greater than zero")
    contract_scheduled_hours = _d(
        payload.get("contract_scheduled_hours"), str(theoretical_hours)
    )
    if contract_scheduled_hours <= ZERO:
        raise ValueError("Contract scheduled monthly hours must be greater than zero")
    if contract_scheduled_hours > theoretical_hours:
        raise ValueError(
            "Contract scheduled monthly hours cannot exceed full-time theoretical hours"
        )
    # A short full-time calendar month is still full-time.  CCSS minimum bases
    # and the SSM comparison are prorated by the contractual occupation ratio,
    # not by hours actually paid or by the historic 173-hour conversion base.
    employment_ratio = _clamp(
        contract_scheduled_hours / theoretical_hours, ZERO, ONE
    )
    apply_minimum = bool(payload.get("apply_minimum_contribution_base", True))
    social_scheme = payload.get("social_scheme", "luxembourg")
    if social_scheme not in {"luxembourg", "foreign", "exempt"}:
        raise ValueError(f"Unsupported social-security scheme: {social_scheme}")
    if social_scheme in {"foreign", "exempt"}:
        apply_minimum = False
    minimum_base = _round_cent(params.social_minimum_wage * employment_ratio)
    ceiling = params.contributable_ceiling
    health_care_enabled = bool(payload.get("health_care_applicable", True))
    health_cash_enabled = bool(payload.get("health_cash_applicable", True))
    pension_enabled = bool(payload.get("pension_applicable", True))
    dependency_enabled = bool(payload.get("dependency_applicable", True))

    raw_bases = {
        risk: sum(
            (
                component["amount"]
                for component in components
                if risk in _risk_set(component)
            ),
            ZERO,
        )
        for risk in (
            "health_care", "health_cash", "mutuality", "pension",
            "accident", "dependency", "occupational_health",
        )
    }
    capped_risks = tuple(risk for risk in raw_bases if risk != "dependency")
    capped_risk_enabled = {
        risk: {
            "health_care": health_care_enabled,
            "health_cash": health_cash_enabled,
            "pension": pension_enabled,
        }.get(risk, True)
        for risk in capped_risks
    }
    risk_applicability_input = payload.get("social_risk_applicability")
    if risk_applicability_input is not None:
        if not isinstance(risk_applicability_input, Mapping):
            raise TypeError("Social-risk applicability must be a mapping")
        unknown_risks = set(risk_applicability_input).difference(capped_risks)
        if unknown_risks:
            raise ValueError(
                "Unsupported social-risk applicability: "
                + ", ".join(sorted(str(risk) for risk in unknown_risks))
            )
        for risk, applicable in risk_applicability_input.items():
            if not isinstance(applicable, bool):
                raise TypeError(
                    f"Social-risk applicability for {risk} must be boolean"
                )
            capped_risk_enabled[risk] = applicable
    health_care_enabled = capped_risk_enabled["health_care"]
    health_cash_enabled = capped_risk_enabled["health_cash"]
    pension_enabled = capped_risk_enabled["pension"]
    effective_risk_applicability = {
        risk: bool(
            social_scheme not in {"foreign", "exempt"}
            and capped_risk_enabled[risk]
        )
        for risk in capped_risks
    }
    social_cumulative_input = payload.get("social_cumulative")
    if social_cumulative_input is not None and not isinstance(
        social_cumulative_input, Mapping
    ):
        raise TypeError("Social cumulative context must be a mapping")
    social_cumulative: dict[str, dict[str, Decimal]] = {}
    if social_scheme in {"foreign", "exempt"}:
        bases = {risk: ZERO for risk in raw_bases}
        for risk in capped_risks:
            social_cumulative[risk] = {
                "prior_unplafonded": ZERO,
                "prior_assessed": ZERO,
                "prior_ceiling": ZERO,
                "current_unplafonded": ZERO,
                "current_assessed": ZERO,
                "current_ceiling": ZERO,
                "unplafonded_ytd": ZERO,
                "assessed_ytd": ZERO,
                "ceiling_ytd": ZERO,
            }
    else:
        bases = {
            "dependency": (
                max(ZERO, raw_bases["dependency"])
                if dependency_enabled
                else ZERO
            )
        }
        for risk in capped_risks:
            raw = raw_bases[risk]
            risk_is_enabled = capped_risk_enabled[risk]
            current_unplafonded = (
                max(raw, minimum_base)
                if risk_is_enabled and raw > ZERO and apply_minimum
                else max(ZERO, raw) if risk_is_enabled else ZERO
            )
            current_ceiling = ceiling if risk_is_enabled else ZERO
            if social_cumulative_input is None:
                prior_unplafonded = ZERO
                prior_assessed = ZERO
                prior_ceiling = ZERO
                current_assessed = min(current_unplafonded, current_ceiling)
            else:
                risk_context = social_cumulative_input.get(risk)
                if not isinstance(risk_context, Mapping):
                    raise ValueError(
                        f"Missing cumulative social-security context for {risk}"
                    )
                prior_unplafonded = _d(
                    risk_context.get("unplafonded_ytd_before")
                )
                prior_assessed = _d(risk_context.get("assessed_ytd_before"))
                prior_ceiling = _d(risk_context.get("ceiling_ytd_before"))
                if min(prior_unplafonded, prior_assessed, prior_ceiling) < ZERO:
                    raise ValueError(
                        "Prior cumulative social-security values cannot be negative"
                    )
                if risk_is_enabled:
                    target_ytd = min(
                        prior_unplafonded + current_unplafonded,
                        prior_ceiling + current_ceiling,
                    )
                    current_assessed = target_ytd - prior_assessed
                    if current_assessed < ZERO:
                        raise ValueError(
                            f"Cumulative social-security context is inconsistent for {risk}"
                        )
                else:
                    current_assessed = ZERO
            bases[risk] = current_assessed
            social_cumulative[risk] = {
                "prior_unplafonded": prior_unplafonded,
                "prior_assessed": prior_assessed,
                "prior_ceiling": prior_ceiling,
                "current_unplafonded": current_unplafonded,
                "current_assessed": current_assessed,
                "current_ceiling": current_ceiling,
                "unplafonded_ytd": prior_unplafonded + current_unplafonded,
                "assessed_ytd": prior_assessed + current_assessed,
                "ceiling_ytd": prior_ceiling + current_ceiling,
            }

    ee_health_care = _round_cent(
        bases["health_care"] * params.employee_health_care_rate
    ) if health_care_enabled else ZERO
    ee_health_cash = _round_cent(
        bases["health_cash"] * params.employee_health_cash_rate
    ) if health_cash_enabled else ZERO
    ee_pension = _round_cent(
        bases["pension"] * params.employee_pension_rate
    ) if pension_enabled else ZERO

    if paid_hours >= Decimal("150"):
        dependency_abatement = params.dependency_abatement
    else:
        dependency_abatement = _round_cent(
            params.dependency_abatement * paid_hours / Decimal("173")
        )
    dependency_base_after_abatement = max(
        ZERO, bases["dependency"] - dependency_abatement
    )
    ee_dependency = _round_cent(
        dependency_base_after_abatement * params.dependency_rate
    ) if dependency_enabled else ZERO

    employer = dict(payload.get("employer", {}))
    accident_factor = _d(employer.get("accident_factor"), "1")
    if accident_factor <= ZERO:
        raise ValueError("The accident bonus-malus factor must be positive")
    mde_class = int(employer.get("mde_class", 1))
    if mde_class not in (1, 2, 3, 4):
        raise ValueError("The Mutualite des employeurs class must be 1, 2, 3 or 4")
    occupational_rate = _d(
        employer.get("occupational_health_rate"),
        str(params.occupational_health_rate),
    )
    family_benefit_rate = _d(employer.get("family_benefit_rate"))
    if occupational_rate < ZERO or family_benefit_rate < ZERO:
        raise ValueError("Employer contribution rates cannot be negative")

    er_health = ZERO
    if health_care_enabled:
        er_health += _round_cent(bases["health_care"] * params.employer_health_care_rate)
    if health_cash_enabled:
        er_health += _round_cent(bases["health_cash"] * params.employer_health_cash_rate)
    er_pension = _round_cent(
        bases["pension"] * params.employer_pension_rate
    ) if pension_enabled else ZERO
    er_accident = _round_cent(
        bases["accident"] * params.accident_base_rate * accident_factor
    )
    er_mutuality = _round_cent(
        bases["mutuality"] * params.mutuality_rates[mde_class - 1]
    )
    er_occupational = _round_cent(bases["occupational_health"] * occupational_rate)
    # Ordinary private-sector employers do not bear this contribution.  The
    # caller may supply the authority-supported rate for the limited employer
    # categories that do.
    er_family = _round_cent(bases["pension"] * family_benefit_rate)

    ordinary_gross = sum(
        (component["amount"] for component in components if component["tax"] == "ordinary"),
        ZERO,
    )
    nonperiodic_gross = sum(
        (component["amount"] for component in components if component["tax"] == "nonperiodic"),
        ZERO,
    )
    gross = sum(
        (component["amount"] for component in components if component.get("gross", True)),
        ZERO,
    )
    cash_total = sum(
        (component["amount"] for component in components if component.get("cash", True)),
        ZERO,
    )

    # Allocate capped health/pension bases in the same order as the tax
    # computation: ordinary/exempt remuneration first, non-periodic pay next,
    # then the tax-exempt overtime base.  The overtime health contribution is
    # expressly non-deductible for withholding-tax purposes.
    def allocated_base(tax_treatment: str, risk: str) -> Decimal:
        target_raw = sum(
            (
                component["amount"]
                for component in components
                if component["tax"] == tax_treatment and risk in _risk_set(component)
            ),
            ZERO,
        )
        other_first = sum(
            (
                component["amount"]
                for component in components
                if component["tax"] != tax_treatment
                and component.get("social") != "overtime_base"
                and risk in _risk_set(component)
            ),
            ZERO,
        )
        available = max(ZERO, bases[risk] - max(minimum_base, other_first))
        return min(max(ZERO, target_raw), available)

    nonperiodic_health = _round_cent(
        allocated_base("nonperiodic", "health_care") * params.employee_health_care_rate
    ) if health_care_enabled else ZERO
    nonperiodic_pension = _round_cent(
        allocated_base("nonperiodic", "pension") * params.employee_pension_rate
    ) if pension_enabled else ZERO
    overtime_health_base = sum(
        (
            component["amount"]
            for component in components
            if component.get("social") == "overtime_base"
        ),
        ZERO,
    )
    non_overtime_health_raw = raw_bases["health_care"] - overtime_health_base
    overtime_health_assessed = min(
        max(ZERO, overtime_health_base),
        max(ZERO, bases["health_care"] - max(minimum_base, non_overtime_health_raw)),
    )
    nondeductible_overtime_health = _round_cent(
        overtime_health_assessed * params.employee_health_care_rate
    ) if health_care_enabled else ZERO

    deductible_social_total = ee_health_care + ee_health_cash + ee_pension
    nonperiodic_deductible_social = nonperiodic_health + nonperiodic_pension
    ordinary_deductible_social = max(
        ZERO,
        deductible_social_total
        - nonperiodic_deductible_social
        - nondeductible_overtime_health,
    )

    tax_card = dict(payload.get("tax_card", {}))
    tax_mode = tax_card.get("mode", "missing")
    prior_nonperiodic_semi_net = _d(
        payload.get("prior_nonperiodic_semi_net")
    )
    if prior_nonperiodic_semi_net < ZERO:
        raise ValueError("Prior non-periodic semi-net remuneration cannot be negative")
    monthly_deduction = max(ZERO, _d(tax_card.get("deduction")))
    amvp = max(ZERO, _d(tax_card.get("amvp")))
    if amvp:
        if tax_mode not in {"main", "main_rate"}:
            raise ValueError("AMVP may be applied only from a main tax card")
        if effective_date.year < 2026:
            raise ValueError("AMVP is available only from 2026")
        if amvp > Decimal("750"):
            raise ValueError("Monthly AMVP cannot exceed the tax-card maximum of EUR 750")
    ordinary_semi_net = max(
        ZERO,
        ordinary_gross - ordinary_deductible_social - monthly_deduction - amvp,
    )
    nonperiodic_semi_net = max(
        ZERO, nonperiodic_gross - nonperiodic_deductible_social
    )
    warnings: list[str] = []

    if tax_mode == "main":
        tax_class = str(tax_card.get("tax_class", ""))
        periodic_tax = monthly_withholding_tax(ordinary_semi_net, tax_class)
        annual_ordinary_input = payload.get("annual_ordinary_semi_net")
        if annual_ordinary_input in (None, ""):
            annual_ordinary = ordinary_semi_net * Decimal("12")
            if nonperiodic_semi_net:
                warnings.append("annual_ordinary_semi_net_inferred")
        else:
            annual_ordinary = _d(annual_ordinary_input)
        # Under Arts. 33-34 of the 1974 implementing regulation, earlier
        # non-periodic semi-net remuneration exceeding EUR 250 forms part of
        # the annual reference remuneration for a later non-periodic payment.
        # It is added once; amounts at or below the threshold are disregarded.
        annual_nonperiodic_reference = annual_ordinary
        if prior_nonperiodic_semi_net > Decimal("250"):
            annual_nonperiodic_reference += prior_nonperiodic_semi_net
        bonus_tax = nonperiodic_withholding_tax(
            nonperiodic_semi_net, annual_nonperiodic_reference, tax_class
        )
    elif tax_mode in {"main_rate", "additional"}:
        rate = _d(tax_card.get("rate"))
        if rate < ZERO or rate > Decimal("100"):
            raise ValueError("The percentage tax-card rate must be between 0 and 100")
        periodic_tax = _floor_to(ordinary_semi_net * rate / Decimal("100"), TENTH)
        bonus_tax = _floor_to(nonperiodic_semi_net * rate / Decimal("100"), TENTH)
    elif tax_mode == "missing":
        class_one = monthly_withholding_tax(ordinary_semi_net, "1")
        minimum_33 = _floor_to(ordinary_semi_net * Decimal("0.33"), TENTH)
        periodic_tax = max(class_one, minimum_33)
        bonus_tax = _floor_to(nonperiodic_semi_net * Decimal("0.33"), TENTH)
        warnings.append("tax_card_missing_official_fallback_applied")
    elif tax_mode == "exempt":
        periodic_tax = ZERO
        bonus_tax = ZERO
    else:
        raise ValueError(f"Unsupported tax-card mode: {tax_mode}")

    tax_gross = periodic_tax + bonus_tax
    cis = ZERO
    co2 = ZERO
    cissm = ZERO
    cim = ZERO
    credit_reconciliation = None
    if tax_mode in {"main", "main_rate"}:
        current_cis_eligible = tax_card.get("cis", True)
        current_co2_eligible = tax_card.get("co2", True)
        if not isinstance(current_cis_eligible, bool) or not isinstance(
            current_co2_eligible, bool
        ):
            raise TypeError("Employee tax-credit eligibility must be boolean")
        credit_context = payload.get("credit_context")
        if credit_context is not None:
            if not isinstance(credit_context, Mapping):
                raise TypeError("Employee tax-credit context must be a mapping")
            current_credit_nonperiodic = sum(
                (
                    component["amount"]
                    for component in components
                    if component.get("gross", True)
                    and component["tax"] == "nonperiodic"
                ),
                ZERO,
            )
            current_credit_ordinary = gross - current_credit_nonperiodic
            credits, credit_reconciliation = _credit_context_result(
                context=credit_context,
                current_ordinary_gross=current_credit_ordinary,
                current_nonperiodic_gross=current_credit_nonperiodic,
                current_cis_eligible=current_cis_eligible,
                current_ci_co2_eligible=current_co2_eligible,
                year=effective_date.year,
            )
            cis = credits["CIS"]
            co2 = credits["CI_CO2"]
        else:
            credits = employee_tax_credits(gross, effective_date.year)
            if current_cis_eligible:
                cis = credits["CIS"]
            if current_co2_eligible:
                co2 = credits["CI_CO2"]
        if tax_card.get("cissm", False):
            cissm = _cissm(
                components,
                paid_hours,
                theoretical_hours,
                _d(payload.get("prior_nonperiodic_gross")),
            )
        cim = max(ZERO, _d(tax_card.get("cim")))
    tax_net = tax_gross - cis - co2 - cissm - cim

    ee_health = ee_health_care + ee_health_cash
    net = _round_cent(
        cash_total - ee_health - ee_pension - ee_dependency - tax_net
    )
    employer_contributions = (
        er_health
        + er_pension
        + er_accident
        + er_mutuality
        + er_occupational
        + er_family
    )
    employer_cost = _round_cent(sum((component["amount"] for component in components), ZERO) + employer_contributions)

    minimum_status = payload.get("minimum_wage_status")
    if minimum_status:
        statutory_minimum = _round_cent(
            minimum_monthly_wage(effective_date, str(minimum_status))
            * employment_ratio
        )
        minimum_comparison_pay = sum(
            (
                component["amount"]
                for component in components
                if component.get("counts_for_minimum_wage", component.get("social") == "regular")
            ),
            ZERO,
        )
        if minimum_comparison_pay < statutory_minimum:
            warnings.append("pay_below_statutory_minimum")
    else:
        statutory_minimum = ZERO

    amounts = {
        "GROSS": _round_cent(gross),
        "CASH_GROSS": _round_cent(cash_total),
        "EE_HEALTH_CARE": ee_health_care,
        "EE_HEALTH_CASH": ee_health_cash,
        "EE_HEALTH": ee_health,
        "EE_PENSION": ee_pension,
        "EE_DEPENDENCY": ee_dependency,
        # ECSP workpapers must keep dependency insurance out of CSTO and must
        # identify the non-deductible overtime health subset separately.  Use
        # the actual capped/minimum-base allocation above; it is unsafe to
        # reconstruct this later as overtime gross multiplied by a rate.
        "EE_SOCIAL_TOTAL_EXCL_DEPENDENCY": deductible_social_total,
        "EE_OVERTIME_HEALTH_NONDEDUCTIBLE": nondeductible_overtime_health,
        "EE_SOCIAL_DEDUCTIBLE": _round_cent(
            deductible_social_total - nondeductible_overtime_health
        ),
        "TAX_PERIODIC": periodic_tax,
        "TAX_NONPERIODIC": bonus_tax,
        "TAX_GROSS": tax_gross,
        "CIS": cis,
        "CI_CO2": co2,
        "CISSM": cissm,
        "CIM": cim,
        "AMVP": amvp,
        "TAX_NET": tax_net,
        "NET": net,
        "ER_HEALTH": er_health,
        "ER_PENSION": er_pension,
        "ER_ACCIDENT": er_accident,
        "ER_MUTUALITY": er_mutuality,
        "ER_OCC_HEALTH": er_occupational,
        "ER_FAMILY": er_family,
        "ER_TOTAL": employer_contributions,
        "EMPLOYER_COST": employer_cost,
    }
    bases.update(
        {
            "dependency_after_abatement": dependency_base_after_abatement,
            "dependency_abatement": dependency_abatement,
            "ordinary_tax": ordinary_semi_net,
            "nonperiodic_tax": nonperiodic_semi_net,
            "minimum_contribution": minimum_base,
            "minimum_wage": statutory_minimum,
        }
    )
    return {
        "calculator_version": CALCULATOR_VERSION,
        "calculator_source_sha256": CALCULATOR_SOURCE_SHA256,
        "amounts": amounts,
        "bases": bases,
        "parameters": params.payload(),
        "social_risk_applicability": effective_risk_applicability,
        "social_cumulative": social_cumulative,
        "credit_reconciliation": credit_reconciliation,
        "warnings": sorted(set(warnings)),
    }


__all__ = [
    "CALCULATOR_VERSION",
    "StatutoryParameters",
    "annual_salary_withholding_tax",
    "calculate_payroll",
    "employee_tax_credits",
    "minimum_monthly_wage",
    "monthly_withholding_tax",
    "nonperiodic_withholding_tax",
    "PARAMETERS_CONFIRMED_TO",
    "parameters_confirmed",
    "parameters_for",
]
