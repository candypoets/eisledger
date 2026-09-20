"""Separate routing evaluator. Never imported by model execution."""
import json,sys
from pathlib import Path
out=Path(sys.argv[1]);expected=json.loads(Path(sys.argv[2]).read_text());report=json.loads((out/'report.json').read_text());rows=[]
for result in report['results']:
    target=expected[result['id']];route=result['route']
    rows.append({'id':result['id'],'expected':target['branch'],'actual':route['branch'],'status':route['status'],'matched':route['branch']==target['branch'],'evidenceSupported':bool(route.get('evidence'))})
evaluation={'scope':'Routing and abstention only; no native accounting acceptance','matched':sum(r['matched'] for r in rows),'total':len(rows),'expectedCases':len(expected),'rows':rows,'failure':report.get('failure'),'allCasesVisited':len(rows)==len(expected)}
(out/'evaluation.json').write_text(json.dumps(evaluation,indent=2)+'\n');print(json.dumps({k:v for k,v in evaluation.items() if k!='rows'}))
