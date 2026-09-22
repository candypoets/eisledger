"""Coordinator-only record assertions; private expectations never reach handlers."""
import json
import hashlib
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'evaluation'))
from expected_evidence_holds import expected_holds, check_holds, with_bucket_details
from snapshot import capture
from state_expectations import evaluate,account_map_from_documents
from pos_treatment_assertions import retail_fixture_oracle,verify_pos_treatments


def evaluate_stage(manifest, scenario_root, index, out):
    snapshot = capture(manifest)
    (out/'native-complete.json').write_text(json.dumps(snapshot,indent=2))
    expected = json.loads((scenario_root/'private-expectations.json').read_text())
    # Source-authoring OPEN is not a real bank transaction. Production must use
    # its opening journal; retain this representation gap explicitly for review.
    holds = expected_holds(scenario_root, index)
    scoped = {
        'invoices': {k:v for k,v in expected['invoices'].items() if v['source']['stage'] <= index and not (index == 2 and k in holds)},
        'bank': [v for v in expected['bank'] if v['stage'] <= index and v['id'] != 'OPEN'],
        'checks': expected['checks'], 'semantic_review': expected.get('semantic_review'),
    }
    documents=[]
    for extraction in out.parent.glob('email-*/document-extraction.json'):
        if int(extraction.parent.name.split('-')[1])>index+1:continue
        for doc in json.loads(extraction.read_text())['attachments']:
            text_path=doc.get('embedded_text_path')
            if not text_path or not Path(text_path).is_file():continue
            text=Path(text_path).read_text()
            documents.append({'path':doc['filename'],'text':text,'textSha256':hashlib.sha256(text.encode()).hexdigest(),'sha256':doc['sha256']})
    result = evaluate(scoped,snapshot,account_map_from_documents(documents))
    pos_oracle = retail_fixture_oracle(expected, scenario_root.name, index)
    if pos_oracle:
        result['posTreatmentChecks'] = verify_pos_treatments(pos_oracle, snapshot)
        # Missing metadata is unverified, never a successful semantic check.
        result['counts']['mismatch'] += sum(row['status'] != 'verified' for row in result['posTreatmentChecks'])
    if holds:
        run = json.loads((out/'result.json').read_text())['snapshot']
        assertions = check_holds(holds, index, with_bucket_details(run['events'], manifest['workspace']), snapshot, run['jobId'])
        result['expectedEvidenceHolds'] = assertions
        result['counts']['mismatch'] += sum(row['status'] == 'mismatch' for row in assertions)
    result['excludedOpeningRepresentation'] = 'Source-authoring OPEN bank row requires a separate native opening-journal assertion.'
    result['payrollLimit'] = 'Payroll presence and calculation assertions are not included in this stage comparison.'
    (out/'record-comparison.json').write_text(json.dumps(result,indent=2))
    return {'counts':result['counts'],'completeScenarioPass':False}
