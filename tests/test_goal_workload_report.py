import json
import hashlib
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'acceptance'))
import goal_workload_report as report


def stage(tmp_path, monkeypatch, native=False):
    monkeypatch.setattr(report,'ROOT',tmp_path)
    folder=tmp_path/'route';job=folder/'job-01';job.mkdir(parents=True)
    events=[{'type':'thread.started','thread_id':'A'}, {'type':'turn.started'},
        {'type':'item.completed','item':{'id':'s1','type':'command_execution'}},
        {'type':'item.completed','item':{'id':'s2','type':'command_execution'}},
        {'type':'turn.completed','usage':{'input_tokens':100,'cached_input_tokens':40,'output_tokens':10}},
        {'type':'turn.completed','usage':{'input_tokens':250,'cached_input_tokens':120,'output_tokens':20}}]
    (job/'codex-events.jsonl').write_text('\n'.join(json.dumps(e) for e in events))
    counter={'usage_observed':True,'threads':{'A':{'input_tokens':200,'cached_input_tokens':100,'output_tokens':15}},
        'shell_calls':1,'file_change_calls':0,'tool_calls':1,'image_views':0,'model_tool_calls':1}
    (job/('codex-rollout-usage.json' if native else 'codex-observer-usage.json')).write_text(json.dumps(counter))
    return folder,{'index':0,'job_directory':'job-01','job_id':'job_test','status':'execution_completed','elapsed_seconds':3}


def test_partial_observer_is_lower_bound_and_cannot_reduce_cli_counts(tmp_path,monkeypatch):
    folder,s=stage(tmp_path,monkeypatch)
    value=report.stage_summary(folder,s)
    assert not value['native_tool_metadata_complete']
    assert 'lower bounds' in value['tool_measurement_limit']
    assert value['usage']['shell_calls']==2
    assert value['usage']['known_usage']=={'input_tokens':250,'cached_input_tokens':120,'output_tokens':20,'uncached_input_tokens':130}


def test_retained_native_metadata_is_complete_without_certifying_accounting(tmp_path,monkeypatch):
    folder,s=stage(tmp_path,monkeypatch,native=True)
    value=report.stage_summary(folder,s)
    assert value['native_tool_metadata_complete']
    assert value['usage']['known_usage']['input_tokens']==250


def test_route_keeps_missing_native_counts_unknown_and_no_speed_claim(tmp_path,monkeypatch):
    folder,s=stage(tmp_path,monkeypatch)
    meta={'scenario':'generic','route':'candidate','status':'execution_completed','model':'model','reasoning_effort':'medium',
        'agent_image':'image','source_root':'frozen','fixture_sha256':'f'*64,'stages':[s]}
    (folder/'manifest.json').write_text(json.dumps(meta));(folder/'before.json').write_text('{}')
    value=report.route_summary(folder)
    assert value['tool_counters']['model_tool_calls'] is None
    assert value['observed_native_tool_lower_bounds']['model_tool_calls']==1
    assert value['speedup_claim'] is None and not value['equivalent_work_verified']
    assert value['thread_max_tokens']['input_tokens']==250


def test_annual_vat_counts_native_records_and_capability_gaps_stay_unknown(tmp_path,monkeypatch):
    folder,s=stage(tmp_path,monkeypatch)
    after=folder/'job-01/after.json'
    after.write_text(json.dumps({'vat':[],'annual':[{'id':7}],
                                'annual_vat':[{'id':11,'preparation_state':'needs_review'}]}))
    value=report.stage_summary(folder,s)
    assert value['draft_counts']=={'vat':0,'annual':1,'annual_vat':1}
    assert value['registered_artifacts']==0 and value['native_version_count']==0
    gap={'capability':'model_not_installed','model':'lu.annual.vat.declaration'}
    after.write_text(json.dumps({'vat':[],'annual':[],'annual_vat':gap}))
    value=report.stage_summary(folder,s)
    assert value['draft_counts']['annual_vat'] is None
    assert value['draft_count_limits']['annual_vat']==gap


def native_trace(job, name='0.jsonl'):
    folder = job / 'benchmark-native-traces'
    folder.mkdir(exist_ok=True)
    rows = [
        {'timestamp': '2026-10-02T00:00:00Z', 'type': 'event_msg', 'payload': {'type': 'task_started'}},
        {'timestamp': '2026-10-02T00:00:01Z', 'type': 'response_item', 'payload': {'type': 'function_call', 'call_id': 'a'}},
        {'timestamp': '2026-10-02T00:00:02Z', 'type': 'response_item', 'payload': {'type': 'function_call_output', 'call_id': 'a'}},
        {'timestamp': '2026-10-02T00:00:03Z', 'type': 'token_usage_record', 'payload': {
            'thread_token_usage': {'input_tokens': 9000, 'cached_input_tokens': 8000, 'output_tokens': 2000}}},
        {'timestamp': '2026-10-02T00:00:04Z', 'type': 'event_msg', 'payload': {'type': 'task_complete'}},
    ]
    path = folder / name
    path.write_text('\n'.join(json.dumps(row) for row in rows))
    return path


def test_actual_retained_native_phases_are_pinned_without_replacing_canonical_metrics(tmp_path, monkeypatch):
    folder, s = stage(tmp_path, monkeypatch, native=True)
    trace = native_trace(folder / 'job-01')
    value = report.stage_summary(folder, s)
    timing = value['native_phase_timing']
    assert timing['complete'] and timing['trace_count'] == 1
    row = timing['profiles'][0]
    assert row['path'] == 'benchmark-native-traces/0.jsonl'
    assert row['sha256'] == hashlib.sha256(trace.read_bytes()).hexdigest()
    assert row['profile']['task_wall_seconds'] == 4 and row['profile']['tool_roundtrip_seconds'] == 1
    assert row['profile']['unattributed_seconds'] == 3
    assert value['elapsed_seconds'] == 3 and value['usage']['known_usage']['input_tokens'] == 250


def test_absent_native_trace_is_unknown_not_zero_duration(tmp_path, monkeypatch):
    folder, s = stage(tmp_path, monkeypatch)
    timing = report.stage_summary(folder, s)['native_phase_timing']
    assert not timing['available'] and not timing['complete']
    assert timing['profiles'] == [] and 'tool_roundtrip_seconds' not in timing


def test_invalid_or_incomplete_native_trace_cannot_certify_phases_or_echo_contents(tmp_path, monkeypatch):
    folder, s = stage(tmp_path, monkeypatch)
    trace = native_trace(folder / 'job-01')
    trace.write_text('SECRET_INVALID_TRACE')
    timing = report.stage_summary(folder, s)['native_phase_timing']
    assert timing['available'] and not timing['complete']
    assert 'SECRET_INVALID_TRACE' not in json.dumps(timing)
    assert timing['profiles'][0]['profile']['task_wall_seconds'] is None
    trace = native_trace(folder / 'job-01')
    trace.write_text('\n'.join(trace.read_text().splitlines()[:-1]))
    timing = report.stage_summary(folder, s)['native_phase_timing']
    assert not timing['complete'] and timing['profiles'][0]['profile']['task_wall_seconds'] is None


def test_overlapping_trace_profiles_are_separate_and_never_summed(tmp_path, monkeypatch):
    folder, s = stage(tmp_path, monkeypatch)
    native_trace(folder / 'job-01')
    native_trace(folder / 'job-01', '1.jsonl')
    timing = report.stage_summary(folder, s)['native_phase_timing']
    assert timing['complete'] and timing['trace_count'] == 2
    assert [row['profile']['task_wall_seconds'] for row in timing['profiles']] == [4, 4]
    assert 'task_wall_seconds' not in timing


def test_native_trace_symlink_is_not_read(tmp_path, monkeypatch):
    folder, s = stage(tmp_path, monkeypatch)
    trace = native_trace(folder / 'job-01')
    trace.unlink()
    outside = tmp_path / 'outside.jsonl'
    outside.write_text('PRIVATE_SOURCE')
    trace.symlink_to(outside)
    timing = report.stage_summary(folder, s)['native_phase_timing']
    assert not timing['complete'] and 'PRIVATE_SOURCE' not in json.dumps(timing)
