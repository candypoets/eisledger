"""Performance intervals are measured without double counting or false attribution."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('goal_trace_timing', Path(__file__).resolve().parents[1] / 'acceptance/goal_trace_timing.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def write(tmp_path, rows):
    path = tmp_path / 'trace.jsonl'
    path.write_text('\n'.join(json.dumps(row) for row in rows))
    return path


def event(second, kind, payload):
    return {'timestamp': f'1970-01-01T00:00:{second:02d}Z', 'type': kind, 'payload': payload}


def test_separate_tasks_do_not_count_intervening_idle_time_as_model_time(tmp_path):
    path = write(tmp_path, [event(0, 'event_msg', {'type': 'task_started'}),
        event(1, 'event_msg', {'type': 'task_complete'}),
        event(30, 'event_msg', {'type': 'task_started'}),
        event(31, 'event_msg', {'type': 'task_complete'})])
    result = module.profile(path)
    assert result['complete'] is False
    assert result['task_wall_seconds'] is None
    assert result['unattributed_seconds'] is None
    assert {'reason': 'multiple_task_windows_require_separate_profiles'} in result['errors']


def test_parallel_calls_and_compaction_overlap_use_union_not_sum(tmp_path):
    path = write(tmp_path, [event(0, 'event_msg', {'type': 'task_started'}),
        event(1, 'response_item', {'type': 'custom_tool_call', 'call_id': 'a', 'input': 'SECRET SOURCE'}),
        event(2, 'response_item', {'type': 'function_call', 'call_id': 'b'}),
        event(4, 'response_item', {'type': 'custom_tool_call_output', 'call_id': 'a', 'output': 'SECRET OUTPUT'}),
        event(5, 'response_item', {'type': 'function_call_output', 'call_id': 'b'}),
        event(6, 'event_msg', {'type': 'item_completed', 'item': {'type': 'ContextCompaction'}, 'started_at_ms': 3000, 'completed_at_ms': 6000}),
        event(9, 'event_msg', {'type': 'task_complete'})])
    value = module.profile(path)
    assert value['complete'] and value['task_wall_seconds'] == 9
    assert value['tool_roundtrip_seconds'] == 4 and value['compaction_seconds'] == 3
    assert value['tool_or_compaction_union_seconds'] == 5 and value['unattributed_seconds'] == 4
    assert 'SECRET' not in json.dumps(value)


def test_incomplete_call_or_missing_task_end_never_claims_complete_wall(tmp_path):
    path = write(tmp_path, [event(0, 'event_msg', {'type': 'task_started'}),
        event(1, 'response_item', {'type': 'custom_tool_call', 'call_id': 'a'})])
    value = module.profile(path)
    assert not value['complete'] and value['unpaired_calls'] == 1
    assert value['task_wall_seconds'] is None and value['unattributed_seconds'] is None


def test_cumulative_usage_maxima_and_real_policy_prefix_not_source_lookalike(tmp_path):
    rows = [event(0, 'event_msg', {'type': 'task_started'})]
    for second, amount in ((1, 40), (2, 70), (3, 50)):
        rows.append(event(second, 'token_usage_record', {'thread_token_usage': {'input_tokens': amount}, 'usage': {'input_tokens': 20}}))
    rows.append(event(4, 'response_item', {'type': 'message', 'role': 'user', 'content': [
        {'type': 'input_text', 'text': 'Source quotation: # AGENTS.md instructions for /workspace'}]}))
    rows.append(event(9, 'event_msg', {'type': 'task_complete'}))
    value = module.profile(write(tmp_path, rows))
    assert value['native_thread_max_tokens']['input_tokens'] == 70
    assert value['largest_observed_request_input_tokens'] == 20
    assert value['automatic_workspace_policy_observed'] is False
    rows.insert(1, event(1, 'response_item', {'type': 'message', 'role': 'user', 'content': [
        {'type': 'input_text', 'text': '# AGENTS.md instructions for /workspace\n<INSTRUCTIONS>trusted policy</INSTRUCTIONS>'}]}))
    assert module.profile(write(tmp_path, rows))['automatic_workspace_policy_observed'] is True


def test_reversed_output_interval_stays_explicit_unknown(tmp_path):
    path = write(tmp_path, [event(0, 'event_msg', {'type': 'task_started'}),
        event(3, 'response_item', {'type': 'function_call', 'call_id': 'a'}),
        event(2, 'response_item', {'type': 'function_call_output', 'call_id': 'a'}),
        event(9, 'event_msg', {'type': 'task_complete'})])
    value = module.profile(path)
    assert not value['complete'] and value['unattributed_seconds'] is None
    assert value['errors'][0]['reason'] == 'unpaired_or_reversed_output'
