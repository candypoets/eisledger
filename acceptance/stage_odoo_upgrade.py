"""Manual candidate-image validation against a copy of the synthetic test ledger.

EISLEDGER_RUN_ODOO_UPGRADE_TEST=1 .venv/bin/python acceptance/stage_odoo_upgrade.py
Does not modify the serving addons, upgrade client DBs, or start an HTTP Odoo server.
"""
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess


def main():
    if os.environ.get('EISLEDGER_RUN_ODOO_UPGRADE_TEST') != '1':
        raise SystemExit('Requires EISLEDGER_RUN_ODOO_UPGRADE_TEST=1')
    repo = Path(__file__).resolve().parents[1]
    tenant = 'tnt_faf44b6b33f4864a5d89'
    source = 'acct_' + tenant
    root = Path('/srv/eisledger-test')
    with sqlite3.connect(f'file:{root}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
        row = db.execute('SELECT odoo_database,simulation_mode,email FROM tenants WHERE id=?',(tenant,)).fetchone()
        assert row == (source, 1, 'proactive-29a7f7ab77b2d5801eb27df1@example.invalid')
        assert db.execute("SELECT count(*) FROM jobs WHERE tenant_id=? AND status IN ('queued','running')",(tenant,)).fetchone()[0] == 0
    workspace = root / 'tenants' / tenant / 'workspace'
    assert json.loads((workspace / 'odoo/provisioning.json').read_text())['database'] == source
    job = json.loads((root / 'jobs/job_efa051df366b452598f5/job.json').read_text())
    assert job['tenant']['id'] == tenant and job['tenant']['odoo_database'] == source
    run = secrets.token_hex(12); candidate = 'eisledger_upgrade_' + run
    destination = Path('/srv/eisledger-test-library/accounting/runs') / ('odoo-upgrade-' + run)
    destination.mkdir(mode=0o700)
    data = destination / 'data'; data.mkdir()
    store = Path('/root/odoo-docker/odoo-data/filestore') / source
    if store.exists(): shutil.copytree(store, data / 'filestore' / candidate)
    proof = {'source_database':source,'candidate_database':candidate,'source_is_simulation':True,'source_tenant':tenant}
    (destination / 'proof.json').write_text(json.dumps(proof))
    image = 'eisledger-odoo-upgrade:' + run
    with (destination / 'private-build.log').open('w') as log:
        subprocess.run(['docker','build','-f','Dockerfile.odoo','--target','bootstrap','-t',image,'.'],cwd=repo,stdout=log,stderr=log,check=True,timeout=900)
    for path in [destination, *destination.rglob('*')]:
        os.chown(path,101,101)
        path.chmod(0o700 if path.is_dir() else 0o600)
    command = ['docker','run','--rm','--name','eisledger-upgrade-'+run,
               '--network','odoo-docker_default','--entrypoint','/bin/sh',
               '-v','/root/odoo-docker/.env:/run/secrets/odoo.env:ro',
               '-v','/root/odoo-docker/odoo-addons:/mnt/extra-addons:ro',
               '-v',str(destination)+':/evidence:rw','-v',str(data)+':/candidate-data:rw',
               '-v',str(repo / 'acceptance/validate_odoo_upgrade.py')+':/validate.py:ro',
               image,'-c','set -a; . /run/secrets/odoo.env; set +a; exec python3 /validate.py']
    with (destination / 'private-container.log').open('w') as log:
        completed = subprocess.run(command,stdout=log,stderr=log,timeout=3600)
    print('Evidence: ' + str(destination / 'report.json'))
    if completed.returncode: raise SystemExit('Candidate validation failed; see private evidence')
    report=json.loads((destination/'report.json').read_text())
    print(json.dumps({k:report[k] for k in ('status','capabilities','cleanup','protected_inventory_unchanged','source_ledger_unchanged')}))


if __name__ == '__main__': main()
