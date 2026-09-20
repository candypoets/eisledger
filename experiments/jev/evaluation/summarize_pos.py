"""Read retained POS reports; do not dispatch or read tenant credentials."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'runs/pos-probe-v1'
rows=[]
for p in sorted(root.glob('*/execution/report.json')):
 d=json.loads(p.read_text());r=d.get('result') or {};b=d['budget'];life=json.loads((p.parents[1]/'tenant-lifecycle-final.json').read_text())
 rows.append({'run':p.parents[1].name,'status':r.get('status'),'failure':d.get('failure'),'unresolved':r.get('unresolved'),'decisions':{k:v.get('choice') for k,v in r.get('pos',{}).items()},'reference':r.get('values',{}).get('ref'),'moveType':r.get('values',{}).get('move_type'),'account':r.get('treatment',{}).get('account',{}).get('code'),'verification':r.get('verification'),'paymentStatus':r.get('paymentStatus'),'completePos':r.get('completePos',False),'requests':b['calls'],'reportedCost':b['reportedCost'],'deleted':life.get('phase')=='deleted' and life.get('databaseDropConfirmed')})
summary={'runs':rows,'requests':sum(r['requests'] for r in rows),'reportedCost':sum(r['reportedCost'] for r in rows),'allDatabasesDeleted':all(r['deleted'] for r in rows),'completeAccountingPass':False}
(root/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
