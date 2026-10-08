from __future__ import annotations

import base64
import json
import threading
import time
from dataclasses import replace
from pathlib import Path

from eisledger.agent_runner import VerifiedPayrollDelivery, run_job
from eisledger.config import Settings
from eisledger.models import MockMail
from eisledger.runtime import LocalAgentRuntime
from eisledger.service import EisledgerService


def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_root=tmp_path,
        host_data_root=tmp_path,
        agent_image="unused",
        agent_runtime="local",
        agent_engine="deterministic",
        agent_network="none",
        agent_egress_network=None,
        agent_timeout_seconds=30,
        host_codex_home=tmp_path / "codex",
        odoo_provisioner="mock",
        odoo_url="http://odoo.invalid:8069",
        odoo_api_network="eisledger-odoo-api",
        odoo_bootstrap_image="unused",
        odoo_bootstrap_network="unused",
        odoo_host_env_file=tmp_path / "odoo.env",
        odoo_host_addons=tmp_path / "addons",
        odoo_host_data=tmp_path / "data",
        workspace_uid=None,
        workspace_gid=None,
    )


def mail(message_id: str, sender: str = "client@example.com") -> MockMail:
    return MockMail.model_validate(
        {
            "message_id": message_id,
            "from": sender,
            "subject": "Q2 documents",
            "text": "Please review the attached invoice.",
            "attachments": [
                {
                    "filename": "invoice.pdf",
                    "content_type": "application/pdf",
                    "content_base64": base64.b64encode(b"synthetic invoice").decode(),
                }
            ],
        }
    )


def test_bootstrap_process_and_persist(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    service.create_client("client@example.com")
    job, created = service.receive_mail(mail("<one@example>"))
    assert created is True
    completed = service.process_job(job["id"])
    assert completed["status"] == "succeeded"
    tenant = service.store.tenant_by_email("client@example.com")
    assert tenant["status"] == "needs_client_input"
    assert tenant["odoo_database"].startswith("acct_tnt_")
    assert (service.workspaces.workspace(tenant["id"]) / "reports/status/latest.json").exists()
    assert len(service.store.list_outbound(tenant["id"])) == 1
    assert service.store.list_verification_outbound() == []


def test_orchestrator_report_policy_reaches_every_job(tmp_path: Path) -> None:
    service = EisledgerService(replace(settings(tmp_path), auto_prepare_reports=True))
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<auto-reports@example>"))
    assert service.process_job(job["id"])["status"] == "succeeded"
    payload = json.loads((service.workspaces.job_directory(job["id"]) / "job.json").read_text())
    assert payload["vault_requests"] == [
        {"kind": "year_end", "policy": "ledger_activity"},
        {"kind": "vat", "policy": "ledger_activity"},
    ]


class PreparedPayrollRuntime:
    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        return {
            "status": "ready_for_expert_review",
            "schema_version": 2,
            "filing_preparations": [],
            "reply": {
                "subject": "Payroll preparation update",
                "body": "The payroll preparation is complete. We will contact you about the next step.",
            },
            "summary": {
                "actions": ["Prepared the immutable payroll review package"],
                "missing_information": [],
                "odoo_records": [
                    {
                        "model": "eisledger.lu.payroll.review.package",
                        "reference": "Payroll review — January 2026 — v1",
                        "action": "prepared",
                    }
                ],
                "risks": [],
                "payroll_work": True,
                "payroll_case_ids": [41],
                "payroll_client_document_issues": [],
                "payroll_review_packages": [
                    {
                        "model": "eisledger.lu.payroll.review.package",
                        "id": 91,
                        "case_id": 41,
                        "reference": "Payroll review — January 2026 — v1",
                        "state": "ready_for_expert_review",
                        "payload_sha256": "b" * 64,
                    }
                ],
                "odoo_context": {},
            },
        }


def test_payroll_expert_package_stays_internal_to_separate_handoff(
    tmp_path: Path, monkeypatch
) -> None:
    service = EisledgerService(settings(tmp_path), runtime=PreparedPayrollRuntime())
    ledger_client = object()
    monkeypatch.setattr(service, "_payroll_odoo_client", lambda tenant: ledger_client)
    verified: list[tuple[dict, object]] = []

    def verify(result: dict, client: object) -> VerifiedPayrollDelivery:
        verified.append((result, client))
        return VerifiedPayrollDelivery((41,), ())

    monkeypatch.setattr("eisledger.service.verify_payroll_result_against_odoo", verify)
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<payroll-handoff@example>"))

    assert service.process_job(job["id"])["status"] == "succeeded"

    outbound = service.store.list_outbound(job["tenant_id"])
    assert len(outbound) == 1
    assert outbound[0]["recipient"] == "client@example.com"
    assert verified and verified[0][1] is ledger_client
    assert "Payroll review — January 2026 — v1" not in outbound[0]["body"]
    assert "b" * 64 not in outbound[0]["body"]
    assert outbound[0]["body"] == service.store.get_job(job["id"])["result"]["reply"]["body"]
    stored_result = service.store.get_job(job["id"])["result"]
    package = stored_result["summary"]["payroll_review_packages"][0]
    assert package["reference"] == "Payroll review — January 2026 — v1"
    assert package["payload_sha256"] == "b" * 64


class PayrollClientDocumentRuntime(PreparedPayrollRuntime):
    def run(self, *args, **kwargs) -> dict:
        result = super().run(*args, **kwargs)
        result["status"] = "needs_client_input"
        result["reply"] = {
            "subject": "Your accounting update",
            "body": "Your supplier invoice is recorded. Please send the employee's current tax card so I can finish their payroll.",
        }
        result["summary"]["missing_information"] = ["Employee tax card"]
        result["summary"]["payroll_client_document_issues"] = [
            {"case_id": 41, "issue_id": 72}
        ]
        result["summary"]["payroll_review_packages"] = []
        return result


def test_service_preserves_agent_wording_for_verified_payroll_document_request(
    tmp_path: Path, monkeypatch
) -> None:
    service = EisledgerService(settings(tmp_path), runtime=PayrollClientDocumentRuntime())
    monkeypatch.setattr(service, "_payroll_odoo_client", lambda tenant: object())
    odoo_request = "Please provide the current employee tax card."
    monkeypatch.setattr(
        "eisledger.service.verify_payroll_result_against_odoo",
        lambda result, client: VerifiedPayrollDelivery((41,), (odoo_request,)),
    )
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<payroll-client-document@example>"))

    assert service.process_job(job["id"])["status"] == "succeeded"

    outbound = service.store.list_outbound(job["tenant_id"])
    assert len(outbound) == 1
    assert outbound[0]["body"] == service.store.get_job(job["id"])["result"]["reply"]["body"]
    assert "supplier invoice is recorded" in outbound[0]["body"]
    assert "employee's current tax card" in outbound[0]["body"]
    assert odoo_request not in outbound[0]["body"]
    assert "agent_action" not in outbound[0]["body"]
    assert "professional_review" not in outbound[0]["body"]
    assert "Internal reviewer" not in outbound[0]["subject"]


def test_workspace_prepares_all_agent_write_roots(tmp_path: Path, monkeypatch) -> None:
    configured = replace(settings(tmp_path), workspace_uid=10001, workspace_gid=10001)
    ownership: list[Path] = []
    monkeypatch.setattr("eisledger.workspace.os.chown", lambda path, uid, gid: ownership.append(path))

    service = EisledgerService(configured)
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<ownership@example>"))
    tenant = service.store.get_tenant(job["tenant_id"])
    workspace = service.workspaces.workspace(tenant["id"])
    service.workspaces.prepare_for_agent(tenant["id"])

    assert workspace in ownership
    assert workspace / "reports" in ownership


def test_duplicate_message_is_idempotent(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    service.create_client("client@example.com")
    first, created = service.receive_mail(mail("<duplicate@example>"))
    second, duplicate_created = service.receive_mail(mail("<duplicate@example>"))
    assert created is True
    assert duplicate_created is False
    assert first["id"] == second["id"]
    service.process_job(first["id"])
    assert len(service.store.list_outbound(first["tenant_id"])) == 1


def test_known_tenant_verify_business_text_is_an_accounting_job(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    service.create_client("client@example.com")
    business_mail = mail("<verify-reference@example>")
    business_mail.text = "VERIFY vendor_reference\nPlease reconcile this supplier."

    first, created = service.receive_mail(business_mail)
    duplicate, duplicate_created = service.receive_mail(business_mail)

    assert created is True
    assert duplicate_created is False
    assert duplicate["id"] == first["id"]
    with service.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM onboarding_inbound_messages"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM verification_challenges"
        ).fetchone()[0] == 0
    assert service.store.list_verification_outbound() == []


def test_duplicate_id_cannot_cross_tenants_or_replace_evidence(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    service.create_client("a@example.com")
    service.create_client("b@example.com")
    first, _ = service.receive_mail(mail("<shared@example>", "a@example.com"))
    original = service.store.get_message(first["message_id"])
    try:
        service.receive_mail(mail("<shared@example>", "b@example.com"))
    except ValueError as exc:
        assert "another routing identity" in str(exc)
    else:
        raise AssertionError("Cross-tenant Message-ID collision should fail")
    preserved = service.store.get_message(first["message_id"])
    assert preserved["sender"] == original["sender"]
    assert preserved["attachments"] == original["attachments"]
    assert list((tmp_path / "control" / "mail-quarantine").rglob("*.eml"))


class ConcurrencyRuntime:
    def __init__(self) -> None:
        self.guard = threading.Lock()
        self.active = 0
        self.maximum = 0

    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        with self.guard:
            self.active += 1
            self.maximum = max(self.maximum, self.active)
        time.sleep(0.1)
        try:
            return run_job(job_path)
        finally:
            with self.guard:
                self.active -= 1


def test_jobs_are_serialized_per_tenant(tmp_path: Path) -> None:
    runtime = ConcurrencyRuntime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    service.create_client("client@example.com")
    first, _ = service.receive_mail(mail("<first@example>"))
    second, _ = service.receive_mail(mail("<second@example>"))
    threads = [
        threading.Thread(target=service.process_job, args=(first["id"],)),
        threading.Thread(target=service.process_job, args=(second["id"],)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert runtime.maximum == 1
    assert service.store.get_job(first["id"])["status"] == "succeeded"
    assert service.store.get_job(second["id"])["status"] == "succeeded"


def test_later_recovery_thread_does_not_block_earlier_job(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path), runtime=ConcurrencyRuntime())
    service.create_client("client@example.com")
    first, _ = service.receive_mail(mail("<first-recovery@example>"))
    second, _ = service.receive_mail(mail("<second-recovery@example>"))
    later = threading.Thread(target=service.process_job, args=(second["id"],), daemon=True)
    earlier = threading.Thread(target=service.process_job, args=(first["id"],), daemon=True)
    later.start()
    time.sleep(0.05)
    earlier.start()
    earlier.join(timeout=5)
    later.join(timeout=5)
    assert not earlier.is_alive() and not later.is_alive()
    assert service.store.get_job(first["id"])["status"] == "succeeded"
    assert service.store.get_job(second["id"])["status"] == "succeeded"


def test_different_emails_receive_distinct_tenants(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    service.create_client("a@example.com")
    service.create_client("b@example.com")
    first, _ = service.receive_mail(mail("<a@example>", "a@example.com"))
    second, _ = service.receive_mail(mail("<b@example>", "b@example.com"))
    assert first["tenant_id"] != second["tenant_id"]
    tenant_a = service.store.get_tenant(first["tenant_id"])
    tenant_b = service.store.get_tenant(second["tenant_id"])
    assert tenant_a["workspace"] != tenant_b["workspace"]
    assert tenant_a["odoo_database"] != tenant_b["odoo_database"]


def test_running_job_is_recovered_after_restart(tmp_path: Path) -> None:
    service = EisledgerService(settings(tmp_path))
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<recover@example>"))
    assert service.store.start_job(job["id"]) is True
    assert service.store.get_job(job["id"])["status"] == "running"
    assert service.store.recoverable_jobs() == [job["id"]]
    assert service.store.get_job(job["id"])["status"] == "queued"


def test_mixed_accounting_reply_survives_real_payroll_verification_and_retry(tmp_path, monkeypatch):
    import copy
    from email import policy
    from email.parser import BytesParser
    from test_agent_runner import _ready_payroll_contract

    result, odoo = _ready_payroll_contract()
    result["filing_preparations"] = []
    result["reply"] = {
        "subject": "Your January accounting",
        "body": "January payroll is prepared and the payslips are available. "
                "I also recorded supplier invoice INV-204 and matched its payment. "
                "Nothing further is needed from you for these items.",
    }
    result["summary"]["odoo_records"].append(
        {"model": "account.move", "reference": "INV-204", "action": "posted"}
    )

    class Runtime:
        calls = 0

        def run(self, *args):
            self.calls += 1
            return copy.deepcopy(result)

    runtime = Runtime()
    service = EisledgerService(settings(tmp_path), runtime=runtime)
    monkeypatch.setattr(service, "_payroll_odoo_client", lambda tenant: odoo)
    service.create_client("client@example.com")
    incoming = mail("<mixed-payroll-invoice@example>")
    job, _ = service.receive_mail(incoming)
    assert service.process_job(job["id"])["status"] == "succeeded"
    replay, created = service.receive_mail(incoming)
    assert not created and replay["id"] == job["id"]
    assert service.process_job(replay["id"])["status"] == "succeeded"
    assert runtime.calls == 1
    assert [(model, method) for model, method, _ in odoo.calls] == [
        ("eisledger.lu.payroll.case", "inspect"),
        ("eisledger.lu.payroll.review.package", "read"),
    ]
    replies = service.store.list_outbound(job["tenant_id"])
    assert len(replies) == 1
    assert replies[0]["body"] == result["reply"]["body"]
    raw = service.workspaces.read_outbound(job["tenant_id"], replies[0]["raw_path"])
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert message.get_body(("plain",)).get_content().strip() == result["reply"]["body"]
    html = message.get_body(("html",)).get_content()
    assert "January payroll is prepared" in html and "INV-204" in html


def test_failed_payroll_verification_sends_reply_with_review_notice(tmp_path, monkeypatch):
    import copy
    from test_agent_runner import _ready_payroll_contract

    result, odoo = _ready_payroll_contract()
    result["filing_preparations"] = []
    odoo.packages[0]["payload_sha256"] = "0" * 64
    result["reply"]["body"] += " Supplier invoice INV-204 was recorded."

    class Runtime:
        def run(self, *args):
            return copy.deepcopy(result)

    service = EisledgerService(settings(tmp_path), runtime=Runtime())
    monkeypatch.setattr(service, "_payroll_odoo_client", lambda tenant: odoo)
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<invalid-payroll-package@example>"))
    completed = service.process_job(job["id"])
    assert completed["status"] == "succeeded"
    assert completed["result"]["status"] == "bookkeeping_in_progress"
    assert any("needs_review" in risk and "does not match Odoo" in risk
               for risk in completed["result"]["summary"]["risks"])
    replies = service.store.list_outbound(job["tenant_id"])
    assert len(replies) == 1
    assert "Payroll review notice" in replies[0]["body"]
    assert "Supplier invoice INV-204 was recorded." in replies[0]["body"]
    assert result["reply"]["body"] in replies[0]["body"]


def test_runtime_failure_still_queues_one_client_reply(tmp_path):
    class Runtime:
        def run(self, *args):
            raise RuntimeError("private internal error")

    service = EisledgerService(settings(tmp_path), runtime=Runtime())
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<runtime-failure@example>"))
    assert service.process_job(job["id"])["status"] == "failed"
    service.process_job(job["id"])
    replies = service.store.list_outbound(job["tenant_id"])
    assert len(replies) == 1
    assert "could not finish" in replies[0]["body"]
    assert "private internal error" not in replies[0]["body"]


def test_failed_job_retry_preserves_unsent_notice_and_sends_distinct_reply(tmp_path):
    class FailingRuntime:
        def run(self, *args):
            raise RuntimeError("temporary runtime failure")

    service = EisledgerService(settings(tmp_path), runtime=FailingRuntime())
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<retry-after-failure@example>"))
    assert service.process_job(job["id"])["status"] == "failed"
    failure = service.store.list_outbound(job["tenant_id"])[0]
    assert failure["delivery_status"] == "pending"

    service.store.retry_failed_job(job["id"])
    assert service.store.get_outbound(failure["id"])["delivery_status"] == "superseded"
    assert service.process_job(job["id"])["status"] == "failed"
    service.store.retry_failed_job(job["id"])
    service.runtime = LocalAgentRuntime("deterministic")
    assert service.process_job(job["id"])["status"] == "succeeded"

    replies = service.store.list_outbound(job["tenant_id"])
    assert len(replies) == 2
    recovered = next(reply for reply in replies if reply["id"] != failure["id"])
    assert recovered["delivery_status"] == "pending"
    assert recovered["external_message_id"] != failure["external_message_id"]
    assert recovered["body"] != failure["body"]
    assert service.store.claim_delivery()["id"] == recovered["id"]


def test_tenant_jobs_claim_in_received_order(tmp_path):
    service = EisledgerService(settings(tmp_path))
    service.create_client("client@example.com")
    first, _ = service.receive_mail(mail("<first-in-order@example>"))
    second, _ = service.receive_mail(mail("<second-in-order@example>"))
    assert not service.store.start_job(second["id"])
    assert service.store.start_job(first["id"])
    assert not service.store.start_job(second["id"])
    service.store.finish_job(first["id"], {})
    assert service.store.start_job(second["id"])


def test_recovered_worker_keeps_original_job_and_workspace_inputs(tmp_path, monkeypatch):
    service = EisledgerService(settings(tmp_path))
    service.create_client("client@example.com")
    job, _ = service.receive_mail(mail("<preserved-worker@example>"))
    assert service.process_job(job["id"])["status"] == "succeeded"
    job_path = service.workspaces.job_directory(job["id"]) / 'job.json'
    original = job_path.read_bytes()
    with service.store.connect() as connection:
        connection.execute("UPDATE jobs SET status = 'queued' WHERE id = ?", (job['id'],))
    monkeypatch.setattr(service.runtime, 'has_existing_worker', lambda *args: True, raising=False)
    monkeypatch.setattr(service.workspaces, 'prepare_for_agent', lambda *args: (_ for _ in ()).throw(AssertionError('must preserve inputs')))
    service.process_job(job['id'])
    assert job_path.read_bytes() == original
