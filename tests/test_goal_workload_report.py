import json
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
