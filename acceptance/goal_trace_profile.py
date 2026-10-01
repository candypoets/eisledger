"""Describe measured tool/context volume; category labels are heuristic."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
from eisledger.codex_usage import summarize


def profile(path):
    calls=[];messages=[];segment=0;seen=set()
    for line in path.read_text().splitlines():
        row=json.loads(line)
        if row['type']=='turn.started':
            segment+=1
        if row['type']!='item.completed':
            continue
        item=row['item'];key=(segment,item.get('id'))
        if key in seen:
            continue
        seen.add(key)
        if item['type']=='agent_message':
            messages.append(len(item.get('text','').encode()))
        if item['type']!='command_execution':
            continue
        command=item.get('command','');output=item.get('aggregated_output','')
        if any(c in command for c in ['eisledger-odoo inspect','eisledger-odoo apply','eisledger-odoo settle','eisledger-odoo status']):
            category='workbench'
        elif any(c in command for c in ['eisledger-odoo fields','eisledger-odoo models','eisledger-odoo metadata']):
            category='native_contract_navigation'
        elif 'pdftotext' in command or 'source-text' in command:
            category='source_inspection'
        elif 'SKILL.md' in command or '/references/' in command:
            category='instructions_and_references'
        else:
            category='execution_and_other'
        calls.append({'id':item.get('id'),'segment':segment,'category':category,
            'command_bytes':len(command.encode()),'output_bytes':len(output.encode()),
            'exit_code':item.get('exit_code'),'command':command})
    category={}
    for call in calls:
        row=category.setdefault(call['category'],{'calls':0,'command_bytes':0,'output_bytes':0})
        row['calls']+=1
        row['command_bytes']+=call['command_bytes'];row['output_bytes']+=call['output_bytes']
    duplicates=Counter(c['command'] for c in calls)
    return {'usage':summarize([path]),'categories':category,
        'agent_message_bytes':sum(messages),'repeated_exact_commands':sum(n-1 for n in duplicates.values()),
        'largest_outputs':[{'segment':c['segment'],'id':c['id'],'category':c['category'],
                            'output_bytes':c['output_bytes']} for c in sorted(calls,key=lambda c:c['output_bytes'],reverse=True)[:10]],
        'attribution_note':'Command categories are heuristic; bytes are measured, not token estimates.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events',type=Path)
    args=parser.parse_args()
    print(json.dumps(profile(args.events),indent=2))
