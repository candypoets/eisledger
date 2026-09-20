"""Read-only progress at durable document checkpoints."""
from collections import Counter
import json
from pathlib import Path
import sys

root=Path(sys.argv[1])
for case in sorted(p for p in root.iterdir() if p.is_dir()):
    report=case/'execution/report.json'
    done=report.exists()
    if not done:
        checkpoints=list((case/'execution').glob('checkpoint-*.json'))
        if not checkpoints:
            print(json.dumps({'case':case.name,'status':'starting'}))
            continue
        report=max(checkpoints,key=lambda p:int(p.stem.split('-')[1]))
    data=json.loads(report.read_text())
    print(json.dumps({'case':case.name,'finished':done,
        'documents':len(data['results']),
        'statuses':dict(Counter(r['status'] for r in data['results'])),
        'calls':data['budget']['calls'],'retries':data['budget'].get('retries',0),
        'reportedCost':data['budget']['reportedCost'],
        'failure':data.get('failure')}))
