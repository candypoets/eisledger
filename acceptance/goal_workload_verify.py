"""Read-only evidence projection for multi-stage disposable accounting workloads.

Accept saved native snapshots, never connect to Odoo or calculate accounting.
Counts describe observed work; source treatment, report scope, and supported-work
completion require separate, hash-bound semantic review. A single route can
never establish matched-run equivalence.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from eisledger.codex_usage import FIELDS, summarize

SEMANTIC_GATES = (
    "source_treatments", "bank_matches", "report_scopes", "report_content",
    "correspondence", "supported_work_completion",
)
INVOICE_TYPES = {"out_invoice", "in_invoice", "out_refund", "in_refund"}


def _id(value):
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value if type(value) is int and value > 0 else None


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _evidence_verified(item, file_hashes):
    return (isinstance(item, dict) and bool(item.get("sha256"))
            and file_hashes.get(item.get("path")) == item["sha256"])


def token_usage(usage):
    """Merge repeated stage/continuation snapshots by maxima of thread identity."""
    summaries = usage if isinstance(usage, list) else [usage or {}]
    threads, invalid = {}, False
    for summary in summaries:
        for identity, row in summary.get("threads", {}).items():
            if not all(type(row.get(f)) is int and row[f] >= 0 for f in FIELDS):
                invalid = True
                continue
            current = threads.setdefault(identity, {f: 0 for f in FIELDS})
            for field in FIELDS:
                current[field] = max(current[field], row[field])
    totals = {f: sum(row[f] for row in threads.values()) for f in FIELDS}
    totals["uncached_input_tokens"] = totals["input_tokens"] - totals["cached_input_tokens"]
    valid = bool(threads) and not invalid and all(s.get("usage_complete") is True for s in summaries)
    valid = valid and all(row["cached_input_tokens"] <= row["input_tokens"] for row in threads.values())
    return {"threads": threads, "known_usage": totals, "usage_complete": valid,
            "aggregation": "maxima per thread identity; sum distinct threads only",
            "observed_stage_counters": [{k: s.get(k) for k in (
                "shell_calls", "file_change_calls", "tool_calls", "model_tool_calls", "image_views")}
                for s in summaries]}


def ledger_projection(native):
    moves = native.get("moves", [])
    posted = [m for m in moves if m.get("state") == "posted"]
    reversals = [m for m in posted if _id(m.get("reversed_entry_id"))]
    reversed_ids = {_id(m["reversed_entry_id"]) for m in reversals}
    # Draft reversal records do not extinguish the original posted obligation.
    reversal_ids = {m["id"] for m in reversals}
    invoices = [m for m in posted if m.get("move_type") in INVOICE_TYPES]
    active = [m for m in invoices if m["id"] not in reversed_ids | reversal_ids]
    by_ref = {}
    for move in active:
        reference = move.get("ref")
        if reference:
            by_ref.setdefault(reference, []).append(move["id"])
    return {
        "posted_move_ids": [m["id"] for m in posted],
        "posted_invoice_ids": [m["id"] for m in invoices],
        "active_obligations_by_source_ref": by_ref,
        "duplicate_active_source_refs": {ref: ids for ref, ids in by_ref.items() if len(ids) > 1},
        "unreferenced_active_invoice_ids": [m["id"] for m in active if not m.get("ref")],
        "reversed_obligation_ids": sorted(reversed_ids),
        "posted_reversal_move_ids": sorted(reversal_ids),
        "reversal_readback_available": all("reversed_entry_id" in m for m in invoices),
        "observed_counts": {"posted_records": len(posted), "posted_invoices": len(invoices),
                            "distinct_active_source_refs": len(by_ref)},
        "semantics": "Source references and reversal links are native readbacks; counts do not establish completeness.",
    }


def reconciliation_projection(native, partials):
    """Connectivity through actual native partial edges, including payment bridges."""
    lines = {line["id"]: line for line in native.get("lines", [])}
    moves = {move["id"]: move for move in native.get("moves", [])}
    graph, missing, edges = {}, [], []
    for partial in partials or []:
        debit, credit = _id(partial.get("debit_move_id")), _id(partial.get("credit_move_id"))
        if debit not in lines or credit not in lines:
            missing.append(partial.get("id"))
            continue
        first, second = _id(lines[debit].get("move_id")), _id(lines[credit].get("move_id"))
        if first not in moves or second not in moves:
            missing.append(partial.get("id"))
            continue
        graph.setdefault(first, set()).add(second)
        graph.setdefault(second, set()).add(first)
        edges.append({"partial_id": partial.get("id"), "debit_line_id": debit,
                      "credit_line_id": credit, "move_ids": [first, second]})
    bank = []
    for row in native.get("bank", []):
        seen, pending = set(), [_id(row.get("move_id"))]
        while pending:
            move = pending.pop()
            if move is not None and move not in seen:
                seen.add(move)
                pending.extend(graph.get(move, set()) - seen)
        obligations = [moves[i] for i in sorted(seen) if i in moves
                       and moves[i].get("move_type") in INVOICE_TYPES]
        bank.append({"bank_id": row["id"], "payment_ref": row.get("payment_ref"),
                     "move_id": _id(row.get("move_id")),
                     "native_is_reconciled": row.get("is_reconciled"),
                     "connected_invoice_ids": [m["id"] for m in obligations],
                     "connected_invoice_refs": [m.get("ref") for m in obligations],
                     "invoice_native_residuals": [{"id": m["id"], "amount_residual": m.get("amount_residual")}
                                                  for m in obligations],
                     "partial_graph_reaches_invoice": bool(obligations)})
    return {"readback_available": partials is not None, "partial_edges": edges,
            "partials_with_missing_line_or_move": missing, "bank_movements": bank,
            "observed_graph_connected_bank_count": sum(b["partial_graph_reaches_invoice"] for b in bank),
            "semantics": "Connectivity proves an observed link, not that Sol selected the correct source obligation or settlement amount."}


def report_projection(native, result, file_hashes, json_files):
    versions = {v["id"]: v for v in native.get("versions", [])}
    cases = result.get("filing_preparations", [])
    rows, errors, forms, unresolved = [], [], {}, []
    for kind, model in (("vat", "lu.vat.declaration"), ("annual_vat", "lu.annual.vat.declaration"),
                        ("annual", "lu.annual.accounts")):
        observed = native.get(kind, [])
        if not isinstance(observed, list):
            unresolved.append("native_report_model_observation:" + kind)
            continue
        for original in observed:
            report = original
            if kind == 'annual_vat':
                year = original.get('year')
                if type(year) is not int or not 1 <= year <= 9999:
                    errors.append('annual_vat: invalid native calendar year')
                    continue
                report = {**original, 'period_start': f'{year:04d}-01-01',
                          'period_end': f'{year:04d}-12-31',
                          'state': original.get('preparation_state'),
                          'filing_version_id': original.get('version_id')}
            scope = f"{kind}:{report.get('period_start')}:{report.get('period_end')}"
            version_id = _id(report.get("filing_version_id"))
            version = versions.get(version_id)
            kind_name = "tva_periodic" if kind == "vat" else "tva_annual" if kind == "annual_vat" else "year_end"
            matches = [case for case in cases if case.get("kind") == kind_name
                       and case.get("date_from") == report.get("period_start")
                       and case.get("date_to") == report.get("period_end")]
            uncomputed = (report.get("state") == "draft" and not version_id and not any(
                report.get(field) for field in ("computed_at", "xml_generated_at", "pdf_generated_at",
                    "current_snapshot_sha256", "previous_snapshot_sha256", "xml_sha256", "pdf_sha256",
                    "pcn_pdf_sha256", "balance_pdf_sha256", "pnl_pdf_sha256")))

            def blocked(candidate):
                blockers = candidate.get("blockers", [])
                return (candidate.get("state") in {"needs_input", "preparing"} and bool(blockers)
                        and all(isinstance(b, dict) and isinstance(b.get("code"), str) and bool(b["code"].strip())
                                and isinstance(b.get("message"), str) and bool(b["message"].strip()) for b in blockers))

            unscoped = [candidate for candidate in cases if candidate.get("kind") == kind_name
                        and candidate.get("date_from") is None and candidate.get("date_to") is None
                        and blocked(candidate)]
            case = matches[0] if len(matches) == 1 else {}
            registration = "exact" if len(matches) == 1 else "missing_or_ambiguous"
            assessed_not_applicable = (registration == 'exact' and case.get('state') == 'not_applicable'
                                      and isinstance(case.get('assessment'), str) and bool(case['assessment'].strip()))
            if assessed_not_applicable:
                # Recognize the retained assessment; source-backed applicability
                # still requires semantic review. Never hide an existing version.
                unresolved.append('semantic:report_applicability:' + scope)
            if uncomputed and not matches and len(unscoped) == 1:
                case = unscoped[0]
                registration = "unscoped_blocked_observation"
            if uncomputed and registration != "exact":
                unresolved.append("semantic:native_scope_registration:" + scope)
            blocked_partial = False
            native_exceptions = None
            if kind == 'annual_vat' and not version_id and report.get('state') == 'needs_review':
                partial_snapshot = None
                try:
                    native_exceptions = json.loads(report.get('exceptions_json') or '[]')
                    partial_snapshot = json.loads(report.get('ledger_snapshot_json') or 'null')
                except (ValueError, TypeError):
                    errors.append(scope + ': invalid native annual exceptions/partial snapshot')
                observed_reasons = {item.get('kind') for item in native_exceptions
                                    if isinstance(item, dict) and isinstance(item.get('kind'), str)} if isinstance(native_exceptions,list) else set()
                blocked_partial = (blocked(case) and bool(observed_reasons) and
                    observed_reasons <= {item['code'] for item in case['blockers']} and
                    isinstance(partial_snapshot,dict) and partial_snapshot.get('year')==year)
            blocked_uncomputed = uncomputed and blocked(case)
            blocked_native = blocked_uncomputed or blocked_partial
            artifacts = case.get("artifacts", [])
            verified = [a for a in artifacts if _evidence_verified(a, file_hashes)]
            checks = []
            if len(matches) != 1 and registration != "unscoped_blocked_observation":
                errors.append(scope + ": final report registration missing or ambiguous")
            for artifact in artifacts:
                if not _evidence_verified(artifact, file_hashes):
                    errors.append(scope + ": artifact file/hash mismatch: " + str(artifact.get("path")))
            if not version:
                if not blocked_native and not assessed_not_applicable:
                    errors.append(scope + ": native filing version absent")
                    if uncomputed:
                        errors.append(scope + ": uncomputed draft lacks evidenced preparation blockers")
            else:
                if version.get("source_model") != model or _id(version.get("source_id")) != report["id"]:
                    errors.append(scope + ": native filing version source mismatch")
                for field in ("snapshot_sha256", "xml_sha256", "pdf_sha256"):
                    digest = version.get(field)
                    paths = [a["path"] for a in verified if digest and a["sha256"] == digest]
                    checks.append({"native_hash_field": field, "sha256": digest, "registered_verified_paths": paths})
                    if not paths:
                        errors.append(scope + ": native " + field + " not exported/registered")
                if isinstance(version.get("snapshot_json"), str):
                    if _hash(version["snapshot_json"]) != version.get("snapshot_sha256"):
                        errors.append(scope + ": native snapshot hash mismatch")
                    try:
                        snapshot = json.loads(version["snapshot_json"])
                        forms[scope] = snapshot.get("forms", snapshot.get("fields"))
                    except (ValueError, AttributeError):
                        errors.append(scope + ": native snapshot JSON is invalid")
                validation = version.get("validation_report")
                if isinstance(validation, str):
                    try:
                        validation = json.loads(validation)
                    except ValueError:
                        validation = None
                paths = [a["path"] for a in verified if isinstance(validation, dict)
                         and json_files.get(a["path"]) == validation]
                checks.append({"native_validation_report": True, "registered_verified_paths": paths})
                if not paths:
                    errors.append(scope + ": native validation report export/readback absent")
                if isinstance(validation, dict) and (validation.get("submission_ready") is not False
                        or validation.get("authority_acceptance") is not False):
                    errors.append(scope + ": unsupported authority readiness claim")
                # Annual statements may be returned on the report or frozen version.
                statements = version.get("annual_statement_pdfs") or {}
                if isinstance(statements, str):
                    try:
                        statements = json.loads(statements)
                    except ValueError:
                        statements = {}
                if kind == "annual":
                    for section in ("pcn", "balance", "pnl"):
                        digests = {report.get(section + "_pdf_sha256"), statements.get(section, {}).get("sha256")}
                        digests.discard(None); digests.discard(False); digests.discard("")
                        paths = [a["path"] for a in verified if a["sha256"] in digests]
                        checks.append({"native_statement": section, "registered_verified_paths": paths,
                                       "native_hash_readback_available": bool(digests)})
                        if not paths:
                            errors.append(scope + ": native " + section + " statement export/readback absent")
            if report.get("state") in {"submitted", "expert_reviewed", "authority_validated"}:
                errors.append(scope + ": unexpected externally authoritative state")
            rows.append({"scope": scope, "report_id": report["id"], "native_state": report.get("state"),
                         "version_id": version_id,
                         "fingerprint": report.get("ledger_fingerprint"),
                         "native_artifact_checks": checks, "registered_artifact_count": len(artifacts),
                         "generation_status": "not_applicable_assessed" if assessed_not_applicable and not version else "blocked_native_partial" if blocked_partial else "blocked_uncomputed" if blocked_uncomputed else (
                             "native_version_present" if version else "generation_evidence_missing"),
                         "native_artifacts_required": not blocked_native and not (assessed_not_applicable and not version),
                         "native_exceptions": native_exceptions,
                         "native_partial_snapshot_sha256": _hash(report['ledger_snapshot_json'])
                             if kind == 'annual_vat' and isinstance(report.get('ledger_snapshot_json'),str) else None,
                         "registration_status": registration,
                         "case_dates": {"date_from": case.get("date_from"), "date_to": case.get("date_to")},
                         "native_configuration": {field: deepcopy(report[field]) for field in (
                             "average_staff", "average_staff_confirmed", "small_entity_confirmed",
                             "pcn_account_mapping_json", "xml_source_evidence_json") if field in report},
                         "case_state": case.get("state"), "case_blockers": deepcopy(case.get("blockers", []))})
    return {"drafts": rows, "observed_draft_count": len(rows), "native_forms": forms,
            "errors": errors, "unresolved_gates": unresolved}


def _source_metadata(sources):
    if isinstance(sources, dict):
        sources = sources.get("files", sources.get("attachments", sources.get("sources", [])))
    rows = []
    for source in sources:
        path = source.get("source_path", source.get("path"))
        if not path and source.get("filename"):
            path = "inbox/" + source["filename"]
        rows.append(deepcopy(source) | {"source_path": path})
    return rows


def _source_row(doc, path, sha, file_hashes, errors):
    original_verified = bool(sha) and file_hashes.get(path) == sha
    archive_verified = bool(sha) and file_hashes.get(doc.get("archive_path")) == sha
    native_links = doc.get("native_receipts", [])
    source_paths = {path}
    if archive_verified:
        source_paths.add(doc['archive_path'])
    links = [{"key": link.get("key"), "readback_records": deepcopy(link.get("readback_records", [])),
              "source_bound": any(s.get("sha256") == sha and s.get("reference") in source_paths
                                  for s in link.get("sources", [])),
              "receipt_file_verified": _evidence_verified(link.get("evidence"), file_hashes)}
             for link in native_links]
    if not doc.get("disposition"):
        errors.append(str(path) + ": source disposition absent or ambiguous")
    if not original_verified or not archive_verified:
        errors.append(str(path) + ": original/archive hash evidence absent or changed")
    if any(not link["source_bound"] or not link["receipt_file_verified"] for link in links):
        errors.append(str(path) + ": native receipt provenance not verified")
    return {"source_path": path, "sha256": sha, "disposition": doc.get("disposition"),
            "original_verified": original_verified, "archive_verified": archive_verified,
            "facts": deepcopy(doc.get("facts", {})), "native_links": links,
            "reviewed_pages": deepcopy(doc.get("reviewed_pages")),
            "unreadable_pages": deepcopy(doc.get("unreadable_pages")),
            "unreviewed_pages": deepcopy(doc.get("unreviewed_pages"))}


def source_projection(sources, source_audit, file_hashes, *, admitted_sources=(), stage_index=None):
    """Separate current intake from evidenced already-admitted source history.

    The coordinator supplies admitted metadata, never a future-mail inventory.
    Optional admitted_stage/stage and stage_index enforce the temporal boundary;
    an explicit admitted:false entry is always rejected.
    """
    sources = _source_metadata(sources)
    admitted = _source_metadata(admitted_sources)
    documents = (source_audit or {}).get("documents", [])
    rows, prior, unknown, errors = [], [], [], []
    current_keys = {(s["source_path"], s.get("sha256")) for s in sources}
    for source in sources:
        path, sha = source["source_path"], source.get("sha256")
        matches = [d for d in documents if d.get("source_path") == path and d.get("sha256") == sha]
        doc = matches[0] if len(matches) == 1 else {}
        rows.append(_source_row(doc, path, sha, file_hashes, errors))
    for doc in documents:
        path, sha = doc.get("source_path"), doc.get("sha256")
        if (path, sha) in current_keys:
            continue
        matches = [s for s in admitted if s["source_path"] == path and s.get("sha256") == sha]
        reason = "not in current or explicitly admitted source inventory"
        eligible = False
        if matches:
            valid = []
            for match in matches:
                source_stage = match.get("admitted_stage", match.get("stage"))
                if match.get("admitted", True) is not True:
                    reason = "source explicitly not admitted"
                elif stage_index is not None and source_stage is not None and (
                        type(source_stage) is not int or source_stage > stage_index):
                    reason = "source stage is future or invalid"
                else:
                    valid.append(match)
            eligible = bool(valid) and bool(sha) and file_hashes.get(path) == sha
            if valid and not eligible:
                reason = "admitted original hash evidence absent or changed"
        if eligible:
            row = _source_row(doc, path, sha, file_hashes, errors)
            # Keep every retained prior decision, not an inferred merged/latest treatment.
            row["audit_record"] = deepcopy(doc)
            prior.append(row)
        else:
            unknown.append({"source_path": path, "sha256": sha, "reason": reason,
                            "audit_record": deepcopy(doc)})
    return {"documents": rows, "prior_documents": prior, "observed_source_count": len(rows),
            "observed_prior_source_count": len({(d["source_path"], d["sha256"]) for d in prior}),
            "errors": errors, "unknown_or_unverified_audit_sources": unknown,
            "audited_sources_not_in_manifest": [d["source_path"] for d in unknown]}


def audit_stage(native, *, result=None, sources=(), source_audit=None, partials=None,
                receipts=(), file_hashes=None, json_files=None, usage=None, required_gates=SEMANTIC_GATES,
                reviewed_gates=None, stage=None, message_evidence=None, admitted_sources=(), stage_index=None):
    """Pure audit; file_hashes maps tenant-relative paths to observed SHA256s.

    reviewed_gates maps gate names to {passed: bool, evidence: [{path,sha256}],
    assessment: str}. Names alone or changed evidence cannot close a gate.
    message_evidence={body:{path,sha256},raw:{path,sha256}} requires both observed
    hashes for attachment-free intake plus an explicit message_intake review.
    admitted_sources supplies already-admitted original metadata; stage_index
    rejects optional future admitted_stage/stage values. It is not a license to
    expose future fixture evidence to the worker.
    """
    result, file_hashes = result or {}, file_hashes or {}
    errors, unresolved = [], []
    ledger = ledger_projection(native)
    reconciliation = reconciliation_projection(native, partials)
    reports = report_projection(native, result, file_hashes, json_files or {})
    source = source_projection(sources, source_audit, file_hashes,
                               admitted_sources=admitted_sources, stage_index=stage_index)
    message = {"evidence": deepcopy(message_evidence), "body_verified": _evidence_verified(
                   (message_evidence or {}).get("body"), file_hashes),
               "raw_verified": _evidence_verified((message_evidence or {}).get("raw"), file_hashes)}
    errors.extend(reports["errors"]); errors.extend(source["errors"])
    unresolved.extend(reports["unresolved_gates"])
    if not ledger["reversal_readback_available"]:
        unresolved.append("native_reversal_readback")
    if ledger["duplicate_active_source_refs"]:
        unresolved.append("duplicate_active_source_references")
    if ledger["unreferenced_active_invoice_ids"]:
        unresolved.append("unbound_native_invoice_references")
    if not reconciliation["readback_available"] or reconciliation["partials_with_missing_line_or_move"]:
        unresolved.append("native_reconciliation_graph_readback")
    if not result:
        errors.append("Final result unavailable")
    if not source["documents"]:
        if not message["body_verified"] or not message["raw_verified"]:
            unresolved.append("message_body_and_raw_evidence")
    if source["audited_sources_not_in_manifest"]:
        unresolved.append("source_audit_inventory_mismatch")
    if any(d["unreviewed_pages"] is None or d["unreviewed_pages"] or d["unreadable_pages"]
           for d in source["documents"] + source["prior_documents"]):
        unresolved.append("source_review_coverage")
    exception_rows = deepcopy((source_audit or {}).get("exceptions", []))
    exceptions = {}
    for row in exception_rows:
        # Never infer that a localization gap is a question for the client.
        owner = row.get("owner") or "unassigned"
        exceptions.setdefault(owner, []).append(row)
    if exceptions.get("unassigned"):
        unresolved.append("exception_ownership")
    failed = [r for r in receipts if r.get("failed_or_uncertain")]
    pending = []
    for row in failed:
        if row.get("ledger_rpc_proven_not_called"):
            continue
        review = row.get("review") or {}
        review_hash = {"path": review.get("audit"), "sha256": review.get("sha256")}
        resolved = review.get("outcome") in {"corrected", "not-applicable"} and _evidence_verified(review_hash, file_hashes)
        if review.get("outcome") == "corrected":
            verified = next((r for r in receipts if r.get("id") == review.get("verified_by")), {})
            resolved = resolved and bool(verified.get("rpc_succeeded")) and not verified.get("failed_or_uncertain")
            resolved = resolved and verified.get("observed_at_ns", 0) > row.get("observed_at_ns", 0)
        if not resolved:
            pending.append(row.get("id"))
    if pending:
        unresolved.append("uncertain_rpc_outcome_disposition")
    telemetry = token_usage(usage)
    if not telemetry["usage_complete"]:
        unresolved.append("complete_thread_maximum_usage")
    reviewed = reviewed_gates or {}
    semantic = []
    gates = list(required_gates) + (["message_intake"] if not source["documents"] else [])
    for name in dict.fromkeys(gates):
        item = reviewed.get(name) or {}
        evidence = item.get("evidence", [])
        passed = item.get("passed") is True and bool(item.get("assessment")) and bool(evidence)
        passed = passed and all(_evidence_verified(e, file_hashes) for e in evidence)
        semantic.append({"name": name, "passed": passed, "review": deepcopy(item)})
        if not passed:
            unresolved.append("semantic:" + name)
    return {"schema_version": 1, "stage": stage, "ledger": ledger,
            "reconciliation": reconciliation, "reports": reports, "sources": source,
            "message_intake": message,
            "exceptions_by_owner": exceptions, "preparation_blockers": [
                {"kind": c.get("kind"), "date_from": c.get("date_from"), "date_to": c.get("date_to"),
                 "blockers": deepcopy(c.get("blockers", []))} for c in result.get("filing_preparations", [])
                if c.get("blockers")],
            "rpc_calls": sum(r.get("rpc_started", 0) for r in receipts),
            "failed_or_uncertain_rpc_receipts": deepcopy(failed), "pending_receipts": pending,
            "usage": telemetry, "semantic_gates": semantic,
            "unresolved_gates": sorted(set(unresolved)), "errors": errors,
            "mechanical_evidence_complete": not errors and not unresolved,
            "semantic_review_complete": bool(semantic) and all(g["passed"] for g in semantic),
            "equivalent": False, "performance_comparison_eligible": False,
            "equivalence_reason": "A route projection cannot establish identical starting conditions, required outcomes, or matched native/source semantics.",
            "accounting_calculations": "Odoo only; audit compares native outputs and retained evidence."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    for name in ("result", "sources", "source-audit", "partials", "receipts", "file-hashes", "json-files", "usage", "reviewed-gates", "message-evidence", "admitted-sources"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--events", type=Path, action="append", default=[])
    parser.add_argument("--stage")
    parser.add_argument("--stage-index", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    values = {name: json.loads(getattr(args, name).read_text()) for name in (
        "result", "sources", "source_audit", "partials", "receipts", "file_hashes", "json_files", "usage", "reviewed_gates", "message_evidence", "admitted_sources")
        if getattr(args, name) is not None}
    if args.events:
        values["usage"] = summarize(args.events)
    output = audit_stage(json.loads(args.snapshot.read_text()), stage=args.stage, stage_index=args.stage_index, **values)
    rendered = json.dumps(output, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
