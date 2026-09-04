"""Deterministic review artifacts for Luxembourg payroll declarations.

This pure-Python module prepares review data.  It does **not** create, sign, or
submit an authority declaration.  In particular, the ECSP JSON is an internal
amount-control workpaper.  It is neither an annual salary certificate nor ACD
schema-valid XML.

Primary official references, retrieved 2026-09-04:

* ACD RTS filing, cadence, and electronic format documentation:
  https://impotsdirects.public.lu/fr/echanges_electroniques/Declaration_RTS.html
* ACD RTS corrections and negative reversal amounts:
  https://impotsdirects.public.lu/fr/echanges_electroniques/Declaration_RTS/FAQ.html
* ACD annual ECSP integrator documentation for tax year 2025:
  https://impotsdirects.public.lu/dam-assets/fr/echanges-electroniques/
  directive_cooperation/documentationintgrateur-ecsp-2025-v11.pdf
* ACD specimen salary certificate (Model 160) for tax year 2025:
  https://impotsdirects.public.lu/dam-assets/fr/formulaires/
  fiches_d_impot/2025/160f-2025.pdf
* Guichet annual salary/pension certificate filing guidance:
  https://guichet.public.lu/fr/entreprises/fiscalite/impots-benefices/
  imposition-salaires/fiche-retenue-impot/extrait-compte-salaire-pension.html

Only the authority publications are authoritative.  The pinned ECSP reference
does not justify claiming compatibility with a later tax year's XSD.
"""

from __future__ import annotations

import calendar
import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Iterable


RTS_SOURCE_URL = (
    "https://impotsdirects.public.lu/fr/echanges_electroniques/"
    "Declaration_RTS.html"
)
RTS_CORRECTIONS_SOURCE_URL = (
    "https://impotsdirects.public.lu/fr/echanges_electroniques/"
    "Declaration_RTS/FAQ.html"
)
RTS_BALANCE_SOURCE_URL = (
    "https://impotsdirects.public.lu/dam-assets/fr/archive/newsletter/2009/"
    "nl_210109/RGD_du_27_d__cembre_1974_concernant_la_proc__dure_de_la_"
    "retenue_d__imp__t_sur_les_salaires_et_les_pensions.pdf"
)
ECSP_SOURCE_URL = (
    "https://impotsdirects.public.lu/dam-assets/fr/echanges-electroniques/"
    "directive_cooperation/documentationintgrateur-ecsp-2025-v11.pdf"
)
ECSP_FILING_SOURCE_URL = (
    "https://guichet.public.lu/fr/entreprises/fiscalite/impots-benefices/"
    "imposition-salaires/fiche-retenue-impot/"
    "extrait-compte-salaire-pension.html"
)
ECSP_CORRECTIONS_SOURCE_URL = (
    "https://impotsdirects.public.lu/fr/echanges_electroniques/"
    "directive_cooperation/FAQ.html"
)
ECSP_MODEL_160_SOURCE_URL = (
    "https://impotsdirects.public.lu/dam-assets/fr/formulaires/"
    "fiches_d_impot/2025/160f-2025.pdf"
)
DECLARATION_SOURCES_RETRIEVED_ON = "2026-09-04"
ECSP_REFERENCE_TAX_YEAR = 2025

NOT_AUTHORITY_SUBMISSION = "NOT AN AUTHORITY SUBMISSION"
RTS_REVIEW_KIND = "EISLEDGER_LU_RTS_REVIEW"
ECSP_CONTROL_WORKPAPER_KIND = "EISLEDGER_LU_ECSP_CONTROL_WORKPAPER"

_CENT = Decimal("0.01")
_MAX_AUTHORITY_AMOUNT = Decimal("99999999.99")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


class DeclarationValidationError(ValueError):
    """Raised when declaration preparation would require inventing a fact."""


def _required_text(value: object, field: str, *, maximum: int = 128) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise DeclarationValidationError(
            f"{field} must be a non-empty string without surrounding whitespace"
        )
    if len(value) > maximum:
        raise DeclarationValidationError(
            f"{field} cannot exceed {maximum} characters"
        )
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise DeclarationValidationError(f"{field} cannot contain control characters")
    return value


def _currency(value: object) -> str:
    if not isinstance(value, str) or _CURRENCY_RE.fullmatch(value) is None:
        raise DeclarationValidationError(
            "currency must be a 3-letter uppercase ISO-style code"
        )
    return value


def _country(value: object) -> str:
    if not isinstance(value, str) or _COUNTRY_RE.fullmatch(value) is None:
        raise DeclarationValidationError(
            "residence_country must be a 2-letter uppercase country code"
        )
    return value


def _year_month(year: object, month: object) -> tuple[int, int]:
    if type(year) is not int or year < 2009:
        raise DeclarationValidationError("year must be an integer from 2009 onward")
    if type(month) is not int or not 1 <= month <= 12:
        raise DeclarationValidationError("month must be an integer from 1 to 12")
    return year, month


def _money(value: object, field: str) -> Decimal:
    """Validate exact cents without silently rounding signed adjustments."""

    if not isinstance(value, Decimal):
        raise DeclarationValidationError(f"{field} must be a Decimal amount")
    if not value.is_finite():
        raise DeclarationValidationError(f"{field} must be finite")
    if abs(value) > _MAX_AUTHORITY_AMOUNT:
        raise DeclarationValidationError(f"{field} exceeds the supported amount range")
    try:
        quantized = value.quantize(_CENT)
    except InvalidOperation as exc:
        raise DeclarationValidationError(
            f"{field} cannot be represented as exact cents"
        ) from exc
    if value != quantized:
        raise DeclarationValidationError(f"{field} cannot contain fractions of a cent")
    return Decimal("0.00") if quantized == 0 else quantized


def _amount_text(value: Decimal) -> str:
    return format(value, ".2f")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


@dataclass(frozen=True, slots=True)
class RtsRecord:
    """One immutable payroll contribution to a monthly RTS review.

    ``tax_withheld`` and ``tax_credits`` are separate so the review preserves
    both Model 950 inputs.  The cadence and balance use withholding after the
    employer-bonified credits.  Both inputs accept signed exact-cent
    adjustments, as required for correction reversals.
    """

    employer_identifier: str
    year: int
    month: int
    currency: str
    source_record_id: str
    tax_withheld: Decimal
    tax_credits: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class RtsMonthlyAggregate:
    employer_identifier: str
    year: int
    month: int
    currency: str
    tax_withheld: Decimal
    tax_credits: Decimal
    net_payable_or_credit: Decimal
    cadence: str
    authority_period: str
    authority_period_start: date
    authority_period_end: date
    statutory_due_date: date
    nil_return: bool
    source_record_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RtsReviewArtifact:
    monthly: tuple[RtsMonthlyAggregate, ...]
    csv_bytes: bytes
    sha256: str


def _rts_record_values(record: RtsRecord) -> tuple[object, ...]:
    if not isinstance(record, RtsRecord):
        raise DeclarationValidationError("records must contain RtsRecord instances")
    employer = _required_text(
        record.employer_identifier, "employer_identifier", maximum=64
    )
    year, month = _year_month(record.year, record.month)
    currency = _currency(record.currency)
    source_id = _required_text(record.source_record_id, "source_record_id")
    withheld = _money(record.tax_withheld, "tax_withheld")
    credits = _money(record.tax_credits, "tax_credits")
    return employer, year, month, currency, source_id, withheld, credits


def _cadence_and_period(
    year: int, month: int, net_withholding: Decimal
) -> tuple[str, str, date, date]:
    if net_withholding >= Decimal("750"):
        cadence = "monthly"
        period = f"{year:04d}-{month:02d}"
        start = date(year, month, 1)
        end = date(year, month, calendar.monthrange(year, month)[1])
    elif net_withholding >= Decimal("75"):
        cadence = "quarterly"
        quarter = ((month - 1) // 3) + 1
        first_month = ((quarter - 1) * 3) + 1
        last_month = first_month + 2
        period = f"{year:04d}-Q{quarter}"
        start = date(year, first_month, 1)
        end = date(year, last_month, calendar.monthrange(year, last_month)[1])
    else:
        cadence = "annual"
        period = f"{year:04d}"
        start = date(year, 1, 1)
        end = date(year, 12, 31)
    return cadence, period, start, end


def _due_date(period_end: date) -> date:
    if period_end.month == 12:
        return date(period_end.year + 1, 1, 10)
    return date(period_end.year, period_end.month + 1, 10)


def aggregate_monthly_rts(
    records: Iterable[RtsRecord],
) -> tuple[RtsMonthlyAggregate, ...]:
    """Aggregate records for one employer/currency into immutable month rows."""

    try:
        values = [_rts_record_values(record) for record in records]
    except TypeError as exc:
        raise DeclarationValidationError("records must be an iterable") from exc
    if not values:
        raise DeclarationValidationError("at least one RTS record is required")

    employers = {value[0] for value in values}
    currencies = {value[3] for value in values}
    if len(employers) != 1:
        raise DeclarationValidationError(
            "an RTS review cannot mix employer identifiers"
        )
    if len(currencies) != 1:
        raise DeclarationValidationError("an RTS review cannot mix currencies")

    source_ids = [value[4] for value in values]
    if len(set(source_ids)) != len(source_ids):
        raise DeclarationValidationError("RTS source_record_id values must be unique")

    grouped: dict[tuple[int, int], list[tuple[object, ...]]] = {}
    for value in values:
        grouped.setdefault((value[1], value[2]), []).append(value)

    monthly: list[RtsMonthlyAggregate] = []
    employer = next(iter(employers))
    currency = next(iter(currencies))
    for (year, month), group in sorted(grouped.items()):
        withheld = sum((value[5] for value in group), Decimal("0.00"))
        credits = sum((value[6] for value in group), Decimal("0.00"))
        withheld = _money(withheld, "aggregated tax_withheld")
        credits = _money(credits, "aggregated tax_credits")
        net = _money(withheld - credits, "net_payable_or_credit")
        cadence, period, period_start, period_end = _cadence_and_period(
            year, month, net
        )
        monthly.append(
            RtsMonthlyAggregate(
                employer_identifier=employer,
                year=year,
                month=month,
                currency=currency,
                tax_withheld=withheld,
                tax_credits=credits,
                net_payable_or_credit=net,
                cadence=cadence,
                authority_period=period,
                authority_period_start=period_start,
                authority_period_end=period_end,
                statutory_due_date=_due_date(period_end),
                nil_return=withheld == 0 and credits == 0,
                source_record_ids=tuple(sorted(value[4] for value in group)),
            )
        )
    return tuple(monthly)


def rts_review_csv_bytes(
    monthly: Iterable[RtsMonthlyAggregate],
) -> bytes:
    """Return a canonical UTF-8 CSV review artifact, never an authority file."""

    rows = list(monthly)
    if not rows or any(not isinstance(row, RtsMonthlyAggregate) for row in rows):
        raise DeclarationValidationError(
            "monthly must contain at least one RtsMonthlyAggregate"
        )
    rows.sort(key=lambda row: (row.year, row.month, row.employer_identifier))
    keys = [(row.employer_identifier, row.year, row.month) for row in rows]
    if len(set(keys)) != len(keys):
        raise DeclarationValidationError("monthly RTS aggregate keys must be unique")

    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        (
            "artifact_kind",
            "artifact_status",
            "employer_identifier",
            "tax_year",
            "source_month",
            "currency",
            "tax_withheld",
            "tax_credits",
            "net_payable_or_credit",
            "balance_direction",
            "cadence",
            "authority_period",
            "authority_period_start",
            "authority_period_end",
            "statutory_due_date",
            "nil_return",
            "source_record_ids_json",
            "official_source_url",
            "official_balance_source_url",
            "official_corrections_source_url",
            "source_retrieved_on",
        )
    )
    for row in rows:
        if row.net_payable_or_credit > 0:
            direction = "payable_to_authority"
        elif row.net_payable_or_credit < 0:
            direction = "credit_to_employer"
        else:
            direction = "zero"
        writer.writerow(
            (
                RTS_REVIEW_KIND,
                NOT_AUTHORITY_SUBMISSION,
                row.employer_identifier,
                str(row.year),
                f"{row.month:02d}",
                row.currency,
                _amount_text(row.tax_withheld),
                _amount_text(row.tax_credits),
                _amount_text(row.net_payable_or_credit),
                direction,
                row.cadence,
                row.authority_period,
                row.authority_period_start.isoformat(),
                row.authority_period_end.isoformat(),
                row.statutory_due_date.isoformat(),
                "true" if row.nil_return else "false",
                json.dumps(
                    row.source_record_ids,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                RTS_SOURCE_URL,
                RTS_BALANCE_SOURCE_URL,
                RTS_CORRECTIONS_SOURCE_URL,
                DECLARATION_SOURCES_RETRIEVED_ON,
            )
        )
    return stream.getvalue().encode("utf-8")


def build_rts_review(records: Iterable[RtsRecord]) -> RtsReviewArtifact:
    monthly = aggregate_monthly_rts(records)
    artifact = rts_review_csv_bytes(monthly)
    return RtsReviewArtifact(
        monthly=monthly,
        csv_bytes=artifact,
        sha256=_sha256(artifact),
    )


@dataclass(frozen=True, slots=True)
class EcspControlRecord:
    """Immutable payslip facts for an ECSP amount-control workpaper.

    All monetary values are signed ledger movements.  A full reversal therefore
    uses the opposite signs instead of editing the original event.  The input
    deliberately does not accept a generic ``tax_withheld`` or generic employee
    social-contribution total: those names previously allowed net tax and the
    non-reportable dependency contribution to be mistaken for ECSP facts.

    ``tax_withheld_before_credits`` corresponds to ``ImpotRetenu``.  The four
    employer-bonified credits remain separate.  ``CSTO`` is the employee share
    of total Luxembourg/foreign social contributions *excluding* dependency;
    ``CSND`` is the subset attributable to the tax-exempt overtime remuneration.
    The deductible control amount is derived as CSTO minus CSND.  Other special
    non-deductible contribution categories (CPPA/CIMP/CLOC/CJSA) are outside
    this bounded record and must be treated as a missing fact upstream.

    AMVP is retained only as an audit fact.  It is an upstream taxable-income
    deduction, not a tax credit, and the pinned 2025 ECSP schema has no AMVP
    field.  This service does not infer a later tax year's authority mapping.
    """

    employer_identifier: str
    employee_identifier: str
    employee_family_name: str
    employee_given_names: str
    tax_year: int
    month: int
    residence_country: str
    currency: str
    original_identifier: str
    gross_remuneration: Decimal
    tax_withheld_before_credits: Decimal
    social_contributions_total_excluding_dependency: Decimal
    social_contributions_nondeductible_overtime: Decimal = Decimal("0")
    credit_cis: Decimal = Decimal("0")
    credit_cim: Decimal = Decimal("0")
    credit_ci_co2: Decimal = Decimal("0")
    credit_cissm: Decimal = Decimal("0")
    amvp_tax_base_deduction: Decimal = Decimal("0")
    correction_identifier: str | None = None
    annulment_identifier: str | None = None


@dataclass(frozen=True, slots=True)
class EcspSourceEvent:
    period: str
    residence_country: str
    original_identifier: str
    correction_identifier: str | None
    annulment_identifier: str | None
    gross_remuneration: Decimal
    tax_withheld_before_credits: Decimal
    credit_cis: Decimal
    credit_cim: Decimal
    credit_ci_co2: Decimal
    credit_cissm: Decimal
    social_contributions_total_excluding_dependency: Decimal
    social_contributions_nondeductible_overtime: Decimal
    social_contributions_deductible: Decimal
    amvp_tax_base_deduction: Decimal

    @property
    def tax_credits_total(self) -> Decimal:
        return (
            self.credit_cis
            + self.credit_cim
            + self.credit_ci_co2
            + self.credit_cissm
        )


@dataclass(frozen=True, slots=True)
class EcspResidenceSegment:
    sequence: int
    residence_country: str
    period_start: str
    period_end: str
    periods: tuple[str, ...]
    gross_remuneration: Decimal
    tax_withheld_before_credits: Decimal
    credit_cis: Decimal
    credit_cim: Decimal
    credit_ci_co2: Decimal
    credit_cissm: Decimal
    social_contributions_total_excluding_dependency: Decimal
    social_contributions_nondeductible_overtime: Decimal
    social_contributions_deductible: Decimal
    amvp_tax_base_deduction: Decimal
    source_events: tuple[EcspSourceEvent, ...]

    @property
    def tax_credits_total(self) -> Decimal:
        return (
            self.credit_cis
            + self.credit_cim
            + self.credit_ci_co2
            + self.credit_cissm
        )


@dataclass(frozen=True, slots=True)
class EcspControlWorkpaperArtifact:
    employer_identifier: str
    employee_identifier: str
    employee_family_name: str
    employee_given_names: str
    tax_year: int
    currency: str
    residence_segments: tuple[EcspResidenceSegment, ...]
    json_bytes: bytes
    sha256: str


@dataclass(frozen=True, slots=True)
class _ValidatedEcspEvent:
    employer_identifier: str
    employee_identifier: str
    employee_family_name: str
    employee_given_names: str
    tax_year: int
    month: int
    residence_country: str
    currency: str
    original_identifier: str
    correction_identifier: str | None
    annulment_identifier: str | None
    gross_remuneration: Decimal
    tax_withheld_before_credits: Decimal
    credit_cis: Decimal
    credit_cim: Decimal
    credit_ci_co2: Decimal
    credit_cissm: Decimal
    social_contributions_total_excluding_dependency: Decimal
    social_contributions_nondeductible_overtime: Decimal
    social_contributions_deductible: Decimal
    amvp_tax_base_deduction: Decimal

    @property
    def effective_identifier(self) -> str:
        return (
            self.annulment_identifier
            or self.correction_identifier
            or self.original_identifier
        )


def _optional_identifier(value: object, field: str) -> str | None:
    if value is None:
        return None
    return _required_text(value, field)


def _social_controls(
    total: object, nondeductible_overtime: object
) -> tuple[Decimal, Decimal, Decimal]:
    csto = _money(
        total, "social_contributions_total_excluding_dependency"
    )
    csnd = _money(
        nondeductible_overtime,
        "social_contributions_nondeductible_overtime",
    )
    if csto and csnd and (csto < 0) != (csnd < 0):
        raise DeclarationValidationError(
            "social_contributions_nondeductible_overtime must have the same "
            "sign as social_contributions_total_excluding_dependency"
        )
    if abs(csnd) > abs(csto):
        raise DeclarationValidationError(
            "social_contributions_nondeductible_overtime cannot exceed "
            "social_contributions_total_excluding_dependency"
        )
    deductible = _money(
        csto - csnd, "social_contributions_deductible"
    )
    return csto, csnd, deductible


def _ecsp_event(record: EcspControlRecord) -> _ValidatedEcspEvent:
    if not isinstance(record, EcspControlRecord):
        raise DeclarationValidationError(
            "records must contain EcspControlRecord instances"
        )
    employer = _required_text(
        record.employer_identifier, "employer_identifier", maximum=64
    )
    employee = _required_text(
        record.employee_identifier, "employee_identifier", maximum=64
    )
    family_name = _required_text(
        record.employee_family_name, "employee_family_name", maximum=80
    )
    given_names = _required_text(
        record.employee_given_names, "employee_given_names", maximum=80
    )
    year, month = _year_month(record.tax_year, record.month)
    country = _country(record.residence_country)
    currency = _currency(record.currency)
    original = _required_text(record.original_identifier, "original_identifier")
    correction = _optional_identifier(
        record.correction_identifier, "correction_identifier"
    )
    annulment = _optional_identifier(
        record.annulment_identifier, "annulment_identifier"
    )
    identifiers = [item for item in (original, correction, annulment) if item]
    if len(set(identifiers)) != len(identifiers):
        raise DeclarationValidationError(
            "original, correction, and annulment identifiers must be distinct"
        )
    csto, csnd, deductible = _social_controls(
        record.social_contributions_total_excluding_dependency,
        record.social_contributions_nondeductible_overtime,
    )
    return _ValidatedEcspEvent(
        employer_identifier=employer,
        employee_identifier=employee,
        employee_family_name=family_name,
        employee_given_names=given_names,
        tax_year=year,
        month=month,
        residence_country=country,
        currency=currency,
        original_identifier=original,
        correction_identifier=correction,
        annulment_identifier=annulment,
        gross_remuneration=_money(record.gross_remuneration, "gross_remuneration"),
        tax_withheld_before_credits=_money(
            record.tax_withheld_before_credits,
            "tax_withheld_before_credits",
        ),
        credit_cis=_money(record.credit_cis, "credit_cis"),
        credit_cim=_money(record.credit_cim, "credit_cim"),
        credit_ci_co2=_money(record.credit_ci_co2, "credit_ci_co2"),
        credit_cissm=_money(record.credit_cissm, "credit_cissm"),
        social_contributions_total_excluding_dependency=csto,
        social_contributions_nondeductible_overtime=csnd,
        social_contributions_deductible=deductible,
        amvp_tax_base_deduction=_money(
            record.amvp_tax_base_deduction,
            "amvp_tax_base_deduction",
        ),
    )


def _source_event(event: _ValidatedEcspEvent) -> EcspSourceEvent:
    return EcspSourceEvent(
        period=f"{event.tax_year:04d}-{event.month:02d}",
        residence_country=event.residence_country,
        original_identifier=event.original_identifier,
        correction_identifier=event.correction_identifier,
        annulment_identifier=event.annulment_identifier,
        gross_remuneration=event.gross_remuneration,
        tax_withheld_before_credits=event.tax_withheld_before_credits,
        credit_cis=event.credit_cis,
        credit_cim=event.credit_cim,
        credit_ci_co2=event.credit_ci_co2,
        credit_cissm=event.credit_cissm,
        social_contributions_total_excluding_dependency=(
            event.social_contributions_total_excluding_dependency
        ),
        social_contributions_nondeductible_overtime=(
            event.social_contributions_nondeductible_overtime
        ),
        social_contributions_deductible=event.social_contributions_deductible,
        amvp_tax_base_deduction=event.amvp_tax_base_deduction,
    )


def _sum_event_amounts(
    events: list[EcspSourceEvent], attribute: str, field: str
) -> Decimal:
    return _money(
        sum((getattr(event, attribute) for event in events), Decimal("0.00")),
        field,
    )


def _finish_segment(
    sequence: int, events: list[EcspSourceEvent]
) -> EcspResidenceSegment:
    csto = _sum_event_amounts(
        events,
        "social_contributions_total_excluding_dependency",
        "segment social_contributions_total_excluding_dependency",
    )
    csnd = _sum_event_amounts(
        events,
        "social_contributions_nondeductible_overtime",
        "segment social_contributions_nondeductible_overtime",
    )
    deductible = _money(
        csto - csnd, "segment social_contributions_deductible"
    )
    return EcspResidenceSegment(
        sequence=sequence,
        residence_country=events[0].residence_country,
        period_start=events[0].period,
        period_end=events[-1].period,
        periods=tuple(dict.fromkeys(event.period for event in events)),
        gross_remuneration=_sum_event_amounts(
            events, "gross_remuneration", "segment gross_remuneration"
        ),
        tax_withheld_before_credits=_sum_event_amounts(
            events,
            "tax_withheld_before_credits",
            "segment tax_withheld_before_credits",
        ),
        credit_cis=_sum_event_amounts(
            events, "credit_cis", "segment credit_cis"
        ),
        credit_cim=_sum_event_amounts(
            events, "credit_cim", "segment credit_cim"
        ),
        credit_ci_co2=_sum_event_amounts(
            events, "credit_ci_co2", "segment credit_ci_co2"
        ),
        credit_cissm=_sum_event_amounts(
            events, "credit_cissm", "segment credit_cissm"
        ),
        social_contributions_total_excluding_dependency=csto,
        social_contributions_nondeductible_overtime=csnd,
        social_contributions_deductible=deductible,
        amvp_tax_base_deduction=_sum_event_amounts(
            events,
            "amvp_tax_base_deduction",
            "segment amvp_tax_base_deduction",
        ),
        source_events=tuple(events),
    )


def _ecsp_payload(
    *,
    employer: str,
    employee: str,
    family_name: str,
    given_names: str,
    tax_year: int,
    currency: str,
    segments: tuple[EcspResidenceSegment, ...],
) -> dict[str, object]:
    def amount_controls(
        item: EcspResidenceSegment | EcspSourceEvent,
    ) -> dict[str, object]:
        return {
            "gross_remuneration_control_total": _amount_text(
                item.gross_remuneration
            ),
            "tax_withheld_before_credits": _amount_text(
                item.tax_withheld_before_credits
            ),
            "tax_credits": {
                "CIS": _amount_text(item.credit_cis),
                "CIM": _amount_text(item.credit_cim),
                "CICO2": _amount_text(item.credit_ci_co2),
                "CISSM": _amount_text(item.credit_cissm),
                "total": _amount_text(item.tax_credits_total),
            },
            "social_contributions": {
                "csto_total_excluding_dependency": _amount_text(
                    item.social_contributions_total_excluding_dependency
                ),
                "csnd_overtime_nondeductible": _amount_text(
                    item.social_contributions_nondeductible_overtime
                ),
                "deductible_after_csnd": _amount_text(
                    item.social_contributions_deductible
                ),
                "dependency_contribution_included": False,
            },
            "audit_only": {
                "amvp_tax_base_deduction": _amount_text(
                    item.amvp_tax_base_deduction
                ),
                "included_in_tax_credits": False,
                "ecsp_2025_authority_field": None,
            },
        }

    return {
        "artifact_kind": ECSP_CONTROL_WORKPAPER_KIND,
        "artifact_status": NOT_AUTHORITY_SUBMISSION,
        "authority_submission": False,
        "annual_salary_certificate": False,
        "schema_valid_authority_xml": False,
        "schema_note": (
            "Internal deterministic amount-control workpaper only. It omits "
            "authority-required gross-remuneration natures, exemption and special "
            "deduction codes, tax-class/rate periods, CNS periods, taxing-right and "
            "workday allocations, annual population completeness, and schema/registry "
            "validation. Build and validate a separate filing against the ACD XSD for "
            "the applicable tax year."
        ),
        "amount_semantics": {
            "tax_withheld_before_credits": "ACD ImpotRetenu control amount",
            "tax_credits": "CIS, CIM, CICO2 and CISSM remain separate",
            "csto": (
                "employee social contributions excluding dependency; includes the "
                "CSND subset"
            ),
            "csnd": (
                "employee social contribution on exempt overtime remuneration; "
                "a subset of CSTO"
            ),
            "deductible_social": "CSTO minus CSND in this bounded workpaper",
            "amvp": (
                "audit-only upstream tax-base deduction; not a credit and not mapped "
                "to the pinned 2025 ECSP schema"
            ),
        },
        "correction_note": (
            "Authority corrections and annulments additionally require the active "
            "RefMessageID, RefExtraitID, DebiteurID, and AnneeRevenu references."
        ),
        "provenance": {
            "ecsp_reference_tax_year": ECSP_REFERENCE_TAX_YEAR,
            "ecsp_source_url": ECSP_SOURCE_URL,
            "model_160_source_url": ECSP_MODEL_160_SOURCE_URL,
            "corrections_source_url": ECSP_CORRECTIONS_SOURCE_URL,
            "filing_source_url": ECSP_FILING_SOURCE_URL,
            "retrieved_on": DECLARATION_SOURCES_RETRIEVED_ON,
        },
        "employer_identifier": employer,
        "employee": {
            "identifier": employee,
            "family_name": family_name,
            "given_names": given_names,
        },
        "tax_year": tax_year,
        "currency": currency,
        "residence_segments": [
            {
                "sequence": segment.sequence,
                "residence_country": segment.residence_country,
                "period_start": segment.period_start,
                "period_end": segment.period_end,
                "periods": list(segment.periods),
                **amount_controls(segment),
                "source_events": [
                    {
                        "period": event.period,
                        "residence_country": event.residence_country,
                        "original_identifier": event.original_identifier,
                        "correction_identifier": event.correction_identifier,
                        "annulment_identifier": event.annulment_identifier,
                        **amount_controls(event),
                    }
                    for event in segment.source_events
                ],
            }
            for segment in segments
        ],
    }


def build_ecsp_control_workpaper(
    records: Iterable[EcspControlRecord],
) -> EcspControlWorkpaperArtifact:
    """Build one employee/year amount-control workpaper, split per country.

    Country grouping retains residence history for review.  It is not proof of
    the ACD taxing-right classification or of a complete annual population.
    """

    try:
        events = [_ecsp_event(record) for record in records]
    except TypeError as exc:
        raise DeclarationValidationError("records must be an iterable") from exc
    if not events:
        raise DeclarationValidationError("at least one ECSP control record is required")

    singular_fields = {
        "employer_identifier": {event.employer_identifier for event in events},
        "employee_identifier": {event.employee_identifier for event in events},
        "employee_family_name": {event.employee_family_name for event in events},
        "employee_given_names": {event.employee_given_names for event in events},
        "tax_year": {event.tax_year for event in events},
        "currency": {event.currency for event in events},
    }
    for field, values in singular_fields.items():
        if len(values) != 1:
            raise DeclarationValidationError(
                f"an ECSP control workpaper cannot mix {field} values"
            )

    event_ids = [event.effective_identifier for event in events]
    if len(set(event_ids)) != len(event_ids):
        raise DeclarationValidationError(
            "original/correction/annulment event identifiers must be unique"
        )

    events.sort(
        key=lambda event: (
            event.tax_year,
            event.month,
            event.effective_identifier,
            event.original_identifier,
            event.correction_identifier or "",
            event.annulment_identifier or "",
        )
    )
    events_by_country: dict[str, list[EcspSourceEvent]] = {}
    for event in events:
        source_event = _source_event(event)
        events_by_country.setdefault(source_event.residence_country, []).append(
            source_event
        )
    ordered_country_groups = sorted(
        events_by_country.values(),
        key=lambda group: (group[0].period, group[0].residence_country),
    )
    segments = [
        _finish_segment(sequence, group)
        for sequence, group in enumerate(ordered_country_groups, start=1)
    ]
    frozen_segments = tuple(segments)

    employer = next(iter(singular_fields["employer_identifier"]))
    employee = next(iter(singular_fields["employee_identifier"]))
    family_name = next(iter(singular_fields["employee_family_name"]))
    given_names = next(iter(singular_fields["employee_given_names"]))
    tax_year = next(iter(singular_fields["tax_year"]))
    currency = next(iter(singular_fields["currency"]))
    payload = _ecsp_payload(
        employer=employer,
        employee=employee,
        family_name=family_name,
        given_names=given_names,
        tax_year=tax_year,
        currency=currency,
        segments=frozen_segments,
    )
    json_bytes = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return EcspControlWorkpaperArtifact(
        employer_identifier=employer,
        employee_identifier=employee,
        employee_family_name=family_name,
        employee_given_names=given_names,
        tax_year=tax_year,
        currency=currency,
        residence_segments=frozen_segments,
        json_bytes=json_bytes,
        sha256=_sha256(json_bytes),
    )


__all__ = [
    "DECLARATION_SOURCES_RETRIEVED_ON",
    "ECSP_CONTROL_WORKPAPER_KIND",
    "ECSP_FILING_SOURCE_URL",
    "ECSP_CORRECTIONS_SOURCE_URL",
    "ECSP_MODEL_160_SOURCE_URL",
    "ECSP_REFERENCE_TAX_YEAR",
    "ECSP_SOURCE_URL",
    "NOT_AUTHORITY_SUBMISSION",
    "RTS_CORRECTIONS_SOURCE_URL",
    "RTS_BALANCE_SOURCE_URL",
    "RTS_REVIEW_KIND",
    "RTS_SOURCE_URL",
    "DeclarationValidationError",
    "EcspControlRecord",
    "EcspControlWorkpaperArtifact",
    "EcspResidenceSegment",
    "EcspSourceEvent",
    "RtsMonthlyAggregate",
    "RtsRecord",
    "RtsReviewArtifact",
    "aggregate_monthly_rts",
    "build_ecsp_control_workpaper",
    "build_rts_review",
    "rts_review_csv_bytes",
]
