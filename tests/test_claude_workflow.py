import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from eisledger import claude_workflow as workflow


def setup(tmp_path, monkeypatch):
    job = tmp_path / 'job'; job.mkdir()
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    auth = tmp_path / 'auth.json'; auth.write_text('{"test":"private"}')
    policy = tmp_path / 'policy'; policy.write_text('Odoo owns accounting calculations.')
    schema = tmp_path / 'schema'; schema.write_text('{"type":"object"}')
    monkeypatch.setenv('EISLEDGER_CLAUDE_AUTH_FILE', str(auth))
    monkeypatch.setenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '60')
    monkeypatch.delenv('EISLEDGER_CLAUDE_MODEL', raising=False)
    monkeypatch.delenv('EISLEDGER_CLAUDE_EFFORT', raising=False)
    monkeypatch.setattr(workflow, 'receipt_feedback', lambda *a: [])
    calls = []; session = str(uuid4())
    def run(args, **kwargs):
        config = Path(kwargs['env']['CLAUDE_CONFIG_DIR'])
        assert (config/'.credentials.json').read_bytes() == auth.read_bytes()
        assert not (config/'projects').exists()
        calls.append((args, kwargs, config))
        for row in [
            {'type':'system', 'subtype':'init', 'session_id':session, 'model':'claude-haiku-5-5'},
            {'type':'result', 'subtype':'success', 'session_id':session, 'is_error':False,
             'structured_output':{'phase':len(calls)}, 'total_cost_usd':0.01,
             'usage':{'input_tokens':10,'output_tokens':5,'cache_read_input_tokens':20,'cache_creation_input_tokens':30}},
        ]:
            kwargs['stdout'].write(json.dumps(row)+'\n')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(workflow.subprocess, 'run', run)
    return job, workspace, policy, schema, calls


def test_isolated_guidance_auth_usage_and_no_repeat(tmp_path, monkeypatch):
    job, workspace, policy, schema, calls = setup(tmp_path, monkeypatch)
    final = workflow.run_workflow(job, workspace, 'Work', policy_path=policy, schema_path=schema)
    assert json.loads(final.read_text()) == {'phase':1}
    args, kwargs, config = calls[0]
    assert args[args.index('--append-system-prompt-file')+1] == str(policy)
    assert args[args.index('--setting-sources')+1] == ''
    assert not config.exists()
    usage = json.loads((job/'claude-usage.json').read_text())
    assert usage['usage_complete']
    assert usage['known_usage'] == {'input_tokens':60,'uncached_input_tokens':40,'cached_input_tokens':20,'output_tokens':5}
    with pytest.raises(FileExistsError):
        workflow.run_workflow(job, workspace, 'Replay', policy_path=policy, schema_path=schema)
    assert len(calls) == 1


@pytest.mark.parametrize('always_fail', [False, True])
def test_one_same_session_correction_only(tmp_path, monkeypatch, always_fail):
    job, workspace, policy, schema, calls = setup(tmp_path, monkeypatch)
    def validate(final):
        return [{'code':'missing_fact'}] if always_fail or len(calls)==1 else []
    def run():
        return workflow.run_workflow(job, workspace, 'Work', policy_path=policy, schema_path=schema, validation_feedback=validate)
    if always_fail:
        with pytest.raises(RuntimeError, match='correction limit'): run()
    else:
        assert json.loads(run().read_text()) == {'phase':2}
        assert json.loads((job/'claude-final.before-correction.json').read_text()) == {'phase':1}
    assert len(calls)==2
    assert '--resume' in calls[1][0]
    assert calls[0][2] == calls[1][2]
    assert 'missing_fact' in calls[1][1]['input']
    assert 'Do not repeat completed accounting operations' in calls[1][1]['input']
    assert not calls[0][2].exists()


@pytest.mark.parametrize('fault', ['session', 'model', 'missing_result', 'is_error', 'handoff'])
def test_stream_integrity_is_not_treated_as_accounting_success(tmp_path, monkeypatch, fault):
    job, workspace, policy, schema, calls = setup(tmp_path, monkeypatch)
    real = workflow.subprocess.run
    def bad(args, **kwargs):
        result = real(args, **kwargs)
        kwargs['stdout'].flush()
        path = Path(kwargs['stdout'].name)
        rows = [json.loads(s) for s in path.read_text().splitlines()]
        if fault == 'session': rows[-1]['session_id'] = str(uuid4())
        if fault == 'model': rows[0]['model'] = 'another-model'
        if fault == 'missing_result': rows.pop()
        if fault == 'is_error': rows[-1]['is_error'] = True
        if fault == 'handoff': rows[-1]['structured_output'] = None
        path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
        return result
    monkeypatch.setattr(workflow.subprocess, 'run', bad)
    with pytest.raises(RuntimeError):
        workflow.run_workflow(job, workspace, 'Work', policy_path=policy, schema_path=schema)
    assert len(calls)==1
    assert json.loads((job/'claude-workflow.json').read_text())['state']=='failed'
    assert not calls[0][2].exists()


def test_initial_source_images_are_supplied_as_images(tmp_path):
    page = tmp_path/'page.png'; page.write_bytes(b'prepared-image')
    content = json.loads(workflow.message('Inspect sources', [page]))['message']['content']
    assert content[-1]['type']=='image'
    assert content[-1]['source']['media_type']=='image/png'


def test_usage_missing_counts_is_explicitly_incomplete():
    assert workflow.usage_summary([{'usage':{'input_tokens':1}}])['usage_complete'] is False


def test_real_handoff_constraints_preserved_for_claude(tmp_path):
    from eisledger.result_handoff import handoff_schema
    schema = handoff_schema()
    path = tmp_path/'schema.json'; path.write_text(json.dumps(schema))
    args = workflow.command(path, tmp_path/'policy')
    supplied = json.loads(args[args.index('--json-schema')+1])
    assert '$schema' not in supplied
    assert supplied == {k:v for k,v in schema.items() if k != '$schema'}
