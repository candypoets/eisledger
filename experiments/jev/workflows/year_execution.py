"""Disposable full-year execution attempts followed by isolated state scoring.

No acceptance campaign/job runner or external filing/payment is invoked.
Expectations are opened only in a separate evaluator after the snapshot is sealed.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from scenarios import PACK, SCENARIOS
ROOT=Path(__file__).resolve().parents[3]
LAB=ROOT/'experiments/jev';MANIFEST=LAB/'runs/branching-write-tenant.json'
PYTHON='/root/code/eisledger/.venv/bin/python'

def main():
    out=Path(sys.argv[1]).resolve();prior=Path(sys.argv[2]).resolve();out.mkdir(mode=0o700)
    summary={'complete':False,'scope':'actual_execution_attempt_and_separate_expected_state_evaluation','scenarios':[]}
    concurrency=int(os.environ.get('JEV_TRANSACTION_CONCURRENCY','32'))
    if not 1 <= concurrency <= 32:raise ValueError('Transaction concurrency must be 1..32')
    summary['transactionConcurrency']=concurrency
    selected=tuple(sys.argv[3:]) or SCENARIOS
    if len(set(selected))!=len(selected) or any(s not in SCENARIOS for s in selected):raise ValueError('Known, unique scenarios required')
    summary['requestedScenarios']=list(selected)
    summary['executionAttemptsComplete']=False
    for scenario in selected:
        run=out/scenario;run.mkdir()
        manifest=json.loads((PACK/scenario/'manifest.json').read_text())
        if MANIFEST.exists():
            if json.loads(MANIFEST.read_text()).get('phase')!='deleted':raise ValueError('Existing lab tenant requires reconciliation')
            MANIFEST.rename(run/'previous-deleted-lifecycle.json')
        subprocess.run([PYTHON,str(LAB/'branching/disposable_tenant.py'),'create',manifest['company']],check=True,cwd=ROOT)
        try:
            config={'manifest':str(MANIFEST),'priorReport':str(prior),'out':str(run/'execution'),
                    'intakeDirectory':str(LAB/'runs/scenario-comparison-v1/full-year-intake'/scenario),
                    'transactionConcurrency':concurrency,'bankRowConcurrency':32,'odooRpcConcurrency':8,
                    'stageCount':len(manifest['stages']),'maxTotalCalls':50000,'maxTotalReserved':15,
                    'retryPolicy':{'maxRetries':6,'baseDelayMs':1000,'maxDelayMs':30000,'baseTimeoutMs':30000,'maxTimeoutMs':60000}}
            configpath=run/'config.json';configpath.write_text(json.dumps(config,indent=2))
            subprocess.run(['node','--experimental-sqlite',str(LAB/'workflows/year_execution_live.mjs'),str(configpath)],check=True,cwd=ROOT)
            prior=run/'execution/report.json';report=json.loads(prior.read_text())
            subprocess.run([PYTHON,str(LAB/'evaluation/snapshot.py'),str(MANIFEST),str(run/'odoo-snapshot.json')],check=True,cwd=ROOT)
            subprocess.run([PYTHON,str(LAB/'evaluation/state_expectations.py'),str(PACK/scenario/'private-expectations.json'),str(run/'odoo-snapshot.json'),str(run/'expected-state-comparison.json')],check=True,cwd=ROOT)
            summary['scenarios'].append({'scenario':scenario,'report':str(prior),'comparison':str(run/'expected-state-comparison.json'),'failure':report.get('failure')})
            summary['latestBudgetReport']=str(prior);(out/'summary.json').write_text(json.dumps(summary,indent=2))
            if report['budget']['stopped']:raise RuntimeError('Global budget or nonrecoverable provider stop; evidence retained')
            # Native failures stop mutations in this database. Its complete read
            # snapshot is retained above, then the disposable tenant is deleted.
            # An independent fresh scenario can still proceed without replaying
            # the failed mutation or assuming that it did not commit.
        finally:
            subprocess.run([PYTHON,str(LAB/'branching/disposable_tenant.py'),'cleanup'],check=True,cwd=ROOT)
            (run/'tenant-lifecycle-final.json').write_bytes(MANIFEST.read_bytes())
    summary['executionAttemptsComplete']=True
    # This marks visitation/cleanup, never full accounting acceptance.
    (out/'summary.json').write_text(json.dumps(summary,indent=2))

if __name__=='__main__':main()
