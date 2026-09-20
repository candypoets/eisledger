"""Summarize sealed lab results; never imported into model execution."""
from collections import Counter
import json
from pathlib import Path
import sys


def final_statement_checks(inputs, snapshot):
    rows={r['id']:r for r in snapshot.get('bankStatements',[])}
    checks=[]
    for source in inputs:
        row=rows.get(source['id'])
        expected={k:source['values'][k] for k in ('balance_start','balance_end_real')}
        expected['balance_end']=source['values']['balance_end_real']
        mismatch={k:{'source':v,'actual':row.get(k)} for k,v in expected.items() if row.get(k)!=v} if row else {}
        checks.append({'id':source['id'],'status':'missing' if row is None else 'mismatch' if mismatch else 'matched',
                       'mismatch':mismatch,'sourceSha256':source['facts']['opening']['sourceSha256']})
    return checks


def summarize(root):
    cases = []
    for directory in sorted(root.iterdir()):
        if not directory.is_dir():
            continue
        report_path = directory / 'execution/report.json'
        if not report_path.exists():
            cases.append({'scenario': directory.name, 'status': 'running_or_incomplete'})
            continue
        execution = json.loads(report_path.read_text())
        case = {'scenario': directory.name, 'status': 'execution_attempt_finished',
                'failure': execution.get('failure'), 'budget': execution['budget'],
                'elapsedMs': execution['elapsedMs'],
                'documentStatuses': dict(Counter(r['status'] for r in execution['results'])),
                'unresolvedReasons': dict(Counter(r['reason'] for r in execution['results'] if r.get('reason')))}
        comparison_path = directory / 'expected-state-comparison.json'
        if (directory/'expected-state-comparison-v2.json').exists():comparison_path=directory/'expected-state-comparison-v2.json'
        if comparison_path.exists():
            comparison = json.loads(comparison_path.read_text())
            case['comparisonArtifact']=str(comparison_path)
            case['bankAccountIdentityChecks']=dict(Counter(r['status'] for r in comparison.get('bankAccountIdentityChecks',[])))
            case['expectedRecords'] = {
                group: dict(Counter(r['status'] for r in comparison['results'] if r['group'] == group))
                for group in sorted({r['group'] for r in comparison['results']})}
            case['completeScenarioPass'] = comparison['completeScenarioPass']
            case['unscoredSemanticChecks'] = len(comparison['semanticChecks'])
        snapshot_path = directory / 'odoo-snapshot.json'
        if snapshot_path.exists():
            snapshot = json.loads(snapshot_path.read_text())
            case['observedRecords'] = {k: len(snapshot[k]) for k in ('invoices', 'bank', 'payroll')}
            case['nativeReconciledBankRows'] = sum(bool(r['is_reconciled']) for r in snapshot['bank'])
            inputs=[json.loads(p.read_text()) for p in (directory/'execution').glob('*/statement-source-inputs.json')]
            case['finalStatementChecks']=final_statement_checks(inputs,snapshot)
        lifecycle_path = directory / 'tenant-lifecycle-final.json'
        statement_checks=[json.loads(p.read_text()) for p in (directory/'execution').glob('*/statement-native-verification.json')]
        case['nativeStatementChecks']=dict(Counter(r['status'] for r in statement_checks))
        case['tenantDeleted'] = lifecycle_path.exists() and json.loads(lifecycle_path.read_text()).get('phase') == 'deleted'
        cases.append(case)
    return {'scope': 'execution_attempts_with_incomplete_adapters_and_partial_expected_state_checks',
            'cases': cases,
            'reportedBatchCost': sum(c.get('budget', {}).get('reportedCost', 0) for c in cases),
            'batchDispatches': sum(c.get('budget', {}).get('calls', 0) for c in cases),
            'batchRetries': sum(c.get('budget', {}).get('retries', 0) for c in cases),
            'limitations': ['A matched bank row does not certify its allocation.',
                            'Payroll presence does not certify payroll calculations.',
                            'Named semantic checks remain unscored.',
                            'Timing includes unresolved branches and is not an end-to-end speed comparison.']}


if __name__ == '__main__':
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
