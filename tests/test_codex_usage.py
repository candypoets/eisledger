import json
from eisledger.codex_usage import summarize


def trace(path, rows):
    path.write_text('\n'.join(json.dumps(row) for row in rows))
    return path


def start(thread):
    return [{'type': 'thread.started', 'thread_id': thread}, {'type': 'turn.started'}]


def complete(i, c, o):
    return {'type': 'turn.completed', 'usage': {'input_tokens': i, 'cached_input_tokens': c, 'output_tokens': o}}


def test_thread_maxima_even_when_snapshots_repeat_across_files(tmp_path):
    a = trace(tmp_path/'a', start('A') + [complete(100, 40, 10)])
    b = trace(tmp_path/'b', start('A') + [complete(300, 200, 25)])
    c = trace(tmp_path/'c', start('B') + [complete(50, 0, 5)])
    result = summarize([b, a, c, b])
    assert result['usage_complete']
    assert result['known_usage'] == {'input_tokens': 350, 'cached_input_tokens': 200, 'output_tokens': 30, 'uncached_input_tokens': 150}


def test_late_failed_turn_is_unknown_even_with_earlier_completed_usage(tmp_path):
    path = trace(tmp_path/'events', start('A') + [complete(100, 40, 10), {'type': 'turn.started'}, {'type': 'turn.failed'}])
    result = summarize([path])
    assert not result['usage_complete'] and result['incomplete_threads'] == ['A']
    assert result['known_usage']['input_tokens'] == 100


def test_tool_start_completion_deduplicated_and_missing_usage_retained(tmp_path):
    item = {'type': 'command_execution', 'id': 'cmd1'}
    path = trace(tmp_path/'events', start('A') + [{'type': 'item.started', 'item': item}, {'type': 'item.completed', 'item': item}])
    result = summarize([path, path])
    assert result['shell_calls'] == result['tool_calls'] == 1
    assert not result['usage_complete']


def test_resumed_turn_item_ids_can_restart_at_zero(tmp_path):
    item = {'type': 'command_execution', 'id': 'item_0'}
    rows = start('A') + [{'type': 'item.completed', 'item': item}, complete(100, 40, 10)]
    rows += start('A') + [{'type': 'item.completed', 'item': item}, complete(300, 200, 25)]
    path = trace(tmp_path/'events', rows)
    result = summarize([path])
    assert result['shell_calls'] == 2
    assert result['known_usage']['input_tokens'] == 300
