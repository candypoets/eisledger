import json

from eisledger.codex_live_usage import LiveUsageMonitor
from eisledger.codex_usage import summarize


def test_live_counters_survive_private_trace_loss_without_payload_or_false_completion(tmp_path):
    home = tmp_path / 'home'; sessions = home / 'sessions'; sessions.mkdir(parents=True)
    job = tmp_path / 'job'; job.mkdir()
    trace = sessions / 'native.jsonl'
    rows = [{'type': 'session_meta', 'payload': {'id': 'thread'}},
        {'type': 'token_usage_record', 'payload': {'thread_id': 'thread', 'thread_token_usage':
            {'input_tokens': 100, 'cached_input_tokens': 40, 'output_tokens': 10}}},
        {'type': 'response_item', 'payload': {'type': 'function_call', 'call_id': 'one', 'arguments': 'PRIVATE SOURCE'}},
        {'type': 'event_msg', 'payload': {'type': 'item_completed', 'thread_id': 'thread', 'turn_id': 'turn',
            'item': {'id': 'one', 'type': 'CommandExecution', 'aggregated_output': 'PRIVATE OUTPUT'}}}]
    trace.write_text(''.join(json.dumps(r) + '\n' for r in rows) + '{"type":"unfinished')
    monitor = LiveUsageMonitor(home, job)
    observed = monitor.snapshot()
    assert observed['usage_observed'] and not observed['usage_complete']
    assert observed['known_usage']['uncached_input_tokens'] == 60
    assert observed['shell_calls'] == observed['model_tool_calls'] == 1
    assert 'PRIVATE' not in (job / 'codex-live-usage.json').read_text()
    assert (job / 'codex-live-usage.json').stat().st_mode & 0o777 == 0o600
    trace.unlink()
    persisted = monitor.snapshot()
    assert persisted['known_usage'] == observed['known_usage']
    events = job / 'events.jsonl'
    events.write_text(json.dumps({'type': 'thread.started', 'thread_id': 'thread'}) + '\n')
    merged = summarize([events], rollout_counters=persisted)
    assert merged['known_usage']['input_tokens'] == 100 and not merged['usage_complete']


def test_atomic_snapshots_use_thread_maxima_and_counter_failure_preserves_last_observation(tmp_path):
    home = tmp_path / 'home'; sessions = home / 'sessions'; sessions.mkdir(parents=True)
    job = tmp_path / 'job'; job.mkdir()
    monitor = LiveUsageMonitor(home, job)
    assert not monitor.snapshot()['usage_observed']
    trace = sessions / 'native.jsonl'
    row = {'type': 'token_usage_record', 'payload': {'thread_id': 'A', 'thread_token_usage':
        {'input_tokens': 200, 'cached_input_tokens': 80, 'output_tokens': 20}}}
    trace.write_text((json.dumps(row) + '\n') * 3)
    first = monitor.snapshot()
    assert first['known_usage']['input_tokens'] == 200
    trace.write_text('invalid completed row\n')
    failed = monitor.snapshot()
    assert failed['counter_extraction_failed']
    assert failed['known_usage'] == first['known_usage']
    assert not list(job.glob('.usage-*'))
