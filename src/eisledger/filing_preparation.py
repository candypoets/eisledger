"""Tenant-scoped preparation packages, not professional approvals or submissions."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo

from lxml import etree

from .contracts import Artifact, Evidence, Preparation

from .util import safe_component, utcnow

MAX_FILE = 25 * 1024 * 1024
MAX_PACKAGE = 100 * 1024 * 1024


def validated_preparations(result):
    rows = result.get("filing_preparations", [])  # Legacy results are unassessed, not ready.
    if not isinstance(rows, list) or len(rows) > 100:
        raise ValueError("filing_preparations must be a bounded list")
    cases = [Preparation.model_validate(row) for row in rows]
    keys = [canonical(case_key(row.model_dump())) for row in cases]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate filing period/scope assessment")
    return cases


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def case_key(row):
    return {k: row[k] for k in ("kind", "scope", "date_from", "date_to", "period_basis", "purpose", "correction_reference")}


def preparation_context(now=None):
    local = (now or datetime.now(ZoneInfo("Europe/Luxembourg"))).astimezone(ZoneInfo("Europe/Luxembourg"))
    return {"schema_version": 1, "timezone": "Europe/Luxembourg", "current_date": local.date().isoformat(),
            "as_of": local.isoformat(), "trigger": "accepted_client_email",
            "instruction": "Code generates and delivers VAT/year-end drafts after the accounting session. Sol resolves accounting inputs, without reviewing generated reports or assessing routine report scopes. Date is not completeness evidence; no scheduled wakeups or external submissions."}


def previous_preparations(store, tenant_id):
    with store.connect() as db:
        rows = db.execute("""SELECT v.payload_json,c.version_id FROM filing_preparation_current c
            JOIN filing_preparation_versions v ON v.tenant_id=c.tenant_id AND v.case_id=c.case_id
            AND v.version_id=c.version_id WHERE c.tenant_id=? ORDER BY c.assessed_at DESC LIMIT 100""",
            (tenant_id,)).fetchall()
    return [{**json.loads(row["payload_json"]), "version_id": row["version_id"]} for row in rows]


def verified_bytes(workspace, evidence):
    relative = PurePosixPath(evidence.path)
    target = workspace
    for part in relative.parts:
        target = target / part
        if target.is_symlink():
            raise ValueError("Symlink evidence is not permitted")
    target.resolve().relative_to(workspace.resolve())
    if not target.is_file() or target.stat().st_size > MAX_FILE:
        raise ValueError("Missing or oversized evidence")
    content = target.read_bytes()
    if len(content) > MAX_FILE or hashlib.sha256(content).hexdigest() != evidence.sha256:
        raise ValueError("Evidence checksum mismatch")
    return content


def record_preparations(service, tenant, job, result, clock):
    """Freeze verified bytes outside agent workspace; commit case pointers together."""
    cases = validated_preparations(result)
    tenant = service.store.initialize_simulation_mode(tenant["id"], service.settings.simulation_mode)
    simulation = bool(tenant["simulation_mode"])
    workspace = service.workspaces.workspace(tenant["id"])
    legacy_simulation = None
    try:
        profile_bytes = (workspace / "company/profile.json").read_bytes()
        profile_sha256 = hashlib.sha256(profile_bytes).hexdigest()
        profile = json.loads(profile_bytes)
        # Retain old profile formats as source annotations only. Neither form
        # can change the orchestrator-owned tenant execution mode.
        legacy = profile.get("simulation") if isinstance(profile, dict) else None
        if isinstance(legacy, bool):
            legacy_simulation = legacy
        elif isinstance(legacy, dict) and isinstance(legacy.get("enabled"), bool):
            legacy_simulation = legacy["enabled"]
    except (OSError, ValueError, AttributeError):
        profile_sha256 = None
    snapshots = []
    verification_failures = []
    for case in cases:
        row = case.model_dump()
        case_id = "fil_" + hashlib.sha256(canonical([tenant["id"], case_key(row)])).hexdigest()[:24]
        errors = []
        if profile_sha256 is None and (case.state == "prepared" or case.artifacts):
            errors.append({"code": "company_context_unavailable", "message": "Company context must be restored before preparation readiness can be established."})
        if legacy_simulation is True and not simulation and (case.state == "prepared" or case.artifacts):
            errors.append({"code": "simulation_mode_conflict", "message": "Evidence marked fictional cannot establish real filing readiness. Review the source context; the tenant mode has not changed."})
        files = []
        total = 0
        references = ([e for check in case.checks for e in check.evidence]
                      + [e for observation in case.external_evidence for e in observation.evidence]
                      + list(case.artifacts))
        for ref in references:
            try:
                content = verified_bytes(workspace, ref)
                total += len(content)
                if total > MAX_PACKAGE:
                    raise ValueError("Package exceeds safe evidence bound")
                if isinstance(ref, Artifact):
                    if ref.content_type == "application/pdf" and not content.startswith(b"%PDF-"):
                        raise ValueError("Invalid PDF signature")
                    if ref.content_type == "application/xml":
                        parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
                        root = etree.fromstring(content, parser)
                        if root.getroottree().docinfo.doctype:
                            raise ValueError("DTD not permitted in filing export")
                # Preserve private check evidence as well as downloadable output.
                files.append((ref, content))
            except (OSError, ValueError, etree.XMLSyntaxError):
                errors.append({"code": "artifact_verification_failed" if isinstance(ref, Artifact) else "evidence_verification_failed",
                               "message": "Required evidence is missing, changed, malformed or oversized."})
        if case.date_to and case.date_to > clock["current_date"] and case.state == "prepared" and case.trigger not in {"client_requested", "payroll_due"}:
            errors.append({"code": "period_not_closed", "message": "A future period requires an explicit preparation request or supported payroll timing."})
        row["blockers"] += errors
        if errors:
            row["state"] = "preparing"
            verification_failures.append({"scope": row["scope"], "date_from": row["date_from"], "date_to": row["date_to"],
                                          "artifact_failure": any(e["code"] == "artifact_verification_failed" for e in errors)})
        row["simulation"] = simulation
        row["legacy_profile_simulation"] = legacy_simulation
        row["company_profile_sha256"] = profile_sha256
        # Canonical content defines version: unchanged confirmed packages reuse it.
        version = "fpv_" + hashlib.sha256(canonical([tenant["id"], row])).hexdigest()
        storage = service.settings.data_root / "control/filing-packages" / tenant["id"] / version
        storage.mkdir(parents=True, exist_ok=True)
        if profile_sha256:
            profile_snapshot = storage / profile_sha256
            if not profile_snapshot.exists():
                with profile_snapshot.open("xb") as output:
                    output.write(profile_bytes)
        for ref, content in files:
            path = storage / ref.sha256
            if path.exists():
                if path.read_bytes() != content:
                    raise ValueError("Immutable package snapshot conflict")
            else:
                with path.open("xb") as output:
                    output.write(content)
        snapshots.append((case_id, version, row))
    with service.store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE filing_preparation_current SET stale=1 WHERE tenant_id=?", (tenant["id"],))
        for case_id, version, row in snapshots:
            db.execute("INSERT OR IGNORE INTO filing_preparation_versions VALUES (?,?,?,?,?)",
                       (tenant["id"], case_id, version, canonical(row).decode(), utcnow()))
            db.execute("""INSERT INTO filing_preparation_current VALUES (?,?,?,?,?,0)
                       ON CONFLICT(tenant_id,case_id) DO UPDATE SET version_id=excluded.version_id,
                       job_id=excluded.job_id,assessed_at=excluded.assessed_at,stale=0""",
                       (tenant["id"], case_id, version, job["id"], clock["as_of"]))
    return verification_failures


def preparation_view(store, settings, tenant_id, workspace, public_root):
    """Public projection excludes internal paths/check evidence and any authority claims."""
    with store.connect() as db:
        rows = db.execute("""SELECT v.payload_json,c.* FROM filing_preparation_current c
            JOIN filing_preparation_versions v ON v.tenant_id=c.tenant_id AND v.case_id=c.case_id
            AND v.version_id=c.version_id WHERE c.tenant_id=? ORDER BY c.case_id""", (tenant_id,)).fetchall()
    cases, downloads = [], {}
    for row in rows:
        payload = json.loads(row["payload_json"])
        errors = list(payload["blockers"])
        stale = bool(row["stale"])
        try:
            if payload["company_profile_sha256"] is not None and hashlib.sha256((workspace / "company/profile.json").read_bytes()).hexdigest() != payload["company_profile_sha256"]:
                stale = True
        except OSError:
            stale = True
        for check in payload["checks"] + payload.get("external_evidence", []):
            for ref in check["evidence"]:
                try:
                    verified_bytes(workspace, Evidence.model_validate(ref))
                except (OSError, ValueError):
                    stale = True
        if stale:
            errors.append({"code": "reassessment_required", "message": "This package has not been confirmed against the latest work and evidence."})
        artifacts = []
        for artifact in payload["artifacts"]:
            try:
                verified_bytes(workspace, Artifact.model_validate(artifact))
            except (OSError, ValueError):
                stale = True
                errors.append({"code": "artifact_changed", "message": "Reassess the package after source artifact changes."})
            sha = artifact["sha256"]
            source = settings.data_root / "control/filing-packages" / tenant_id / row["version_id"] / sha
            if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != sha:
                stale = True
                errors.append({"code": "snapshot_unavailable", "message": "A package artifact is unavailable."})
                continue
            handle = "filing_" + hashlib.sha256(canonical([tenant_id, row["version_id"], sha])).hexdigest()[:32]
            relative = f"downloads/filings/{row['version_id']}/{sha}"
            target = public_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(source.read_bytes())
            downloads[handle] = {"source": "public", "path": relative,
                                 "filename": safe_component(Path(artifact["path"]).name, "filing-document"),
                                 "content_type": artifact["content_type"], "sha256": sha}
            artifacts.append({"handle": handle, "role": artifact["role"], "sha256": sha,
                              "content_type": artifact["content_type"], "filename": safe_component(Path(artifact["path"]).name, "filing-document")})
        from .filing_handoff import handoff_reasons
        with store.connect() as db:
            request = db.execute("SELECT id,state,version_id FROM filing_handoff_requests WHERE tenant_id=? AND case_id=?",
                                 (tenant_id, row['case_id'])).fetchone()
        handoff_blockers = handoff_reasons(settings, tenant_id, row['version_id'], payload)
        if request:
            handoff_blockers.append('handoff_already_started')
        cases.append({"id": row["case_id"], **case_key(payload), "version_id": row["version_id"],
                      "state": "stale" if stale else payload["state"],
                      "purpose": payload["purpose"], "assessment": payload["assessment"],
                      "assessment_basis": "agent_preparation_with_verified_artifacts",
                      "simulation": payload["simulation"], "assessed_at": row["assessed_at"],
                      "blockers": errors, "artifacts": artifacts,
                      "review_state": "not_requested", "submission_state": "not_tracked",
                      "handoff": dict(request) if request else None,
                      "allowed_actions": (["view_package"] if artifacts else []) + ([] if handoff_blockers else ["start_handoff"]),
                      "review_request_available": not handoff_blockers,
                      "handoff_unavailable_reasons": handoff_blockers})
    return {"schema_version": 1, "generated_at": utcnow(), "status": "available" if cases else "not_assessed", "cases": cases}, downloads
