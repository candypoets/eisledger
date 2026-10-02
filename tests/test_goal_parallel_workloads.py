"""Source admission/serialization guards: no Docker, paid model or Odoo."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ACCEPTANCE=Path(__file__).resolve().parents[1]/'acceptance'
sys.path.insert(0,str(ACCEPTANCE))
from goal_parallel_workloads import checked_sources, stage_job, metadata_snapshot, route_run


def source_mail(tmp_path):
    raw=tmp_path/'raw.eml';raw.write_bytes(b'Historical test transport\r\n')
    content=b'issued source bytes'
    return {'text':'Source message','body_sha256':hashlib.sha256(b'Source message').hexdigest(),
        'subject':'Accounting','source_job':'source_job','source_message_id':'<original@example.invalid>',
        'received_at':'2026-09-30T12:00:00Z','retained_replay_raw_path':str(raw),
        'retained_replay_raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
        'attachments':[{'filename':'invoice.pdf','sha256':hashlib.sha256(content).hexdigest(),
            'size':len(content),'content_type':'application/pdf','content_base64':base64.b64encode(content).decode()}]}


def test_source_drift_and_path_escape_fail_before_admission(tmp_path):
    mail=source_mail(tmp_path)
    assert len(checked_sources(mail))==1
    mail['text']='changed'
    with pytest.raises(ValueError,match='body changed'):checked_sources(mail)
    mail=source_mail(tmp_path);mail['attachments'][0]['filename']='../invoice.pdf'
    with pytest.raises(ValueError,match='basename'):checked_sources(mail)
    mail=source_mail(tmp_path);mail['attachments'][0]['content_base64']=base64.b64encode(b'changed').decode()
    with pytest.raises(ValueError,match='attachment changed'):checked_sources(mail)


def test_comparison_efforts_are_explicit_route_configuration_not_fixture_content(tmp_path, monkeypatch):
    import goal_parallel_workloads
    calls = []
    def run(*args):
        calls.append({'route': args[2], 'source': args[3], 'addons': args[4], 'effort': args[9]})
        return {'status': 'execution_completed', 'reasoning_effort': args[9]}
    monkeypatch.setattr(goal_parallel_workloads, 'route_run', run)
    fixture = {'scenario': 'cignite', 'reasoning_effort': 'untrusted-override'}
    routes = goal_parallel_workloads.workload_run(tmp_path, fixture, 'same-image', {}, 60, {},
                                                  {'reference': 'medium', 'candidate': 'low'})
    assert [row['reasoning_effort'] for row in routes] == ['medium', 'low']
    assert calls == [
        {'route': 'reference', 'source': tmp_path / 'reference-source', 'addons': tmp_path / 'candidate-source', 'effort': 'medium'},
        {'route': 'candidate', 'source': tmp_path / 'candidate-source', 'addons': tmp_path / 'candidate-source', 'effort': 'low'}]
    summary = json.loads((tmp_path / 'cignite/execution-summary.json').read_text())
    assert summary['manual_semantic_audit_required'] is True and not summary['equivalent_work_verified']


def test_unsupported_effort_rejected_before_disposable_state_creation(tmp_path, monkeypatch):
    import goal_parallel_workloads
    started = []
    monkeypatch.setattr(goal_parallel_workloads, 'start', lambda *a: started.append(True))
    with pytest.raises(ValueError, match='supported Sol benchmark effort'):
        goal_parallel_workloads.initialize_route(tmp_path, {}, 'candidate', tmp_path, tmp_path, 'image', 'none')
    assert started == []


def test_one_stage_only_raw_and_prior_state_preserved(tmp_path,monkeypatch):
    monkeypatch.setattr('goal_parallel_workloads.os.chown',lambda *a:None)
    folder=tmp_path/'route';(folder/'workspace/inbox').mkdir(parents=True)
    mail=source_mail(tmp_path)
    manifest={'tenant_id':'tnt_01234567890123456789','database':'acct_tnt_01234567890123456789','stages':[]}
    fixture={'legal_name':None,'simulation_mode':False}
    job,_,_=stage_job(folder,fixture,mail,0,manifest,{'current_date':'2026-10-02'})
    message=json.loads((job/'job.json').read_text())['message']
    assert (folder/'workspace'/message['body_path']).read_text()==mail['text']
    assert hashlib.sha256((folder/'workspace'/message['body_path']).read_bytes()).hexdigest()==message['body_sha256']
    saved=json.loads((job/'job.json').read_text())
    assert saved['message']['body']==mail['text']
    assert saved['tenant']['legal_name'] is None and saved['tenant']['simulation_mode'] is False
    assert saved['previous_preparations']==[]
    assert (folder/'workspace'/saved['message']['raw_path']).is_file()
    source=folder/'workspace'/saved['message']['attachments'][0]['stored_path']
    original=source.read_bytes()
    case={'kind':'tva_periodic','scope':'company','date_from':'2026-04-01','date_to':'2026-06-30',
          'purpose':'draft','correction_reference':None,'state':'needs_client_input'}
    (job/'result.json').write_text(json.dumps({'filing_preparations':[case]}))
    manifest['stages']=[{'job_directory':job.name,'message_id':saved['message']['message_id']}]
    next_job,_,_=stage_job(folder,fixture,mail,1,manifest,{'current_date':'2026-10-02'})
    later=json.loads((next_job/'job.json').read_text())
    assert later['previous_preparations']==[case]
    assert later['message']['in_reply_to']==saved['message']['message_id']
    assert source.read_bytes()==original
    assert len(list((folder/'workspace/inbox/sources').rglob('invoice.pdf')))==1
    with pytest.raises(FileExistsError):stage_job(folder,fixture,mail,1,manifest,{})


def test_metadata_readback_uses_installed_annual_vat_model_and_its_actual_native_fields(monkeypatch):
    import goal_parallel_workloads
    initial = {"moves": [], "lines": [], "annual": [], "vat": [], "versions": []}
    monkeypatch.setattr(goal_parallel_workloads, "snapshot", lambda client: initial)

    class NativeMetadata:
        def __init__(self):
            self.calls = []

        def execute_kw(self, model, method, args, kwargs):
            self.calls.append((model, method, args, kwargs))
            if model == "ir.model":
                return int(args[0][0][2] == "lu.annual.vat.declaration")
            if method == "fields_get":
                if model == "lu.annual.vat.declaration":
                    return {field: {"type": "native"} for field in (
                        "year", "preparation_state", "version_id", "filing_regime", "exceptions_json")}
                return {}
            if model == "lu.annual.vat.declaration" and method == "search_read":
                assert set(kwargs["fields"]) == {
                    "year", "preparation_state", "version_id", "filing_regime", "exceptions_json"}
                return [{"id": 3, "year": 2026, "preparation_state": "needs_review", "version_id": False,
                         "filing_regime": "quarterly", "exceptions_json": '["annual mappings unknown"]'}]
            if method == "search_read":
                return []
            raise AssertionError("Unexpected native metadata method")

    client = NativeMetadata()
    native = metadata_snapshot(client)
    assert native["annual_vat"] == [{"id": 3, "year": 2026, "preparation_state": "needs_review", "version_id": False,
                                     "filing_regime": "quarterly", "exceptions_json": '["annual mappings unknown"]'}]
    assert all(model != "lu.vat.annual.declaration" for model, *_ in client.calls)
    assert native["staff"] == {"capability": "model_not_installed", "model": "hr.employee"}


@pytest.mark.parametrize("failed_first_stage", [False, True])
def test_route_freezes_original_stage_bytes_before_next_intake_can_overwrite_them(tmp_path, monkeypatch, failed_first_stage):
    import goal_parallel_workloads
    folder = tmp_path / "route"; folder.mkdir()
    current = folder / "workspace/internal"; current.mkdir(parents=True)
    original = b'{"assessment":"original completed-stage evidence"}'
    updated = b'{"assessment":"later admitted mail changes assessment"}'
    shared = current / "audit.json"
    initial = {"moves": [], "bank": [], "vat": [], "annual": []}
    (folder / "before.json").write_text(json.dumps(initial))
    manifest = {"scenario": "test", "stages": []}
    admitted = []
    monkeypatch.setattr(goal_parallel_workloads, "initialize_route", lambda *args: (folder, {}, manifest))

    def admit(folder, fixture, mail, index, manifest, clock):
        admitted.append(index)
        if index == 1:
            frozen = folder / "job-01/frozen-evidence/internal/audit.json"
            assert frozen.read_bytes() == original
            shared.write_bytes(updated)
            assert frozen.read_bytes() == original
        job = folder / ("job-%02d" % (index + 1)); job.mkdir()
        return job, "job-id-" + str(index), "message-id-" + str(index)

    def complete(folder, meta, manifest, job, job_id, message_id, timeout):
        if len(manifest["stages"]) == 0:
            shared.write_bytes(original)
        observed = {"internal/audit.json": hashlib.sha256(shared.read_bytes()).hexdigest()}
        (job / "evidence-hashes.json").write_text(json.dumps(observed))
        stage = {"job_directory": job.name, "status": "failed_incomplete" if failed_first_stage else "execution_completed",
                 "elapsed_seconds": 1}
        manifest["stages"].append(stage)
        return stage

    monkeypatch.setattr(goal_parallel_workloads, "stage_job", admit)
    monkeypatch.setattr(goal_parallel_workloads, "execute_stage", complete)
    result = route_run(tmp_path, {"scenario": "test", "mails": [{}, {}]}, "candidate",
                       tmp_path, tmp_path, "unused-image", {}, 60, {})
    assert (folder / "job-01/frozen-evidence/internal/audit.json").read_bytes() == original
    index = json.loads((folder / "job-01/frozen-evidence/index.json").read_text())
    assert not index["missing_or_changed"] and index["worker_inputs_changed"] is False
    if failed_first_stage:
        assert admitted == [0] and result["status"] == "failed_incomplete"
    else:
        assert admitted == [0, 1] and result["status"] == "execution_completed"
        assert (folder / "job-02/frozen-evidence/internal/audit.json").read_bytes() == updated
