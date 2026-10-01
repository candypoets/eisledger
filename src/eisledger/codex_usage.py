"""Matched run telemetry: maxima per thread, never sum cumulative snapshots."""
import json
from pathlib import Path

FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens')
TOOLS = {'command_execution', 'mcp_tool_call', 'web_search', 'image_view'}


def summarize(paths):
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
    totals = {field: sum(row[field] for row in threads.values()) for field in FIELDS}
    totals['uncached_input_tokens'] = totals['input_tokens'] - totals['cached_input_tokens']
    return {'thread_count': len(threads), 'known_usage': totals,
            'usage_complete': not incomplete and not unattributed,
            'incomplete_threads': sorted(incomplete), 'unattributed_receipts': unattributed,
            'threads': threads, 'shell_calls': sum(kind == 'command_execution' for kind in calls.values()),
            'tool_calls': len(calls)}
