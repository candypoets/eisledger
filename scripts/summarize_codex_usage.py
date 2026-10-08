"""Summarize exec receipts without counting resumed thread totals twice.

Usage: python scripts/summarize_codex_usage.py EVENTS_JSONL [EVENTS_JSONL ...]
Codex turn.completed usage is cumulative within its thread. Different thread
IDs are independent; multiple receipts for one thread are successive snapshots.
"""
import json
import sys
from pathlib import Path

FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens')


def summarize(paths):
    threads = {}
    missing = []
    seen = {}
    for path in map(Path, paths):
        thread = str(path)
        found = False
        for line in path.read_text().splitlines():
            event = json.loads(line)
            if event.get('type') == 'thread.started':
                thread = event.get('thread_id') or str(path)
                seen.setdefault(thread, set()).add(str(path))
            if event.get('type') == 'turn.started':
                seen.setdefault(thread, set()).add(str(path))
            if event.get('type') == 'turn.completed' and event.get('usage'):
                found = True
                usage = {key: event['usage'].get(key, 0) for key in FIELDS}
                threads.setdefault(thread, []).append({'path': str(path), **usage})
        if not found:
            missing.append(str(path))
    phases = []
    totals = {key: 0 for key in FIELDS}
    for thread, receipts in threads.items():
        previous = {key: 0 for key in FIELDS}
        for receipt in sorted(receipts, key=lambda row: row['input_tokens']):
            delta = {key: max(0, receipt[key] - previous[key]) for key in FIELDS}
            phases.append({'thread_id': thread, 'path': receipt['path'], **delta})
            previous = {key: max(previous[key], receipt[key]) for key in FIELDS}
        for key in FIELDS:
            totals[key] += previous[key]
    missing_threads = [{'thread_id': thread, 'paths': sorted(paths)}
                       for thread, paths in seen.items() if thread not in threads]
    missing = sorted(set(missing) | {path for row in missing_threads for path in row['paths']})
    return {'thread_count': len(threads), **totals, 'phases': phases,
            'missing_receipts': missing, 'missing_threads': missing_threads}


if __name__ == '__main__':
    print(json.dumps(summarize(sys.argv[1:]), indent=2))
