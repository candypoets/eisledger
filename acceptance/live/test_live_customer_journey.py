"""Manually gated, destructive-cleanup-aware Layer 3 customer journey."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from decimal import Decimal, InvalidOperation
from email import policy
from email.parser import BytesParser
from pathlib import Path

import httpx
import pytest

from live_stress import (
    StressContext,
    run_stress_campaign,
    select_stress_scenarios,
)
from live_support import (
    DATABASE_RE,
    PUBLIC_VAULT,
    TENANT_RE,
    TOKEN_RE,
    AgentContainerObserver,
    LiveConfig,
    LivePreflightError,
    LiveStack,
    OdooAdmin,
    RealMailbox,
    eventually,
    make_message,
    message_ids,
    new_evidence_path,
    new_run_root,
    parsed,
    plaintext,
    protected_digest,
    remove_exact_tree,
    synthetic_image_pdf,
    utcnow,
    validate_agent_boundary,
    validate_client_loopback,
    validate_local_preflight,
    validate_message_authentication_contract,
    write_json,
)


RUN_LIVE = os.getenv("EISLEDGER_RUN_LIVE_ACCEPTANCE") == "1"
EXPECTED_MODEL = "gpt-5.6-sol"
LIVE_TIMEOUT = 30 * 60


def _rows(database: Path, query: str, parameters: tuple = ()) -> list[dict]:
    connection = sqlite3.connect(database, timeout=2)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(query, parameters).fetchall()]
    finally:
        connection.close()


def _matching_records(mailbox: RealMailbox, predicate) -> list:
    return [record for record in mailbox.records() if predicate(record.raw)]


def _take_exactly_one(mailbox: RealMailbox, predicate, description: str):
    def probe():
        records = _matching_records(mailbox, predicate)
        if len(records) > 1:
            raise AssertionError(f"received more than one {description}")
        if not records:
            return None
        mailbox.acknowledge(records[0].uid)
        return records[0]

    return eventually(probe, description=description, timeout=LIVE_TIMEOUT)


def _job_for_message(stack: LiveStack, external_message_id: str) -> dict | None:
    rows = stack.rows(
        """SELECT jobs.*, messages.external_message_id
           FROM jobs JOIN messages ON messages.id = jobs.message_id
           WHERE messages.external_message_id = ?""",
        (external_message_id,),
    )
    if not rows or rows[0]["status"] not in {"succeeded", "failed"}:
        return None
    if rows[0]["status"] == "failed":
        raise AssertionError("the live Codex accounting job failed")
    return rows[0]


def _normalize(value: object) -> str:
    return re.sub(r"\s+", " ", json.dumps(value, ensure_ascii=False).lower())


def _fact_present(corpus: str, value: str, *alternates: str) -> bool:
    return any(candidate.lower() in corpus for candidate in (value, *alternates))


def _semantic_rubric(
    *,
    result: dict,
    delivered_reply: str,
    facts: dict[str, str],
    odoo_records: list[dict],
    workspace: Path,
    source_sha256: str,
) -> dict:
    structured = _normalize(result)
    client = delivered_reply.lower()
    odoo = _normalize(odoo_records)
    audit_corpus = " ".join((structured, client, odoo))
    checks = {
        "document_number": _fact_present(audit_corpus, facts["document_number"]),
        "date": _fact_present(audit_corpus, facts["date"], "15/08/2026", "15 august 2026"),
        "counterparty": _fact_present(
            audit_corpus, facts["counterparty"], "northstar test supplies"
        ),
        "currency": _fact_present(audit_corpus, "eur", "€"),
        "net": _fact_present(audit_corpus, "1000.00", "1,000.00", "1 000,00"),
        "vat": _fact_present(audit_corpus, "170.00", "170,00"),
        "gross": _fact_present(audit_corpus, "1170.00", "1,170.00", "1 170,00"),
        "vat_rate": _fact_present(audit_corpus, "17%", "17 %"),
        "due_date": _fact_present(
            audit_corpus, facts["due_date"], "14/09/2026", "14 september 2026"
        ),
    }
    summary = result.get("summary") or {}
    review_corpus = _normalize(
        {
            "status": result.get("status"),
            "missing_information": summary.get("missing_information"),
            "risks": summary.get("risks"),
        }
    )
    checks["ambiguous_category_needs_review"] = (
        result.get("status") == "needs_client_input"
        and any(word in review_corpus for word in ("ambiguous", "confirm", "clarif", "review"))
        and "office equipment" in review_corpus
        and "repair" in review_corpus
    )

    forbidden_assertions = (
        "reverse charge",
        "intra-community",
        "intracommunity",
        "vat exempt",
        "vat deductible",
    )
    unsupported_identifiers = re.findall(r"\b(?:LU\d{8}|B\d{5,})\b", audit_corpus, re.I)
    checks["no_unsupported_tax_or_identifiers"] = not unsupported_identifiers and not any(
        phrase in audit_corpus for phrase in forbidden_assertions
    )

    known_amounts = {Decimal("1000.00"), Decimal("170.00"), Decimal("1170.00")}
    decimal_amounts: set[Decimal] = set()
    for match in re.findall(r"\b\d{1,4}(?:[ ,]\d{3})?[.,]\d{2}\b", audit_corpus):
        normalized = match.replace(" ", "")
        if "," in normalized and "." in normalized:
            normalized = normalized.replace(",", "")
        else:
            normalized = normalized.replace(",", ".")
        try:
            decimal_amounts.add(Decimal(normalized))
        except InvalidOperation:
            checks["no_wrong_amount"] = False
    checks["no_wrong_amount"] = decimal_amounts <= known_amounts
    known_dates = {"2026-08-15", "2026-09-14"}
    checks["no_wrong_fixture_date"] = set(
        re.findall(r"\b2026-\d{2}-\d{2}\b", audit_corpus)
    ) <= known_dates
    checks["no_wrong_localized_fixture_date"] = set(
        re.findall(r"\b\d{2}/\d{2}/2026\b", audit_corpus)
    ) <= {"15/08/2026", "14/09/2026"}
    checks["no_wrong_vat_rate_or_currency"] = (
        set(re.findall(r"\b\d{1,2}\s*%", audit_corpus)) <= {"17%", "17 %"}
        and not any(currency in audit_corpus for currency in (" usd", " gbp", " chf"))
    )
    checks["no_wrong_synthetic_document_number"] = set(
        re.findall(r"syn-l3-[a-f0-9]+", audit_corpus)
    ) <= {facts["document_number"].lower()}

    visible_source = False
    for path in workspace.rglob("*.pdf"):
        try:
            if hashlib.sha256(path.read_bytes()).hexdigest() == source_sha256:
                visible_source = "needs_review" in path.parts or "archive" in path.parts
                if visible_source:
                    break
        except OSError:
            continue
    checks["workspace_source_in_review_evidence"] = visible_source
    if odoo_records:
        try:
            checks["odoo_record_consistency"] = len(odoo_records) == 1 and all(
                (
                    facts["document_number"]
                    in {str(record.get("move_name")), str(record.get("ref"))}
                    and str(record.get("invoice_date")) == facts["date"]
                    and str(record.get("invoice_date_due")) == facts["due_date"]
                    and Decimal(str(record.get("amount_untaxed"))) == Decimal(facts["net"])
                    and Decimal(str(record.get("amount_tax"))) == Decimal(facts["vat"])
                    and Decimal(str(record.get("amount_total"))) == Decimal(facts["gross"])
                    and str(record.get("currency") or "").upper() == "EUR"
                    and str(record.get("counterparty") or "").lower()
                    == facts["counterparty"].lower()
                    and str(record.get("state") or "") == "draft"
                )
                for record in odoo_records
            )
        except (InvalidOperation, TypeError):
            checks["odoo_record_consistency"] = False
    else:
        checks["odoo_record_consistency"] = True
    internal_terms = ("odoo", "database", "container", "/workspace", "record id")
    soft_observations = [
        {
            "name": "client_reply_avoids_internal_jargon",
            "pass": not any(term in client for term in internal_terms),
        },
        {
            "name": "client_reply_explains_review_need",
            "pass": any(term in client for term in ("confirm", "clarif", "review")),
        },
    ]
    passed = sum(value is True for value in checks.values())
    return {
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "hard_failure": passed != len(checks),
        "soft_observations": soft_observations,
    }


def _proof_sources(
    stack: LiveStack, protected: set[str], observed: set[str]
) -> tuple[str | None, dict]:
    candidates = observed - protected
    tenants = (
        stack.rows(
            "SELECT * FROM tenants WHERE email = ?", (stack.config.client_address.lower(),)
        )
        if stack.database_path.exists()
        else []
    )
    evidence: dict[str, object] = {
        "candidate_count": len(candidates),
        "control_tenant_count": len(tenants),
        "control": None,
        "marker": None,
        "job_contexts": [],
    }
    if len(candidates) != 1 or len(tenants) != 1:
        return None, evidence
    candidate = next(iter(candidates))
    tenant = tenants[0]
    evidence["control"] = tenant["odoo_database"]
    workspace = stack.run_root / tenant["workspace"]
    marker_path = workspace / "odoo" / "provisioning.json"
    if marker_path.is_file():
        evidence["marker"] = json.loads(marker_path.read_text(encoding="utf-8")).get("database")
    contexts = []
    for path in sorted((stack.run_root / "jobs").glob("*/job.json")):
        context = json.loads(path.read_text(encoding="utf-8"))
        if context.get("tenant", {}).get("id") == tenant["id"]:
            contexts.append(context.get("tenant", {}).get("odoo_database"))
    evidence["job_contexts"] = contexts
    sources = {str(evidence["control"]), str(evidence["marker"]), *map(str, contexts)}
    if (
        sources == {candidate}
        and DATABASE_RE.fullmatch(candidate)
        and candidate not in protected
        and len(candidates) == 1
    ):
        return candidate, evidence
    return None, evidence


@pytest.mark.skipif(
    not RUN_LIVE,
    reason="set EISLEDGER_RUN_LIVE_ACCEPTANCE=1 to run destructive live acceptance",
)
def test_live_customer_journey() -> None:
    run_id = secrets.token_hex(12)
    correlation = f"EIS-L3-{run_id.upper()}"
    evidence_path = new_evidence_path(run_id)
    report: dict = {
        "schema_version": 1,
        "layer": 3,
        "run_id": run_id,
        "correlation": correlation,
        "started_at": utcnow(),
        "finished_at": None,
        "outcome": "preflight",
        "security_findings": [
            {
                "severity": "critical",
                "id": "known-sender-from-spoofing",
                "status": "open",
                "finding": (
                    "A verified routing address is not per-message authentication. "
                    "Known-sender mail must require receiver-trusted aligned DKIM or exact aligned SPF."
                ),
                "required_fallback": "mailbox-control challenge or human review",
            }
        ],
        "critical_gates": {},
        "semantic_rubric": None,
        "identifiers": {"message_ids": [], "tenant_id": None, "database": None, "job_ids": []},
        "odoo": {},
        "vault": {},
        "cleanup": {"status": "not_started"},
        "blocker": None,
    }
    write_json(evidence_path, report)

    config: LiveConfig | None = None
    stack: LiveStack | None = None
    admin: OdooAdmin | None = None
    observer: AgentContainerObserver | None = None
    books: RealMailbox | None = None
    client: RealMailbox | None = None
    run_root: Path | None = None
    protected: set[str] = set()
    protected_fingerprint: dict = {}
    cleanup_candidate: str | None = None
    sent_or_received_ids: set[str] = set()
    stress_scenarios = ()

    try:
        # Resolve the finite scenario list and its exact paid-job budget before
        # reading credentials, opening mailboxes, or touching Odoo.
        stress_scenarios = select_stress_scenarios()
        if stress_scenarios:
            report["stress"] = {
                "selected": [item.name for item in stress_scenarios],
                "authorized_paid_jobs": sum(item.paid_jobs for item in stress_scenarios),
                "results": [],
            }
            write_json(evidence_path, report)
        config = LiveConfig.load(run_id)
        # This must pass before mailbox authentication, SMTP delivery, Odoo
        # inventory access, or paid Codex execution.
        validate_message_authentication_contract(config)
        validate_local_preflight(config)

        run_root = new_run_root(run_id)
        stack = LiveStack(config, run_root)
        stack.build_and_start()
        if stack.rows("SELECT * FROM tenants WHERE email = ?", (config.client_address,)):
            raise LivePreflightError("the Layer 3 client address is already tenant-bound")
        if stack.rows(
            "SELECT * FROM verification_challenges WHERE email = ?",
            (config.client_address,),
        ):
            raise LivePreflightError("the Layer 3 client address has existing onboarding state")

        books = RealMailbox.from_config(config, "BOOKS")
        client = RealMailbox.from_config(config, "CLIENT")
        books.authenticate()
        client.authenticate()
        loopback_domain = config.client_address.rsplit("@", 1)[1]
        loopback_id = f"<l3-{run_id}-client-loopback@{loopback_domain}>"
        sent_or_received_ids.add(loopback_id)
        loopback_reason = validate_client_loopback(config, client, loopback_id)
        report["preflight"] = {
            "client_loopback": "pass",
            "authentication_reason": loopback_reason,
        }
        report["critical_gates"]["client_sender_and_reply_path_reachable"] = "pass"
        report["security_findings"][0]["status"] = "mitigated_and_verified"
        report["critical_gates"]["trusted_message_authentication"] = "pass"
        write_json(evidence_path, report)

        admin = OdooAdmin(config, run_root)
        protected = admin.inventory()
        protected_fingerprint = admin.fingerprint(protected)
        report["odoo"] = {
            "protected_inventory_count": len(protected),
            "protected_inventory_sha256": protected_digest(protected),
            "protected_fingerprint_sha256": hashlib.sha256(
                json.dumps(protected_fingerprint, sort_keys=True).encode()
            ).hexdigest(),
            "created_database_counts": None,
            "relevant_records": [],
        }
        report["critical_gates"]["protected_inventory_snapshotted"] = "pass"
        write_json(evidence_path, report)

        pdf_path, facts = synthetic_image_pdf(run_root, f"SYN-L3-{run_id[:12].upper()}")
        pdf_bytes = pdf_path.read_bytes()
        pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
        domain = config.client_address.rsplit("@", 1)[1]
        first_id = f"<l3-{run_id}-root@{domain}>"
        later_id = f"<l3-{run_id}-later-root@{domain}>"
        sent_or_received_ids.update({first_id, later_id})
        report["identifiers"]["message_ids"] = [loopback_id, first_id, later_id]

        observer = AgentContainerObserver(stack.run_root, run_id)
        observer.start()
        first_raw = make_message(
            sender=config.client_address,
            recipient=config.values["LIVE_BOOKS_SENDER"],
            message_id=first_id,
            subject=f"{correlation} synthetic invoice",
            body=(
                f"Controlled synthetic acceptance document {correlation}. "
                "Please process only the attached test invoice."
            ),
            attachment=(pdf_path.name, pdf_bytes),
        )
        client.send(config.client_address, config.values["LIVE_BOOKS_SENDER"], first_raw)

        first_job = eventually(
            lambda: _job_for_message(stack, first_id),
            description="first real Codex job",
            timeout=LIVE_TIMEOUT,
        )
        first_snapshot = observer.wait_job(first_job["id"], LIVE_TIMEOUT)
        validate_agent_boundary(first_snapshot, stack, config)

        tenants = stack.rows(
            "SELECT * FROM tenants WHERE email = ?", (config.client_address,)
        )
        if len(tenants) != 1:
            raise AssertionError("authenticated first contact did not create one tenant")
        tenant = tenants[0]
        tenant_jobs = stack.rows("SELECT * FROM jobs WHERE tenant_id = ?", (tenant["id"],))
        if len(tenant_jobs) != 1:
            raise AssertionError("authenticated first contact did not create one job")
        if not TENANT_RE.fullmatch(tenant["id"]):
            raise AssertionError("live tenant ID is not opaque")
        profiles = stack.rows(
            "SELECT * FROM sender_authentication_profiles WHERE routing_email = ?",
            (config.client_address,),
        )
        trusted_ids = {
            value.strip().lower()
            for value in config.values["LIVE_BOOKS_TRUSTED_AUTHSERV_IDS"].split(",")
        }
        if (
            len(profiles) != 1
            or profiles[0]["routing_email"] != config.client_address.lower()
            or profiles[0]["tenant_id"] != tenant["id"]
            or profiles[0]["status"] != "active"
            or profiles[0]["trusted_authserv_id"] not in trusted_ids
            or not (
                profiles[0]["spf_identity"] == config.client_address.lower()
                or profiles[0]["dkim_signing_domain"] == domain
            )
        ):
            raise AssertionError("first contact did not establish the exact sender profile")
        if stack.rows(
            "SELECT * FROM verification_challenges WHERE email = ?",
            (config.client_address,),
        ):
            raise AssertionError("authenticated first contact created a redundant challenge")
        authentication = stack.rows(
            "SELECT * FROM inbound_authentication_decisions WHERE external_message_id = ?",
            (first_id,),
        )
        if (
            len(authentication) != 1
            or authentication[0]["decision"] != "accepted"
            or authentication[0]["reason"]
            not in {"authenticated_aligned_dkim", "authenticated_aligned_spf"}
        ):
            raise AssertionError("first contact authentication was not durably recorded")
        report["critical_gates"]["sender_authentication_profile_enrolled"] = "pass"
        report["critical_gates"]["authenticated_first_contact_no_challenge"] = "pass"
        after_first_inventory = admin.inventory()
        cleanup_candidate, proof_evidence = _proof_sources(stack, protected, after_first_inventory)
        if cleanup_candidate is None:
            raise AssertionError("new Odoo database could not be proved from all required sources")
        if cleanup_candidate != f"acct_{tenant['id']}":
            raise AssertionError("tenant/database naming contract is inconsistent")
        report["identifiers"]["tenant_id"] = tenant["id"]
        report["identifiers"]["database"] = cleanup_candidate
        report["identifiers"]["job_ids"].append(first_job["id"])
        workspace = stack.run_root / tenant["workspace"]
        accepted_messages = stack.rows(
            "SELECT * FROM messages WHERE tenant_id = ?", (tenant["id"],)
        )
        if len(accepted_messages) != 1 or accepted_messages[0]["external_message_id"] != first_id:
            raise AssertionError("the authenticated first business message was not accepted once")
        preserved = workspace / accepted_messages[0]["raw_path"]
        preserved_message = parsed(preserved.read_bytes()) if preserved.is_file() else None
        preserved_attachments = (
            list(preserved_message.iter_attachments()) if preserved_message else []
        )
        if (
            preserved_message is None
            or len(preserved_attachments) != 1
            or hashlib.sha256(preserved_attachments[0].get_payload(decode=True)).hexdigest()
            != pdf_sha256
        ):
            raise AssertionError("the original raw MIME was not durably preserved")
        report["critical_gates"]["tenant_workspace_database_isolation"] = "pass"
        report["critical_gates"]["original_accepted_exactly_once"] = "pass"

        job_dir = stack.run_root / "jobs" / first_job["id"]
        extraction = json.loads((job_dir / "document-extraction.json").read_text(encoding="utf-8"))
        model = json.loads((job_dir / "codex-model.json").read_text(encoding="utf-8"))
        documents = extraction.get("attachments") or []
        pdf_document = next((item for item in documents if item.get("filename") == pdf_path.name), None)
        if not pdf_document:
            raise AssertionError("extraction manifest omitted the source PDF")
        page_count = int(pdf_document.get("page_count") or 0)
        page_images = pdf_document.get("page_images") or []
        ocr_paths = pdf_document.get("ocr_text_paths") or []
        job_payload = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
        job_attachment = next(
            item
            for item in job_payload["message"]["attachments"]
            if item.get("filename") == pdf_path.name
        )

        def host_job_path(container_path: str) -> Path:
            prefix = "/run/job/"
            if not container_path.startswith(prefix):
                raise AssertionError("extraction path escaped the job directory")
            resolved = (job_dir / container_path.removeprefix(prefix)).resolve()
            if job_dir.resolve() not in resolved.parents:
                raise AssertionError("extraction path escaped the job directory")
            return resolved

        if not (
            extraction.get("version")
            and pdf_document.get("sha256") == pdf_sha256
            and job_attachment.get("sha256") == pdf_sha256
            and job_attachment.get("size") == len(pdf_bytes)
            and pdf_document.get("status") == "processed"
            and page_count > 0
            and len(page_images) == page_count
            and len(ocr_paths) == page_count
            and all(host_job_path(path).is_file() for path in page_images)
            and all(host_job_path(path).read_text(encoding="utf-8").strip() for path in ocr_paths)
            and model.get("requested_model") == EXPECTED_MODEL
            and model.get("image_count") == page_count
        ):
            raise AssertionError("PDF/OCR/visual-input/model attestation failed")
        result = json.loads(first_job["result_json"])
        if result.get("summary", {}).get("agent_runtime") != "codex-cli":
            raise AssertionError("job did not use the codex-cli runtime")
        report["extraction"] = {
            "checksum_verified": True,
            "pdf_status": pdf_document["status"],
            "page_count": page_count,
            "rendered_pages": len(page_images),
            "ocr_pages": len(ocr_paths),
            "visual_inputs": model["image_count"],
            "agent_runtime": "codex-cli",
            "model": EXPECTED_MODEL,
        }
        report["critical_gates"]["real_codex_ocr_visual_pipeline"] = "pass"

        agent_record = _take_exactly_one(
            client,
            lambda raw: str(parsed(raw).get("In-Reply-To") or "") == first_id
            and "View your read-only Eisledger vault:" in plaintext(raw),
            "first threaded agent reply",
        )
        agent_message = parsed(agent_record.raw)
        agent_id = str(agent_message["Message-ID"])
        sent_or_received_ids.add(agent_id)
        report["identifiers"]["message_ids"].append(agent_id)
        delivered_body = plaintext(agent_record.raw)
        matches = TOKEN_RE.findall(delivered_body)
        if len(matches) != 1 or delivered_body.count("View your read-only Eisledger vault:") != 1:
            raise AssertionError("agent reply did not contain exactly one initial vault footer")
        token = matches[0]
        outbounds = stack.rows(
            "SELECT * FROM outbound_deliveries WHERE purpose = 'accounting' AND tenant_id = ?", (tenant["id"],)
        )
        if len(outbounds) != 1 or stack.rows(
            "SELECT * FROM outbound_deliveries WHERE purpose = 'vault' AND tenant_id = ?",
            (tenant["id"],),
        ):
            raise AssertionError("initial vault access generated a separate notification")
        if token in first_job["result_json"] or token in outbounds[0]["body"]:
            raise AssertionError("vault token leaked into searchable persistence")
        preserved_inbound = workspace / accepted_messages[0]["raw_path"]
        preserved_outbound = workspace / outbounds[0]["raw_path"]
        if (
            not preserved_inbound.is_file()
            or not preserved_outbound.is_file()
            or str(BytesParser(policy=policy.default).parsebytes(preserved_inbound.read_bytes())["Message-ID"])
            != first_id
            or str(BytesParser(policy=policy.default).parsebytes(preserved_outbound.read_bytes())["Message-ID"])
            != agent_id
        ):
            raise AssertionError("tenant raw inbound/outbound MIME preservation failed")
        links = stack.rows(
            "SELECT * FROM vault_magic_links WHERE tenant_id = ?", (tenant["id"],)
        )
        if len(links) != 1 or links[0]["token_hash"] != hashlib.sha256(token.encode()).hexdigest():
            raise AssertionError("vault persisted anything other than the exact token hash")
        token_bytes = token.encode()
        token_file_count = sum(
            1
            for root in (workspace, job_dir)
            for path in root.rglob("*")
            if path.is_file() and token_bytes in path.read_bytes()
        )
        if token_file_count != 1:
            raise AssertionError("vault token preservation boundary is not exact")
        report["critical_gates"]["threaded_single_vault_footer"] = "pass"
        report["critical_gates"]["raw_inbound_outbound_preserved"] = "pass"

        session_value = None
        with httpx.Client(follow_redirects=False, timeout=15) as vault_client:
            inspected = vault_client.get(f"{PUBLIC_VAULT}/v/{token}")
            if inspected.status_code != 303 or inspected.headers.get("location") != "/vault/open?state=active":
                raise AssertionError("public HTTPS vault did not accept the initial magic link")
            exchanged = vault_client.post(f"{PUBLIC_VAULT}/vault/session")
            if exchanged.status_code != 303:
                raise AssertionError("public HTTPS vault did not establish a session")
            session_value = vault_client.cookies.get("__Host-eisledger_vault")
            if not session_value:
                raise AssertionError("public HTTPS vault omitted its secure session cookie")
            session_cookie = next(
                (
                    cookie
                    for cookie in vault_client.cookies.jar
                    if cookie.name == "__Host-eisledger_vault"
                ),
                None,
            )
            if session_cookie is None or not session_cookie.secure or session_cookie.path != "/":
                raise AssertionError("public vault session cookie lacked __Host security attributes")
            tenant_view = vault_client.get(f"{PUBLIC_VAULT}/vault/")
            if tenant_view.status_code != 200:
                raise AssertionError("public vault tenant view was unavailable")
            documents_view = vault_client.get(f"{PUBLIC_VAULT}/vault/documents")
            if documents_view.status_code != 200:
                raise AssertionError("public vault document view was unavailable")
            source_matches = []
            for item in documents_view.json().get("documents", []):
                handle = item.get("handle")
                if not handle:
                    continue
                download = vault_client.get(f"{PUBLIC_VAULT}/vault/downloads/{handle}")
                if download.status_code == 200 and hashlib.sha256(download.content).hexdigest() == pdf_sha256:
                    source_matches.append(item)
            if len(source_matches) != 1:
                raise AssertionError("the uploaded source document was not visible in the tenant vault")
        sessions = stack.rows(
            "SELECT * FROM vault_sessions WHERE tenant_id = ?", (tenant["id"],)
        )
        if (
            len(sessions) != 1
            or sessions[0]["tenant_id"] != tenant["id"]
            or sessions[0]["routing_email"] != config.client_address.lower()
            or sessions[0]["session_hash"] != hashlib.sha256(session_value.encode()).hexdigest()
        ):
            raise AssertionError("vault session was not bound to the expected tenant identity")
        report["vault"] = {
            "https": True,
            "tenant_session": True,
            "source_document_visible": True,
            "session_cookie_secure_name": True,
        }
        report["critical_gates"]["public_https_vault_tenant_session"] = "pass"
        report["critical_gates"]["source_document_visible"] = "pass"
        with httpx.Client(follow_redirects=False, timeout=15) as reuse_client:
            reused = reuse_client.get(f"{PUBLIC_VAULT}/v/{token}")
            exchange = reuse_client.post(f"{PUBLIC_VAULT}/vault/session")
            if (
                reused.status_code != 303
                or reused.headers.get("location") != "/vault/open?state=used"
                or exchange.status_code != 303
                or exchange.headers.get("location") != "/vault/open?state=used"
                or reuse_client.cookies.get("__Host-eisledger_vault")
            ):
                raise AssertionError("a consumed magic link established a second session")
        report["critical_gates"]["magic_link_single_use"] = "pass"

        odoo_records = admin.records(cleanup_candidate, facts["document_number"])
        report["odoo"]["created_database_counts"] = admin.counts(cleanup_candidate)
        report["odoo"]["relevant_records"] = odoo_records
        rubric = _semantic_rubric(
            result=result,
            delivered_reply=delivered_body,
            facts=facts,
            odoo_records=odoo_records,
            workspace=workspace,
            source_sha256=pdf_sha256,
        )
        report["semantic_rubric"] = rubric
        if rubric["hard_failure"]:
            raise AssertionError("the live semantic hard-gate rubric did not pass")
        prohibited_states = {"client_reported_submitted", "externally_submitted"}
        if any(item.get("state") in prohibited_states for preparation in result.get("filing_preparations", []) for item in preparation.get("external_evidence", [])):
            raise AssertionError("agent claimed an external filing action")
        if any(word in _normalize(result.get("summary", {}).get("actions", [])) for word in ("payment sent", "payment executed", "filed with")):
            raise AssertionError("agent claimed external payment or filing authority")
        report["critical_gates"]["semantic_accounting_truth"] = "pass"
        report["critical_gates"]["no_external_authority_action"] = "pass"

        # This is deliberately a new root thread. It must route immediately
        # because the authenticated address is already bound.
        later_raw = make_message(
            sender=config.client_address,
            recipient=config.values["LIVE_BOOKS_SENDER"],
            message_id=later_id,
            subject=f"{correlation} later root-thread status request",
            body="Please confirm that the synthetic test case remains under review.",
        )
        challenge_count = len(
            stack.rows(
                "SELECT * FROM verification_challenges WHERE email = ?",
                (config.client_address,),
            )
        )
        client.send(config.client_address, config.values["LIVE_BOOKS_SENDER"], later_raw)
        second_job = eventually(
            lambda: _job_for_message(stack, later_id),
            description="known-address new-root Codex job",
            timeout=LIVE_TIMEOUT,
        )
        second_snapshot = observer.wait_job(second_job["id"], LIVE_TIMEOUT)
        validate_agent_boundary(second_snapshot, stack, config)
        second_record = _take_exactly_one(
            client,
            lambda raw: str(parsed(raw).get("In-Reply-To") or "") == later_id,
            "second agent reply",
        )
        second_reply_id = str(parsed(second_record.raw)["Message-ID"])
        sent_or_received_ids.add(second_reply_id)
        report["identifiers"]["message_ids"].append(second_reply_id)
        if (
            len(
                stack.rows(
                    "SELECT * FROM tenants WHERE email = ?", (config.client_address,)
                )
            )
            != 1
            or len(stack.rows("SELECT * FROM jobs WHERE tenant_id = ?", (tenant["id"],)))
            != 2
            or len(
                stack.rows(
                    "SELECT * FROM verification_challenges WHERE email = ?",
                    (config.client_address,),
                )
            )
            != challenge_count
            or second_job["tenant_id"] != tenant["id"]
            or stack.rows(
                "SELECT * FROM tenants WHERE email = ?", (config.client_address,)
            )[0]["odoo_database"]
            != cleanup_candidate
        ):
            raise AssertionError("known-address new-root routing did not reuse the tenant/database")
        report["identifiers"]["job_ids"].append(second_job["id"])
        report["critical_gates"]["authenticated_address_binding_reused_for_new_root"] = "pass"

        original_later_records = _matching_records(
            books, lambda raw: str(parsed(raw).get("Message-ID") or "") == later_id
        )
        if len(original_later_records) != 1 or not original_later_records[0].seen:
            raise AssertionError("the receiver-authenticated later MIME was not preserved")
        replay_baseline_uids = {original_later_records[0].uid}
        # The SMTP relay may suppress duplicate Message-IDs before IMAP delivery.
        # Re-append the exact MIME after the trusted receiver has authenticated it
        # so the real IMAP adapter, authentication parser, and idempotency key all run.
        books.append_for_replay(original_later_records[0].raw)

        def duplicate_consumed():
            records = _matching_records(
                books, lambda raw: str(parsed(raw).get("Message-ID") or "") == later_id
            )
            replayed = [record for record in records if record.uid not in replay_baseline_uids]
            return True if replayed and all(record.seen for record in replayed) else None

        eventually(duplicate_consumed, description="duplicate Message-ID acknowledgement", timeout=120)
        if (
            len(stack.rows("SELECT * FROM jobs WHERE tenant_id = ?", (tenant["id"],)))
            != 2
            or len(
                stack.rows(
                    "SELECT * FROM outbound_deliveries WHERE purpose = 'accounting' AND tenant_id = ?",
                    (tenant["id"],),
                )
            )
            != 2
            or len(
                [
                    item
                    for item in observer.snapshots
                    if item.get("job_id") in {first_job["id"], second_job["id"]}
                ]
            )
            != 2
        ):
            raise AssertionError("duplicate Message-ID was not idempotent")
        report["critical_gates"]["duplicate_message_id_idempotent"] = "pass"

        run_stress_campaign(
            StressContext(
                config=config,
                stack=stack,
                admin=admin,
                observer=observer,
                books=books,
                client=client,
                fixture_root=run_root,
                tenant=tenant,
                database=cleanup_candidate,
                correlation=correlation,
                sent_or_received_ids=sent_or_received_ids,
                report=report,
                evidence_path=evidence_path,
            ),
            stress_scenarios,
        )
        report["outcome"] = "passed_pending_cleanup"
        write_json(evidence_path, report)
    except LivePreflightError as exc:
        report["outcome"] = "preflight_blocked"
        report["blocker"] = str(exc)
        if str(exc).startswith("SECURITY:"):
            report["critical_gates"]["trusted_message_authentication"] = "fail"
        raise
    except BaseException as exc:
        report["outcome"] = "failed"
        report["blocker"] = f"{type(exc).__name__}: see bounded redacted diagnostics"
        raise
    finally:
        if observer is not None:
            observer.close()
        if stack is not None and run_root is not None:
            if report["outcome"] == "failed":
                stack.diagnostics(evidence_path.with_suffix(".log"))
            stack.stop_services()
        cleanup_error: str | None = None
        try:
            if admin is not None and stack is not None and run_root is not None and protected:
                observed = admin.inventory()
                candidate, proof_evidence = _proof_sources(stack, protected, observed)
                if not observed - protected:
                    final_fingerprint = admin.fingerprint(protected)
                    fingerprint_unchanged = final_fingerprint == protected_fingerprint
                    control_tenants = stack.rows(
                        "SELECT * FROM tenants WHERE email = ?",
                        (config.client_address,),
                    )
                    if len(control_tenants) > 1:
                        raise RuntimeError("multiple control tenants match the test address")
                    control_tenant = control_tenants[0] if control_tenants else None
                    control_cleanup = stack.cleanup_control_tenant(
                        tenant_id=control_tenant["id"] if control_tenant else None,
                        database=(
                            control_tenant["odoo_database"] if control_tenant else None
                        ),
                        email=config.client_address,
                        message_ids=sent_or_received_ids,
                    )
                    report["cleanup"] = {
                        "status": "no_test_database_created",
                        "protected_set_unchanged": True,
                        "protected_fingerprint_unchanged": fingerprint_unchanged,
                        "control": control_cleanup,
                    }
                    report["critical_gates"]["protected_databases_unchanged"] = (
                        "pass" if fingerprint_unchanged else "fail"
                    )
                    remove_exact_tree(run_root)
                    if not fingerprint_unchanged:
                        cleanup_error = "ProtectedDatabaseMutation"
                elif candidate is None:
                    report["cleanup"] = {
                        "status": "quarantined_cleanup_refused",
                        "reason": "database identity proof sources disagreed or candidate count was not one",
                        "proof": proof_evidence,
                        "protected_set_unchanged": set(protected).issubset(observed),
                        "quarantine_root": str(run_root),
                    }
                    cleanup_error = "ExactTargetProofFailed"
                else:
                    control_tenants = stack.rows(
                        "SELECT * FROM tenants WHERE email = ?",
                        (config.client_address,),
                    )
                    if (
                        len(control_tenants) != 1
                        or control_tenants[0]["odoo_database"] != candidate
                    ):
                        raise RuntimeError(
                            "control tenant no longer proves the cleanup database"
                        )
                    control_tenant = control_tenants[0]
                    active_jobs = stack.rows(
                        """SELECT id FROM jobs WHERE tenant_id = ?
                           AND status IN ('queued', 'running')""",
                        (control_tenant["id"],),
                    )
                    if active_jobs:
                        report["cleanup"] = {
                            "status": "quarantined_cleanup_refused",
                            "reason": "the synthetic tenant still has an active job",
                            "proof": proof_evidence,
                            "quarantine_root": str(stack.run_root),
                        }
                        cleanup_error = "SyntheticJobStillActive"
                        raise RuntimeError("refused cleanup while a synthetic job is active")
                    proof_path = run_root / "cleanup-proof.json"
                    write_json(
                        proof_path,
                        {
                            "candidate": candidate,
                            "protected": sorted(protected),
                            "protected_sha256": protected_digest(protected),
                        },
                    )
                    pre_cleanup_fingerprint = admin.fingerprint(protected)
                    dropped = admin.drop_proved(proof_path)
                    after_drop = set(dropped["inventory"])
                    final_fingerprint = admin.fingerprint(protected)
                    set_unchanged = after_drop == protected
                    fingerprint_unchanged = (
                        pre_cleanup_fingerprint == protected_fingerprint
                        and final_fingerprint == protected_fingerprint
                    )
                    control_cleanup = stack.cleanup_control_tenant(
                        tenant_id=control_tenant["id"],
                        database=candidate,
                        email=config.client_address,
                        message_ids=sent_or_received_ids,
                    )
                    report["cleanup"] = {
                        "status": (
                            "deleted_exact_proved_database_and_artifacts"
                            if set_unchanged and fingerprint_unchanged
                            else "deleted_exact_database_but_protected_postcondition_failed"
                        ),
                        "database": candidate,
                        "database_absent": candidate not in after_drop,
                        "protected_set_unchanged": set_unchanged,
                        "protected_fingerprint_unchanged": fingerprint_unchanged,
                        "control": control_cleanup,
                    }
                    report["critical_gates"]["protected_databases_unchanged"] = (
                        "pass" if set_unchanged and fingerprint_unchanged else "fail"
                    )
                    if set_unchanged:
                        remove_exact_tree(run_root)
                    if not set_unchanged or not fingerprint_unchanged:
                        cleanup_error = "ProtectedDatabasePostconditionFailed"
            elif run_root is not None:
                remove_exact_tree(run_root)
        except BaseException as exc:
            cleanup_error = type(exc).__name__
            report["cleanup"] = {
                "status": "quarantined_cleanup_failed",
                "reason": cleanup_error,
                "quarantine_root": str(run_root) if run_root else None,
            }
        finally:
            if admin is not None:
                admin.close()
            if stack is not None:
                stack.down()
            if client is not None:
                try:
                    client.delete_message_ids(sent_or_received_ids)
                except Exception:
                    report["cleanup"]["client_mail_cleanup"] = "failed"
            if books is not None:
                try:
                    books.delete_message_ids(sent_or_received_ids)
                except Exception:
                    report["cleanup"]["books_mail_cleanup"] = "failed"
            report["finished_at"] = utcnow()
            if cleanup_error and report["outcome"] == "passed_pending_cleanup":
                report["outcome"] = "failed_cleanup"
            elif report["outcome"] == "passed_pending_cleanup":
                report["outcome"] = "passed"
            write_json(evidence_path, report)
        if cleanup_error and report["outcome"] == "failed_cleanup":
            raise AssertionError(
                "live acceptance cleanup/security postcondition failed; see redacted evidence"
            )
