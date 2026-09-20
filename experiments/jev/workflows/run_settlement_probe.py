"""A bounded synthetic sale-plus-settlement probe, with snapshot and unconditional cleanup.

Reads no evaluator expectations. sources.json must already contain the explicitly
released original sources and client messages for this probe.
"""
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
LAB=ROOT/'experiments/jev'
MANIFEST=LAB/'runs/branching-write-tenant.json'
PYTHON='/root/code/eisledger/.venv/bin/python'


def main():
    out=Path(sys.argv[1]).resolve();prior=Path(sys.argv[2]).resolve();company=sys.argv[3]
    if not (out/'sources.json').exists():raise ValueError('Prepared source packet required')
    if MANIFEST.exists():
        if json.loads(MANIFEST.read_text()).get('phase')!='deleted':raise ValueError('Another lab tenant is active')
        MANIFEST.rename(out/'previous-deleted-lifecycle.json')
    subprocess.run([PYTHON,str(LAB/'branching/disposable_tenant.py'),'create',company],check=True,cwd=ROOT)
    try:
        config={'manifest':str(MANIFEST),'sources':str(out/'sources.json'),'priorReport':str(prior),
                'out':str(out/'execution'),'maxTotalCalls':50000,'maxTotalReserved':15,'classifyForms':True,'provider':'typesafe','settlement':not (len(sys.argv)>4 and sys.argv[4]=='cash'),'cashSettlement':len(sys.argv)>4 and sys.argv[4]=='cash','posContext':len(sys.argv)>4 and sys.argv[4] in ['pos-context','context-replay','cash'],'contextReplay':len(sys.argv)>4 and sys.argv[4]=='context-replay',
                'retryPolicy':{'maxRetries':6,'baseDelayMs':1000,'maxDelayMs':30000,'baseTimeoutMs':30000,'maxTimeoutMs':60000}}
        path=out/'config.json'
        with path.open('x') as f:json.dump(config,f,indent=2)
        subprocess.run(['node',str(LAB/'workflows/invoice_live.mjs'),str(path)],check=True,cwd=ROOT)
        subprocess.run([PYTHON,str(LAB/'evaluation/snapshot.py'),str(MANIFEST),str(out/'odoo-snapshot.json')],check=True,cwd=ROOT)
    finally:
        subprocess.run([PYTHON,str(LAB/'branching/disposable_tenant.py'),'cleanup'],check=True,cwd=ROOT)
        (out/'tenant-lifecycle-final.json').write_bytes(MANIFEST.read_bytes())


if __name__=='__main__':main()
