"""Read-only elapsed/context audit of retained private native benchmark traces.

Tool intervals use actual call/output timestamps. Compaction uses its native
interval. Remaining wall time is unattributed, never claimed as reasoning time.
No source/command/argument/output text is emitted or accounting totals computed.
"""
from datetime import datetime
import argparse
import json
from pathlib import Path


def union_ms(intervals):
    end, total = None, 0
    for start, stop in sorted(intervals):
        if stop < start:
            raise ValueError('Reversed timing interval')
        if end is None or start >= end:
            total += stop - start
        elif stop > end:
            total += stop - end
        end = max(end if end is not None else stop, stop)
    return total


def profile(path):
    calls, intervals, compactions, completed, errors = {}, [], [], set(), []
    begin, finish, usage, max_request = None, None, {}, 0
    task_starts, task_finishes = 0, 0
    automatic_policy = False
    with Path(path).open() as stream:
        for number, line in enumerate(stream, 1):
            row = json.loads(line)
            payload = row.get('payload', {})
            try:
                stamp = int(datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00')).timestamp() * 1000)
            except (KeyError, TypeError, ValueError):
                errors.append({'line': number, 'reason': 'timestamp_unavailable'})
                continue
            kind, item_kind = row.get('type'), payload.get('type')
            if kind == 'event_msg' and item_kind == 'task_started':
                task_starts += 1
                begin = min(begin if begin is not None else stamp, stamp)
            if kind == 'event_msg' and item_kind == 'task_complete':
                task_finishes += 1
                finish = max(finish if finish is not None else stamp, stamp)
            if kind == 'response_item' and item_kind in {'function_call', 'custom_tool_call'}:
                key = payload.get('call_id')
                if not key or key in calls:
                    errors.append({'line': number, 'reason': 'missing_or_duplicate_call'})
                else:
                    calls[key] = stamp
            if kind == 'response_item' and item_kind in {'function_call_output', 'custom_tool_call_output'}:
                key = payload.get('call_id')
                if key not in calls or key in completed or stamp < calls[key]:
                    errors.append({'line': number, 'reason': 'unpaired_or_reversed_output'})
                else:
                    completed.add(key)
                    intervals.append((calls[key], stamp))
            if kind == 'event_msg' and item_kind == 'item_completed' and payload.get('item', {}).get('type') == 'ContextCompaction':
                start, stop = payload.get('started_at_ms'), payload.get('completed_at_ms')
                if type(start) is int and type(stop) is int and stop >= start:
                    compactions.append((start, stop))
                else:
                    errors.append({'line': number, 'reason': 'compaction_interval_unknown'})
            if kind == 'token_usage_record':
                # Maxima, not sums of cumulative snapshots. Native observations
                # complement canonical CLI/rollout counters, never replace them.
                counters = payload.get('thread_token_usage', {})
                for key in ('input_tokens', 'cached_input_tokens', 'output_tokens', 'reasoning_output_tokens'):
                    value = counters.get(key)
                    if type(value) is int and value >= 0:
                        usage[key] = max(usage.get(key, 0), value)
                value = payload.get('usage', {}).get('input_tokens')
                if type(value) is int and value >= 0:
                    max_request = max(max_request, value)
            if kind == 'response_item' and item_kind == 'message' and payload.get('role') == 'user':
                automatic_policy |= any(part.get('type') == 'input_text' and
                    part.get('text', '').startswith('# AGENTS.md instructions for /workspace')
                    for part in payload.get('content', []))
    if begin is None or finish is None or finish < begin:
        errors.append({'reason': 'complete_task_window_unavailable'})
    elif task_starts != 1 or task_finishes != 1:
        errors.append({'reason': 'multiple_task_windows_require_separate_profiles'})
    all_intervals = intervals + compactions
    if begin is not None and finish is not None and any(start < begin or stop > finish for start, stop in all_intervals):
        errors.append({'reason': 'observed_interval_outside_task_window'})
    unpaired = len(set(calls) - completed)
    complete = not errors and not unpaired
    wall = (finish - begin) / 1000 if complete else None
    observed = union_ms(all_intervals) / 1000
    return {'complete': complete, 'task_wall_seconds': wall,
        'tool_roundtrip_seconds': union_ms(intervals) / 1000,
        'compaction_seconds': union_ms(compactions) / 1000, 'compactions': len(compactions),
        'tool_or_compaction_union_seconds': observed,
        'unattributed_seconds': round(wall - observed, 3) if wall is not None else None,
        'completed_model_tool_calls': len(completed), 'unpaired_calls': unpaired,
        'largest_observed_request_input_tokens': max_request or None,
        'native_thread_max_tokens': usage, 'automatic_workspace_policy_observed': automatic_policy,
        'errors': errors,
        'limits': 'Remainder includes generation, queuing, serialization and input handling; reasoning-item display durations are not model reasoning time. Native timing/usage supplements canonical matched accounting measurements. No source review or quality inferred.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    args = parser.parse_args()
    print(json.dumps(profile(args.trace), indent=2))
