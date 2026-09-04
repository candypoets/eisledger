"""Pure calculations for selected Luxembourg employment/payroll cases.

This module intentionally does not decide whether an employee is entitled to a
payment, leave, tax exemption, or State reimbursement.  Those conclusions need
contracts, attendance evidence, medical certificates, collective agreements,
and sometimes an authority decision.  Callers supply the already-established
facts; these helpers validate and apply only the bounded arithmetic below.

All monetary and hour inputs accept :class:`~decimal.Decimal` or decimal text.
Results are mappings whose values are exclusively ``Decimal`` so they can be
fingerprinted without binary-float ambiguity.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")
FOUR_DECIMALS = Decimal("0.0001")
STANDARD_MONTHLY_HOURS = Decimal("173")
STATUTORY_ANNUAL_LEAVE_DAYS = Decimal("26")
MINIMUM_OVERTIME_PREMIUM_RATE = Decimal("0.40")
OVERTIME_LEAVE_FACTOR = Decimal("1.5")
SUNDAY_PREMIUM_RATE = Decimal("0.70")
ADOLESCENT_SUNDAY_PREMIUM_RATE = Decimal("1.00")
HOLIDAY_PREMIUM_RATE = Decimal("1.00")
MEAL_VOUCHER_EMPLOYER_EXEMPTION = Decimal("12.20")
MEAL_VOUCHER_EMPLOYEE_MINIMUM = Decimal("2.80")
MEAL_VOUCHER_FACE_MAXIMUM = Decimal("15.00")
PATERNITY_EMPLOYER_HOURS = Decimal("16")
STATE_SALARY_CAP_MULTIPLE = Decimal("5")


PROVENANCE = {
    "overtime": (
        "https://itm.public.lu/fr/questions-reponses/droit-travail/"
        "duree-travail/c/c5.html"
    ),
    "sunday_holiday": (
        "https://itm.public.lu/fr/questions-reponses/droit-travail/"
        "duree-travail/e/e6.html"
    ),
    "adolescent_sunday_holiday": (
        "https://itm.public.lu/fr/questions-reponses/droit-travail/"
        "duree-travail/i/i13.html"
    ),
    "severance": (
        "https://itm.public.lu/fr/questions-reponses/droit-travail/"
        "licenciement-demission/a/a22.html"
    ),
    "annual_leave": (
        "https://itm.public.lu/fr/questions-reponses/droit-travail/"
        "conges/a/a18.html"
    ),
    "meal_voucher": (
        "https://impotsdirects.public.lu/dam-assets/fr/legislation/"
        "circulaires/lir-115-7-du-3112025.pdf"
    ),
    "mde": (
        "https://guichet.public.lu/fr/entreprises/ressources-humaines/"
        "sante/incapacite-travail/periode-incapacite.html"
    ),
    "paternity": (
        "https://guichet.public.lu/fr/citoyens/travail/conges-jours-feries/"
        "situation-personnelle/conge-paternite.html"
    ),
    "carer": (
        "https://guichet.public.lu/en/entreprises/ressources-humaines/"
        "conges/situation-perso/conge-aidant.html"
    ),
    "force_majeure": (
        "https://guichet.public.lu/fr/entreprises/ressources-humaines/"
        "conges/situation-perso/conge-force-majeure.html"
    ),
}


def _decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a decimal value, not a boolean")
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a valid decimal value") from exc
    if not number.is_finite():
        raise ValueError(f"{name} must be finite")
    return number


def _nonnegative(value: Any, name: str) -> Decimal:
    number = _decimal(value, name)
    if number < ZERO:
        raise ValueError(f"{name} cannot be negative")
    return number


def _positive(value: Any, name: str) -> Decimal:
    number = _decimal(value, name)
    if number <= ZERO:
        raise ValueError(f"{name} must be greater than zero")
    return number


def _whole_nonnegative(value: Any, name: str) -> Decimal:
    number = _nonnegative(value, name)
    if number != number.to_integral_value():
        raise ValueError(f"{name} must be a whole number")
    return number


def _confirmed(value: Any, name: str) -> None:
    if type(value) is not bool:  # bool subclasses int; require an explicit fact.
        raise TypeError(f"{name} must be an explicit boolean")
    if not value:
        raise ValueError(f"{name} must be confirmed before calculation")


def _flag(value: Any, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an explicit boolean")
    return value


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _hours(value: Decimal) -> Decimal:
    return value.quantize(FOUR_DECIMALS, rounding=ROUND_HALF_UP)


def _result(**values: Decimal) -> dict[str, Decimal]:
    if not all(isinstance(value, Decimal) for value in values.values()):
        raise TypeError("Employment-case results must contain Decimal values only")
    return values


def hourly_rate(monthly_salary: Any) -> dict[str, Decimal]:
    """Return the normal hourly rate, using the statutory 173-hour divisor."""

    monthly = _nonnegative(monthly_salary, "monthly_salary")
    return _result(
        monthly_salary=_money(monthly),
        monthly_hours=STANDARD_MONTHLY_HOURS,
        hourly_rate=_hours(monthly / STANDARD_MONTHLY_HOURS),
    )


def overtime_cash(
    monthly_salary: Any,
    overtime_hours: Any,
    premium_rate: Any,
) -> dict[str, Decimal]:
    """Calculate separately rounded overtime base and cash premium.

    ``premium_rate`` is a factor (``0.40`` means 40%), must be supplied by the
    caller, and may reflect a more favourable contract or collective agreement.
    This helper does not decide whether cash rather than leave is permissible.
    """

    monthly = _nonnegative(monthly_salary, "monthly_salary")
    worked = _nonnegative(overtime_hours, "overtime_hours")
    premium = _nonnegative(premium_rate, "premium_rate")
    if premium < MINIMUM_OVERTIME_PREMIUM_RATE:
        raise ValueError("premium_rate cannot be below the statutory 40 percent")
    rate = _hours(monthly / STANDARD_MONTHLY_HOURS)
    base_amount = _money(rate * worked)
    premium_amount = _money(base_amount * premium)
    return _result(
        overtime_hours=_hours(worked),
        hourly_rate=rate,
        premium_rate=premium,
        base_amount=base_amount,
        premium_amount=premium_amount,
        cash_amount=base_amount + premium_amount,
    )


def overtime_compensatory_leave(overtime_hours: Any) -> dict[str, Decimal]:
    """Return paid compensatory leave at 1.5 hours per overtime hour."""

    worked = _nonnegative(overtime_hours, "overtime_hours")
    return _result(
        overtime_hours=_hours(worked),
        leave_factor=OVERTIME_LEAVE_FACTOR,
        compensatory_leave_hours=_hours(worked * OVERTIME_LEAVE_FACTOR),
    )


def cumulative_work_premiums(
    monthly_salary: Any,
    worked_hours: Any,
    *,
    is_sunday: bool,
    is_public_holiday: bool,
    is_overtime: bool,
    is_adolescent: bool,
    overtime_premium_rate: Any = MINIMUM_OVERTIME_PREMIUM_RATE,
) -> dict[str, Decimal]:
    """Calculate explicitly selected, cumulative work-time premiums.

    The caller must classify all four facts.  The returned ``total_premium`` is
    additional pay only; it does not repeat base pay already present in salary.
    """

    sunday = _flag(is_sunday, "is_sunday")
    holiday = _flag(is_public_holiday, "is_public_holiday")
    overtime = _flag(is_overtime, "is_overtime")
    adolescent = _flag(is_adolescent, "is_adolescent")
    monthly = _nonnegative(monthly_salary, "monthly_salary")
    worked = _nonnegative(worked_hours, "worked_hours")
    overtime_rate = _nonnegative(overtime_premium_rate, "overtime_premium_rate")
    if overtime and overtime_rate < MINIMUM_OVERTIME_PREMIUM_RATE:
        raise ValueError(
            "overtime_premium_rate cannot be below the statutory 40 percent"
        )

    rate = _hours(monthly / STANDARD_MONTHLY_HOURS)
    reference_base = _money(rate * worked)
    sunday_rate = (
        ADOLESCENT_SUNDAY_PREMIUM_RATE if adolescent else SUNDAY_PREMIUM_RATE
    ) if sunday else ZERO
    holiday_rate = HOLIDAY_PREMIUM_RATE if holiday else ZERO
    applied_overtime_rate = overtime_rate if overtime else ZERO
    sunday_amount = _money(reference_base * sunday_rate)
    holiday_amount = _money(reference_base * holiday_rate)
    overtime_amount = _money(reference_base * applied_overtime_rate)
    return _result(
        worked_hours=_hours(worked),
        hourly_rate=rate,
        reference_base=reference_base,
        sunday_rate=sunday_rate,
        sunday_premium=sunday_amount,
        holiday_rate=holiday_rate,
        holiday_premium=holiday_amount,
        overtime_rate=applied_overtime_rate,
        overtime_premium=overtime_amount,
        cumulative_rate=sunday_rate + holiday_rate + applied_overtime_rate,
        total_premium=sunday_amount + holiday_amount + overtime_amount,
    )


def severance_months(completed_service_years: Any) -> dict[str, Decimal]:
    """Return statutory severance months for completed years of service."""

    years = _whole_nonnegative(completed_service_years, "completed_service_years")
    if years >= Decimal("30"):
        months = Decimal("12")
    elif years >= Decimal("25"):
        months = Decimal("9")
    elif years >= Decimal("20"):
        months = Decimal("6")
    elif years >= Decimal("15"):
        months = Decimal("3")
    elif years >= Decimal("10"):
        months = Decimal("2")
    elif years >= Decimal("5"):
        months = Decimal("1")
    else:
        months = ZERO
    return _result(completed_service_years=years, severance_months=months)


def severance_amount(
    completed_service_years: Any,
    eligible_monthly_average: Any,
    *,
    reference_period_months: Any,
    reference_validated: bool,
) -> dict[str, Decimal]:
    """Apply severance months to a caller-validated 12-month eligible average."""

    _confirmed(reference_validated, "reference_validated")
    reference_months = _whole_nonnegative(
        reference_period_months, "reference_period_months"
    )
    if reference_months != Decimal("12"):
        raise ValueError("severance requires a validated 12-month reference")
    average = _nonnegative(eligible_monthly_average, "eligible_monthly_average")
    entitlement = severance_months(completed_service_years)
    months = entitlement["severance_months"]
    return _result(
        completed_service_years=entitlement["completed_service_years"],
        reference_period_months=reference_months,
        eligible_monthly_average=_money(average),
        severance_months=months,
        severance_amount=_money(average * months),
    )


def annual_leave_entitlement(
    annual_entitlement_days: Any,
    daily_hours: Any,
    completed_months: Any,
) -> dict[str, Decimal]:
    """Calculate annual hours and one-twelfth accrual for completed months.

    The caller supplies the applicable legal/contractual entitlement and work
    schedule.  The helper enforces only Luxembourg's general 26-day floor.
    """

    annual_days = _nonnegative(annual_entitlement_days, "annual_entitlement_days")
    if annual_days < STATUTORY_ANNUAL_LEAVE_DAYS:
        raise ValueError("annual_entitlement_days cannot be below 26")
    day_hours = _positive(daily_hours, "daily_hours")
    months = _whole_nonnegative(completed_months, "completed_months")
    if months > Decimal("12"):
        raise ValueError("completed_months cannot exceed 12 for annual accrual")
    annual_hours = annual_days * day_hours
    return _result(
        annual_entitlement_days=_hours(annual_days),
        daily_hours=_hours(day_hours),
        annual_entitlement_hours=_hours(annual_hours),
        completed_months=months,
        accrued_days=_hours(annual_days * months / Decimal("12")),
        accrued_hours=_hours(annual_hours * months / Decimal("12")),
    )


def annual_leave_pay(
    reference_monthly_average: Any,
    leave_hours: Any,
    *,
    reference_period_months: Any,
    reference_validated: bool,
) -> dict[str, Decimal]:
    """Calculate leave pay from a caller-validated 3- or 12-month average.

    The caller is responsible for including habitual overtime/accessories and
    excluding non-periodic items as required by the employee's facts.
    """

    _confirmed(reference_validated, "reference_validated")
    average = _nonnegative(reference_monthly_average, "reference_monthly_average")
    paid_hours = _nonnegative(leave_hours, "leave_hours")
    reference_months = _whole_nonnegative(
        reference_period_months, "reference_period_months"
    )
    if reference_months not in (Decimal("3"), Decimal("12")):
        raise ValueError("reference_period_months must be 3 or 12")
    rate = _hours(average / STANDARD_MONTHLY_HOURS)
    return _result(
        reference_monthly_average=_money(average),
        reference_period_months=reference_months,
        leave_hours=_hours(paid_hours),
        hourly_leave_rate=rate,
        leave_pay=_money(rate * paid_hours),
    )


def meal_voucher_exemption(
    face_value: Any,
    employee_contribution: Any,
    actually_worked_days: Any,
    *,
    eligibility_confirmed: bool,
) -> dict[str, Decimal]:
    """Calculate the exempt employer share for one voucher per worked day."""

    _confirmed(eligibility_confirmed, "eligibility_confirmed")
    face = _positive(face_value, "face_value")
    employee = _nonnegative(employee_contribution, "employee_contribution")
    days = _whole_nonnegative(actually_worked_days, "actually_worked_days")
    if face > MEAL_VOUCHER_FACE_MAXIMUM:
        raise ValueError("face_value exceeds the EUR 15 meal-voucher maximum")
    if employee < MEAL_VOUCHER_EMPLOYEE_MINIMUM:
        raise ValueError("employee_contribution is below EUR 2.80")
    if employee > face:
        raise ValueError("employee_contribution cannot exceed face_value")
    employer = face - employee
    exempt = min(employer, MEAL_VOUCHER_EMPLOYER_EXEMPTION)
    return _result(
        actually_worked_days=days,
        face_value_per_day=_money(face),
        employee_contribution_per_day=_money(employee),
        employer_contribution_per_day=_money(employer),
        exempt_employer_amount_per_day=_money(exempt),
        total_face_value=_money(face * days),
        total_employee_contribution=_money(employee * days),
        total_employer_contribution=_money(employer * days),
        total_exempt_employer_amount=_money(exempt * days),
        total_nonexempt_employer_amount=_money((employer - exempt) * days),
    )


def mde_reimbursement_estimate(
    gross_salary: Any,
    employer_health: Any,
    employer_pension: Any,
    employer_accident: Any,
    validated_absence_hours: Any,
    total_work_hours: Any,
    *,
    reimbursement_kind: str,
    absence_validated: bool,
) -> dict[str, Decimal]:
    """Estimate MDE reimbursement using the official A * nH / TH formula."""

    _confirmed(absence_validated, "absence_validated")
    gross = _nonnegative(gross_salary, "gross_salary")
    health = _nonnegative(employer_health, "employer_health")
    pension = _nonnegative(employer_pension, "employer_pension")
    accident = _nonnegative(employer_accident, "employer_accident")
    absent = _nonnegative(validated_absence_hours, "validated_absence_hours")
    total = _positive(total_work_hours, "total_work_hours")
    if absent > total:
        raise ValueError("validated_absence_hours cannot exceed total_work_hours")
    try:
        reimbursement_rate = {
            "standard_80": Decimal("0.80"),
            "full_100": Decimal("1.00"),
        }[reimbursement_kind]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            "reimbursement_kind must be 'standard_80' or 'full_100'"
        ) from exc
    base_a = gross + health + pension + accident
    absence_base = base_a * absent / total
    return _result(
        gross_salary=_money(gross),
        employer_health=_money(health),
        employer_pension=_money(pension),
        employer_accident=_money(accident),
        reimbursement_base_a=_money(base_a),
        validated_absence_hours=_hours(absent),
        total_work_hours=_hours(total),
        absence_ratio=_hours(absent / total),
        reimbursable_absence_base=_money(absence_base),
        reimbursement_rate=reimbursement_rate,
        reimbursement_estimate=_money(absence_base * reimbursement_rate),
    )


def paternity_state_reimbursement(
    monthly_base_salary: Any,
    leave_hours: Any,
    social_minimum_monthly_wage: Any,
    *,
    eligibility_confirmed: bool,
) -> dict[str, Decimal]:
    """Estimate the salary portion reimbursed by the State after hour 16.

    This full-time statutory helper does not infer entitlement, part-time
    proration, multiple-birth rights, employer contributions, or filing
    timeliness.  Those facts stay with the caller.  The base salary is capped at
    five times the supplied effective social minimum wage.
    """

    _confirmed(eligibility_confirmed, "eligibility_confirmed")
    monthly = _nonnegative(monthly_base_salary, "monthly_base_salary")
    claimed_hours = _nonnegative(leave_hours, "leave_hours")
    minimum_wage = _positive(
        social_minimum_monthly_wage, "social_minimum_monthly_wage"
    )
    monthly_cap = minimum_wage * STATE_SALARY_CAP_MULTIPLE
    capped_monthly = min(monthly, monthly_cap)
    state_hours = max(ZERO, claimed_hours - PATERNITY_EMPLOYER_HOURS)
    raw_hourly = capped_monthly / STANDARD_MONTHLY_HOURS
    return _result(
        leave_hours=_hours(claimed_hours),
        employer_borne_hours=_hours(min(claimed_hours, PATERNITY_EMPLOYER_HOURS)),
        state_reimbursable_hours=_hours(state_hours),
        monthly_base_salary=_money(monthly),
        monthly_salary_cap=_money(monthly_cap),
        capped_monthly_base_salary=_money(capped_monthly),
        capped_hourly_base_salary=_hours(raw_hourly),
        salary_reimbursement=_money(raw_hourly * state_hours),
    )


def half_rate_state_reimbursement(
    eligible_cost: Any,
    statutory_cap: Any,
    *,
    eligibility_confirmed: bool,
) -> dict[str, Decimal]:
    """Apply the common 50% carer/force-majeure reimbursement to a capped cost.

    The caller supplies an eligible salary-plus-employer-contribution cost and
    its matching statutory cap after applying the employee's hours, employer
    count, and effective SSM.  This helper deliberately does not infer them.
    """

    _confirmed(eligibility_confirmed, "eligibility_confirmed")
    cost = _nonnegative(eligible_cost, "eligible_cost")
    cap = _nonnegative(statutory_cap, "statutory_cap")
    capped_cost = min(cost, cap)
    rate = Decimal("0.50")
    return _result(
        eligible_cost=_money(cost),
        statutory_cap=_money(cap),
        capped_eligible_cost=_money(capped_cost),
        reimbursement_rate=rate,
        state_reimbursement=_money(capped_cost * rate),
    )


__all__ = [
    "PROVENANCE",
    "annual_leave_entitlement",
    "annual_leave_pay",
    "cumulative_work_premiums",
    "half_rate_state_reimbursement",
    "hourly_rate",
    "mde_reimbursement_estimate",
    "meal_voucher_exemption",
    "overtime_cash",
    "overtime_compensatory_leave",
    "paternity_state_reimbursement",
    "severance_amount",
    "severance_months",
]
