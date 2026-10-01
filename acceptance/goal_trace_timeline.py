"""Private native command timeline for per-iteration performance audits.

Elapsed intervals and bytes are measurements; categories are heuristics. Do not
attribute all time outside commands to provider latency or count it as idle time.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import shlex


def timeline(paths):
    commands, messages, seen = [], [], set()
    for path in paths:
        for line in path.open():
            row = json.loads(line)
            payload = row.get('payload', {})
            if row.get('type') != 'event_msg' or payload.get('type') != 'item_completed':
                continue
            item = payload.get('item', {})
            identity = (payload.get('thread_id'), payload.get('turn_id'), item.get('id'))
            if identity in seen:
                continue
            seen.add(identity)
            finish = datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00')).timestamp()
            if item.get('type') == 'AgentMessage':
                messages.append({'finish': finish, 'bytes': len(json.dumps(item.get('content', '')).encode())})
            if item.get('type') != 'CommandExecution':
                continue
            duration = item.get('duration', {})
            duration = duration.get('secs', 0) + duration.get('nanos', 0) / 1e9
            command = item.get('command', [])
            command = shlex.join(command) if isinstance(command, list) else command
            commands.append({'id': item.get('id'), 'start': finish-duration, 'finish': finish,
                'duration_s': round(duration, 6), 'command': command, 'exit_code': item.get('exit_code'),
                'output_bytes': len(item.get('aggregated_output', '').encode())})
    commands.sort(key=lambda x: x['start'])
    origin = commands[0]['start'] if commands else 0
    intervals = []
    for command in commands:
        a, b = command['start'], command['finish']
        if intervals and a <= intervals[-1][1]:
            intervals[-1][1] = max(intervals[-1][1], b)
        else:
            intervals.append([a,b])
        command['start_s'] = round(a-origin,3)
        command['finish_s'] = round(b-origin,3)
        del command['start'];del command['finish']
    union = sum(b-a for a,b in intervals)
    last = max([c['finish_s'] for c in commands] + [m['finish']-origin for m in messages] + [0])
    return {'command_count': len(commands), 'shell_running_interval_union_seconds': round(union,3),
            'shell_duration_sum_seconds': round(sum(c['duration_s'] for c in commands),3),
            'first_command_to_last_observed_seconds': round(last,3),
            'outside_shell_intervals_seconds': round(last-union,3),
            'last_shell_to_final_observed_message_seconds': round(last-commands[-1]['finish_s'],3) if commands else None,
            'commands': commands, 'attribution': 'Outside-shell time includes model reasoning, context, decoding, image and provider time; no exact split inferred.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('traces', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = timeline(args.traces)
    args.output.write_text(json.dumps(report,indent=2)+'\n');args.output.chmod(0o600)
    print(json.dumps({k:v for k,v in report.items() if k!='commands'}))
