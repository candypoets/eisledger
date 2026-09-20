"""Host-only adapter to the existing orchestrator maintenance command.

No allocator implementation is copied into the pinned worktree. Only this lab's
manifest-owned tenant is configured. Credentials never enter model packets/logs.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / 'experiments/jev/runs/branching-write-tenant.json'
ORCHESTRATOR = Path('/root/code/eisledger')
ALLOCATOR = Path('/srv/eisledger-allocator/ecdf.sqlite3')


def main():
    m = json.loads(MANIFEST.read_text())
    root = Path(m['root'])
    if m.get('createdBy') != 'jev-branching-lab' or root.parent != Path('/srv') or not root.name.startswith('eisledger-jev-disposable-') or m['database'] != 'acct_' + m['tenant']:
        raise ValueError('Lab ownership mismatch')
    if not ALLOCATOR.is_file():
        raise ValueError('Existing allocator database unavailable; never create a replacement')
    if sys.argv[1] == 'configure':
        if m['phase'] != 'ready':
            raise ValueError('Ready disposable tenant required')
        env = {**os.environ, 'PYTHONPATH': str(ORCHESTRATOR / 'src'),
               'EISLEDGER_DATA_ROOT': str(root), 'EISLEDGER_HOST_DATA_ROOT': str(root),
               'EISLEDGER_ODOO_PROVISIONER': 'live',
               'EISLEDGER_ECDF_ALLOCATOR_DATABASE': str(ALLOCATOR),
               'EISLEDGER_ECDF_ALLOCATOR_URL': 'http://ecdf-allocator:8080'}
        # The maintained utility checks both registered and Odoo bootstrap identity.
        subprocess.run(['/root/code/eisledger/.venv/bin/python', '-m',
                        'eisledger.ecdf_allocator_provisioning', '--tenant', m['tenant'], '--apply'],
                       env=env, cwd=ORCHESTRATOR, check=True)
        m['allocatorConfiguredByExistingOrchestratorCommand'] = True
        m['allocatorUtilityHashes'] = {name: hashlib.sha256((ORCHESTRATOR / 'src/eisledger' / name).read_bytes()).hexdigest()
            for name in ['ecdf_allocator_provisioning.py', 'ecdf_allocator.py', 'config.py', 'odoo.py']}
    elif sys.argv[1] == 'revoke':
        if not m.get('allocatorConfiguredByExistingOrchestratorCommand'):
            return
        # Revoke this exact test credential only. Keep immutable reference
        # reservations so cleanup cannot cause reference reuse in the shared service.
        with sqlite3.connect(ALLOCATOR.as_uri() + '?mode=rw', uri=True) as db:
            db.execute('DELETE FROM ecdf_allocator_tenants WHERE tenant_id=?', (m['tenant'],))
            if db.execute('SELECT 1 FROM ecdf_allocator_tenants WHERE tenant_id=?', (m['tenant'],)).fetchone():
                raise ValueError('Credential revocation not confirmed')
        m['allocatorCredentialRevoked'] = True
    else:
        raise ValueError('Expected configure or revoke')
    MANIFEST.write_text(json.dumps(m, indent=2) + '\n')
    print(json.dumps({'tenant': m['tenant'], 'action': sys.argv[1], 'confirmed': True}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'failed', 'type': type(error).__name__, 'details': 'suppressed to protect credentials'}))
        sys.exit(1)
