"""Coordinator-only record assertions; private expectations never reach handlers."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'evaluation'))
from snapshot import capture
from state_expectations import evaluate


def evaluate_stage(manifest, scenario_root, index, out):
    snapshot = capture(manifest)
    (out/'native-complete.json').write_text(json.dumps(snapshot,indent=2))
    expected = json.loads((scenario_root/'private-expectations.json').read_text())
    # Source-authoring OPEN is not a real bank transaction. Production must use
    # its opening journal; retain this representation gap explicitly for review.
    scoped = {
        'invoices': {k:v for k,v in expected['invoices'].items() if v['source']['stage'] <= index},
        'bank': [v for v in expected['bank'] if v['stage'] <= index and v['id'] != 'OPEN'],
        'checks': expected['checks'], 'semantic_review': expected.get('semantic_review'),
    }
    result = evaluate(scoped,snapshot)
    result['excludedOpeningRepresentation'] = 'Source-authoring OPEN bank row requires a separate native opening-journal assertion.'
    result['payrollLimit'] = 'Payroll presence and calculation assertions are not included in this stage comparison.'
    (out/'record-comparison.json').write_text(json.dumps(result,indent=2))
    return {'counts':result['counts'],'completeScenarioPass':False}
