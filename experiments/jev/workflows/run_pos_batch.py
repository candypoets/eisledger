"""One disposable synthetic POS subset run; no acceptance campaign or gold inputs."""
import json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/jev'
MANIFEST=LAB/'runs/branching-write-tenant.json';PYTHON='/root/code/eisledger/.venv/bin/python'
out=Path(sys.argv[1]).resolve();prior=Path(sys.argv[2]).resolve();out.mkdir(mode=0o700)
intake=LAB/'runs/scenario-comparison-v1/full-year-intake/retail'
company=json.loads((intake/'stage-0/0-request.json').read_text())['packet']['state']['tenantCompany']['name']
if MANIFEST.exists():
 if json.loads(MANIFEST.read_text()).get('phase')!='deleted':raise ValueError('Another tenant is active')
 MANIFEST.rename(out/'previous-deleted-lifecycle.json')
subprocess.run([PYTHON,str(LAB/'branching/disposable_tenant.py'),'create',company],check=True,cwd=ROOT)
try:
 config={'manifest':str(MANIFEST),'priorReport':str(prior),'out':str(out/'execution'),'intakeDirectory':str(intake),'stageCount':len(list(intake.glob('stage-*-inputs.json'))),'retryPolicy':{'maxRetries':6,'baseDelayMs':1000,'maxDelayMs':30000,'baseTimeoutMs':30000,'maxTimeoutMs':60000}}
 (out/'config.json').write_text(json.dumps(config,indent=2))
 subprocess.run(['node',str(LAB/'workflows/pos_batch_live.mjs'),str(out/'config.json')],check=True,cwd=ROOT)
 subprocess.run([PYTHON,str(LAB/'evaluation/snapshot.py'),str(MANIFEST),str(out/'odoo-snapshot.json')],check=True,cwd=ROOT)
finally:
 subprocess.run([PYTHON,str(LAB/'branching/disposable_tenant.py'),'cleanup'],check=True,cwd=ROOT)
 (out/'tenant-lifecycle-final.json').write_bytes(MANIFEST.read_bytes())
