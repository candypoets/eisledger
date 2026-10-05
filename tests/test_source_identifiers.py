"""Transcription guard tests: no Odoo, Docker, mailbox, or model invocation."""
import copy
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from eisledger import odoo_cli
from eisledger import source_identifiers as source


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"; workspace.mkdir()
    inbox = workspace / "inbox"; inbox.mkdir()
    attachment = inbox / "employer.pdf"; attachment.write_bytes(b"%PDF-retained-test-source")
    digest = hashlib.sha256(attachment.read_bytes()).hexdigest()
    job = tmp_path / "job"; job.mkdir()
    extraction = job / "document-extraction"; extraction.mkdir()
    text = extraction / "embedded.txt"
    text.write_text("Employer registration\nSECUline identifier TST001; employee 001234.\n")
    manifest = job / "document-extraction.json"
    manifest.write_text(json.dumps({"attachments": [{"status": "processed", "source_path": "inbox/employer.pdf",
        "sha256": digest, "embedded_text_path": str(text), "ocr_text_paths": []}]}))
    snapshot = source.snapshot_sources(manifest, workspace)
    source.save_catalog(snapshot, job)
    monkeypatch.setenv("EISLEDGER_JOB_DIR", str(job))
    monkeypatch.setenv("EISLEDGER_WORKSPACE", str(workspace))
    spec = {"text": "s1-embedded", "line": 2, "start": 20, "end": 26}
    # Derive the offsets from the line in this test, not another typed identifier.
    line = snapshot["texts"]["s1-embedded"]["lines"][1]
    spec.update(start=line.index("TST001"), end=line.index("TST001") + 6)
    return SimpleNamespace(snapshot=snapshot, job=job, workspace=workspace,
        attachment=attachment, extraction=text, digest=digest, manifest=manifest,
        ref={"$source": spec})


def test_copy_verbatim_nested_payload_and_preserve_leading_zeros(prepared):
    p = prepared
    listing = source.describe(p.snapshot, "s1-embedded")
    token = next(t for t in listing["lines"][1]["tokens"] if t["value"] == "001234")
    plan = [{"facts": [{"value_text": p.ref}, {"value_text": token["reference"]}]}, {"$ref": "created"}]
    copied = source.resolve_sources(plan, p.snapshot)
    assert [f["value_text"] for f in copied[0]["facts"]] == ["TST001", "001234"]
    assert copied[1] == {"$ref": "created"}
    assert plan[0]["facts"][0]["value_text"] == p.ref  # Not a mutating resolver.
    assert (p.job / source.CATALOG).stat().st_mode & 0o777 == 0o600


def test_exact_multitoken_occurrences_are_explicit_preserve_duplicates_and_whitespace(prepared):
    snapshot=copy.deepcopy(prepared.snapshot)
    snapshot['texts']['s1-embedded']['lines']=['Name ACME SARL; Name ACME SARL','ACME  SARL']
    result=source.literal_occurrences(snapshot,'s1-embedded','ACME SARL')
    assert len(result['occurrences'])==2
    handles=[row['reference']['$source'] for row in result['occurrences']]
    assert handles[0]!=handles[1]
    assert [source.select(snapshot,h) for h in handles]==['ACME SARL','ACME SARL']
    assert len(source.literal_occurrences(snapshot,'s1-embedded','ACME  SARL')['occurrences'])==1
    assert not source.literal_occurrences(snapshot,'s1-embedded','acme sarl')['occurrences']
    with pytest.raises(ValueError):source.literal_occurrences(snapshot,'s1-embedded',' ACME SARL ')
    assert result['source']['source_sha256']==prepared.digest


def test_returned_token_handles_round_trip_without_counting_offsets(prepared):
    listing = source.describe(prepared.snapshot, 's1-embedded', first=2, count=1)
    assert listing['lines'][0]['line'] == 2
    for token in listing['lines'][0]['tokens']:
        assert isinstance(token['reference']['$source'], str)
        assert source.resolve_sources(token['reference'], prepared.snapshot) == token['value']
    assert source.select(prepared.snapshot, 's1-embedded:L2:T3') == 'TST001'
    assert source.select(prepared.snapshot, 's1-embedded:L2:T5') == '001234'


@pytest.mark.parametrize('handle', ['s1-embedded:L0:T1', 's1-embedded:L-1:T1',
    's1-embedded:L1:T0', 's1-embedded:L1:T999', 's1-embedded:L999:T1',
    's1-unknown:L1:T1', 's1-embedded:L2:T3:extra', 'TST001'])
def test_invalid_token_handle_rejected_before_rpc(prepared, monkeypatch, handle):
    monkeypatch.setattr(odoo_cli, '_client', lambda: pytest.fail('must not connect'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'call', 'res.company', 'write',
        '--args-json', json.dumps([[1], {'lu_seculine_id': {'$source': handle}}])])
    with pytest.raises(SystemExit) as error:
        odoo_cli.main()
    assert error.value.code == 2


def test_token_handle_preserves_punctuation_unicode_and_zeroes():
    snapshot = {'texts': {'s1-embedded': {'lines': ['ID 00-ÉT.001/25']}}}
    token = source.describe(snapshot, 's1-embedded')['lines'][0]['tokens'][1]
    assert source.resolve_sources(token['reference'], snapshot) == '00-ÉT.001/25'


def test_literal_field_delimiters_copy_complete_names_without_counting_characters():
    snapshot={'texts':{'s1-embedded':{'lines':['Company: Goal Disposable Accounting','Supplier: Société 00-ÉT S.à r.l.; customer: Exact tenant']}}}
    assert source.select(snapshot,{'text':'s1-embedded','line':1})=='Company: Goal Disposable Accounting'
    assert source.select(snapshot,{'text':'s1-embedded','line':1,'after':'Company: '})=='Goal Disposable Accounting'
    assert source.select(snapshot,{'text':'s1-embedded','line':2,'after':'Supplier: ','before':'; customer:'})=='Société 00-ÉT S.à r.l.'
    for spec in ({'text':'s1-embedded','line':2,'after':'Missing: '},
                 {'text':'s1-embedded','line':2,'after':'Supplier: ','before':'; absent'},
                 {'text':'s1-embedded','line':2,'after':'Supplier: ','start':10}):
        with pytest.raises(ValueError):source.select(snapshot,spec)
    snapshot['texts']['s1-embedded']['lines'][0]='Company: A; Company: B'
    with pytest.raises(ValueError,match='ambiguous'):
        source.select(snapshot,{'text':'s1-embedded','line':1,'after':'Company: '})


def test_delimited_column_preserves_exact_source_zeroes_unicode_and_missing_inputs():
    snapshot={'texts':{'s1-embedded':{'lines':['2025-04-10 | 00-ÉT.001/25 | Société S.à r.l. | EUR -234','001234;unknown;;50 or 80']}}}
    selector={'text':'s1-embedded','line':1,'separator':' | ','column':2}
    assert source.select(snapshot,selector)=='00-ÉT.001/25'
    assert source.select(snapshot,{**selector,'column':4})=='EUR -234'
    assert source.select(snapshot,{**selector,'line':2,'separator':';','column':1})=='001234'
    assert source.select(snapshot,{**selector,'line':2,'separator':';','column':4})=='50 or 80'
    for change in [{'column':5},{'column':0},{'column':True},{'separator':''},{'line':0}, {'line':2,'separator':';','column':3}]:
        with pytest.raises(ValueError):source.select(snapshot,{**selector,**change})


@pytest.mark.parametrize("change", [{"line": 0}, {"line": -1}, {"line": True}, {"line": 4},
    {"start": -1}, {"end": 999}, {"text": "../../secret"}, {"extra": "not-allowed"}])
def test_invalid_selections_rejected_without_echoing_content(prepared, change):
    with pytest.raises(ValueError) as error:
        source.select(prepared.snapshot, prepared.ref["$source"] | change)
    assert "TST001" not in str(error.value)


@pytest.mark.parametrize("target", ["attachment", "extraction", "catalog"])
def test_cli_rejects_changed_source_or_catalog_before_rpc(prepared, monkeypatch, target):
    if target == "catalog":
        catalog = json.loads((prepared.job / source.CATALOG).read_text())
        catalog["texts"]["s1-embedded"]["lines"][1] = "SECUline identifier TS001"
        (prepared.job / source.CATALOG).write_text(json.dumps(catalog))
    else:
        getattr(prepared, target).write_text("changed")
    monkeypatch.setattr(odoo_cli, "_client", lambda: pytest.fail("RPC must not initialize"))
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", "call", "res.company", "write", "--args-json",
        json.dumps([[1], {"lu_seculine_id": prepared.ref}])])
    with pytest.raises(SystemExit): odoo_cli.main()


@pytest.mark.parametrize("command", ["call", "batch"])
@pytest.mark.parametrize("handle", [False, True])
def test_rpc_receives_source_value_without_model_retyping(prepared, monkeypatch, command, handle):
    if handle:
        prepared.ref = {"$source": "s1-embedded:L2:T3"}
    calls = []
    def execute(model, method, args, kwargs):
        calls.append((model, method, args, kwargs)); return 91 if method == "create" else True
    monkeypatch.setattr(odoo_cli, "_client", lambda: SimpleNamespace(execute_kw=execute))
    if command == "call":
        argv = ["call", "eisledger.authority.document", "ingest_document", "--args-json",
                json.dumps([{"facts": [{"value_text": prepared.ref}]}])]
    else:
        plan = prepared.job / "plan.json"
        plan.write_text(json.dumps({"steps": [
            {"id": "create", "model": "example", "method": "create", "args": [{"ref": prepared.ref}]},
            {"id": "write", "model": "example", "method": "write",
             "args": [[{"$ref": "create"}], {"ref": prepared.ref}]}]}))
        argv = ["batch", str(plan), "--receipt", str(prepared.job / "receipt")]
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", *argv]); odoo_cli.main()
    assert "TST001" in json.dumps(calls) and "$source" not in json.dumps(calls)
    if command == "batch": assert calls[1][2] == [[91], {"ref": "TST001"}]


class Ledger:
    def __init__(self, p, value="TST001"):
        self.documents = [{"id": 1, "archive_path": "inbox/employer.pdf", "source_sha256": p.digest,
                           "state": "recorded", "supersedes_id": False}]
        self.facts = [{"id": 10, "document_id": [1, "employer"], "fact_key": "seculine_id",
                       "value_type": "text", "value_text": value, "value_reference": False}]
        self.company = {"id": 1, "lu_seculine_id": value, "lu_ccss_registration_document_id": [1, "employer"]}
        self.calls = []

    def execute_kw(self, model, method, args, kwargs):
        self.calls.append((model, method))
        assert method in {"search_count", "search_read", "fields_get"}
        if model == "ir.model": return 1
        if model == "eisledger.authority.document": return self.documents
        if model == "eisledger.authority.fact":
            return [f for f in self.facts if f["document_id"][0] in args[0][0][2]]
        if method == "fields_get": return {k: {} for k in self.company}
        return [self.company]


@pytest.mark.parametrize("value,passes", [("TST001", True), ("TS001", False), ("TST002", False),
    ("tst001", False), ("TST00", False), ("ST001", False)])
def test_read_actual_projection_and_company_not_agent_summary(prepared, value, passes):
    result = source.check_identifiers(Ledger(prepared, value), prepared.snapshot, prepared.workspace)
    assert not bool(result["issues"]) == passes
    assert len(result["checked"]) == 2
    assert not result["source_authentication"] and not result["semantic_field_selection_verified"]
    assert value not in json.dumps(result)  # Private values absent from wrapper feedback.


def test_unchanged_company_cannot_hide_wrong_projection(prepared):
    ledger = Ledger(prepared, "TS001"); ledger.company["lu_seculine_id"] = False
    result = source.check_identifiers(ledger, prepared.snapshot, prepared.workspace)
    assert [i["location"][0] for i in result["issues"]] == ["eisledger.authority.fact"]


def test_actual_company_change_checked_even_when_projection_is_correct(prepared):
    ledger = Ledger(prepared); ledger.company["lu_seculine_id"] = "TST002"
    result = source.check_identifiers(ledger, prepared.snapshot, prepared.workspace)
    assert [i["location"][0] for i in result["issues"]] == ["res.company"]


def test_wrapper_uses_memory_not_mutable_catalog_and_detects_original_change(prepared):
    altered = copy.deepcopy(prepared.snapshot)
    altered["texts"]["s1-embedded"]["lines"][1] = "SECUline identifier TS001"
    (prepared.job / source.CATALOG).write_text(json.dumps(altered))
    assert source.check_identifiers(Ledger(prepared, "TS001"), prepared.snapshot, prepared.workspace)["issues"]
    prepared.attachment.write_bytes(b"altered-original")
    issues = source.check_identifiers(Ledger(prepared), prepared.snapshot, prepared.workspace)["issues"]
    assert any(i["message"] == "Preserved source attachment changed" for i in issues)


def test_no_sources_means_explicit_no_coverage_not_false_verification(tmp_path):
    client = SimpleNamespace(execute_kw=lambda *args: pytest.fail("No sources require no RPC"))
    report = source.check_identifiers(client, {"texts": {}}, tmp_path)
    assert report["checked"] == [] and report["coverage"] == "no_extracted_sources"


def test_recorded_correction_supersedes_bad_fact_but_draft_does_not(prepared):
    ledger = Ledger(prepared, "TS001")
    ledger.documents.append(dict(ledger.documents[0], id=2, state="draft", supersedes_id=[1, "old"]))
    ledger.facts.append(dict(ledger.facts[0], id=11, document_id=[2, "new"], value_text="TST001"))
    ledger.company.update(lu_seculine_id="TST001", lu_ccss_registration_document_id=[2, "new"])
    assert source.check_identifiers(ledger, prepared.snapshot, prepared.workspace)["issues"]
    ledger.documents[1]["state"] = "recorded"
    assert not source.check_identifiers(ledger, prepared.snapshot, prepared.workspace)["issues"]
    ledger.company["lu_ccss_registration_document_id"] = [1, "old"]
    assert source.check_identifiers(ledger, prepared.snapshot, prepared.workspace)["issues"]


def test_extraction_cannot_escape_its_root_through_a_symlink(prepared, tmp_path):
    outside = tmp_path / "outside"; outside.write_text("TST001")
    prepared.extraction.unlink(); prepared.extraction.symlink_to(outside)
    with pytest.raises(ValueError): source.snapshot_sources(prepared.manifest, prepared.workspace)


def test_bounded_readback_refuses_incomplete_query(prepared):
    ledger = Ledger(prepared); ledger.documents *= source.MAX_ROWS + 1
    with pytest.raises(ValueError, match="record limit"):
        source.check_identifiers(ledger, prepared.snapshot, prepared.workspace)


def test_runner_feedback_is_wired_to_frozen_sources_and_actual_client(prepared, monkeypatch):
    from eisledger import agent_runner as runner, codex_workflow
    p = prepared
    # Runner normally creates this file exclusively after extraction.
    (p.job / source.CATALOG).unlink()
    instructions = p.job / "instructions"; instructions.write_text("test instructions")
    monkeypatch.setattr(runner, "AGENT_INSTRUCTIONS", instructions)
    monkeypatch.setattr(runner, "RESULT_SCHEMA", instructions)
    monkeypatch.setattr(runner, "prepare_document_inputs", lambda *args:
        SimpleNamespace(manifest_path=p.manifest, image_paths=()))
    monkeypatch.setattr(runner, "_codex_prompt", lambda *args, **kwargs: "test")
    from eisledger import result_handoff
    monkeypatch.setattr(result_handoff, 'resolve_handoff', lambda *args: None)
    monkeypatch.setattr(runner, "_validate_final_with_repair", lambda *args: {"summary": {}})
    bound = []
    monkeypatch.setattr(runner.OdooCredentials, "from_file", lambda *a, **kw: bound.append(kw))
    ledger = Ledger(p, "TS001")
    monkeypatch.setattr(runner, "OdooClient", lambda *args, **kwargs: ledger)
    from eisledger import report_refresh, workbench_bootstrap
    monkeypatch.setattr(report_refresh, 'refresh_reports', lambda *args: ({'state': 'refreshed'}, []))
    monkeypatch.setattr(workbench_bootstrap, 'prepare_operator_inputs', lambda *args, **kwargs: None)
    observations = []
    def workflow(*args, validation_feedback, **kwargs):
        # Pretend an agent edits its convenience catalog and falsely says complete.
        (p.job / source.CATALOG).write_text('{}')
        final = p.job / "codex-final.json"
        final.write_text('{"summary":{}}')
        observations.append(validation_feedback(final))
        ledger.facts[0]["value_text"] = "TST001"
        ledger.company["lu_seculine_id"] = "TST001"
        observations.append(validation_feedback(final))
        return final
    monkeypatch.setattr(codex_workflow, "run_workflow", workflow)
    job = {"id": "job-source-validation", "tenant": {"id": "tnt_test", "odoo_database": "acct_tnt_test"}}
    result = runner._run_codex_job(job, p.job / "job.json", p.workspace, {"company": {}})
    assert observations[0] and not observations[1]
    assert bound == [{"expected_tenant_id": "tnt_test", "expected_database": "acct_tnt_test"}]
    assert result["summary"]["agent_runtime"] == "codex-cli"
    report = json.loads((p.job / "source-identifier-check.json").read_text())
    assert len(report["checked"]) == 2 and not report["issues"]


def test_value_occurrence_is_not_semantic_field_authentication(prepared):
    # Another identifier occurs in the same source: deterministic presence checks
    # must not be described as proving that the agent selected the right label.
    result = source.check_identifiers(Ledger(prepared, "001234"), prepared.snapshot, prepared.workspace)
    assert not result["issues"] and not result["semantic_field_selection_verified"]


@pytest.mark.parametrize('value', ['ACD', 'TST', '001', 'ACD-TST', '001.2'])
def test_subtokens_are_not_complete_source_identifiers(value):
    assert not source._exact(value, [{'lines': ['Identifier: ACD-TST-001.2/3.']}])
    assert source._exact('ACD-TST-001.2/3', [{'lines': ['Identifier: ACD-TST-001.2/3.']}])
