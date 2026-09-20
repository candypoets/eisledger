"""Post-run evaluator only. Private expectations never enter a model packet."""
import json,sys
from pathlib import Path
from state_expectations import evaluate
out=Path(sys.argv[1]);identity=sys.argv[2]
expected=json.loads(Path('/srv/eisledger-test-library/accounting/full-year-20260915-complete/retail/private-expectations.json').read_text())
selected={'invoices':{identity:expected['invoices'][identity]},'checks':expected['checks']}
snapshot=json.loads((out/'odoo-snapshot.json').read_text())
comparison=evaluate(selected,snapshot)
comparison['representationNote']='The frozen oracle specifies out_invoice; the POS branch deliberately uses native out_receipt to record an existing receipt. This mismatch is retained, not silently changed into a pass.'
report=json.loads((out/'execution/report.json').read_text())
comparison['sourceReadback']=report.get('result',{}).get('verification')
comparison['posComplete']=False
(out/'expected-state-comparison.json').write_text(json.dumps(comparison,indent=2))
print(json.dumps({'case':identity,'counts':comparison['counts'],'results':comparison['results']}))
