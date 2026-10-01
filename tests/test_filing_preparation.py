import copy
import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from test_vault import configured_service, verified_tenant, vault_token
from test_vault_ui import browser_client, open_session
from test_service import mail

from eisledger.contracts import CHECKS
from eisledger.contracts import Evidence
from eisledger.filing_preparation import (
 Preparation, preparation_context, preparation_view, record_preparations,
    validated_preparations, verified_bytes,
)


@pytest.mark.parametrize("legacy", [True, {"enabled": True}, False, {"enabled": False}])
@pytest.mark.parametrize("prepared", [True], indirect=True)
def test_legacy_profile_formats_do_not_override_tenant_mode_or_break_context(prepared, legacy):
    service, tenant, workspace, job, row = prepared
    profile = workspace / "company/profile.json"
    values = json.loads(profile.read_text())
    values["simulation"] = legacy
    profile.write_text(json.dumps(values))
    assert record_preparations(service, tenant, job, {"filing_preparations": [row]},
                               preparation_context(datetime(2026, 9, 8, tzinfo=UTC))) == []
    assert service.store.get_tenant(tenant["id"])["simulation_mode"] == 1
    assert publish(prepared)[0]["cases"][0]["simulation"] is True


def test_profile_cannot_turn_real_tenant_into_simulation(prepared):
    service, tenant, workspace, job, row = prepared
    (workspace / "company/profile.json").write_text('{"simulation":true}')
    record_preparations(service, tenant, job, {"filing_preparations": [row]},
                        preparation_context(datetime(2026, 9, 8, tzinfo=UTC)))
    assert service.store.get_tenant(tenant["id"])["simulation_mode"] == 0
    cases, _ = publish(prepared)
    assert cases["cases"][0]["state"] == "preparing"
    assert any(b["code"] == "simulation_mode_conflict" for b in cases["cases"][0]["blockers"])


@pytest.mark.parametrize("bad_evidence", [False, True])
@pytest.mark.parametrize("profile_content", [None, '{"simulation":true}', '{"simulation":{"enabled":true}}'])
def test_not_applicable_without_artifacts_does_not_raise_filing_warning(prepared, profile_content, bad_evidence):
    from test_agent_runner import result
    service, tenant, workspace, job, row = prepared
    profile = workspace / "company/profile.json"
    if profile_content is None:
        profile.unlink()
    else:
        profile.write_text(profile_content)
    row.update(state="not_applicable", artifacts=[], checks=[],
               assessment="No filing applies to these unrelated documents")
    if bad_evidence:
        row["checks"] = [{"code": "scope_confirmed", "status": "passed",
                          "evidence": [{"path": "company/profile.json", "sha256": "0" * 64}]}]
    response = result()
    response.update(status="needs_client_input", filing_preparations=[row])
    response["reply"]["body"] = "These documents concern another company; they have been preserved without accounting entries."
    response["summary"]["odoo_records"] = []
    class Runtime:
        def run(self, *args):
            return copy.deepcopy(response)
    service.runtime = Runtime()
    completed = service.process_job(job["id"])
    assert completed["status"] == "succeeded"
    body = service.store.list_outbound(tenant["id"])[0]["body"]
    if bad_evidence:
        assert "Some filing assessments could not be verified" in body
        assert "filing package files" not in body
        assert body.endswith(response["reply"]["body"])
    else:
        assert body == response["reply"]["body"]


def test_workspace_prefix_is_canonicalized_and_still_checks_symlinks(prepared, tmp_path):
    workspace = prepared[2]
    source = prepared[-1]["artifacts"][0]
    ref = Evidence(path="/workspace/" + source["path"], sha256=source["sha256"])
    assert ref.path == source["path"]
    assert verified_bytes(workspace, ref).startswith(b"%PDF-")
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(verified_bytes(workspace, ref))
    link = workspace / "reports/escape.pdf"
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="Symlink"):
        verified_bytes(workspace, Evidence(path="/workspace/reports/escape.pdf", sha256=source["sha256"]))


@pytest.mark.parametrize("path", ["/etc/passwd", "/workspace/../other/invoice.pdf", "/workspace//company/profile.json",
                                   "/workspace/./company/profile.json", "/workspace/company/../../secret", "/workspace2/company/profile.json"])
def test_workspace_prefix_does_not_allow_other_absolute_or_noncanonical_paths(path):
    with pytest.raises(ValueError):
        Evidence(path=path, sha256="a" * 64)


def artifact(workspace, name, content, role, content_type):
    path = workspace / "reports/vat_tva/2026" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return dict(path=str(path.relative_to(workspace)), sha256=hashlib.sha256(content).hexdigest(),
                role=role, content_type=content_type, generator="mock-quarterly-generator",
                generator_version="fixture-v1", schema_id="fixture-schema-v1")


@pytest.fixture
def prepared(tmp_path, request):
    service = configured_service(tmp_path)
    service.settings = replace(service.settings, simulation_mode=getattr(request, "param", False))
    tenant = verified_tenant(service, "owner@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    pdf = artifact(workspace, "review.pdf", b"%PDF-1.4\nfixture review\n%%EOF", "review_pdf", "application/pdf")
    xml = artifact(workspace, "filing.xml", b'<?xml version="1.0"?><fixture/>', "filing_export", "application/xml")
    source = {k: pdf[k] for k in ("path", "sha256")}
    row = dict(kind="tva_periodic", scope="TVA_DECT", date_from="2026-04-01", date_to="2026-06-30",
               period_basis="calendar_quarter", purpose="original", correction_reference=None,
               state="prepared", trigger="closed_period", assessment="Fixture preparation complete",
               blockers=[], checks=[dict(code=k, status="passed", evidence=[source]) for k in sorted(CHECKS)],
               artifacts=[pdf, xml])
    job, _ = service.receive_mail(mail("<prepared@example.com>", tenant["email"]))
    return service, tenant, workspace, job, row


def publish(prepared, rows=None):
    service, tenant, workspace, job, row = prepared
    record_preparations(service, tenant, job, {"filing_preparations": [row] if rows is None else rows},
                        preparation_context(datetime(2026, 9, 8, tzinfo=UTC)))
    return preparation_view(service.store, service.settings, tenant["id"], workspace,
                            service.settings.resolved_vault_public_root / "fixture")


def test_ready_package_immutable_deduped_no_external_actions(prepared):
    service, tenant, workspace, _job, row = prepared
    first, downloads = publish(prepared)
    second, _ = publish(prepared)
    case = first["cases"][0]
    assert case["state"] == "prepared"
    assert "prepared_for_human_review" not in case
    assert case["version_id"] == second["cases"][0]["version_id"]
    assert case["allowed_actions"] == ["view_package", "start_handoff"]
    assert case["review_request_available"] is True
    assert case["review_state"] == "not_requested" and case["submission_state"] == "not_tracked"
    assert len(downloads) == 2
    assert "internal/" not in json.dumps(first)
    with service.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM filing_preparation_versions").fetchone()[0] == 1
    old = workspace / row["artifacts"][0]["path"]
    old.write_bytes(b"%PDF-1.4\nchanged\n%%EOF")
    # Original frozen bytes remain available, but source change invalidates readiness.
    view, _ = preparation_view(service.store, service.settings, tenant["id"], workspace,
                               service.settings.resolved_vault_public_root / "fixture")
    assert view["cases"][0]["state"] == "stale"
    assert view["cases"][0]["review_request_available"]


@pytest.mark.parametrize("mutation", ["missing_pdf", "blocker", "missing_check", "no_evidence", "null_period", "duplicate_check", "absolute", "traversal"])
def test_invalid_readiness_claims_rejected(prepared, mutation):
    row = copy.deepcopy(prepared[-1])
    if mutation == "missing_pdf":
        row["artifacts"] = row["artifacts"][1:]
    elif mutation == "blocker":
        row["blockers"] = [{"code": "missing", "message": "Need evidence"}]
    elif mutation == "missing_check":
        row["checks"].pop()
    elif mutation == "no_evidence":
        row["checks"][0]["evidence"] = []
    elif mutation == "null_period":
        row["date_from"] = row["date_to"] = None
    elif mutation == "duplicate_check":
        row["checks"][1] = row["checks"][0]
    else:
        row["artifacts"][0]["path"] = "/etc/passwd" if mutation == "absolute" else "reports/../../secrets/file"
    with pytest.raises(ValueError):
        Preparation.model_validate(row)


@pytest.mark.parametrize("failure", ["hash", "missing", "symlink", "bad_xml"])
def test_artifact_failures_block_only_affected_case(prepared, failure):
    row = prepared[-1]
    other = copy.deepcopy(row)
    other["scope"] = "other_supported_scope"
    target = prepared[2] / row["artifacts"][1]["path"]
    # Give unaffected case its own source before damaging the first one.
    other["artifacts"][1] = artifact(prepared[2], "other.xml", target.read_bytes(), "filing_export", "application/xml")
    if failure == "hash":
        row["artifacts"][1]["sha256"] = "0" * 64
    elif failure == "missing":
        target.unlink()
    elif failure == "symlink":
        target.unlink()
        target.symlink_to(prepared[2] / other["artifacts"][1]["path"])
    else:
        target.write_bytes(b"<not-closed>")
        row["artifacts"][1]["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    view, _ = publish(prepared, [row, other])
    cases = {c["scope"]: c for c in view["cases"]}
    assert cases[row["scope"]]["state"] != "prepared"
    assert cases[other["scope"]]["state"] == "prepared"


def test_unassessed_prior_case_is_stale_and_blocked_case_independent(prepared):
    publish(prepared)
    blocked = copy.deepcopy(prepared[-1])
    blocked.update(kind="year_end", scope="annual_financial_statements", date_from=None, date_to=None,
                   period_basis="unknown", state="needs_input", checks=[], artifacts=[],
                   blockers=[{"code": "year_unknown", "message": "Confirm the financial year."}])
    view, _ = publish(prepared, [blocked])
    assert {c["state"] for c in view["cases"]} == {"stale", "needs_input"}
    assert not any(c["state"] == "prepared" for c in view["cases"])
    assert validated_preparations({}) == []


def test_trusted_clock_local_date_and_future_period(prepared):
    clock = preparation_context(datetime(2026, 6, 30, 22, 30, tzinfo=UTC))
    assert clock["current_date"] == "2026-07-01"
    assert clock["timezone"] == "Europe/Luxembourg"
    prepared[-1].update(date_from="2027-04-01", date_to="2027-06-30")
    view, _ = publish(prepared)
    assert view["cases"][0]["state"] != "prepared"
    assert any(b["code"] == "period_not_closed" for b in view["cases"][0]["blockers"])


def test_versions_change_but_old_snapshot_is_retained(prepared):
    service, tenant, _workspace, _job, row = prepared
    first, _ = publish(prepared)
    row["assessment"] = "Revised supported preparation"
    second, _ = publish(prepared)
    assert first["cases"][0]["version_id"] != second["cases"][0]["version_id"]
    with service.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM filing_preparation_versions WHERE tenant_id=?", (tenant["id"],)).fetchone()[0] == 2


@pytest.mark.parametrize("prepared", [True], indirect=True)
def test_authenticated_manifest_api_downloads_and_tenant_isolation(prepared):
    service, tenant, workspace, _job, row = prepared
    profile = workspace / "company/profile.json"
    values = json.loads(profile.read_text())
    values["simulation"] = {"enabled": True}
    profile.write_text(json.dumps(values))
    publish(prepared)
    subject = service.vault._subject(tenant["id"])
    service.vault.projections.publish(tenant, subject)
    service.vault._issue(subject, tenant["email"])
    token, _ = vault_token(service)
    client = browser_client(service)
    assert client.get("/vault/filings", follow_redirects=False).status_code in (401, 303)
    open_session(client, token)
    response = client.get("/vault/filings")
    assert response.status_code == 200
    case = response.json()["cases"][0]
    assert case["simulation"] is True
    handle = case["artifacts"][0]["handle"]
    download = client.get(f"/vault/downloads/{handle}")
    assert download.status_code == 200 and download.content.startswith(b"%PDF-")
    other = verified_tenant(service, "other@example.com")
    other_subject = service.vault._subject(other["id"])
    service.vault.projections.publish(other, other_subject)
    service.vault._issue(other_subject, other["email"])
    other_token, _ = vault_token(service)
    other_client = browser_client(service)
    open_session(other_client, other_token)
    assert other_client.get("/vault/filings").json()["status"] == "not_assessed"
    assert other_client.get(f"/vault/downloads/{handle}").status_code == 404


@pytest.mark.parametrize("invalid_artifact", [False, True])
def test_email_job_runs_generation_contract_and_publishes_ready_case(prepared, invalid_artifact):
    service, tenant, _workspace, job, row = prepared
    delegate = service.runtime
    observed = []
    if invalid_artifact:
        row["artifacts"][1]["sha256"] = "0" * 64

    class GeneratorRuntime:
        def run(self, job_path, *args, **kwargs):
            payload = json.loads(job_path.read_text())
            assert payload["preparation_context"]["timezone"] == "Europe/Luxembourg"
            assert payload["preparation_context"]["current_date"]
            observed.append(payload["previous_preparations"])
            result = delegate.run(job_path, *args, **kwargs)
            result["filing_preparations"] = [copy.deepcopy(row)]
            if invalid_artifact:
                result["status"] = "ready_for_expert_review"
                result["summary"]["missing_information"] = []
                result["reply"]["body"] = "Everything is ready for human review."
            return result

    service.runtime = GeneratorRuntime()
    processed = service.process_job(job["id"])
    assert processed["status"] == "succeeded", processed
    assert observed == [[]]
    next_job, _ = service.receive_mail(mail("<next-preparation@example.com>", tenant["email"]))
    assert service.process_job(next_job["id"])["status"] == "succeeded"
    assert len(observed[1]) == 1
    with service.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM filing_preparation_versions").fetchone()[0] == 1
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)
    case = client.get("/vault/filings").json()["cases"][0]
    assert (case["state"] == "prepared") is not invalid_artifact
    if invalid_artifact:
        result = service.store.get_job(job["id"])["result"]
        assert result["status"] == "bookkeeping_in_progress"
        assert "Preparation remains incomplete" in result["reply"]["body"]


@pytest.mark.parametrize("kind,scope", [("year_end", "annual_financial_statements"),
                                       ("payroll", "DECSAL"), ("payroll", "payslip_delivery:fixture")])
def test_other_package_kinds_and_precise_scope(prepared, kind, scope):
    row = prepared[-1]
    row.update(kind=kind, scope=scope)
    if scope.startswith("payslip_delivery"):
        row["artifacts"] = row["artifacts"][:1]
    view, _ = publish(prepared)
    assert view["cases"][0]["scope"] == scope
    assert view["cases"][0]["state"] == "prepared"


def test_calendar_period_mismatch_and_duplicate_cases_rejected(prepared):
    row = copy.deepcopy(prepared[-1])
    row["date_to"] = "2026-07-01"
    with pytest.raises(ValueError, match="calendar quarter"):
        Preparation.model_validate(row)
    with pytest.raises(ValueError, match="Duplicate"):
        validated_preparations({"filing_preparations": [prepared[-1], prepared[-1]]})


def test_company_context_change_invalidates_readiness_and_preserves_snapshot(prepared):
    service, tenant, workspace, _job, row = prepared
    view, _ = publish(prepared)
    version = view["cases"][0]["version_id"]
    root = service.settings.data_root / "control/filing-packages" / tenant["id"] / version
    assert (root / row["checks"][0]["evidence"][0]["sha256"]).is_file()
    profile = workspace / "company/profile.json"
    old_bytes = profile.read_bytes()
    assert (root / hashlib.sha256(old_bytes).hexdigest()).read_bytes() == old_bytes
    profile.write_text('{"simulation":{"enabled":true}}')
    current, _ = preparation_view(service.store, service.settings, tenant["id"], workspace,
                                  service.settings.resolved_vault_public_root / "fixture")
    assert current["cases"][0]["state"] == "stale"
    assert current["cases"][0]["review_request_available"]


def test_unsupported_generation_remains_visible_not_ready(prepared):
    row = prepared[-1]
    row.update(kind="tva_annual", scope="annual_tva", state="unsupported", artifacts=[], checks=[],
               blockers=[{"code": "generator_unavailable", "message": "No supported annual TVA generator is available."}])
    view, _ = publish(prepared)
    assert view["cases"][0]["state"] == "unsupported"
    assert not view["cases"][0]["review_request_available"]
