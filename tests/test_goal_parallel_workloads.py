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


def test_route_usage_retains_exported_compaction_maxima_without_double_counting(tmp_path):
    from goal_parallel_workloads import route_usage
    def save_rows(path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    def cli(thread, counts):
        return [{'type':'thread.started', 'thread_id':thread}, {'type':'turn.started'},
                {'type':'turn.completed', 'usage':counts}]
    small = {'input_tokens':10, 'cached_input_tokens':5, 'output_tokens':2}
    big = {'input_tokens':100, 'cached_input_tokens':60, 'output_tokens':20}
    maximum = {'input_tokens':150, 'cached_input_tokens':80, 'output_tokens':30}
    native = [{'type':'session_meta', 'payload':{'id':'thread-a'}},
              {'type':'token_usage_record', 'payload':{'thread_token_usage':big}},
              {'type':'token_usage_record', 'payload':{'thread_token_usage':maximum}},
              {'type':'token_usage_record', 'payload':{'thread_token_usage':big}}]
    save_rows(tmp_path/'job-01/codex-events.jsonl', cli('thread-a', small))
    save_rows(tmp_path/'job-01/benchmark-native-traces/0.jsonl', native)
    save_rows(tmp_path/'codex/sessions/duplicate.jsonl', native)
    save_rows(tmp_path/'job-02/codex-events.jsonl', cli('thread-b', small))
    result = route_usage(tmp_path, [{'job_directory':'job-01'}, {'job_directory':'job-02'}])
    assert result['threads']['thread-a'] == maximum
    assert result['thread_count'] == 2 and result['usage_complete']
    assert result['known_usage'] == {'input_tokens':160, 'cached_input_tokens':85,
                                    'output_tokens':32, 'uncached_input_tokens':75}
    save_rows(tmp_path/'job-02/codex-events.jsonl', cli('thread-b', small)[:-1])
    result = route_usage(tmp_path, [{'job_directory':'job-01'}, {'job_directory':'job-02'}])
    assert not result['usage_complete'] and result['incomplete_threads'] == ['thread-b']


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


def test_candidate_only_workload_never_runs_reference(tmp_path, monkeypatch):
    import goal_parallel_workloads
    calls = []
    def run(*args):
        calls.append(args[2])
        return {'status': 'execution_completed'}
    monkeypatch.setattr(goal_parallel_workloads, 'route_run', run)
    goal_parallel_workloads.workload_run(tmp_path, {'scenario': 'saas'}, 'image', {}, 60, {},
                                       routes=['candidate'])
    assert calls == ['candidate']
    summary = json.loads((tmp_path / 'saas/execution-summary.json').read_text())
    assert len(summary['routes']) == 1
    assert summary['equivalent_work_verified'] is False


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


def test_full_year_absent_history_is_explicit_and_admitted_source_bytes_remain_exact(tmp_path, monkeypatch):
    from email import policy
    from email.parser import BytesParser
    from goal_full_year_fixtures import SOURCE_FORMAT
    monkeypatch.setattr('goal_parallel_workloads.os.chown', lambda *a: None)
    folder = tmp_path / 'route'; (folder / 'workspace/inbox').mkdir(parents=True)
    mail = source_mail(tmp_path)
    mail.update(text='Original Unicode é\r\nExact source body\n', received_at=None,
                original_received_at=None, source_message_id=None, original_raw_sha256=None,
                retained_replay_raw_path=None, retained_replay_raw_sha256=None,
                retained_source_json_pointer='/stages/0',
                transport_provenance={'kind':'synthetic_source_stage',
                    'historical_raw_mime':'absent', 'historical_received_at':'absent',
                    'accepted_timestamp_authority':'trusted_benchmark_admission_clock'})
    mail['body_sha256'] = hashlib.sha256(mail['text'].encode('utf-8')).hexdigest()
    fixture = {'legal_name':'Synthetic company', 'simulation_mode':True, 'source_format':SOURCE_FORMAT}
    manifest = {'tenant_id':'tnt_01234567890123456789', 'database':'fresh_disposable', 'stages':[]}
    clock = {'current_date':'2026-10-02', 'as_of':'2026-10-02T12:40:30+02:00'}
    job, _, _ = stage_job(folder, fixture, mail, 0, manifest, clock)
    admitted = json.loads((job / 'job.json').read_text())
    message = admitted['message']
    assert message['created_at'] == clock['as_of']
    assert message['body'] == mail['text']
    assert (folder / 'workspace' / message['body_path']).read_bytes() == mail['text'].encode('utf-8')
    assert not list((folder / 'workspace/inbox').glob('historical-test-mail-*'))
    provenance = json.loads((job / 'source-manifest.json').read_text())
    assert provenance['historical_test_raw_sha256'] is None
    assert provenance['original_received_at'] is None and provenance['original_raw_sha256'] is None
    assert provenance['source_message_id'] is None and provenance['source_json_pointer'] == '/stages/0'
    assert provenance['transport_provenance'] == mail['transport_provenance']
    raw = (folder / 'workspace' / message['raw_path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == message['raw_sha256']
    accepted = BytesParser(policy=policy.default).parsebytes(raw)
    assert accepted['Message-ID'] == message['message_id']
    attachments = list(accepted.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_payload(decode=True) == base64.b64decode(mail['attachments'][0]['content_base64'])
    assert not (folder / 'job-02').exists()  # Later stage/expectations never admitted.


@pytest.mark.parametrize('missing', ['label', 'clock', 'format', 'historical_hash'])
def test_missing_history_requires_truthful_provenance_and_trusted_timestamp(tmp_path, monkeypatch, missing):
    from goal_full_year_fixtures import SOURCE_FORMAT
    monkeypatch.setattr('goal_parallel_workloads.os.chown', lambda *a: None)
    folder = tmp_path / 'route'; (folder / 'workspace/inbox').mkdir(parents=True)
    mail = source_mail(tmp_path)
    mail.update(received_at=None, retained_replay_raw_path=None, retained_replay_raw_sha256=None,
                transport_provenance={'accepted_timestamp_authority':'trusted_benchmark_admission_clock'})
    fixture = {'legal_name':'Synthetic company', 'simulation_mode':True, 'source_format':SOURCE_FORMAT}
    clock = {'as_of':'2026-10-02T12:40:30+02:00'}
    if missing == 'label': mail['transport_provenance'] = {}
    elif missing == 'clock': clock = {}
    elif missing == 'format': fixture.pop('source_format')
    else: mail['retained_replay_raw_path'] = 'missing-history.eml'
    manifest = {'tenant_id':'tnt_01234567890123456789', 'database':'fresh_disposable', 'stages':[]}
    with pytest.raises(ValueError, match='Historical transport|Absent historical date'):
        stage_job(folder, fixture, mail, 0, manifest, clock)
    assert not (folder / 'job-01/job.json').exists()
    assert not list((folder / 'workspace/inbox').glob('accepted-mail-*'))


@pytest.mark.parametrize('initial', ['', 'local_test'])
def test_native_test_allocator_uses_readback_without_duplicate_write(initial):
    from goal_parallel_workloads import native_test_configuration
    class Native:
        value = initial
        calls = []
        def execute_kw(self, model, method, args, kwargs):
            self.calls.append((model, method, args, kwargs))
            assert model == 'ir.config_parameter'
            assert args[0] == 'l10n_lu_ecdf.allocator_mode'
            if method == 'get_param': return self.value
            assert method == 'set_param' and args[1] == 'local_test'
            self.value = args[1]
    native = Native()
    result = native_test_configuration(native)
    assert result['allocator_mode'] == 'local_test'
    assert [c[1] for c in native.calls] == (['get_param','get_param'] if initial == 'local_test'
                                         else ['get_param','set_param','get_param'])


def test_native_test_allocator_failed_readback_blocks_model_admission():
    from goal_parallel_workloads import native_test_configuration
    calls = []
    class Native:
        def execute_kw(self, model, method, args, kwargs):
            calls.append(method)
            return ''  # Native setting could not be established; no blind retry.
    with pytest.raises(ValueError, match='readback failed; no model admission'):
        native_test_configuration(Native())
    assert calls == ['get_param','set_param','get_param']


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
