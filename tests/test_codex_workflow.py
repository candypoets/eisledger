"""Session plumbing the staged pipeline reuses (pipeline/sessions.py)."""
import json
import time
from types import SimpleNamespace

import pytest

from eisledger import codex_workflow as workflow


SESSION = '11111111-1111-4111-8111-111111111111'


def _pass(tmp_path, budget=100):
    job = tmp_path / 'job'; job.mkdir()
    report = {'state': 'started', 'passes': []}
    entry = {'phase': 'story', 'state': 'running'}
    report['passes'].append(entry)
    return job, report, entry, (job / 'codex-final.json', job / 'events.jsonl', job / 'stderr.log',
                                time.monotonic(), budget, job / 'session.json')


def _capacity_rejection(kwargs):
    for row in [{'type': 'thread.started', 'thread_id': SESSION},
                {'type': 'turn.failed', 'error': {'message': workflow._CAPACITY_MESSAGE}}]:
        kwargs['stdout'].write(json.dumps(row) + '\n')
    return SimpleNamespace(returncode=1)


def test_capacity_rejection_retries_the_pass_with_attempt_evidence(tmp_path, monkeypatch):
    job, report, entry, (final, events, log, started, budget, marker) = _pass(tmp_path)
    calls, waits = [], []

    def run(command, **kwargs):
        calls.append(command)
        if len(calls) == 1:
            return _capacity_rejection(kwargs)
        kwargs['stdout'].write(json.dumps({'type': 'thread.started', 'thread_id': SESSION}) + '\n')
        final.write_text('{}')
        return SimpleNamespace(returncode=0)

    def wait(delay):
        assert json.loads(marker.read_text())['state'] == 'waiting_for_retry'
        waits.append(delay)

    monkeypatch.setattr(workflow.subprocess, 'run', run)
    monkeypatch.setattr(workflow.time, 'sleep', wait)
    completed, used = workflow._run_pass(lambda path, session: (path, session), final, None, 'prompt',
                                         tmp_path, {}, events, log, started, budget, marker, report, entry)
    assert completed.returncode == 0 and used.name == 'events-attempt-2.jsonl'
    assert calls == [(final, None), (final, SESSION)]
    assert len(waits) == 1 and entry['attempt_count'] == 2
    assert entry['retries'][0]['reason'] == 'provider_capacity'


def test_capacity_retries_are_bounded(tmp_path, monkeypatch):
    job, report, entry, (final, events, log, started, budget, marker) = _pass(tmp_path)
    calls = []
    monkeypatch.setattr(workflow.time, 'sleep', lambda delay: None)
    monkeypatch.setattr(workflow.subprocess, 'run',
                        lambda command, **kwargs: calls.append(command) or _capacity_rejection(kwargs))
    with pytest.raises(RuntimeError, match='retry limit exhausted'):
        workflow._run_pass(lambda p, s: (p, s), final, None, 'prompt', tmp_path, {}, events, log,
                           started, budget, marker, report, entry)
    assert len(calls) == 4 and entry['attempt_count'] == 4
    assert sorted(path.name for path in job.glob('events*.jsonl')) == [
        'events-attempt-2.jsonl', 'events-attempt-3.jsonl', 'events-attempt-4.jsonl', 'events.jsonl']


def test_retry_cannot_extend_overall_deadline(tmp_path, monkeypatch):
    job, report, entry, (final, events, log, started, budget, marker) = _pass(tmp_path, budget=1)
    calls = []
    monkeypatch.setattr(workflow.subprocess, 'run',
                        lambda command, **kwargs: calls.append(command) or _capacity_rejection(kwargs))
    monkeypatch.setattr(workflow.time, 'sleep', lambda _: pytest.fail('Must not wait beyond deadline'))
    with pytest.raises(TimeoutError, match='deadline'):
        workflow._run_pass(lambda p, s: (p, s), final, None, 'prompt', tmp_path, {}, events, log,
                           started, budget, marker, report, entry)
    assert len(calls) == 1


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


@pytest.mark.parametrize('contents', ['not json', '[]', '{}',
    json.dumps({'type': 'thread.started', 'thread_id': 'invalid'})])
def test_malformed_events_fail_closed(tmp_path, contents):
    events = tmp_path / 'events'; events.write_text(contents)
    assert workflow._rejected_before_work(events, SESSION) is None


def test_auth_refresh_preserved_without_overwriting_concurrent_login(tmp_path):
    source = tmp_path / 'auth.json'
    refreshed = tmp_path / 'refreshed.json'
    original = b'{"synthetic":"old"}'
    updated = b'{"synthetic":"new"}'
    source.write_bytes(original); refreshed.write_bytes(updated)
    workflow._save_auth_refresh(source, original, refreshed)
    assert source.read_bytes() == updated
    assert source.stat().st_mode & 0o777 == 0o600
    source.write_bytes(b'{"synthetic":"concurrent-login"}')
    workflow._save_auth_refresh(source, original, refreshed)
    assert source.read_bytes() == b'{"synthetic":"concurrent-login"}'
