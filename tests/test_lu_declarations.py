from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import sys
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import ModuleType

import pytest


ROOT = Path(__file__).resolve().parents[1]
DECLARATIONS_PATH = (
    ROOT
    / "odoo_addons"
    / "eisledger_lu_payroll"
    / "services"
    / "declarations.py"
)

D = Decimal


def _load_declarations() -> ModuleType:
    """Load the pure review service without importing Odoo or the addon."""

    assert DECLARATIONS_PATH.is_file(), (
        f"The declaration review service is missing: {DECLARATIONS_PATH}"
    )
    spec = importlib.util.spec_from_file_location(
        "eisledger_lu_declarations", DECLARATIONS_PATH
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def declarations() -> ModuleType:
    return _load_declarations()


def _rts(declarations: ModuleType, **overrides: object):
    values: dict[str, object] = {
        "employer_identifier": "20240000123",
        "year": 2026,
        "month": 1,
        "currency": "EUR",
        "source_record_id": "PS-001",
        "tax_withheld": D("100.00"),
        "tax_credits": D("10.00"),
    }
    values.update(overrides)
    return declarations.RtsRecord(**values)


def _ecsp(declarations: ModuleType, **overrides: object):
    values: dict[str, object] = {
        "employer_identifier": "20240000123",
        "employee_identifier": "1990010112345",
        "employee_family_name": "Müller",
        "employee_given_names": "Zoë Anne",
        "tax_year": 2026,
        "month": 1,
        "residence_country": "LU",
        "currency": "EUR",
        "original_identifier": "PS-2026-01",
        "gross_remuneration": D("4000.00"),
        "tax_withheld_before_credits": D("500.00"),
        "social_contributions_total_excluding_dependency": D("450.00"),
        "social_contributions_nondeductible_overtime": D("10.00"),
        "credit_cis": D("50.00"),
        "credit_cim": D("5.00"),
        "credit_ci_co2": D("18.00"),
        "credit_cissm": D("20.00"),
        "amvp_tax_base_deduction": D("0.00"),
    }
    values.update(overrides)
    return declarations.EcspControlRecord(**values)


def test_rts_cadence_boundaries_and_period_dates(
    declarations: ModuleType,
) -> None:
    review = declarations.build_rts_review(
        [
            _rts(
                declarations,
                month=5,
                source_record_id="MAY",
                tax_withheld=D("800.00"),
                tax_credits=D("50.00"),
            ),
            _rts(
                declarations,
                month=6,
                source_record_id="JUN",
                tax_withheld=D("800.00"),
                tax_credits=D("50.01"),
            ),
            _rts(
                declarations,
                month=7,
                source_record_id="JUL",
                tax_withheld=D("100.00"),
                tax_credits=D("25.00"),
            ),
            _rts(
                declarations,
                month=8,
                source_record_id="AUG",
                tax_withheld=D("100.00"),
                tax_credits=D("25.01"),
            ),
        ]
    )

    may, june, july, august = review.monthly
    assert (may.cadence, may.authority_period) == ("monthly", "2026-05")
    assert may.authority_period_start == date(2026, 5, 1)
    assert may.authority_period_end == date(2026, 5, 31)
    assert may.statutory_due_date == date(2026, 6, 10)

    assert (june.cadence, june.authority_period) == ("quarterly", "2026-Q2")
    assert june.authority_period_start == date(2026, 4, 1)
    assert june.authority_period_end == date(2026, 6, 30)
    assert june.statutory_due_date == date(2026, 7, 10)

    assert (july.cadence, july.authority_period) == ("quarterly", "2026-Q3")
    assert july.statutory_due_date == date(2026, 10, 10)

    assert (august.cadence, august.authority_period) == ("annual", "2026")
    assert august.authority_period_start == date(2026, 1, 1)
    assert august.authority_period_end == date(2026, 12, 31)
    assert august.statutory_due_date == date(2027, 1, 10)


def test_rts_due_date_crosses_year_for_month_and_quarter(
    declarations: ModuleType,
) -> None:
    rows = declarations.aggregate_monthly_rts(
        [
            _rts(
                declarations,
                month=11,
                source_record_id="Q4",
                tax_withheld=D("100"),
                tax_credits=D("0"),
            ),
            _rts(
                declarations,
                month=12,
                source_record_id="DEC",
                tax_withheld=D("900"),
                tax_credits=D("0"),
            ),
            _rts(
                declarations,
                year=2027,
                month=1,
                source_record_id="NEXT-JAN",
                tax_withheld=D("900"),
                tax_credits=D("0"),
            ),
        ]
    )
    assert rows[0].authority_period == "2026-Q4"
    assert rows[0].statutory_due_date == date(2027, 1, 10)
    assert rows[1].authority_period == "2026-12"
    assert rows[1].statutory_due_date == date(2027, 1, 10)
    assert rows[2].authority_period == "2027-01"
    assert rows[2].statutory_due_date == date(2027, 2, 10)


def test_rts_nil_return_is_retained_in_exact_canonical_csv(
    declarations: ModuleType,
) -> None:
    review = declarations.build_rts_review(
        [
            _rts(
                declarations,
                source_record_id="NIL-01",
                tax_withheld=D("0"),
                tax_credits=D("0"),
            )
        ]
    )
    expected = (
        "artifact_kind,artifact_status,employer_identifier,tax_year,"
        "source_month,currency,tax_withheld,tax_credits,"
        "net_payable_or_credit,balance_direction,cadence,authority_period,"
        "authority_period_start,authority_period_end,statutory_due_date,"
        "nil_return,source_record_ids_json,official_source_url,"
        "official_balance_source_url,official_corrections_source_url,"
        "source_retrieved_on\n"
        "EISLEDGER_LU_RTS_REVIEW,NOT AN AUTHORITY SUBMISSION,20240000123,"
        "2026,01,EUR,0.00,0.00,0.00,zero,annual,2026,2026-01-01,"
        "2026-12-31,2027-01-10,true,\"[\"\"NIL-01\"\"]\","
        "https://impotsdirects.public.lu/fr/echanges_electroniques/"
        "Declaration_RTS.html,"
        "https://impotsdirects.public.lu/dam-assets/fr/archive/newsletter/2009/"
        "nl_210109/RGD_du_27_d__cembre_1974_concernant_la_proc__dure_de_la_"
        "retenue_d__imp__t_sur_les_salaires_et_les_pensions.pdf,"
        "https://impotsdirects.public.lu/fr/echanges_electroniques/"
        "Declaration_RTS/FAQ.html,2026-09-04\n"
    ).encode("utf-8")

    assert review.csv_bytes == expected
    assert review.monthly[0].nil_return is True
    assert review.monthly[0].source_record_ids == ("NIL-01",)
    assert review.sha256 == hashlib.sha256(expected).hexdigest()


def test_rts_signed_correction_and_credits_preserve_negative_balance(
    declarations: ModuleType,
) -> None:
    # ACD's correction FAQ requires reversing the original as a negative and
    # then recording the corrected amount.  Credits can make the final balance
    # negative; that is an employer credit, not an absolute payable amount.
    review = declarations.build_rts_review(
        [
            _rts(
                declarations,
                source_record_id="REVERSAL",
                tax_withheld=D("-500.00"),
                tax_credits=D("0"),
            ),
            _rts(
                declarations,
                source_record_id="CORRECTED",
                tax_withheld=D("650.00"),
                tax_credits=D("200.00"),
            ),
        ]
    )
    row = review.monthly[0]
    assert row.tax_withheld == D("150.00")
    assert row.tax_credits == D("200.00")
    assert row.net_payable_or_credit == D("-50.00")
    assert row.cadence == "annual"
    assert row.nil_return is False

    parsed = list(csv.DictReader(io.StringIO(review.csv_bytes.decode("utf-8"))))
    assert parsed[0]["net_payable_or_credit"] == "-50.00"
    assert parsed[0]["balance_direction"] == "credit_to_employer"
    assert json.loads(parsed[0]["source_record_ids_json"]) == [
        "CORRECTED",
        "REVERSAL",
    ]


def test_rts_aggregation_and_csv_are_deterministic(
    declarations: ModuleType,
) -> None:
    first = _rts(
        declarations,
        month=2,
        source_record_id="B",
        tax_withheld=D("50"),
    )
    second = _rts(
        declarations,
        month=1,
        source_record_id="A",
        tax_withheld=D("25"),
    )
    third = _rts(
        declarations,
        month=2,
        source_record_id="C",
        tax_withheld=D("30"),
    )
    forward = declarations.build_rts_review(iter([first, second, third]))
    reverse = declarations.build_rts_review(iter([third, second, first]))

    assert forward == reverse
    assert [row.month for row in forward.monthly] == [1, 2]
    assert forward.monthly[1].tax_withheld == D("80.00")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"employer_identifier": ""}, "employer_identifier"),
        ({"currency": "eur"}, "currency"),
        ({"year": 2008}, "year"),
        ({"month": 13}, "month"),
        ({"source_record_id": "A\nB"}, "source_record_id"),
        ({"tax_withheld": None}, "tax_withheld"),
        ({"tax_withheld": D("1.001")}, "fractions"),
        ({"tax_credits": D("NaN")}, "finite"),
    ],
)
def test_rts_fails_closed_on_malformed_facts(
    declarations: ModuleType, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(declarations.DeclarationValidationError, match=message):
        declarations.aggregate_monthly_rts([_rts(declarations, **changes)])


def test_rts_rejects_mixed_employers_currencies_and_duplicate_sources(
    declarations: ModuleType,
) -> None:
    with pytest.raises(declarations.DeclarationValidationError, match="employer"):
        declarations.aggregate_monthly_rts(
            [
                _rts(declarations),
                _rts(
                    declarations,
                    employer_identifier="OTHER",
                    source_record_id="PS-002",
                ),
            ]
        )
    with pytest.raises(declarations.DeclarationValidationError, match="currencies"):
        declarations.aggregate_monthly_rts(
            [
                _rts(declarations),
                _rts(declarations, currency="USD", source_record_id="PS-002"),
            ]
        )
    with pytest.raises(declarations.DeclarationValidationError, match="unique"):
        declarations.aggregate_monthly_rts(
            [_rts(declarations), _rts(declarations)]
        )


def test_ecsp_splits_by_residence_country_and_keeps_history_identifiers(
    declarations: ModuleType,
) -> None:
    records = [
        _ecsp(declarations),
        _ecsp(
            declarations,
            month=2,
            original_identifier="PS-2026-02",
            gross_remuneration=D("4100"),
        ),
        _ecsp(
            declarations,
            month=3,
            residence_country="BE",
            original_identifier="PS-2026-03",
            correction_identifier="PS-2026-03-C1",
            gross_remuneration=D("-50"),
            tax_withheld_before_credits=D("-5"),
            social_contributions_total_excluding_dependency=D("-6"),
            social_contributions_nondeductible_overtime=D("0"),
        ),
        _ecsp(
            declarations,
            month=4,
            residence_country="BE",
            original_identifier="PS-2026-04",
            annulment_identifier="PS-2026-04-A1",
            gross_remuneration=D("-4000"),
            tax_withheld_before_credits=D("-500"),
            social_contributions_total_excluding_dependency=D("-450"),
            social_contributions_nondeductible_overtime=D("-10"),
        ),
        _ecsp(
            declarations,
            month=5,
            residence_country="LU",
            original_identifier="PS-2026-05",
        ),
    ]

    artifact = declarations.build_ecsp_control_workpaper(records)

    countries = tuple(
        segment.residence_country for segment in artifact.residence_segments
    )
    assert countries == ("LU", "BE")
    first, second = artifact.residence_segments
    assert (first.period_start, first.period_end) == ("2026-01", "2026-05")
    assert first.periods == ("2026-01", "2026-02", "2026-05")
    assert first.gross_remuneration == D("12100.00")
    assert (second.period_start, second.period_end) == ("2026-03", "2026-04")
    assert second.periods == ("2026-03", "2026-04")
    assert second.gross_remuneration == D("-4050.00")

    payload = json.loads(artifact.json_bytes)
    assert payload["artifact_kind"] == "EISLEDGER_LU_ECSP_CONTROL_WORKPAPER"
    assert payload["artifact_status"] == "NOT AN AUTHORITY SUBMISSION"
    assert payload["authority_submission"] is False
    assert payload["annual_salary_certificate"] is False
    assert payload["schema_valid_authority_xml"] is False
    events = payload["residence_segments"][1]["source_events"]
    assert events[0]["original_identifier"] == "PS-2026-03"
    assert events[0]["correction_identifier"] == "PS-2026-03-C1"
    assert events[0]["annulment_identifier"] is None
    assert events[1]["annulment_identifier"] == "PS-2026-04-A1"
    assert artifact.sha256 == hashlib.sha256(artifact.json_bytes).hexdigest()


def test_ecsp_control_amounts_preserve_authority_semantics(
    declarations: ModuleType,
) -> None:
    artifact = declarations.build_ecsp_control_workpaper(
        [
            _ecsp(
                declarations,
                tax_withheld_before_credits=D("500.00"),
                credit_cis=D("50.00"),
                credit_cim=D("5.00"),
                credit_ci_co2=D("18.00"),
                credit_cissm=D("20.00"),
                social_contributions_total_excluding_dependency=D("450.00"),
                social_contributions_nondeductible_overtime=D("10.00"),
                amvp_tax_base_deduction=D("750.00"),
            )
        ]
    )

    segment = artifact.residence_segments[0]
    assert segment.tax_withheld_before_credits == D("500.00")
    assert segment.tax_credits_total == D("93.00")
    assert segment.social_contributions_total_excluding_dependency == D("450.00")
    assert segment.social_contributions_nondeductible_overtime == D("10.00")
    assert segment.social_contributions_deductible == D("440.00")
    assert segment.amvp_tax_base_deduction == D("750.00")

    payload = json.loads(artifact.json_bytes)
    controls = payload["residence_segments"][0]
    assert controls["tax_withheld_before_credits"] == "500.00"
    assert controls["tax_credits"] == {
        "CICO2": "18.00",
        "CIM": "5.00",
        "CIS": "50.00",
        "CISSM": "20.00",
        "total": "93.00",
    }
    assert controls["social_contributions"] == {
        "csnd_overtime_nondeductible": "10.00",
        "csto_total_excluding_dependency": "450.00",
        "deductible_after_csnd": "440.00",
        "dependency_contribution_included": False,
    }
    assert controls["audit_only"] == {
        "amvp_tax_base_deduction": "750.00",
        "ecsp_2025_authority_field": None,
        "included_in_tax_credits": False,
    }
    assert "tax_withheld" not in controls
    assert "employee_social_contributions" not in controls


@pytest.mark.parametrize(
    "changes",
    [
        {
            "social_contributions_total_excluding_dependency": D("10.00"),
            "social_contributions_nondeductible_overtime": D("10.01"),
        },
        {
            "social_contributions_total_excluding_dependency": D("-10.00"),
            "social_contributions_nondeductible_overtime": D("1.00"),
        },
    ],
)
def test_ecsp_control_rejects_invalid_csnd_subset(
    declarations: ModuleType, changes: dict[str, object]
) -> None:
    with pytest.raises(
        declarations.DeclarationValidationError,
        match="social_contributions_nondeductible_overtime",
    ):
        declarations.build_ecsp_control_workpaper(
            [_ecsp(declarations, **changes)]
        )


def test_ecsp_control_accepts_signed_social_reversal(
    declarations: ModuleType,
) -> None:
    artifact = declarations.build_ecsp_control_workpaper(
        [
            _ecsp(
                declarations,
                gross_remuneration=D("-4000.00"),
                tax_withheld_before_credits=D("-500.00"),
                social_contributions_total_excluding_dependency=D("-450.00"),
                social_contributions_nondeductible_overtime=D("-10.00"),
                credit_cis=D("-50.00"),
                credit_cim=D("-5.00"),
                credit_ci_co2=D("-18.00"),
                credit_cissm=D("-20.00"),
                amvp_tax_base_deduction=D("-750.00"),
                annulment_identifier="PS-2026-01-A1",
            )
        ]
    )
    segment = artifact.residence_segments[0]
    assert segment.social_contributions_deductible == D("-440.00")
    assert segment.tax_credits_total == D("-93.00")


def test_ecsp_json_is_canonical_utf8_and_input_order_independent(
    declarations: ModuleType,
) -> None:
    january = _ecsp(declarations)
    february = _ecsp(
        declarations,
        month=2,
        original_identifier="PS-2026-02",
    )
    forward = declarations.build_ecsp_control_workpaper(iter([january, february]))
    reverse = declarations.build_ecsp_control_workpaper(iter([february, january]))

    assert forward == reverse
    assert b"M\xc3\xbcller" in forward.json_bytes
    assert b"Zo\xc3\xab Anne" in forward.json_bytes
    assert b"<?xml" not in forward.json_bytes
    assert b": " not in forward.json_bytes
    assert forward.json_bytes == json.dumps(
        json.loads(forward.json_bytes),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"employer_identifier": None}, "employer_identifier"),
        ({"employee_identifier": ""}, "employee_identifier"),
        ({"employee_family_name": None}, "employee_family_name"),
        ({"employee_given_names": " "}, "employee_given_names"),
        ({"residence_country": None}, "residence_country"),
        ({"residence_country": "LUX"}, "residence_country"),
        ({"gross_remuneration": None}, "gross_remuneration"),
        ({"tax_withheld_before_credits": None}, "tax_withheld_before_credits"),
        (
            {"social_contributions_total_excluding_dependency": None},
            "social_contributions_total_excluding_dependency",
        ),
        ({"gross_remuneration": D("1.005")}, "fractions"),
        (
            {
                "original_identifier": "SAME",
                "correction_identifier": "SAME",
            },
            "distinct",
        ),
    ],
)
def test_ecsp_fails_closed_on_missing_or_ambiguous_facts(
    declarations: ModuleType, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(declarations.DeclarationValidationError, match=message):
        declarations.build_ecsp_control_workpaper([_ecsp(declarations, **changes)])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("employer_identifier", "OTHER"),
        ("employee_identifier", "OTHER"),
        ("employee_family_name", "Other"),
        ("employee_given_names", "Other"),
        ("tax_year", 2025),
        ("currency", "USD"),
    ],
)
def test_ecsp_rejects_mixed_annual_employee_facts(
    declarations: ModuleType, field: str, value: object
) -> None:
    second_changes = {
        "month": 2,
        "original_identifier": "PS-2026-02",
        field: value,
    }
    with pytest.raises(declarations.DeclarationValidationError, match="cannot mix"):
        declarations.build_ecsp_control_workpaper(
            [_ecsp(declarations), _ecsp(declarations, **second_changes)]
        )


def test_ecsp_splits_two_residence_countries_within_one_month(
    declarations: ModuleType,
) -> None:
    artifact = declarations.build_ecsp_control_workpaper(
        [
            _ecsp(declarations),
            _ecsp(
                declarations,
                residence_country="FR",
                original_identifier="PS-2026-01-B",
            ),
        ]
    )
    assert tuple(
        segment.residence_country for segment in artifact.residence_segments
    ) == ("FR", "LU")
    assert all(
        segment.periods == ("2026-01",)
        for segment in artifact.residence_segments
    )


def test_ecsp_rejects_duplicate_effective_history_identifiers(
    declarations: ModuleType,
) -> None:
    with pytest.raises(declarations.DeclarationValidationError, match="unique"):
        declarations.build_ecsp_control_workpaper(
            [_ecsp(declarations), _ecsp(declarations)]
        )


def test_returned_declaration_structures_are_immutable(
    declarations: ModuleType,
) -> None:
    rts = declarations.build_rts_review([_rts(declarations)])
    ecsp = declarations.build_ecsp_control_workpaper([_ecsp(declarations)])

    with pytest.raises(FrozenInstanceError):
        rts.monthly[0].cadence = "annual"
    with pytest.raises(FrozenInstanceError):
        ecsp.residence_segments[0].residence_country = "FR"


def test_empty_declaration_inputs_are_rejected(declarations: ModuleType) -> None:
    with pytest.raises(declarations.DeclarationValidationError, match="at least one"):
        declarations.build_rts_review([])
    with pytest.raises(declarations.DeclarationValidationError, match="at least one"):
        declarations.build_ecsp_control_workpaper([])


def test_provenance_uses_official_luxembourg_sources(
    declarations: ModuleType,
) -> None:
    assert declarations.RTS_SOURCE_URL.startswith(
        "https://impotsdirects.public.lu/"
    )
    assert declarations.RTS_CORRECTIONS_SOURCE_URL.startswith(
        "https://impotsdirects.public.lu/"
    )
    assert declarations.ECSP_SOURCE_URL.startswith(
        "https://impotsdirects.public.lu/"
    )
    assert declarations.ECSP_MODEL_160_SOURCE_URL.startswith(
        "https://impotsdirects.public.lu/"
    )
    assert declarations.ECSP_REFERENCE_TAX_YEAR == 2025
    assert (
        declarations.ECSP_CONTROL_WORKPAPER_KIND
        == "EISLEDGER_LU_ECSP_CONTROL_WORKPAPER"
    )
    assert declarations.NOT_AUTHORITY_SUBMISSION == "NOT AN AUTHORITY SUBMISSION"
