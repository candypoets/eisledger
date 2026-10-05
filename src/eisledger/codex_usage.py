"""Matched run telemetry: maxima per thread, never sum cumulative snapshots."""
import json
from pathlib import Path

FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens')
TOOLS = {'command_execution', 'file_change', 'mcp_tool_call', 'web_search', 'image_view'}


def summarize(paths, *, rollout_counters=None):
    threads, calls, incomplete, unattributed = {}, {}, set(), []
    for path in dict.fromkeys(Path(p).resolve() for p in paths):
        segment = 0
        thread = None
        started = False
        completed = False
        for number, line in enumerate(path.read_text().splitlines(), 1):
            event = json.loads(line)
            kind = event.get('type')
            if kind == 'thread.started':
                if thread and started and not completed:
                    incomplete.add(thread)
                thread = event.get('thread_id')
                started, completed = False, False
                if thread:
                    threads.setdefault(thread, {f: 0 for f in FIELDS})
            if kind == 'turn.started':
                segment += 1
                started, completed = True, False
            if kind == 'turn.failed':
                started, completed = True, False
            if kind == 'turn.completed':
                usage = event.get('usage', {})
                if not thread or any(type(usage.get(f)) is not int or usage[f] < 0 for f in FIELDS):
                    unattributed.append({'path': str(path), 'line': number})
                    continue
                completed = True
                for field in FIELDS:
                    threads[thread][field] = max(threads[thread][field], usage[field])
            if kind in {'item.started', 'item.completed'}:
                item = event.get('item', {})
                if item.get('type') in TOOLS:
                    identity = (str(path), thread, segment, item.get('id') or ('unidentified', number))
                    calls[identity] = item.get('type')
        if thread and not completed:
            incomplete.add(thread)
        elif not thread:
            unattributed.append({'path': str(path), 'reason': 'missing_thread_identity'})
    if rollout_counters and rollout_counters.get('usage_observed'):
        for identity, usage in rollout_counters['threads'].items():
            totals = threads.setdefault(identity, {f: 0 for f in FIELDS})
            for field in FIELDS:
                totals[field] = max(totals[field], usage[field])
    totals = {field: sum(row[field] for row in threads.values()) for field in FIELDS}
    totals['uncached_input_tokens'] = totals['input_tokens'] - totals['cached_input_tokens']
    result = {'thread_count': len(threads), 'known_usage': totals,
            'usage_complete': not incomplete and not unattributed,
            'incomplete_threads': sorted(incomplete), 'unattributed_receipts': unattributed,
            'threads': threads, 'shell_calls': sum(kind == 'command_execution' for kind in calls.values()),
            'file_change_calls':sum(kind=='file_change' for kind in calls.values()),
            'tool_calls': len(calls)}
    if rollout_counters and rollout_counters.get('usage_observed'):
        changes=rollout_counters.get('file_change_calls',rollout_counters.get('completed_item_counts',{}).get('FileChange',0))
        native_tools=rollout_counters['tool_calls']
        if 'file_change_calls' not in rollout_counters:
            native_tools+=changes  # Legacy projections excluded FileChange items.
        result.update(cli_tool_calls=result['tool_calls'], cli_shell_calls=result['shell_calls'],
            tool_calls=native_tools, shell_calls=rollout_counters['shell_calls'],file_change_calls=changes,
            image_views=rollout_counters['image_views'], model_tool_calls=rollout_counters['model_tool_calls'],
            tool_calls_source='native_session_completed_items')
    return result


def rollout_summary(paths, *, tolerate_partial=False):
    """Metadata only: native session counters include tools absent from CLI JSON.

    Do not retain arguments, outputs, images or auth in this projection. Completion
    belongs to the workflow/CLI receipt, not the existence of a usage snapshot.
    """
    threads, items, model_calls = {}, {}, set()
    for path in dict.fromkeys(Path(p).resolve() for p in paths):
        thread = None
        with path.open() as source:
            for line in source:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    if tolerate_partial and not line.endswith('\n'):
                        break  # Native writer has not completed its last record.
                    raise
                payload = row.get('payload', {})
                if row.get('type') == 'session_meta':
                    thread = payload.get('id')
                if row.get('type') == 'token_usage_record':
                    identity = payload.get('thread_id') or thread
                    usage = payload.get('thread_token_usage', {})
                    if identity and all(type(usage.get(f)) is int and usage[f] >= 0 for f in FIELDS):
                        totals = threads.setdefault(identity, {f: 0 for f in FIELDS})
                        for field in FIELDS:
                            totals[field] = max(totals[field], usage[field])
                if row.get('type') == 'event_msg' and payload.get('type') == 'item_completed':
                    item = payload.get('item', {})
                    if item.get('id'):
                        items[(payload.get('thread_id') or thread, payload.get('turn_id'), item['id'])] = item.get('type')
                if row.get('type') == 'response_item' and payload.get('type') in {'function_call', 'custom_tool_call'}:
                    if payload.get('call_id'):
                        model_calls.add((thread, payload['call_id']))
    totals = {field: sum(row[field] for row in threads.values()) for field in FIELDS}
    totals['uncached_input_tokens'] = totals['input_tokens'] - totals['cached_input_tokens']
    counts = {kind: sum(value == kind for value in items.values()) for kind in sorted(set(items.values())) if kind}
    tools = {'CommandExecution', 'FileChange', 'ImageView', 'WebSearch', 'McpToolCall', 'DynamicToolCall'}
    return {'threads': threads, 'known_usage': totals, 'usage_observed': bool(threads),
        'completed_item_counts': counts, 'shell_calls': counts.get('CommandExecution', 0),
        'file_change_calls':counts.get('FileChange',0),
        'image_views': counts.get('ImageView', 0), 'tool_calls': sum(counts.get(kind, 0) for kind in tools),
        'model_tool_calls': len(model_calls), 'completion_source': 'workflow_and_cli_events'}
