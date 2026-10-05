"""Pure saved-evidence gates: no live Odoo, accounting arithmetic, or model."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "acceptance"))
from goal_workload_verify import audit_stage, ledger_projection, reconciliation_projection, token_usage


def example():
    snap = json.dumps({"forms": {"native_field": "source-stated-native-value"}})
    snapshot_sha = hashlib.sha256(snap.encode()).hexdigest()
    validation = {"submission_ready": False, "authority_acceptance": False, "internal_gap": "XSD unavailable"}
    native = {
        "moves": [{"id": 1, "move_type": "out_invoice", "ref": "SOURCE-001", "state": "posted",
                   "amount_residual": 0, "reversed_entry_id": False},
                  {"id": 2, "move_type": "entry", "ref": "BANK-001", "state": "posted"}],
        "lines": [{"id": 11, "move_id": [1, "INV"]}, {"id": 22, "move_id": [2, "BANK"]}],
        "bank": [{"id": 3, "payment_ref": "SOURCE-001", "move_id": [2, "BANK"], "is_reconciled": True}],
        "vat": [{"id": 8, "period_start": "2025-01-01", "period_end": "2025-03-31",
                 "state": "draft", "filing_version_id": [9, "v1"]}], "annual": [],
        "versions": [{"id": 9, "source_model": "lu.vat.declaration", "source_id": 8,
                      "snapshot_json": snap, "snapshot_sha256": snapshot_sha,
                      "xml_sha256": "a" * 64, "pdf_sha256": "b" * 64,
                      "validation_report": json.dumps(validation)}],
    }
    artifacts = [{"path": "reports/snapshot.json", "sha256": snapshot_sha},
                 {"path": "reports/vat.xml", "sha256": "a" * 64},
                 {"path": "reports/vat.pdf", "sha256": "b" * 64},
                 {"path": "reports/validation.json", "sha256": "c" * 64}]
    result = {"filing_preparations": [{"kind": "tva_periodic", "date_from": "2025-01-01",
              "date_to": "2025-03-31", "state": "needs_input", "artifacts": artifacts,
              "blockers": [{"code": "internal_xsd_gap", "message": "No developer schema"}]}]}
    hashes = {a["path"]: a["sha256"] for a in artifacts} | {
        "inbox/source.pdf": "d" * 64, "archive/source.pdf": "d" * 64,
        "internal/receipt.json": "e" * 64, "internal/review.json": "f" * 64}
    audit = {"documents": [{"source_path": "inbox/source.pdf", "sha256": "d" * 64,
             "archive_path": "archive/source.pdf", "disposition": "posted supported invoice",
             "facts": {"reference": "SOURCE-001"}, "reviewed_pages": [1], "unreviewed_pages": [],
             "unreadable_pages": [], "native_receipts": [{"key": "invoice:post",
              "evidence": {"path": "internal/receipt.json", "sha256": "e" * 64},
              "sources": [{"reference": "inbox/source.pdf", "sha256": "d" * 64}],
              "readback_records": [{"model": "account.move", "ids": [1]}]}]}],
             "exceptions": [{"owner": "internal", "reason": "XSD unavailable"}]}
    kwargs = {"result": result, "sources": {"files": [{"filename": "source.pdf", "sha256": "d" * 64}]},
              "source_audit": audit, "file_hashes": hashes,
              "json_files": {"reports/validation.json": validation},
              "partials": [{"id": 4, "debit_move_id": [11, "invoice"], "credit_move_id": [22, "bank"]}],
              "usage": {"threads": {"sol-thread": {"input_tokens": 100, "cached_input_tokens": 80,
                                                    "output_tokens": 10}}, "usage_complete": True}}
    return native, kwargs


def test_observed_completed_counts_do_not_certify_source_semantics_or_equivalence():
    native, kwargs = example()
    output = audit_stage(native, **kwargs)
    assert output["ledger"]["observed_counts"]["posted_invoices"] == 1
    assert output["reconciliation"]["observed_graph_connected_bank_count"] == 1
    assert output["reports"]["observed_draft_count"] == 1
    assert not output["errors"]
    assert "semantic:supported_work_completion" in output["unresolved_gates"]
    assert output["equivalent"] is False and output["performance_comparison_eligible"] is False
    assert output["exceptions_by_owner"] == {"internal": [{"owner": "internal", "reason": "XSD unavailable"}]}
    assert output["sources"]["documents"][0]["native_links"][0]["receipt_file_verified"]


@pytest.mark.parametrize('fault', [None, 'wrong_path', 'wrong_hash', 'unverified_archive'])
def test_native_receipt_can_bind_exact_verified_archive_copy(fault):
    native, kwargs = example()
    receipt = kwargs['source_audit']['documents'][0]['native_receipts'][0]
    receipt['sources'][0]['reference'] = 'archive/source.pdf'
    if fault == 'wrong_path':
        receipt['sources'][0]['reference'] = 'archive/unrelated.pdf'
        kwargs['file_hashes']['archive/unrelated.pdf'] = 'd' * 64
    elif fault == 'wrong_hash':
        receipt['sources'][0]['sha256'] = 'a' * 64
    elif fault == 'unverified_archive':
        kwargs['file_hashes'].pop('archive/source.pdf')
    output = audit_stage(native, **kwargs)
    link = output['sources']['documents'][0]['native_links'][0]
    assert link['source_bound'] is (fault is None)
    assert bool(output['errors']) is (fault is not None)
    assert output['performance_comparison_eligible'] is False


def annual_example():
    native,kwargs=example()
    native['annual_vat']=[{'id':12,'year':2025,'filing_regime':'quarterly',
        'source_mode':'ledger','preparation_state':'needs_review','version_id':False,
        'ledger_snapshot_json':json.dumps({'year':2025,'entries':[]}),
        'exceptions_json':json.dumps([{'kind':'unmapped_account','account_id':99}])}]
    kwargs['result']['filing_preparations'].append({'kind':'tva_annual','date_from':'2025-01-01',
        'date_to':'2025-12-31','state':'preparing','artifacts':[],
        'blockers':[{'code':'unmapped_account','message':'Native mapping classification remains review work'}]})
    return native,kwargs


def test_actual_annual_vat_partial_draft_retained_without_inventing_generated_artifacts():
    native,kwargs=annual_example()
    result=audit_stage(native,**kwargs)
    annual=next(r for r in result['reports']['drafts'] if r['scope'].startswith('annual_vat:'))
    assert result['reports']['observed_draft_count']==2
    assert annual['native_state']=='needs_review' and annual['version_id'] is None
    assert annual['generation_status']=='blocked_native_partial'
    assert not annual['native_artifacts_required'] and annual['native_partial_snapshot_sha256']
    assert not result['errors']
    assert not result['performance_comparison_eligible']


@pytest.mark.parametrize('fault',['missing_registration','missing_exception','wrong_year','invalid_partial','false_ready'])
def test_annual_vat_missing_or_misleading_partial_evidence_cannot_pass(fault):
    native,kwargs=annual_example()
    report=native['annual_vat'][0];case=kwargs['result']['filing_preparations'][-1]
    if fault=='missing_registration':kwargs['result']['filing_preparations'].pop()
    if fault=='missing_exception':case['blockers']=[{'code':'different','message':'Not the native exception'}]
    if fault=='wrong_year':report['ledger_snapshot_json']='{"year":2026}'
    if fault=='invalid_partial':report['ledger_snapshot_json']='unverified claimed calculation'
    if fault=='false_ready':case['state']='ready'
    result=audit_stage(native,**kwargs)
    assert result['errors'] and not result['performance_comparison_eligible']


def test_missing_native_annual_model_is_explicit_unknown():
    native,kwargs=example()
    native['annual_vat']={'capability':'model_not_installed'}
    result=audit_stage(native,**kwargs)
    assert 'native_report_model_observation:annual_vat' in result['unresolved_gates']


def test_reversal_excludes_extinguished_original_and_reversal_without_hiding_active_correction():
    native, _ = example()
    native["moves"].extend([
        {"id": 5, "state": "posted", "move_type": "out_refund", "ref": "SOURCE-001-REV", "reversed_entry_id": [1, "original"]},
        {"id": 6, "state": "posted", "move_type": "out_invoice", "ref": "SOURCE-001", "reversed_entry_id": False},
        {"id": 7, "state": "draft", "move_type": "out_refund", "ref": "SOURCE-001-REV2", "reversed_entry_id": [6, "correction"]},
    ])
    ledger = ledger_projection(native)
    assert ledger["active_obligations_by_source_ref"] == {"SOURCE-001": [6]}
    assert ledger["reversed_obligation_ids"] == [1]
    assert ledger["posted_reversal_move_ids"] == [5]
    assert ledger["observed_counts"]["posted_invoices"] == 3


def test_duplicate_source_ref_is_exposed_and_missing_reversal_metadata_stays_unknown():
    native, kwargs = example()
    native["moves"].append(native["moves"][0] | {"id": 10})
    native["moves"][0].pop("reversed_entry_id")
    output = audit_stage(native, **kwargs)
    assert output["ledger"]["duplicate_active_source_refs"] == {"SOURCE-001": [1, 10]}
    assert "duplicate_active_source_references" in output["unresolved_gates"]
    assert "native_reversal_readback" in output["unresolved_gates"]


def test_paid_flags_alone_do_not_establish_actual_reconciliation_graph():
    native, kwargs = example()
    native["moves"][0]["payment_state"] = "paid"
    output = audit_stage(native, **(kwargs | {"partials": []}))
    bank = output["reconciliation"]["bank_movements"][0]
    assert bank["native_is_reconciled"] is True
    assert bank["partial_graph_reaches_invoice"] is False
    assert not output["semantic_review_complete"]


def test_native_payment_bridge_and_partial_payment_keep_exact_residual_readback():
    native, kwargs = example()
    native["moves"][0]["amount_residual"] = "native-nonzero-residual"
    native["moves"].append({"id": 5, "move_type": "entry", "state": "posted"})
    native["lines"].append({"id": 55, "move_id": [5, "payment"]})
    partials = [{"id": 6, "debit_move_id": 11, "credit_move_id": 55},
                {"id": 7, "debit_move_id": 55, "credit_move_id": 22}]
    output = reconciliation_projection(native, partials)
    assert output["bank_movements"][0]["connected_invoice_ids"] == [1]
    assert output["bank_movements"][0]["invoice_native_residuals"] == [
        {"id": 1, "amount_residual": "native-nonzero-residual"}]
    assert len(output["partial_edges"]) == 2


def test_missing_native_edge_readbacks_are_gated_not_silently_dropped():
    native, kwargs = example()
    output = audit_stage(native, **(kwargs | {"partials": [{"id": 6, "debit_move_id": 999, "credit_move_id": 22}]}))
    assert output["reconciliation"]["partials_with_missing_line_or_move"] == [6]
    assert "native_reconciliation_graph_readback" in output["unresolved_gates"]


@pytest.mark.parametrize("fault", ["missing_file", "changed_file", "wrong_version_source", "snapshot_hash", "validation_missing"])
def test_native_report_and_result_artifact_evidence_failures_are_not_counted_as_complete(fault):
    native, kwargs = example()
    if fault == "missing_file":
        kwargs["file_hashes"].pop("reports/vat.xml")
    elif fault == "changed_file":
        kwargs["file_hashes"]["reports/vat.pdf"] = "0" * 64
    elif fault == "wrong_version_source":
        native["versions"][0]["source_id"] = 999
    elif fault == "snapshot_hash":
        native["versions"][0]["snapshot_json"] = "{}"
    elif fault == "validation_missing":
        kwargs["json_files"] = {}
    output = audit_stage(native, **kwargs)
    assert output["errors"] and not output["mechanical_evidence_complete"]


def test_annual_native_statements_each_need_registered_verified_bytes_and_source_version():
    native, kwargs = example()
    report = native["vat"].pop()
    native["annual"] = [report]
    native["versions"][0]["source_model"] = "lu.annual.accounts"
    native["versions"][0]["annual_statement_pdfs"] = {}
    case = kwargs["result"]["filing_preparations"][0]
    case["kind"] = "year_end"
    for section, sha in (("pcn", "1" * 64), ("balance", "2" * 64), ("pnl", "3" * 64)):
        path = "reports/" + section + ".pdf"
        case["artifacts"].append({"path": path, "sha256": sha})
        kwargs["file_hashes"][path] = sha
        native["versions"][0]["annual_statement_pdfs"][section] = {"sha256": sha}
    assert not audit_stage(native, **kwargs)["errors"]
    kwargs["file_hashes"].pop("reports/pcn.pdf")
    errors = audit_stage(native, **kwargs)["errors"]
    assert any("native pcn statement export/readback absent" in error for error in errors)


def test_authority_ready_or_submitted_native_state_cannot_pass_a_draft_benchmark():
    native, kwargs = example()
    native["vat"][0]["state"] = "submitted"
    kwargs["json_files"]["reports/validation.json"]["authority_acceptance"] = True
    native["versions"][0]["validation_report"] = json.dumps(kwargs["json_files"]["reports/validation.json"])
    errors = audit_stage(native, **kwargs)["errors"]
    assert any("unsupported authority readiness claim" in error for error in errors)
    assert any("externally authoritative state" in error for error in errors)


@pytest.mark.parametrize("fault", ["archive", "receipt_hash", "receipt_source", "unknown_pages", "unassigned_exception"])
def test_source_provenance_actual_coverage_and_exception_ownership_are_independent_gates(fault):
    native, kwargs = example()
    doc = kwargs["source_audit"]["documents"][0]
    if fault == "archive":
        kwargs["file_hashes"].pop("archive/source.pdf")
    elif fault == "receipt_hash":
        kwargs["file_hashes"]["internal/receipt.json"] = "0" * 64
    elif fault == "receipt_source":
        doc["native_receipts"][0]["sources"][0]["reference"] = "inbox/other.pdf"
    elif fault == "unknown_pages":
        doc["unreviewed_pages"] = None
    elif fault == "unassigned_exception":
        kwargs["source_audit"]["exceptions"][0].pop("owner")
    output = audit_stage(native, **kwargs)
    assert not output["mechanical_evidence_complete"]
    if fault == "unknown_pages":
        assert "source_review_coverage" in output["unresolved_gates"]
    elif fault == "unassigned_exception":
        assert "exception_ownership" in output["unresolved_gates"]
    else:
        assert output["errors"]


def test_failed_rpc_only_closes_with_retained_disposition_and_successful_later_native_readback():
    native, kwargs = example()
    receipts = [{"id": "failed", "failed_or_uncertain": True, "rpc_started": 1, "rpc_succeeded": 0,
                 "observed_at_ns": 10, "review": {"outcome": "corrected", "audit": "internal/review.json",
                  "sha256": "f" * 64, "verified_by": "readback"}},
                {"id": "readback", "failed_or_uncertain": False, "rpc_started": 1,
                 "rpc_succeeded": 1, "observed_at_ns": 20}]
    output = audit_stage(native, **(kwargs | {"receipts": receipts}))
    assert output["pending_receipts"] == [] and output["rpc_calls"] == 2
    receipts[1]["observed_at_ns"] = 5
    output = audit_stage(native, **(kwargs | {"receipts": receipts}))
    assert output["pending_receipts"] == ["failed"]
    receipts[0]["ledger_rpc_proven_not_called"] = True
    assert audit_stage(native, **(kwargs | {"receipts": receipts}))["pending_receipts"] == []


def test_repeated_thread_usage_snapshots_use_maxima_and_distinct_threads_sum():
    usage = [{"threads": {"one": {"input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 10}}, "usage_complete": True},
             {"threads": {"one": {"input_tokens": 200, "cached_input_tokens": 150, "output_tokens": 15},
                          "two": {"input_tokens": 50, "cached_input_tokens": 25, "output_tokens": 5}}, "usage_complete": True}]
    output = token_usage(usage)
    assert output["known_usage"] == {"input_tokens": 250, "cached_input_tokens": 175,
                                     "uncached_input_tokens": 75, "output_tokens": 20}
    assert output["usage_complete"]
    usage[1]["usage_complete"] = False
    assert not token_usage(usage)["usage_complete"]


def test_invalid_thread_usage_cannot_disappear_into_complete_totals():
    assert not token_usage({"threads": {"good": {"input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 10},
                                         "bad": {"input_tokens": -1}}, "usage_complete": True})["usage_complete"]
    assert not token_usage({"threads": {"bad": {"input_tokens": 1, "cached_input_tokens": 2, "output_tokens": 0}},
                            "usage_complete": True})["usage_complete"]


def test_even_full_hash_bound_semantic_review_cannot_claim_matched_equivalence():
    native, kwargs = example()
    reviewed = {name: {"passed": True, "assessment": "Actual retained source and native review",
                       "evidence": [{"path": "internal/review.json", "sha256": "f" * 64}]}
                for name in ("source_treatments", "bank_matches", "report_scopes", "report_content",
                             "correspondence", "supported_work_completion")}
    output = audit_stage(native, **(kwargs | {"reviewed_gates": reviewed}))
    assert output["semantic_review_complete"] and output["mechanical_evidence_complete"]
    assert not output["equivalent"] and not output["performance_comparison_eligible"]
    kwargs["file_hashes"]["internal/review.json"] = "0" * 64
    assert not audit_stage(native, **(kwargs | {"reviewed_gates": reviewed}))["semantic_review_complete"]


def test_audit_is_deterministic_and_does_not_modify_any_supplied_evidence():
    native, kwargs = example()
    before = deepcopy((native, kwargs))
    one = audit_stage(native, stage="stage-2", **kwargs)
    assert one == audit_stage(native, stage="stage-2", **kwargs)
    assert (native, kwargs) == before


def test_cli_reads_only_saved_inputs_and_emits_same_pure_audit(tmp_path, monkeypatch):
    import goal_workload_verify
    native, kwargs = example()
    snapshot = tmp_path / "native.json"; snapshot.write_text(json.dumps(native))
    result = tmp_path / "result.json"; result.write_text(json.dumps(kwargs["result"]))
    target = tmp_path / "audit.json"
    monkeypatch.setattr(sys, "argv", ["verify", str(snapshot), "--result", str(result), "--output", str(target)])
    goal_workload_verify.main()
    output = json.loads(target.read_text())
    assert output == audit_stage(native, result=kwargs["result"])
    assert not output["equivalent"]


def body_only_stage():
    native = {"moves": [], "lines": [], "bank": [], "vat": [], "annual": [], "versions": []}
    message = {"body": {"path": "inbox/message.txt", "sha256": "a" * 64},
               "raw": {"path": "inbox/accepted.eml", "sha256": "b" * 64}}
    kwargs = {"result": {"status": "needs_client_input"}, "sources": [], "partials": [],
              "file_hashes": {"inbox/message.txt": "a" * 64, "inbox/accepted.eml": "b" * 64},
              "message_evidence": message, "required_gates": [],
              "usage": {"threads": {"one": {"input_tokens": 100, "cached_input_tokens": 80,
                                            "output_tokens": 10}}, "usage_complete": True}}
    return native, kwargs


def test_no_attachments_is_legitimate_hash_bound_message_intake_not_missing_documents():
    native, kwargs = body_only_stage()
    output = audit_stage(native, **kwargs)
    assert "source_inventory_and_disposition" not in output["unresolved_gates"]
    assert "message_body_and_raw_evidence" not in output["unresolved_gates"]
    assert output["sources"]["observed_source_count"] == 0
    assert output["message_intake"]["body_verified"] and output["message_intake"]["raw_verified"]
    # Even an explicitly empty required_gates cannot bypass actual body assessment.
    assert output["unresolved_gates"] == ["semantic:message_intake"]
    kwargs["reviewed_gates"] = {"message_intake": {"passed": True,
        "assessment": "Reviewed admitted body: onboarding facts only; no unsupported transactions invented",
        "evidence": list(kwargs["message_evidence"].values())}}
    reviewed = audit_stage(native, **kwargs)
    assert reviewed["mechanical_evidence_complete"] and reviewed["semantic_review_complete"]
    assert not reviewed["equivalent"]


@pytest.mark.parametrize("fault", ["absent", "body_missing", "raw_missing", "raw_changed"])
def test_attachment_free_intake_requires_both_retained_body_and_raw_hashes(fault):
    native, kwargs = body_only_stage()
    if fault == "absent":
        kwargs["message_evidence"] = None
    elif fault == "body_missing":
        kwargs["file_hashes"].pop("inbox/message.txt")
    elif fault == "raw_missing":
        kwargs["file_hashes"].pop("inbox/accepted.eml")
    else:
        kwargs["file_hashes"]["inbox/accepted.eml"] = "0" * 64
    output = audit_stage(native, **kwargs)
    assert "message_body_and_raw_evidence" in output["unresolved_gates"]
    assert not output["mechanical_evidence_complete"]


def test_prior_admitted_audit_sources_preserve_facts_history_without_false_current_intake_mismatch():
    native, kwargs = example()
    original_doc = deepcopy(kwargs["source_audit"]["documents"][0])
    kwargs["admitted_sources"] = kwargs["sources"]
    kwargs["sources"] = []
    output = audit_stage(native, stage_index=2, **kwargs)
    assert output["sources"]["documents"] == []
    assert output["sources"]["observed_prior_source_count"] == 1
    prior = output["sources"]["prior_documents"][0]
    assert prior["audit_record"] == original_doc
    assert prior["facts"] == original_doc["facts"] and prior["native_links"][0]["receipt_file_verified"]
    assert not output["sources"]["audited_sources_not_in_manifest"]
    assert "source_audit_inventory_mismatch" not in output["unresolved_gates"]
    # A body-only followup still requires its own body/raw intake evidence.
    assert "message_body_and_raw_evidence" in output["unresolved_gates"]


@pytest.mark.parametrize("fault", ["unknown", "wrong_hash", "original_changed", "not_admitted", "future_stage"])
def test_unknown_unverified_or_future_prior_audit_documents_still_block(fault):
    native, kwargs = example()
    admitted = [{"source_path": "inbox/source.pdf", "sha256": "d" * 64, "admitted_stage": 1}]
    if fault == "unknown":
        admitted = []
    elif fault == "wrong_hash":
        admitted[0]["sha256"] = "0" * 64
    elif fault == "original_changed":
        kwargs["file_hashes"]["inbox/source.pdf"] = "0" * 64
    elif fault == "not_admitted":
        admitted[0]["admitted"] = False
    elif fault == "future_stage":
        admitted[0]["admitted_stage"] = 3
    kwargs["sources"] = []
    output = audit_stage(native, admitted_sources=admitted, stage_index=2, **kwargs)
    assert output["sources"]["prior_documents"] == []
    assert output["sources"]["unknown_or_unverified_audit_sources"][0]["source_path"] == "inbox/source.pdf"
    assert "source_audit_inventory_mismatch" in output["unresolved_gates"]


def test_multiple_prior_decisions_retain_history_and_cannot_hide_changed_archive_or_unknown_coverage():
    native, kwargs = example()
    previous = kwargs["source_audit"]["documents"][0]
    later = deepcopy(previous) | {"facts": {"reference": "SOURCE-001", "correction_review": "new source explains corrected treatment"}}
    kwargs["source_audit"]["documents"].append(later)
    kwargs["admitted_sources"] = kwargs["sources"]
    kwargs["sources"] = []
    output = audit_stage(native, **kwargs)
    assert output["sources"]["observed_prior_source_count"] == 1
    assert len(output["sources"]["prior_documents"]) == 2
    assert output["sources"]["prior_documents"][1]["facts"]["correction_review"]
    later["unreviewed_pages"] = None
    kwargs["file_hashes"]["archive/source.pdf"] = "0" * 64
    output = audit_stage(native, **kwargs)
    assert "source_review_coverage" in output["unresolved_gates"]
    assert any("original/archive hash" in error for error in output["errors"])


def test_verified_prior_metadata_does_not_admit_same_filename_with_different_source_hash():
    native, kwargs = example()
    kwargs["sources"] = []
    kwargs["admitted_sources"] = [{"filename": "source.pdf", "sha256": "0" * 64}]
    output = audit_stage(native, **kwargs)
    assert output["sources"]["prior_documents"] == []
    assert "source_audit_inventory_mismatch" in output["unresolved_gates"]


def test_current_prior_and_unknown_future_sources_are_partitioned_without_losing_evidence():
    native, kwargs = example()
    current = deepcopy(kwargs["source_audit"]["documents"][0])
    current.update(source_path="inbox/current.pdf", sha256="1" * 64, archive_path="archive/current.pdf",
                   facts={"current_evidence": "new source admitted only at this stage"}, native_receipts=[])
    future = deepcopy(current) | {"source_path": "inbox/future.pdf", "sha256": "2" * 64,
                                  "facts": {"future_evidence": "must remain unadmitted"}}
    kwargs["source_audit"]["documents"].extend([current, future])
    kwargs["file_hashes"].update({"inbox/current.pdf": "1" * 64, "archive/current.pdf": "1" * 64})
    kwargs["sources"] = [{"source_path": "inbox/current.pdf", "sha256": "1" * 64}]
    kwargs["admitted_sources"] = [{"source_path": "inbox/source.pdf", "sha256": "d" * 64, "admitted_stage": 1}]
    output = audit_stage(native, stage_index=2, **kwargs)
    assert not output["errors"]
    assert output["sources"]["documents"][0]["facts"] == current["facts"]
    assert output["sources"]["prior_documents"][0]["source_path"] == "inbox/source.pdf"
    assert output["sources"]["audited_sources_not_in_manifest"] == ["inbox/future.pdf"]
    assert output["sources"]["unknown_or_unverified_audit_sources"][0]["audit_record"] == future


def blocked_annual_stage():
    native, kwargs = example()
    native["vat"] = []; native["versions"] = []
    native["annual"] = [{"id": 1, "period_start": "2026-01-01", "period_end": "2026-12-31",
                         "state": "draft", "filing_version_id": False,
                         "average_staff": 0, "average_staff_confirmed": False,
                         "small_entity_confirmed": False, "pcn_account_mapping_json": "{}"}]
    kwargs["result"]["filing_preparations"] = [{"kind": "year_end", "state": "needs_input",
        "date_from": None, "date_to": None, "artifacts": [], "blockers": [
            {"code": "staff_unknown", "message": "Annual average staff not evidenced"},
            {"code": "entity_eligibility", "message": "Small-entity eligibility remains unconfirmed"},
            {"code": "native_pcn_mapping", "message": "Native statutory account mapping inputs missing"}]}]
    return native, kwargs


def test_uncomputed_blocked_annual_draft_is_observed_without_invented_scope_or_missing_artifacts():
    native, kwargs = blocked_annual_stage()
    output = audit_stage(native, **kwargs)
    assert not output["errors"]
    row = output["reports"]["drafts"][0]
    assert row["scope"] == "annual:2026-01-01:2026-12-31"
    assert row["generation_status"] == "blocked_uncomputed" and not row["native_artifacts_required"]
    assert row["native_artifact_checks"] == [] and row["version_id"] is None
    assert row["registration_status"] == "unscoped_blocked_observation"
    assert row["case_dates"] == {"date_from": None, "date_to": None}
    assert row["case_blockers"] == kwargs["result"]["filing_preparations"][0]["blockers"]
    assert row["native_configuration"]["average_staff_confirmed"] is False
    assert row["native_configuration"]["small_entity_confirmed"] is False
    assert "semantic:native_scope_registration:annual:2026-01-01:2026-12-31" in output["unresolved_gates"]
    assert not output["mechanical_evidence_complete"] and not output["equivalent"]


def test_exact_scoped_blocked_uncomputed_case_needs_no_premature_native_exports():
    native, kwargs = blocked_annual_stage()
    kwargs["result"]["filing_preparations"][0].update(date_from="2026-01-01", date_to="2026-12-31", state="preparing")
    output = audit_stage(native, **kwargs)
    assert not output["errors"]
    row = output["reports"]["drafts"][0]
    assert row["registration_status"] == "exact" and row["generation_status"] == "blocked_uncomputed"
    assert not any("native_scope_registration" in gate for gate in output["unresolved_gates"])
    # General treatment/readiness gates still require the retained semantic audit.
    assert "semantic:supported_work_completion" in output["unresolved_gates"]


def test_exact_not_applicable_assessment_is_registered_without_inventing_a_filing_version():
    native, kwargs = blocked_annual_stage()
    case = kwargs['result']['filing_preparations'][0]
    case.update(date_from='2026-01-01', date_to='2026-12-31', state='not_applicable',
                assessment='Retained source establishes this report is not applicable; semantic review still required.')
    output = audit_stage(native, **kwargs)
    assert not output['errors']
    row = output['reports']['drafts'][0]
    assert row['registration_status'] == 'exact'
    assert row['generation_status'] == 'not_applicable_assessed'
    assert not row['native_artifacts_required']
    assert 'semantic:report_applicability:annual:2026-01-01:2026-12-31' in output['unresolved_gates']
    assert not output['equivalent']
    case['assessment'] = ''
    assert audit_stage(native, **kwargs)['errors']


def test_not_applicable_cannot_hide_existing_native_version_exports():
    native, kwargs = example()
    kwargs['result']['filing_preparations'][0].update(state='not_applicable',
        assessment='Applicability unresolved pending semantic review', artifacts=[])
    output = audit_stage(native, **kwargs)
    assert any('not exported/registered' in error for error in output['errors'])


@pytest.mark.parametrize("fault", ["no_blockers", "imprecise_blocker", "prepared_claim", "ambiguous_unscoped", "computed_state", "computed_fingerprint", "missing_version_readback"])
def test_uncomputed_exception_cannot_hide_missing_reason_or_actual_native_generation(fault):
    native, kwargs = blocked_annual_stage()
    case = kwargs["result"]["filing_preparations"][0]
    report = native["annual"][0]
    if fault == "no_blockers":
        case["blockers"] = []
    elif fault == "imprecise_blocker":
        case["blockers"] = [{"code": "", "message": "unknown"}]
    elif fault == "prepared_claim":
        case["state"] = "prepared"
    elif fault == "ambiguous_unscoped":
        kwargs["result"]["filing_preparations"].append(deepcopy(case))
    elif fault == "computed_state":
        report["state"] = "computed"
    elif fault == "computed_fingerprint":
        report["current_snapshot_sha256"] = "f" * 64
    elif fault == "missing_version_readback":
        report["filing_version_id"] = [9, "native pointer"]
    output = audit_stage(native, **kwargs)
    assert output["errors"]
    assert any("native filing version absent" in error for error in output["errors"])
    assert output["reports"]["drafts"][0]["generation_status"] != "blocked_uncomputed"
    assert not output["mechanical_evidence_complete"]


def test_present_native_version_requires_every_export_even_when_result_still_reports_inputs_missing():
    native, kwargs = example()
    case = kwargs["result"]["filing_preparations"][0]
    case.update(date_from=None, date_to=None, state="needs_input", artifacts=[])
    output = audit_stage(native, **kwargs)
    row = output["reports"]["drafts"][0]
    assert row["generation_status"] == "native_version_present" and row["native_artifacts_required"]
    errors = output["errors"]
    for field in ("snapshot_sha256", "xml_sha256", "pdf_sha256"):
        assert any("native " + field + " not exported/registered" in error for error in errors)
    assert any("native validation report export/readback absent" in error for error in errors)
    assert any("final report registration missing" in error for error in errors)
