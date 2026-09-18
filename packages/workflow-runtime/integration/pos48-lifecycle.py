"""Explicit, host-side synthetic integration lifecycle; private manifest per run.

Reuse the existing orchestrator maintenance provisioner without touching Jev's
active singleton lifecycle. Never clone a client database or print credentials.
"""
import importlib.util
import os
from pathlib import Path
import sys

if os.environ.get('POS48_ALLOW_SYNTHETIC_ODOO') != '1':
    raise SystemExit('Explicit synthetic integration mode required')
source, manifest, command, *rest = sys.argv[1:]
path = Path(source).resolve() / 'experiments/jev/branching/disposable_tenant.py'
spec = importlib.util.spec_from_file_location('pos48_owned_lifecycle', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.MANIFEST = Path(manifest).resolve()
sys.argv = [str(path), command, *rest]
try:
    {'create': module.create, 'cleanup': module.cleanup}[command]()
except Exception as error:
    print(type(error).__name__ + ': integration lifecycle failed (details suppressed)')
    raise SystemExit(1)
