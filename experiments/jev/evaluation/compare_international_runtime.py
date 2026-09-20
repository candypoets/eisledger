"""Compare measured workload/coverage; never calculate accounting values."""
import json,sys
from pathlib import Path
from collections import Counter
base=Path(sys.argv[1]);current=Path(sys.argv[2])
def read(p):return json.loads(p.read_text())
def summary(root):
 r=read(root/'execution/report.json');s=read(root/'odoo-snapshot.json');e=read(root/'expected-state-comparison.json')
 groups={}
 for entry in e['results']:
  groups.setdefault(entry['group'],Counter())[entry['status']]+=1
 decisions=[]
 for p in (root/'execution').glob('**/bank-row-*-rules.json'):
  decisions.extend(read(p))
 return {'elapsedMinutes':r['elapsedMs']/60000,'failure':r.get('failure'),'documents':len(r['results']),
 'stages':len({d['stage'] for d in r['results']}),'jevCalls':r['budget']['calls'],'jevRetries':r['budget'].get('retries'),
 'estimatedNewSpend':r['budget']['newReserved'],'estimatedCumulativeSpend':r['budget']['reserved'],'reportedCost':r['budget']['reportedCost'],
 'invoices':len(s['invoices']),'bankRows':len(s['bank']),'reconciledBankRows':sum(bool(b['is_reconciled']) for b in s['bank']),
 'statements':len(s['bankStatements']),'validCompleteStatements':sum(bool(b['is_complete'] and b['is_valid']) for b in s['bankStatements']),
 'expectationCounts':e['counts'],'expectationGroups':groups,'completeAccountingAcceptance':e['completeScenarioPass'],
 'documentOutcomes':dict(Counter(d.get('reason') or d['status'] for d in r['results'])),
 'nativeRuleOutcomes':dict(Counter(d['status'] for d in decisions)),
 'peakTransactions':r.get('peakTransactions'),'peakBankRows':r.get('peakBankRows')}
a=summary(base);b=summary(current)
result={'baseline':a,'replay':b,'elapsedRatio':a['elapsedMinutes']/b['elapsedMinutes'],'limits':['Timing is for actual incomplete workflow attempts, not complete accounting acceptance.','Retained intake reused; mapping decisions are fresh and stochastic.','New native rules and a dedicated server change more than concurrency alone.','FX rate prerequisite and unsupported branches require separate accounting work.']}
(current.parent/'comparison.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
