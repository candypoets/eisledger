"""Owned synthetic integration run; snapshot and cleanup even after a runner failure."""
import json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/jev';PY='/root/code/eisledger/.venv/bin/python';M=LAB/'runs/branching-write-tenant.json'
out=Path(sys.argv[1]).resolve();prior=Path(sys.argv[2]).resolve();out.mkdir()
if M.exists():
 if json.loads(M.read_text())['phase']!='deleted':raise ValueError('Another owned lab database is active')
 M.rename(out/'previous-lifecycle.json')
subprocess.run([PY,str(LAB/'branching/disposable_tenant.py'),'create','Velo Moselle S.à r.l.'],check=True,cwd=ROOT)
try:
 subprocess.run(['node',str(LAB/'workflows/pos_executors_live.mjs'),str(out/'execution'),str(prior),*sys.argv[3:4]],check=True,cwd=ROOT)
finally:
 try:
  if json.loads(M.read_text())['phase']=='ready':subprocess.run([PY,str(LAB/'evaluation/pos_extended_snapshot.py'),str(M),str(out/'odoo-snapshot.json')],check=True,cwd=ROOT)
 finally:
  subprocess.run([PY,str(LAB/'branching/disposable_tenant.py'),'cleanup'],check=True,cwd=ROOT)
  (out/'tenant-lifecycle-final.json').write_bytes(M.read_bytes())
