from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from eisledger import vault_ui
from eisledger.vault_gateway import VaultGatewaySettings, create_vault_app
from test_vault import (
    DirectControl,
    complete_job,
    configured_service,
    vault_token,
    verified_tenant,
)
from test_service import mail

BROWSER = {"accept": "text/html,application/xhtml+xml"}

JSON_VIEW_ROUTES = (
    "/vault/",
    "/vault/documents",
    "/vault/grand-livre",
    "/vault/tva",
    "/vault/payroll",
    "/vault/year-end",
    "/vault/correspondence",
    "/vault/needs-review",
    "/vault/company",
)

HTML_ROUTES = (
    "/vault/app",
    "/vault/app/documents",
    "/vault/app/accounting",
    "/vault/app/grand-livre",
    "/vault/app/tva",
    "/vault/app/payroll",
    "/vault/app/year-end",
    "/vault/app/correspondence",
    "/vault/app/needs-review",
    "/vault/app/company",
)


def browser_client(service) -> TestClient:
    app = create_vault_app(
        VaultGatewaySettings(
            service.settings.resolved_vault_public_root,
            service.settings.resolved_vault_control_socket.parent / "unused.sock",
            contact_email="eisledger@eisledger.example",
        ),
        DirectControl(service),
    )
    return TestClient(app, base_url="https://vault.example.com")


def open_session(client: TestClient, token: str) -> None:
    assert client.get(f"/v/{token}", follow_redirects=False).status_code == 303
    response = client.post("/vault/session", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/vault/app"


def test_link_states_are_styled_and_keep_the_post_flow(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "client@example.com", "<ui-links@example.com>")
    token, _ = vault_token(service)
    client = browser_client(service)

    active = client.get(f"/v/{token}", follow_redirects=False)
    assert active.headers["location"] == "/vault/open?state=active"
    opened = client.get("/vault/open?state=active", headers=BROWSER)
    assert opened.status_code == 200
    assert 'action="/vault/session"' in opened.text
    assert "Open Ledger" in opened.text
    assert "<script" not in opened.text

    open_session(client, token)
    stale = client.get(f"/v/{token}", follow_redirects=False)
    assert stale.headers["location"] == "/vault/open?state=used"
    used = client.get("/vault/open?state=used", headers=BROWSER)
    assert "This link was already used." in used.text
    assert 'action="/vault/access/resend"' in used.text
    assert "Send a fresh link" in used.text

    confirmation = client.post("/vault/access/resend", headers=BROWSER)
    assert confirmation.status_code == 202
    assert "Check your email" in confirmation.text
    assert "<script" not in confirmation.text

    invalid = client.get("/vault/open?state=expired", headers=BROWSER)
    assert "This secure link has expired." in invalid.text
    assert 'action="/vault/access/resend"' in invalid.text
    nonsense = client.get("/vault/open?state=javascript:alert(1)", headers=BROWSER)
    assert "javascript:" not in nonsense.text


def test_html_routes_require_a_session(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "viewer@example.com", "<ui-auth@example.com>")
    client = browser_client(service)
    for route in HTML_ROUTES:
        denied = client.get(route, headers=BROWSER)
        assert denied.status_code == 401, route
        assert "Your secure session has ended." in denied.text
    denied_account = client.get("/vault/app/accounts/acc_" + "0" * 24, headers=BROWSER)
    assert denied_account.status_code == 401
    # The JSON contract answers the same way it always has.
    denied_json = client.get("/vault/")
    assert denied_json.status_code == 401
    assert denied_json.json() == {"detail": "A current magic-link session is required"}


def test_json_routes_keep_their_exact_shape(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "api@example.com", "<ui-api@example.com>")
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)
    for route in JSON_VIEW_ROUTES:
        response = client.get(route)
        assert response.status_code == 200, route
        assert response.headers["content-type"].startswith("application/json"), route
    index = client.get("/vault/").json()
    assert set(index) == {
        "company",
        "accounting_status",
        "last_job_status",
        "generated_at",
        "sections",
        "payroll",
        "guidance",
    }
    handle = client.get("/vault/grand-livre").json()["accounts"][0]["handle"]
    account = client.get(f"/vault/accounts/{handle}")
    assert account.headers["content-type"].startswith("application/json")
    assert set(account.json()) == {"account", "entries"}


def test_html_pages_contain_real_projection_values_only(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "sections@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    (workspace / "reports" / "tva").mkdir(parents=True)
    (workspace / "reports" / "tva" / "tva-2026-q2.csv").write_bytes(
        b"period,vat_due\n2026-Q2,1250.00\n"
    )
    job, _ = service.receive_mail(mail("<ui-sections@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)

    index = client.get("/vault/app", headers=BROWSER)
    assert index.status_code == 200
    assert "Everything in its place." in index.text
    assert "read-only" in index.text.lower()
    assert "Needs your attention" not in index.text
    assert "<script" not in index.text.replace('<script src="/vault/assets/year.js" defer></script>', "")
    assert tenant["id"] not in index.text
    assert tenant["email"] not in index.text
    assert 'action="/vault/logout"' in index.text

    tva = client.get("/vault/app/tva", headers=BROWSER)
    assert "tva-2026-q2.csv" in tva.text
    handle = client.get("/vault/tva").json()["documents"][0]["handle"]
    assert f'href="/vault/downloads/{handle}"' in tva.text
    assert "MISSING" not in tva.text

    ledger = client.get("/vault/app/grand-livre", headers=BROWSER)
    assert "Example supplier" in ledger.text
    assert "Synthetic fixture" in ledger.text
    assert "12.50" in ledger.text
    account_handle = client.get("/vault/grand-livre").json()["accounts"][0]["handle"]
    assert f'href="/vault/app/accounts/{account_handle}?year=2026"' in ledger.text
    account = client.get(f"/vault/app/accounts/{account_handle}", headers=BROWSER)
    assert "401000" in account.text
    assert "Suppliers" in account.text
    assert "Running balance" not in account.text
    assert "Current balance" not in account.text
    assert "Posted movements" in account.text

    year_end = client.get("/vault/app/year-end", headers=BROWSER)
    assert "No documents are on file for this year." in year_end.text
    review = client.get("/vault/app/needs-review", headers=BROWSER)
    assert '<h1 id="page-title">Review</h1>' in review.text
    assert "No documents are on file for this year." in review.text


def test_html_pages_escape_hostile_values(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "profile@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    profile_path = workspace / "company" / "profile.json"
    profile = json.loads(profile_path.read_text())
    profile.update(
        {
            "legal_name": "Odd <script>alert(1)</script> SARL",
            "rcs_number": "B654321",
            "vat_number": "LU87654321",
        }
    )
    profile_path.write_text(json.dumps(profile))
    job, _ = service.receive_mail(mail("<ui-profile@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)

    page = client.get("/vault/app/company", headers=BROWSER)
    assert page.status_code == 200
    assert "B654321" in page.text
    assert "&lt;script&gt;" in page.text
    assert "<script>alert(1)</script>" not in page.text
    index = client.get("/vault/app", headers=BROWSER)
    assert tenant["id"] not in index.text
    assert "Odd &lt;script&gt;" in index.text


def test_html_pages_keep_tenant_isolation(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant_a = verified_tenant(service, "a@example.com")
    workspace = service.workspaces.workspace(tenant_a["id"])
    (workspace / "reports" / "tva").mkdir(parents=True)
    (workspace / "reports" / "tva" / "secret-a.csv").write_bytes(b"a,1\n")
    job, _ = service.receive_mail(mail("<ui-iso-a@example.com>", tenant_a["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token_a, _ = vault_token(service)
    tenant_b = complete_job(service, "b@example.com", "<ui-iso-b@example.com>")
    token_b, _ = vault_token(service)
    assert tenant_a["id"] != tenant_b["id"]

    app = create_vault_app(
        VaultGatewaySettings(
            service.settings.resolved_vault_public_root,
            service.settings.resolved_vault_control_socket.parent / "unused.sock",
        ),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client_a:
        open_session(client_a, token_a)
        handle_a = client_a.get("/vault/grand-livre").json()["accounts"][0]["handle"]
        assert "secret-a.csv" in client_a.get("/vault/app/documents", headers=BROWSER).text
        assert client_a.get(f"/vault/app/accounts/{handle_a}", headers=BROWSER).status_code == 200

    with TestClient(app, base_url="https://vault.example.com") as client_b:
        open_session(client_b, token_b)
        documents_b = client_b.get("/vault/app/documents", headers=BROWSER)
        assert documents_b.status_code == 200
        assert "secret-a.csv" not in documents_b.text
        assert client_b.get(f"/vault/app/accounts/{handle_a}", headers=BROWSER).status_code == 404
        index_b = client_b.get("/vault/app", headers=BROWSER)
        assert tenant_a["id"] not in index_b.text


def test_home_page_is_styled_and_read_only(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    client = browser_client(service)
    page = client.get("/", headers=BROWSER)
    assert page.status_code == 200
    assert "read-only" in page.text.lower()
    assert "mailto:eisledger@eisledger.example" in page.text
    assert "<script" not in page.text.replace('<script src="/vault/assets/year.js" defer></script>', "")


def test_renderers_reject_invalid_handles_and_malformed_amounts() -> None:
    invalid_handle = "doc_not/opaque?tenant=other"
    documents = vault_ui.render_documents(
        {
            "generated_at": "2026-09-02T10:00:00+00:00",
            "documents": [
                {
                    "handle": invalid_handle,
                    "title": "Untrusted scan",
                    "filename": "scan.png",
                    "size": 10,
                    "category": "correspondence",
                }
            ],
        }
    )
    assert invalid_handle not in documents
    assert "Download unavailable" in documents

    ledger = vault_ui.render_ledger(
        {
            "entries": [
                {
                    "date": "2026-09-02",
                    "partner": "Supplier",
                    "label": "Malformed amount",
                    "account": "acc_not/opaque",
                    "account_code": "401000",
                    "account_name": "Suppliers",
                    "debit": "not-a-number",
                    "credit": "NaN",
                    "balance": "Infinity",
                    "currency": "EUR",
                }
            ]
        }
    )
    assert "/vault/app/accounts/acc_not" not in ledger
    assert "Malformed amount" in ledger
    assert "Running balance" not in ledger
    assert "Total debit" not in ledger
    assert "Total credit" not in ledger


def test_document_copy_describes_the_allowlisted_current_view_honestly() -> None:
    empty = vault_ui.render_documents({"documents": []})
    assert "All types" in empty
    assert "No documents are on file yet." in empty
    assert "Everything you email" not in empty

    index = vault_ui.render_index(
        {
            "company": "Example SARL",
            "accounting_status": "period_ready",
            "sections": {"documents": "not_available"},
        },
        {"documents": []},
    )
    assert "client-visible records" in index
    assert "Nothing is hidden" not in index
    # accounting_status is workspace lifecycle, not accounting health.
    assert "Workspace status" in index
    assert "Accounting status" not in index
    for implied in (
        "reconciliation_in_progress",
        "period_ready",
        "ready_for_expert_review",
        "expert_changes_requested",
        "approved_for_submission",
        "work_complete",
    ):
        assert implied not in vault_ui.STATUS_LABELS


def test_year_navigation_filters_archive_and_preserves_undated_documents(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "years@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    for relative in ("tva/2025/prior-return.csv", "tva/2026/current-return.csv", "tva/undated.csv"):
        path = workspace / "reports" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("amount\n10\n")
    job, _ = service.receive_mail(mail("<years@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)

    for route in ("/vault/app", "/vault/app/documents", "/vault/app/tva"):
        page = client.get(route + "?year=2025")
        assert page.status_code == 200
        assert "prior-return.csv" in page.text
        assert "current-return.csv" not in page.text
        assert "undated.csv" in page.text
        assert 'value="2025" selected' in page.text
        assert 'href="/vault/app/accounting?year=2025"' in page.text
        assert "<script" not in page.text.replace('<script src="/vault/assets/year.js" defer></script>', "")
    latest = client.get("/vault/app/documents?year=invalid").text
    assert "current-return.csv" in latest
    assert "prior-return.csv" not in latest
    ledger = client.get("/vault/app/grand-livre?year=2025").text
    assert "Synthetic fixture" not in ledger
    assert "CSV (all years)" in ledger
    assert "No payroll records are available" in client.get("/vault/app/payroll?year=2025").text


def test_year_context_uses_only_published_years() -> None:
    context = vault_ui.resolve_year_context(
        {"documents": [{"year": 2024}, {"year": 2026}, {"year": "invalid"}, {}]},
        {"years": [2025]}, {"entries": []}, "2024",
    )
    assert context["years"] == ["2026", "2025", "2024"]
    assert context["selected"] == "2024"
