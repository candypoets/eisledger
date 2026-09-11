from __future__ import annotations

import json
from pathlib import Path

from eisledger.vault_payroll import (
    MockPayrollProjectionSource,
    OdooPayrollProjectionSource,
    build_payroll_view,
)
from test_service import mail, settings
from test_vault import (
    configured_service,
    verified_tenant,
    vault_token,
)
from test_vault_ui import browser_client, open_session

BROWSER = {"accept": "text/html,application/xhtml+xml"}


def statutory_result(gross: str, net: str, employer_cost: str) -> str:
    return json.dumps(
        {"amounts": {"GROSS": gross, "NET": net, "EMPLOYER_COST": employer_cost}}
    )


def payslip(
    slip_id: int,
    employee: tuple[int, str],
    month: str,
    gross: str,
    net: str,
    employer_cost: str,
    *,
    state: str = "done",
    credit_note: bool = False,
    correction_kind: str | None = None,
    result: str | None = None,
) -> dict:
    year, month_number = month.split("-")
    last_day = {
        "01": 31, "02": 28, "03": 31, "04": 30, "05": 31, "06": 30,
        "07": 31, "08": 31, "09": 30, "10": 31, "11": 30, "12": 31,
    }[month_number]
    return {
        "id": slip_id,
        "employee_id": [employee[0], employee[1]],
        "contract_id": [100 + employee[0], "Contract"],
        "date_from": f"{year}-{month_number}-01",
        "date_to": f"{year}-{month_number}-{last_day}",
        "state": state,
        "credit_note": credit_note,
        "number": f"SLIP/{slip_id:04d}",
        "name": f"Payslip {month}",
        "lu_correction_kind": correction_kind,
        "lu_correction_of_id": None,
        "lu_history_locked": state == "done",
        "lu_statutory_result": (
            result if result is not None else statutory_result(gross, net, employer_cost)
        ),
    }


def decsal(month: str, *, state: str = "prepared", superseded: bool = False) -> dict:
    year, month_number = month.split("-")
    return {
        "export_type": "DECSAL",
        "state": state,
        "date_from": f"{year}-{month_number}-01",
        "date_to": f"{year}-{month_number}-28",
        "superseded_by_id": [99, "Newer export"] if superseded else False,
    }


SOFIE = (1, "Sofie Bauer")
TOM = (2, "Tom Keller")

EMPLOYEES = [
    {"id": 1, "name": "Sofie Bauer", "job_id": [3, "Studio assistant"]},
    {"id": 2, "name": "Tom Keller", "job_id": [4, "Workshop technician"]},
]
CONTRACTS = [
    {
        "id": 101,
        "employee_id": [1, "Sofie Bauer"],
        "date_start": "2024-03-01",
        "date_end": "2025-12-31",
        "state": "close",
        "wage": 1650.0,
        "lu_standard_monthly_hours": 86.5,
    },
    {
        "id": 102,
        "employee_id": [1, "Sofie Bauer"],
        "date_start": "2026-01-01",
        "date_end": None,
        "state": "open",
        "wage": 1700.0,
        "lu_standard_monthly_hours": 86.5,
    },
    {
        "id": 103,
        "employee_id": [2, "Tom Keller"],
        "date_start": "2026-06-01",
        "date_end": None,
        "state": "open",
        "wage": 2600.0,
        "lu_standard_monthly_hours": 173.0,
    },
]


def raw_payroll() -> dict:
    slips = []
    slip_id = 1
    # 2025: Sofie alone, twelve months at the old contract wage.
    for month in range(1, 13):
        slips.append(
            payslip(slip_id, SOFIE, f"2025-{month:02d}", "1650.00", "1403.00", "1864.55")
        )
        slip_id += 1
    # 2026: Sofie all year; Tom from June.
    for month in range(1, 9):
        slips.append(
            payslip(slip_id, SOFIE, f"2026-{month:02d}", "1700.00", "1443.00", "1921.05")
        )
        slip_id += 1
        if month >= 6:
            slips.append(
                payslip(slip_id, TOM, f"2026-{month:02d}", "2600.00", "2036.00", "2938.04")
            )
            slip_id += 1
    # September 2026 is still in preparation.
    slips.append(
        payslip(slip_id, SOFIE, "2026-09", "1700.00", "1443.00", "1921.05", state="draft")
    )
    slip_id += 1
    exports = [decsal(f"2025-{month:02d}") for month in range(1, 13)]
    exports.append(decsal("2026-07"))
    exports.append(decsal("2026-06", state="superseded"))
    return {
        "source": "odoo",
        "module_available": True,
        "payslips": slips,
        "contracts": CONTRACTS,
        "employees": EMPLOYEES,
        "exports": exports,
        "currency": "EUR",
    }


class FakePayrollSource:
    def __init__(self, raw: dict | None = None):
        self.raw = raw if raw is not None else raw_payroll()

    def read(self, tenant: dict) -> dict:
        return self.raw


def payroll_service(tmp_path: Path, raw: dict | None = None):
    service = configured_service(tmp_path)
    service.vault.projections.payroll_source = FakePayrollSource(raw)
    return service


def payroll_client(service, tmp_path: Path, email: str = "payroll@example.com"):
    tenant = verified_tenant(service, email)
    job, _ = service.receive_mail(mail(f"<{email}-1>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)
    return tenant, client


def test_mock_mode_publishes_honest_empty_payroll(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    assert isinstance(
        service.vault.projections.payroll_source, MockPayrollProjectionSource
    )
    tenant, client = payroll_client(service, tmp_path, "mock-payroll@example.com")

    payload = client.get("/vault/payroll").json()
    assert payload["status"] == "not_available"
    assert payload["years"] == []
    assert payload["source"] == "mock"

    page = client.get("/vault/app/payroll", headers=BROWSER)
    assert page.status_code == 200
    assert "No payroll records are available yet" in page.text
    assert "Prepared" not in page.text
    assert "<script" not in page.text.replace('<script src="/vault/assets/year.js" defer></script>', "")

    index = client.get("/vault/").json()
    assert index["sections"]["payroll"] == "not_available"
    assert index["payroll"]["metric"] is None
    index_page = client.get("/vault/app", headers=BROWSER)
    assert "Payroll cost" not in index_page.text
    assert 'href="/vault/app/payroll?year=2026"' in index_page.text

    subject = service.store.get_vault_subject_by_tenant(tenant["id"])
    root = service.settings.resolved_vault_public_root / "subjects" / subject["id"] / "current"
    manifest = json.loads((root / "manifest.json").read_text())
    published = json.loads((root / manifest["views"]["payroll"]["path"]).read_text())
    assert published["status"] == "not_available"


def test_odoo_payroll_projection_reads_display_fields_only(
    tmp_path: Path, monkeypatch
) -> None:
    calls: list[tuple[str, str, list, dict | None]] = []

    class FakeCredentials:
        @classmethod
        def from_file(cls, path, *, expected_tenant_id, expected_database):
            assert expected_tenant_id == "tenant_payroll"
            assert expected_database == "tenant_payroll_db"
            return object()

    class FakeOdooClient:
        def __init__(self, credentials):
            assert credentials is not None

        def execute_kw(self, model, method, args, kwargs=None):
            calls.append((model, method, args, kwargs))
            if method == "search_count":
                return 1
            if model == "hr.payslip":
                return [payslip(1, SOFIE, "2026-08", "1700.00", "1443.00", "1921.05")]
            if model == "hr.contract":
                return [CONTRACTS[1]]
            if model == "hr.employee":
                return [EMPLOYEES[0]]
            if model == "eisledger.lu.payroll.export":
                return [decsal("2026-08")]
            if model == "res.company":
                return [{"id": 1, "currency_id": [1, "EUR"]}]
            return []

    monkeypatch.setattr("eisledger.vault_payroll.OdooCredentials", FakeCredentials)
    monkeypatch.setattr("eisledger.vault_payroll.OdooClient", FakeOdooClient)
    projection = OdooPayrollProjectionSource(settings(tmp_path)).read(
        {"id": "tenant_payroll", "odoo_database": "tenant_payroll_db"}
    )

    assert projection["module_available"] is True
    assert projection["currency"] == "EUR"
    assert projection["employees"] == [EMPLOYEES[0]]
    assert projection["exports"][0]["export_type"] == "DECSAL"
    payslip_read = next(
        call
        for call in calls
        if call[0] == "hr.payslip" and call[1] == "search_read"
    )
    assert set(payslip_read[3]["fields"]) == {
        "company_id",
        "lu_snapshot",
        "employee_id",
        "contract_id",
        "date_from",
        "date_to",
        "state",
        "credit_note",
        "number",
        "name",
        "lu_correction_kind",
        "lu_correction_of_id",
        "lu_history_locked",
        "lu_statutory_result",
    }
    employee_call = next(call for call in calls if call[0] == "hr.employee")
    assert employee_call[3] == {"fields": ["name", "job_id"]}
    export_read = next(
        call
        for call in calls
        if call[0] == "eisledger.lu.payroll.export" and call[1] == "search_read"
    )
    assert export_read[2] == [[["export_type", "=", "DECSAL"]]]


def test_odoo_payroll_projection_without_payroll_module_is_honest_empty(
    tmp_path: Path, monkeypatch
) -> None:
    class FakeCredentials:
        @classmethod
        def from_file(cls, path, *, expected_tenant_id, expected_database):
            return object()

    class FakeOdooClient:
        def __init__(self, credentials):
            pass

        def execute_kw(self, model, method, args, kwargs=None):
            if model == "ir.model" and args == [[["model", "=", "hr.payslip"]]]:
                return 0
            raise AssertionError(f"unexpected call {model} {method}")

    monkeypatch.setattr("eisledger.vault_payroll.OdooCredentials", FakeCredentials)
    monkeypatch.setattr("eisledger.vault_payroll.OdooClient", FakeOdooClient)
    projection = OdooPayrollProjectionSource(settings(tmp_path)).read(
        {"id": "tenant_payroll", "odoo_database": "tenant_payroll_db"}
    )
    assert projection == {
        "source": "odoo",
        "module_available": False,
        "payslips": [],
        "contracts": [],
        "employees": [],
        "exports": [],
        "currency": None,
    }


def test_payroll_page_renders_roster_months_and_honest_labels(tmp_path: Path) -> None:
    service = payroll_service(tmp_path)
    tenant = verified_tenant(service, "books@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    august = workspace / "reports" / "payroll_social" / "2026" / "2026-08"
    august.mkdir(parents=True)
    (august / "payslip_sofie_2026_08.pdf").write_bytes(b"%PDF-1.4 sofie august")
    (august / "decsal_2026_08.dta").write_bytes(b"01DECSAL-AUGUST")
    annual = workspace / "reports" / "payroll_social" / "2025" / "annual"
    annual.mkdir(parents=True)
    (annual / "ccss_annual_statement_2025.pdf").write_bytes(b"%PDF-1.4 annual")
    job, _ = service.receive_mail(mail("<payroll-1@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)

    payload = client.get("/vault/payroll").json()
    assert payload["status"] == "available"
    assert payload["years"] == ["2026", "2025"]
    assert payload["currency"] == "EUR"
    # Only display fields: no matricules, paths, raw snapshots, or full names.
    assert "lu_ccss_matricule" not in json.dumps(payload)
    assert "archive/" not in json.dumps(payload)
    assert "reports/" not in json.dumps(payload)
    assert "Bauer" not in json.dumps(payload)

    page = client.get("/vault/app/payroll", headers=BROWSER)
    assert page.status_code == 200
    assert "<script" not in page.text.replace('<script src="/vault/assets/year.js" defer></script>', "")
    assert 'aria-current="page">Payroll</a>' in page.text
    # Roster: initials form, monthly hours (never h/week), contract wage.
    assert "Sofie B." in page.text
    assert "Tom K." in page.text
    assert "Sofie Bauer" not in page.text
    assert "Studio assistant" in page.text
    assert "86.5 hours / month" in page.text
    assert "h/week" not in page.text
    assert "€1,700.00 gross / month" in page.text
    assert "€2,600.00 gross / month" in page.text
    # Monthly rows for the current year, newest first.
    assert "Monthly payroll" in page.text
    assert page.text.index("August 2026") < page.text.index("July 2026")
    assert "August 2026 · 2 payslips" in page.text
    assert "€4,300.00 gross" in page.text
    assert "€3,479.00" in page.text
    assert "net calculated" in page.text
    assert "Prepared" in page.text
    assert "In preparation" in page.text  # September drafts
    # Declaration prepared only where a current prepared DECSAL exists.
    assert "Declaration prepared" in page.text
    july_row = page.text.index("July 2026")
    june_row = page.text.index("June 2026")
    assert "Declaration prepared" in page.text[july_row:june_row]
    assert "Declaration prepared" not in page.text[june_row:]
    # No payment, pay day, or filing claims anywhere.
    for forbidden in ("PAID", "FILED", "pay day", "paid 25", "CCSS declared"):
        assert forbidden not in page.text
    # Documents link to real handles, including the .dta declaration.
    assert "payslip sofie 2026 08" in page.text
    assert "decsal 2026 08" in page.text
    august_links = page.text.count('href="/vault/downloads/doc_')
    assert august_links >= 2
    # Year totals: 5×Sofie + 3×(Sofie+Tom).
    assert "€21,400.00 gross" in page.text
    assert "€17,652.00 net calculated" in page.text
    assert "Employer cost, all social contributions included: €24,182.52" in page.text
    assert "2026 to date" in page.text
    # The fiscal summary supersedes the legacy calendar-year metric. This
    # fixture has no company financial-period metadata: do not silently fall back.
    index_page = client.get("/vault/app", headers=BROWSER)
    assert "€24,182.52" not in index_page.text
    index = client.get("/vault/").json()
    assert index["sections"]["payroll"] == "available"
    assert index["payroll"]["metric"] == {
        "year": "2026",
        "to_date": True,
        "employer_cost": "24182.52",
        "employees": 2,
        "currency": "EUR",
    }

    # Past year renders quarterly, with the annual statement document on file.
    past = client.get("/vault/app/payroll?year=2025", headers=BROWSER)
    assert "The year, quarter by quarter" in past.text
    assert "Q4 2025 · 3 payslips" in past.text
    assert "€4,950.00 gross" in past.text
    assert "Declaration prepared" in past.text
    assert "CCSS annual statement · 2025" in past.text
    assert "€19,800.00 gross" in past.text
    assert "€22,374.60" in past.text  # 12 × 1864.55 employer cost
    # Historical roster resolves the contract that was effective in 2025.
    assert "€1,650.00 gross / month" in past.text
    assert "€1,700.00 gross / month" not in past.text
    assert "Tom K." not in past.text

    # An explicit year with no records stays empty.
    fallback = client.get("/vault/app/payroll?year=1999", headers=BROWSER)
    assert "No payroll records are available for this year" in fallback.text
    assert "August 2026" not in fallback.text
    hostile = client.get("/vault/app/payroll?year=javascript:alert(1)", headers=BROWSER)
    assert hostile.status_code == 200
    assert "javascript:" not in hostile.text


def test_payroll_totals_follow_correction_signs(tmp_path: Path) -> None:
    raw = {
        "source": "odoo",
        "module_available": True,
        "currency": "EUR",
        "employees": [EMPLOYEES[0]],
        "contracts": [CONTRACTS[1]],
        "exports": [],
        "payslips": [
            payslip(1, SOFIE, "2026-03", "1000.00", "850.00", "1130.00"),
            payslip(
                2,
                SOFIE,
                "2026-03",
                "1000.00",
                "850.00",
                "1130.00",
                credit_note=True,
                correction_kind="reversal",
            ),
            payslip(
                3,
                SOFIE,
                "2026-03",
                "1050.00",
                "890.00",
                "1186.50",
                correction_kind="replacement",
            ),
            # Never finalized: cancelled and draft payslips carry no figures.
            payslip(
                4, SOFIE, "2026-03", "9999.00", "9999.00", "9999.00", state="cancel"
            ),
            payslip(
                5, SOFIE, "2026-04", "1700.00", "1443.00", "1921.05", state="draft"
            ),
        ],
    }
    view = build_payroll_view(raw, [], "2026-09-04T10:00:00+00:00")
    march = view["per_year"]["2026"]["months"][-1]
    assert march["period"] == "2026-03"
    assert march["payslips"] == 3
    assert march["gross"] == "1050.00"
    assert march["net"] == "890.00"
    assert march["employer_cost"] == "1186.50"
    assert march["correction"] is True
    april = view["per_year"]["2026"]["months"][0]
    assert april["period"] == "2026-04"
    assert april["payslips"] == 0
    assert april["in_preparation"] == 1
    assert april["net"] is None
    totals = view["per_year"]["2026"]["totals"]
    assert totals["gross"] == "1050.00"
    assert totals["net"] == "890.00"
    assert totals["employer_cost"] == "1186.50"

    # A reversal without a replacement nets the original to zero, not to the
    # original amounts: nothing is discarded and nothing is left counted.
    reversal_only = build_payroll_view(
        {**raw, "payslips": raw["payslips"][:2]}, [], "2026-09-04T10:00:00+00:00"
    )
    only = reversal_only["per_year"]["2026"]["months"][0]
    assert only["gross"] == "0.00"
    assert only["net"] == "0.00"
    assert only["employer_cost"] == "0.00"

    service = payroll_service(tmp_path, raw)
    _, client = payroll_client(service, tmp_path, "corrections@example.com")
    page = client.get("/vault/app/payroll", headers=BROWSER)
    assert "Includes a correction" in page.text
    assert "€1,050.00 gross" in page.text
    assert "€890.00" in page.text
    assert "1 more in preparation" not in page.text  # April row is its own month
    assert "In preparation" in page.text


def test_payroll_malformed_amounts_stay_unavailable_not_zero(tmp_path: Path) -> None:
    raw = {
        "source": "odoo",
        "module_available": True,
        "currency": "EUR",
        "employees": [EMPLOYEES[0]],
        "contracts": [CONTRACTS[1]],
        "exports": [],
        "payslips": [
            payslip(1, SOFIE, "2026-02", "1700.00", "1443.00", "1921.05"),
            payslip(2, SOFIE, "2026-03", "1700.00", "1443.00", "1921.05"),
            payslip(
                3,
                SOFIE,
                "2026-03",
                "2600.00",
                "2036.00",
                "2938.04",
                result="{not json",
            ),
        ],
    }
    view = build_payroll_view(raw, [], "2026-09-04T10:00:00+00:00")
    march = view["per_year"]["2026"]["months"][0]
    assert march["period"] == "2026-03"
    assert march["payslips"] == 2
    assert march["gross"] is None
    assert march["net"] is None
    assert march["amounts_complete"] is False
    february = view["per_year"]["2026"]["months"][1]
    assert february["gross"] == "1700.00"
    assert february["amounts_complete"] is True
    assert view["per_year"]["2026"]["totals"]["gross"] is None
    assert view["metric"] is None  # no complete employer-cost year to summarize

    service = payroll_service(tmp_path, raw)
    _, client = payroll_client(service, tmp_path, "malformed@example.com")
    page = client.get("/vault/app/payroll", headers=BROWSER)
    assert "Amounts being checked" in page.text
    assert "€1,700.00 gross" in page.text
    assert "€0.00" not in page.text
    index_page = client.get("/vault/app", headers=BROWSER)
    assert "Payroll cost" not in index_page.text


def test_payroll_dta_downloads_as_attachment(tmp_path: Path) -> None:
    service = payroll_service(tmp_path)
    tenant = verified_tenant(service, "dta@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    period = workspace / "reports" / "payroll_social" / "2026" / "2026-08"
    period.mkdir(parents=True)
    payload_bytes = b"01DECSAL\x00\xff binary transfer"
    (period / "decsal_2026_08.dta").write_bytes(payload_bytes)
    job, _ = service.receive_mail(mail("<dta-1@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)

    documents = client.get("/vault/documents").json()["documents"]
    dta = next(item for item in documents if item["filename"] == "decsal_2026_08.dta")
    assert dta["category"] == "payroll_social"
    assert dta["year"] == 2026
    assert dta["period"] == "2026-08"
    assert dta["content_type"] == "application/octet-stream"

    download = client.get(f"/vault/downloads/{dta['handle']}")
    assert download.status_code == 200
    assert download.content == payload_bytes
    assert download.headers["content-type"] == "application/octet-stream"
    assert "attachment" in download.headers["content-disposition"]

    page = client.get("/vault/app/payroll", headers=BROWSER)
    assert f'/vault/downloads/{dta["handle"]}' in page.text


def test_payroll_keeps_tenant_isolation(tmp_path: Path) -> None:
    service = payroll_service(tmp_path)
    _, client_a = payroll_client(service, tmp_path, "payroll-a@example.com")
    assert "Sofie B." in client_a.get("/vault/app/payroll", headers=BROWSER).text

    # Tenant B has no payroll records and must see an honest empty page.
    service.vault.projections.payroll_source = FakePayrollSource(
        {
            "source": "odoo",
            "module_available": True,
            "payslips": [],
            "contracts": [],
            "employees": [],
            "exports": [],
            "currency": "EUR",
        }
    )
    _, client_b = payroll_client(service, tmp_path, "payroll-b@example.com")
    page_b = client_b.get("/vault/app/payroll", headers=BROWSER)
    assert page_b.status_code == 200
    assert "No payroll records are available yet" in page_b.text
    assert "Sofie" not in page_b.text
    assert client_b.get("/vault/payroll").json()["status"] == "not_available"


def test_payroll_page_escapes_employee_values(tmp_path: Path) -> None:
    raw = raw_payroll()
    raw["employees"] = [
        {"id": 1, "name": "Sofie<script>alert(1)</script>", "job_id": [3, "Assistant"]},
        EMPLOYEES[1],
    ]
    raw["contracts"] = [contract for contract in CONTRACTS if contract["id"] != 103]
    raw["payslips"] = [
        slip for slip in raw["payslips"] if slip["employee_id"][0] == 1
    ]
    service = payroll_service(tmp_path, raw)
    _, client = payroll_client(service, tmp_path, "escape@example.com")
    page = client.get("/vault/app/payroll", headers=BROWSER)
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;script&gt;" in page.text
