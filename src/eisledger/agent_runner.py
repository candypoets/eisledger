from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .contracts import AgentResult
from .odoo import OdooClient, OdooCredentials, wait_for_company_context

REQUIRED_ONBOARDING_FIELDS = {
    "legal_name": "legal company name",
    "rcs_number": "RCS registration number",
    "vat_number": "Luxembourg VAT number or confirmation that none exists",
    "registered_address": "registered office address",
    "fiscal_year_end": "fiscal year end",
    "vat_filing_frequency": "VAT filing frequency, if registered",
}

CODEX_MODEL = "gpt-6.1-sol"


def codex_execution_profile() -> tuple[str, str | None]:
    """Operator-only comparison setting; never read from job/mail content."""
    comparison = os.getenv("EISLEDGER_ACCEPTANCE_CODEX_MODEL", "")
    effort = os.getenv("EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT", "")
    if not comparison:
        if effort:
            raise ValueError("Acceptance reasoning requires an explicit acceptance model")
        return CODEX_MODEL, "medium"
    effort = effort or "low"
    if (comparison, effort) not in {
        ("gpt-6.1-sol", "medium"), ("gpt-6.1-sol", "low"), ("gpt-5.6-luna", "low"), ("gpt-5.6-luna", "max"), ("gpt-5.6-sol", "low")
    }:
        raise ValueError("Unsupported acceptance model")
    if (os.getenv("EISLEDGER_SIMULATION_MODE") != "1"
            or os.getenv("EISLEDGER_MAIL_MODE") != "mock"):
        raise ValueError("Acceptance model requires the mock-mail simulation deployment")
    return comparison, effort

PAYROLL_CASE_MODEL = "eisledger.lu.payroll.case"
PAYROLL_PACKAGE_MODEL = "eisledger.lu.payroll.review.package"


@dataclass(frozen=True)
class VerifiedPayrollDelivery:
    """Tenant-safe payroll delivery facts re-read from the tenant ledger."""

    case_ids: tuple[int, ...]
    client_document_requests: tuple[str, ...]


def _load_job(job_path: Path) -> tuple[dict[str, Any], Path, dict[str, Any]]:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    workspace = Path(os.getenv("EISLEDGER_WORKSPACE", job["workspace"]))
    profile_path = workspace / "company" / "profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    return job, workspace, profile


def _verified_odoo_context(job: dict[str, Any]) -> dict[str, Any] | None:
    odoo_secret = os.getenv("EISLEDGER_ODOO_SECRET")
    if not odoo_secret:
        return None
    credentials = OdooCredentials.from_file(
        Path(odoo_secret),
        expected_tenant_id=job["tenant"]["id"],
        expected_database=job["tenant"]["odoo_database"],
    )
    return wait_for_company_context(credentials)


def _write_result(
    result: dict[str, Any], job_path: Path, workspace: Path, case_ref: str
) -> dict[str, Any]:
    status_dir = workspace / "reports" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    (status_dir / "latest.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    summary = result.get("summary", {})
    actions = summary.get("actions", [])
    missing = summary.get("missing_information", [])
    observations = [
        observation for preparation in result.get("filing_preparations", [])
        for observation in preparation.get("external_evidence", [])
    ]
    client_reported_submitted = any(item["state"] == "client_reported_submitted" for item in observations)
    externally_submitted = any(item["state"] == "externally_submitted" for item in observations)
    (status_dir / "latest.md").write_text(
        f"# Eisledger status\n\n"
        f"- Case: EIS-{case_ref}\n"
        f"- Status: `{result['status']}`\n"
        f"- Accounting actions: {len(actions)}\n"
        f"- Missing information items: {len(missing)}\n"
        f"- Client-reported submission: {'yes' if client_reported_submitted else 'no'}\n"
        f"- Checked external submission evidence: "
        f"{'yes' if externally_submitted else 'no'}\n",
        encoding="utf-8",
    )
    result_path = job_path.parent / "result.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _validate_codex_result(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise ValueError("Agent result must be a JSON object")
    # Runtime annotations are trusted wrapper output, outside the model-authored schema.
    if not isinstance(result.get("summary"), dict):
        raise ValueError("Agent result summary must be an object")
    result = {**result, "summary": dict(result["summary"])}
    # Older in-flight agents may still emit this redundant hint. Ignore it;
    # concrete record references determine verification, never this boolean.
    result["summary"].pop("payroll_work", None)
    candidate = dict(result)
    if not isinstance(candidate.get("summary"), dict):
        raise ValueError("Agent result summary must be an object")
    summary = dict(candidate["summary"])
    summary.pop("agent_runtime", None)
    if "odoo_context" in summary:
        summary["odoo_context"] = {}
    candidate["summary"] = summary
    AgentResult.model_validate(candidate)
    from .filing_preparation import validated_preparations
    result["filing_preparations"] = [row.model_dump() for row in validated_preparations(result)]
    reply = result.get("reply")
    if not isinstance(reply, dict) or not all(
        isinstance(reply.get(key), str) and reply[key].strip()
        for key in ("subject", "body")
    ):
        raise ValueError("Codex result must contain a non-empty email reply")
    client_reply = f"{reply['subject']}\n{reply['body']}"
    summary = result["summary"]
    payroll_case_ids = summary["payroll_case_ids"]
    if len(set(payroll_case_ids)) != len(payroll_case_ids):
        raise ValueError("Codex result contains duplicate payroll case IDs")
    issue_keys = [(issue["case_id"], issue["issue_id"]) for issue in summary["payroll_client_document_issues"]]
    if len(set(issue_keys)) != len(issue_keys):
        raise ValueError("Codex result contains duplicate payroll client-document issues")
    payroll_packages = summary["payroll_review_packages"]
    package_ids = [package["id"] for package in payroll_packages]
    package_case_ids = [package["case_id"] for package in payroll_packages]
    for package in payroll_packages:
        if package["reference"] in client_reply or package["payload_sha256"] in client_reply:
            raise ValueError("Codex payroll review package details must not appear in the client reply")
    if len(set(package_ids)) != len(package_ids):
        raise ValueError("Codex result contains duplicate payroll review package IDs")
    if len(set(package_case_ids)) != len(package_case_ids):
        raise ValueError("Codex result contains multiple packages for one payroll case")
    payroll_recorded = any(
        isinstance(record, dict)
        and isinstance(record.get("model"), str)
        and (
            record["model"] in {"hr.payslip", "hr.payslip.run"}
            or record["model"].startswith("eisledger.lu.payroll")
        )
        for record in summary["odoo_records"]
    )
    if payroll_recorded and not payroll_case_ids:
        raise ValueError("Payroll records require declared Odoo payroll cases")
    referenced_case_ids = set(package_case_ids)
    referenced_case_ids.update(case_id for case_id, _issue_id in issue_keys)
    if not referenced_case_ids.issubset(set(payroll_case_ids)):
        raise ValueError(
            "Codex payroll packages and client-document issues must reference declared cases"
        )
    if result["status"] == "ready_for_expert_review":
        if summary["missing_information"]:
            raise ValueError(
                "Codex result cannot be ready for expert review with missing information"
            )
        if not payroll_packages and not any(
            row.state == "prepared" for row in validated_preparations(result)
        ):
            raise ValueError("Expert readiness requires a structured prepared filing package")
    payroll_ready = any(row.kind == "payroll" and row.state == "prepared"
                        for row in validated_preparations(result)) or any(
        record["model"] == "eisledger.lu.payroll.review.package"
        and record["action"].lower() in {"prepared", "created", "finalized", "completed", "packaged"}
        for record in summary["odoo_records"]
    )
    if payroll_ready:
        if not payroll_packages:
            raise ValueError(
                "Payroll readiness requires an immutable review package reference"
            )
        if not payroll_case_ids:
            raise ValueError(
                "Payroll readiness requires declared Odoo payroll cases"
            )
    return result


def has_payroll_references(result: dict[str, Any]) -> bool:
    """Whether this result declares payroll evidence that needs ledger verification."""
    summary = result["summary"]
    return bool(summary["payroll_case_ids"] or summary["payroll_client_document_issues"]
                or summary["payroll_review_packages"])


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _many2one_id(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    if (
        isinstance(value, (list, tuple))
        and value
        and isinstance(value[0], int)
        and not isinstance(value[0], bool)
        and value[0] > 0
    ):
        return value[0]
    return None


def _valid_digest(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _assert_packaged_payslip_artifacts(
    payslip: Any, *, period_end: Any, issue_codes: set[str]
) -> None:
    if not isinstance(payslip, dict):
        raise ValueError("Odoo payroll review package has no payslip snapshot")
    if payslip.get("state") != "done" or payslip.get("history_locked") is not True:
        raise ValueError("Odoo payroll review package payslip is not finalized and locked")
    for key in (
        "calculation_trace",
        "statutory_input",
        "statutory_result",
        "subject_snapshot",
        "exception_payload",
    ):
        artifact = payslip.get(key)
        if (
            not isinstance(artifact, dict)
            or artifact.get("valid_json") is not True
            or artifact.get("canonical") is not True
            or not _valid_digest(artifact.get("sha256"))
        ):
            raise ValueError(
                f"Odoo payroll review package has an invalid {key.replace('_', ' ')} artifact"
            )
    accounting = payslip.get("accounting")
    if (
        not isinstance(accounting, dict)
        or accounting.get("state") != "posted"
        or accounting.get("balanced") is not True
        or _many2one_id(accounting.get("move_id")) is None
    ):
        raise ValueError(
            "Odoo payroll review package does not contain posted balanced accounting"
        )
    pdf = payslip.get("payslip_pdf")
    if (
        not isinstance(pdf, dict)
        or pdf.get("mimetype") != "application/pdf"
        or pdf.get("digest_matches") is not True
        or not _valid_digest(pdf.get("recorded_sha256"))
        or pdf.get("actual_sha256") != pdf.get("recorded_sha256")
    ):
        raise ValueError(
            "Odoo payroll review package does not contain a digest-verified payslip PDF"
        )

    if "payroll_batch_declarations_deferred_for_client_input" in issue_codes:
        required_declarations: set[str] = set()
    else:
        required_declarations = {"RTS_REVIEW"}
        required_declarations.add(
            "DECSAL_REVIEW"
            if "decsal_not_yet_eligible" in issue_codes
            else "DECSAL"
        )
        if isinstance(period_end, str) and re.fullmatch(
            r"\d{4}-12-\d{2}", period_end
        ):
            required_declarations.add("ECSP_PREPARATION")
    declarations = payslip.get("declaration_artifacts")
    if not isinstance(declarations, list):
        raise ValueError("Odoo payroll review package has no declaration artifacts")
    payslip_id = payslip.get("id")
    for declaration_type in sorted(required_declarations):
        valid = False
        for declaration in declarations:
            if (
                not isinstance(declaration, dict)
                or declaration.get("type") != declaration_type
            ):
                continue
            attachment = declaration.get("artifact")
            selected_ids = declaration.get("selected_payslip_ids")
            source = declaration.get("source")
            review_preview_labeled = (
                declaration_type != "DECSAL_REVIEW"
                or (
                    isinstance(source, dict)
                    and isinstance(source.get("format"), str)
                    and "NOT SUBMISSION-ELIGIBLE" in source["format"]
                )
            )
            if (
                declaration.get("state") in {"prepared", "reviewed"}
                and isinstance(attachment, dict)
                and _valid_digest(attachment.get("sha256"))
                and isinstance(attachment.get("mimetype"), str)
                and bool(attachment["mimetype"].strip())
                and isinstance(selected_ids, list)
                and payslip_id in selected_ids
                and declaration.get("excluded_payslip_count") == 0
                and declaration.get("included_payslip_count") == len(selected_ids)
                and review_preview_labeled
            ):
                valid = True
                break
        if not valid:
            raise ValueError(
                f"Odoo payroll review package is missing required {declaration_type} artifacts"
            )


def verify_payroll_result_against_odoo(
    result: dict[str, Any], client: OdooClient
) -> VerifiedPayrollDelivery:
    """Re-read every declared payroll case/package before client delivery.

    The model result supplies only record identities. Odoo remains authoritative
    for issue category, client-safe request text, readiness and packaged artifacts.
    """

    result = _validate_codex_result(result)
    summary = result["summary"]
    if not has_payroll_references(result):
        return VerifiedPayrollDelivery((), ())
    case_ids = tuple(summary["payroll_case_ids"])
    if not case_ids:
        raise ValueError("Payroll work must identify at least one Odoo payroll case")

    inspection = client.execute_kw(PAYROLL_CASE_MODEL, "inspect", [list(case_ids)])
    if (
        not isinstance(inspection, dict)
        or inspection.get("schema_version") != 1
        or not isinstance(inspection.get("cases"), list)
    ):
        raise ValueError("Odoo returned an invalid payroll case inspection")
    cases: dict[int, dict[str, Any]] = {}
    for case in inspection["cases"]:
        if not isinstance(case, dict):
            raise ValueError("Odoo returned an invalid payroll case record")
        case_id = case.get("id")
        if (
            not isinstance(case_id, int)
            or isinstance(case_id, bool)
            or case_id <= 0
            or case_id in cases
        ):
            raise ValueError("Odoo returned an invalid or duplicate payroll case ID")
        cases[case_id] = case
    if set(cases) != set(case_ids):
        raise ValueError("One or more declared Odoo payroll cases do not exist")

    actual_client_issues: dict[tuple[int, int], str] = {}
    issues_by_case: dict[int, list[dict[str, Any]]] = {}
    for case_id in case_ids:
        attempt = cases[case_id].get("latest_attempt")
        issues = attempt.get("issues") if isinstance(attempt, dict) else None
        if (
            not isinstance(attempt, dict)
            or not isinstance(attempt.get("id"), int)
            or isinstance(attempt.get("id"), bool)
            or attempt["id"] <= 0
            or not _valid_digest(attempt.get("payload_sha256"))
            or not isinstance(issues, list)
        ):
            raise ValueError("Odoo payroll case has no inspectable latest attempt")
        issues_by_case[case_id] = issues
        for issue in issues:
            if not isinstance(issue, dict):
                raise ValueError("Odoo payroll case has an invalid structured issue")
            issue_id = issue.get("id")
            category = issue.get("category")
            request = issue.get("client_email_request")
            if (
                not isinstance(issue_id, int)
                or isinstance(issue_id, bool)
                or issue_id <= 0
                or category
                not in {"client_document", "agent_action", "professional_review"}
            ):
                raise ValueError("Odoo payroll case has an invalid structured issue")
            if category != "client_document":
                if request not in (None, False, ""):
                    raise ValueError(
                        "Odoo autonomous/reviewer issue contains client email text"
                    )
                continue
            if not isinstance(request, str) or not request.strip():
                raise ValueError(
                    "Odoo client-document issue lacks a valid client email request"
                )
            key = (case_id, issue_id)
            if key in actual_client_issues:
                raise ValueError("Odoo returned a duplicate payroll client-document issue")
            actual_client_issues[key] = request.strip().replace("\r", "")
        has_client_issues = any(key[0] == case_id for key in actual_client_issues)
        expected_client_state = "needed" if has_client_issues else "not_needed"
        if cases[case_id].get("client_input_state") != expected_client_state:
            raise ValueError(
                "Odoo payroll client-input state does not match its latest issues"
            )

    declared_client_issues = {
        (issue["case_id"], issue["issue_id"])
        for issue in summary["payroll_client_document_issues"]
    }
    if declared_client_issues != set(actual_client_issues):
        raise ValueError(
            "Payroll client-document references do not match unresolved Odoo issues"
        )

    packages = summary["payroll_review_packages"]
    reported_packages = {package["id"]: package for package in packages}
    package_records: dict[int, dict[str, Any]] = {}
    if reported_packages:
        fields = [
            "id",
            "name",
            "case_id",
            "attempt_id",
            "payslip_id",
            "version",
            "state",
            "payload_json",
            "payload_sha256",
            "issue_ids",
        ]
        records = client.execute_kw(
            PAYROLL_PACKAGE_MODEL,
            "read",
            [list(reported_packages), fields],
        )
        if not isinstance(records, list):
            raise ValueError("Odoo returned an invalid payroll review package response")
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("Odoo returned an invalid payroll review package record")
            package_id = record.get("id")
            if (
                not isinstance(package_id, int)
                or isinstance(package_id, bool)
                or package_id <= 0
                or package_id in package_records
            ):
                raise ValueError(
                    "Odoo returned an invalid or duplicate payroll review package ID"
                )
            package_records[package_id] = record
        if set(package_records) != set(reported_packages):
            raise ValueError("One or more declared Odoo payroll review packages do not exist")

    for package_id, reported in reported_packages.items():
        record = package_records[package_id]
        case_id = _many2one_id(record.get("case_id"))
        if case_id != reported["case_id"] or case_id not in cases:
            raise ValueError("Odoo payroll review package belongs to another case")
        case = cases[case_id]
        latest_package = case.get("latest_review_package")
        if (
            not isinstance(latest_package, dict)
            or latest_package.get("id") != package_id
            or latest_package.get("version") != record.get("version")
            or latest_package.get("state") != "ready_for_expert_review"
            or latest_package.get("payload_sha256") != reported["payload_sha256"]
        ):
            raise ValueError("Declared payroll review package is not the case's ready package")
        if (
            record.get("name") != reported["reference"]
            or record.get("state") != reported["state"]
            or record.get("payload_sha256") != reported["payload_sha256"]
        ):
            raise ValueError("Declared payroll review package metadata does not match Odoo")
        if case.get("expert_review_readiness") not in {"ready", "ready_with_exceptions"}:
            raise ValueError("Odoo payroll case is not ready for professional review")
        if case.get("client_input_state") != "not_needed":
            raise ValueError("Odoo payroll case still needs a client document")
        latest_attempt = case.get("latest_attempt")
        if not isinstance(latest_attempt, dict):
            raise ValueError("Odoo payroll review package has no associated latest attempt")
        if _many2one_id(record.get("attempt_id")) != latest_attempt.get("id"):
            raise ValueError(
                "Odoo payroll review package is not associated with the latest attempt"
            )
        current_issues = issues_by_case[case_id]
        if any(
            issue.get("category") in {"client_document", "agent_action"}
            for issue in current_issues
        ):
            raise ValueError("Odoo payroll case still has autonomous or client work outstanding")
        issue_ids = record.get("issue_ids")
        expected_issue_ids = [issue.get("id") for issue in current_issues]
        if not isinstance(issue_ids, list) or set(issue_ids) != set(expected_issue_ids):
            raise ValueError(
                "Odoo payroll review package does not contain the latest case issues"
            )

        payload_json = record.get("payload_json")
        if not isinstance(payload_json, str):
            raise ValueError("Odoo payroll review package has no immutable payload")
        actual_digest = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        if actual_digest != record.get("payload_sha256"):
            raise ValueError("Odoo payroll review package payload digest does not match")
        try:
            payload = json.loads(payload_json)
        except json.JSONDecodeError as error:
            raise ValueError("Odoo payroll review package payload is not JSON") from error
        if _canonical_json(payload) != payload_json:
            raise ValueError("Odoo payroll review package payload is not canonical JSON")
        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != 1
            or payload.get("kind") != "eisledger_lu_payroll_expert_review_package"
            or payload.get("review_status")
            != "ready_for_expert_review_not_reviewed_or_submitted"
        ):
            raise ValueError("Odoo payroll review package payload has an invalid contract")
        payload_case = payload.get("case")
        payload_attempt = payload.get("attempt")
        if (
            not isinstance(payload_case, dict)
            or payload_case.get("id") != case_id
            or payload.get("version") != record.get("version")
            or payload_case.get("preparation_state") != case.get("preparation_state")
            or payload_case.get("client_input_state") != case.get("client_input_state")
            or payload_case.get("expert_review_readiness")
            != case.get("expert_review_readiness")
            or not isinstance(payload_attempt, dict)
            or payload_attempt.get("id") != latest_attempt.get("id")
            or payload_attempt.get("payload_sha256")
            != latest_attempt.get("payload_sha256")
        ):
            raise ValueError(
                "Odoo payroll review package is not associated with current case readiness"
            )
        payload_payslip = payload.get("payslip")
        if not isinstance(payload_payslip, dict):
            raise ValueError("Odoo payroll review package has no payslip snapshot")
        if _canonical_json(payload_payslip) != _canonical_json(case.get("payslip")):
            raise ValueError(
                "Odoo payroll review package payslip is not the current case artifact"
            )
        if _many2one_id(record.get("payslip_id")) != payload_payslip.get("id"):
            raise ValueError("Odoo payroll review package points to another payslip")
        issue_codes = {
            str(issue.get("code"))
            for issue in current_issues
            if isinstance(issue.get("code"), str)
        }
        _assert_packaged_payslip_artifacts(
            payload_payslip,
            period_end=(case.get("period") or {}).get("to")
            if isinstance(case.get("period"), dict)
            else None,
            issue_codes=issue_codes,
        )

    requests: list[str] = []
    for key in sorted(actual_client_issues):
        request = actual_client_issues[key]
        if request not in requests:
            requests.append(request)
    return VerifiedPayrollDelivery(case_ids, tuple(requests))


def _pipeline_command(
    final_path: Path, *, model: str, effort: str, workspace: Path, output_schema: Path
) -> list[str]:
    """One fresh staged-pipeline session; model and effort come from prd.json "runs"."""
    return [
        "codex", "exec", "--cd", str(workspace), "--color", "never",
        "--model", model, "--skip-git-repo-check",
        "--dangerously-bypass-approvals-and-sandbox", "--ignore-user-config", "--json",
        "--output-schema", str(output_schema), "--output-last-message", str(final_path),
        "-c", f'model_reasoning_effort="{effort}"', "-",
    ]


def _run_codex_job(
    job: dict[str, Any], job_path: Path, workspace: Path, context: dict[str, Any] | None
) -> dict[str, Any]:
    """The staged pipeline: one fixed prd.json loop of code and model stories."""
    from .pipeline.runner import StoppedAfterStory, run_pipeline
    client = None
    if context is not None:
        credentials = OdooCredentials.from_file(
            Path(os.environ.get("EISLEDGER_ODOO_SECRET", "/run/secrets/odoo.json")),
            expected_tenant_id=job["tenant"]["id"], expected_database=job["tenant"]["odoo_database"],
        )
        client = OdooClient(credentials, timeout=120)
    (job_path.parent / "codex-model.json").write_text(
        json.dumps({"runner": "eisledger.pipeline", "models_from": "prd.json"}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    try:
        result = run_pipeline(
            job_path.parent, workspace, job, client, _pipeline_command,
            # Only the orchestrator-owned tenant flag enables synthetic evidence.
            simulation_mode=job.get("tenant", {}).get("simulation_mode") is True,
        )
        result = _validate_codex_result(result)
    except StoppedAfterStory:
        raise   # a bench stop is not a failure: nothing to recover
    except Exception as error:
        from .job_recovery import preserve
        try:
            preserve(job_path.parent, workspace, job, client, error)
        except Exception as recovery_error:
            (job_path.parent / 'recovery-failure.json').write_text(json.dumps({
                'state': 'recovery_required', 'error_type': type(recovery_error).__name__,
                'accepted_result': False}) + '\n')
        raise
    result["summary"]["odoo_context"] = context
    result["summary"]["agent_runtime"] = "codex-pipeline"
    return result


def _run_deterministic_job(
    job: dict[str, Any], profile: dict[str, Any], context: dict[str, Any] | None
) -> dict[str, Any]:
    missing = [label for key, label in REQUIRED_ONBOARDING_FIELDS.items() if not profile.get(key)]
    attachments = job["message"].get("attachments", [])
    case_ref = job["id"].split("_", 1)[-1][:8].upper()
    if missing:
        status = "needs_client_input"
        missing_lines = "\n".join(f"- {item}" for item in missing)
        body = (
            f"Hello,\n\nI opened Eisledger case EIS-{case_ref} and preserved your message"
            f" with {len(attachments)} attachment(s).\n\n"
            "To configure the Luxembourg accounting workspace, please reply with:\n"
            f"{missing_lines}\n\nNo accounting entry or filing has been submitted. Documents "
            "with incomplete accounting facts will remain under review.\n\nEisledger"
        )
    else:
        status = "bookkeeping_in_progress"
        body = (
            f"Hello,\n\nEisledger case EIS-{case_ref} received your message and "
            f"{len(attachments)} attachment(s). The documents are queued for accounting "
            "classification and reconciliation. No filing has been submitted.\n\nEisledger"
        )
    return {
        "status": status,
        "schema_version": 2,
        "filing_preparations": [],
        "reply": {
            "subject": f"Re: [EIS-{case_ref}] {job['message']['subject']}",
            "body": body,
        },
        "summary": {
            "actions": [f"Preserved {len(attachments)} attachment(s)"],
            "missing_information": missing,
            "odoo_records": [],
            "risks": [],
            "payroll_case_ids": [],
            "payroll_client_document_issues": [],
            "payroll_review_packages": [],
            "odoo_context": context,
            "agent_runtime": "deterministic",
        },
    }


def run_job(job_path: Path) -> dict[str, Any]:
    job, workspace, profile = _load_job(job_path)
    context = _verified_odoo_context(job)
    engine = os.getenv("EISLEDGER_AGENT_ENGINE", "deterministic")
    if engine == "codex":
        result = _run_codex_job(job, job_path, workspace, context)
    elif engine == "deterministic":
        result = _run_deterministic_job(job, profile, context)
    else:
        raise ValueError(f"Unknown Eisledger agent engine: {engine}")
    case_ref = job["id"].split("_", 1)[-1][:8].upper()
    return _write_result(result, job_path, workspace, case_ref)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one Eisledger tenant accounting job")
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    # First, before any job input is read: become the runner uid; sessions run as
    # another uid that cannot read the Odoo secret or the Jev key.
    from .pipeline.isolation import enter_runner
    enter_runner()
    from .pipeline.runner import StoppedAfterStory
    try:
        run_job(args.job)
    except StoppedAfterStory as stop:
        # Bench mode (run.json "stop_after"): no result.json, the job folder is the output.
        (args.job.parent / "bench-stop.json").write_text(
            json.dumps({"story": stop.story_id, "status": stop.status}) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
