import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import codex_workflow as workflow


def baseline_run(*args, **kwargs):
    return workflow.run_workflow(*args, strategy="three-pass-baseline", **kwargs)


SESSION = '11111111-1111-4111-8111-111111111111' 


@pytest.mark.parametrize('phase', ['process', 'verify'])
def test_retry_only_rejected_pass_same_session_and_home(tmp_path, monkeypatch, phase):
    login = tmp_path / 'login'; login.mkdir()
    (login / 'auth.json').write_text('{}')
    monkeypatch.setenv('CODEX_HOME', str(login))
    job = tmp_path / 'job'; job.mkdir()
    calls = []
    waits = []

    def run(command, **kwargs):
        final, session = command
        name = 'verify' if final.name == 'codex-final.json' else final.stem.removeprefix('codex-')
        calls.append((name, session, kwargs['env']['CODEX_HOME']))
        kwargs['stdout'].write(json.dumps({'type': 'thread.started', 'thread_id': SESSION}) + '\n')
        if name == phase and sum(c[0] == phase for c in calls) == 1:
            kwargs['stdout'].write(json.dumps({'type': 'turn.failed', 'error': {
                'message': workflow._CAPACITY_MESSAGE}}) + '\n')
            return SimpleNamespace(returncode=1)
        final.write_text(json.dumps({'phase': name, 'completed': [], 'records': [],
                                    'evidence': [], 'affected_periods': [], 'unresolved': [],
                                    'preparation_handoff': []}) if name in {'process', 'reconcile'} else '{}')
        return SimpleNamespace(returncode=0)

    def wait(delay):
        snapshot = json.loads((job / 'codex-workflow.json').read_text())
        assert snapshot['state'] == 'waiting_for_retry'
        assert snapshot['passes'][-1]['state'] == 'waiting_for_retry'
        waits.append(delay)

    monkeypatch.setattr(workflow.subprocess, 'run', run)
    monkeypatch.setattr(workflow.time, 'sleep', wait)
    result = baseline_run(job, tmp_path, 'initial', lambda path, session: (path, session))
    assert result.name == 'codex-final.json'
    assert [c[0] for c in calls] == (['process', 'process', 'reconcile', 'verify']
                                    if phase == 'process' else ['process', 'reconcile', 'verify', 'verify'])
    assert all(c[1] == SESSION for c in calls[1:])
    assert len({c[2] for c in calls}) == 1
    assert not Path(calls[0][2]).exists()
    assert len(waits) == 1
    assert len((job / 'codex-events.jsonl').read_text().splitlines()) == 5


@pytest.mark.parametrize('extra', [
    {'type': 'item.started', 'item': {'type': 'command_execution'}},
    {'type': 'turn.completed'},
    {'type': 'unknown'},
    {'type': 'error', 'message': 'connection reset'},
])
def test_ambiguous_or_executed_turn_never_retryable(tmp_path, extra):
    events = tmp_path / 'events'
    events.write_text('\n'.join(json.dumps(row) for row in [
        {'type': 'thread.started', 'thread_id': SESSION}, extra,
        {'type': 'turn.failed', 'error': {'message': workflow._CAPACITY_MESSAGE}},
    ]))
    assert workflow._rejected_before_work(events, SESSION) is None


def test_exhaustion_bounded_and_preserves_attempt_evidence(tmp_path, monkeypatch):
    login = tmp_path / 'login'; login.mkdir()
    (login / 'auth.json').write_text('{}')
    monkeypatch.setenv('CODEX_HOME', str(login))
    job = tmp_path / 'job'; job.mkdir()
    calls = []
    monkeypatch.setattr(workflow.time, 'sleep', lambda delay: None)

    def run(command, **kwargs):
        calls.append(command)
        for row in [{'type': 'thread.started', 'thread_id': SESSION},
                    {'type': 'turn.failed', 'error': {'message': workflow._CAPACITY_MESSAGE}}]:
            kwargs['stdout'].write(json.dumps(row) + '\n')
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(workflow.subprocess, 'run', run)
    with pytest.raises(RuntimeError, match='retry limit exhausted'):
        baseline_run(job, tmp_path, 'initial', lambda p, s: (p, s))
    assert len(calls) == 4
    report = json.loads((job / 'codex-workflow.json').read_text())
    assert report['state'] == 'failed'
    assert report['passes'][0]['attempt_count'] == 4
    assert len((job / 'codex-events.jsonl').read_text().splitlines()) == 8
    with pytest.raises(FileExistsError):
        baseline_run(job, tmp_path, 'initial', lambda p, s: (p, s))


def test_retry_cannot_extend_overall_deadline(tmp_path, monkeypatch):
    login = tmp_path / 'login'; login.mkdir()
    (login / 'auth.json').write_text('{}')
    monkeypatch.setenv('CODEX_HOME', str(login))
    monkeypatch.setenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '1')
    job = tmp_path / 'job'; job.mkdir()
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        for row in [{'type': 'thread.started', 'thread_id': SESSION},
                    {'type': 'turn.failed', 'error': {'message': workflow._CAPACITY_MESSAGE}}]:
            kwargs['stdout'].write(json.dumps(row) + '\n')
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(workflow.subprocess, 'run', run)
    monkeypatch.setattr(workflow.time, 'sleep', lambda _: pytest.fail('Must not wait beyond deadline'))
    with pytest.raises(TimeoutError, match='deadline'):
        baseline_run(job, tmp_path, 'initial', lambda p, s: (p, s))
    assert len(calls) == 1


@pytest.mark.parametrize('contents', ['not json', '[]', '{}',
    json.dumps({'type': 'thread.started', 'thread_id': 'invalid'})])
def test_malformed_events_fail_closed(tmp_path, contents):
    events = tmp_path / 'events'; events.write_text(contents)
    assert workflow._rejected_before_work(events, SESSION) is None
