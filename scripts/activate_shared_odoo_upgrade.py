"""Activate a prepared, explicitly authorized shared-addon maintenance run.

Leaves services stopped if an upgrade or fingerprint check fails. The serving
Compose image must be set to the prepared image before restarting the server.
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from prepare_shared_odoo_upgrade import ODOO, REPO, query, run


def main():
    root=Path(sys.argv[1]).resolve()
    assert root.parent == (ODOO/'backups').resolve() and re.fullmatch('shared-upgrade-[a-f0-9]{24}',root.name)
    prepared=json.loads((root/'prepared.json').read_text())
    assert prepared['phase']=='backed_up_services_paused'
    proof=prepared['proof']
    assert proof['approval']=='upgrade_existing_test_phase_client_databases'
    assert proof['inventory']==query('postgres',"SELECT json_agg(datname ORDER BY datname) FROM pg_database")
    for name in ('odoo-app','eisledger-orchestrator-1','eisledger-orchestrator-test-1'):
        assert run(['docker','inspect',name,'--format','{{.State.Running}}'],capture_output=True,text=True).stdout.strip()=='false'
    for database, backup in proof['backups'].items():
        p=root/(database+'.dump')
        assert p.stat().st_size==backup['size'] and hashlib.sha256(p.read_bytes()).hexdigest()==backup['sha256']
    old=root/'replaced-live-addons';old.mkdir()
    for name, version in proof['versions'].items():
        source=root/'candidate-addons'/name
        assert ast.literal_eval((source/'__manifest__.py').read_text())['version']==version
        staged=ODOO/'odoo-addons'/('.'+name+'-'+root.name)
        assert not staged.exists()
        shutil.copytree(source,staged)
        target=ODOO/'odoo-addons'/name
        if target.exists(): target.rename(old/name)
        staged.rename(target)
    (root/'activated.json').write_text(json.dumps({'phase':'addons_activated_databases_pending'},indent=2))
    token=root.name.removeprefix('shared-upgrade-')
    with (root/'maintenance.private.log').open('w') as log:
        completed=subprocess.run([
            'docker','run','--rm','--name','eisledger-shared-upgrade-'+token,
            '--network','odoo-docker_default','--entrypoint','/bin/sh',
            '-v','/root/odoo-docker/.env:/run/secrets/odoo.env:ro',
            '-v','/root/odoo-docker/odoo-addons:/mnt/extra-addons:ro',
            '-v','/root/odoo-docker/odoo-data:/var/lib/odoo:rw',
            '-v',str(root/'maintenance')+':/maintenance:rw',
            '-v',str(REPO/'acceptance')+':/maintenance-code:ro',
            proof['candidate_image'],'-c',
            'set -a; . /run/secrets/odoo.env; set +a; exec python3 /maintenance-code/upgrade_shared_odoo.py'],
            stdout=log,stderr=log,timeout=21600)
    report=json.loads((root/'maintenance/report.json').read_text())
    assert completed.returncode==0 and report['status']=='passed', 'Maintenance failed: keep all services paused'
    run(['docker','tag',proof['candidate_image'],'eisledger-odoo-bootstrap:local'])
    (root/'activated.json').write_text(json.dumps({'phase':'databases_upgraded_services_still_paused',
                                                  'database_count':len(report['databases']),
                                                  'serving_image':proof['serving_image']},indent=2))
    print(json.dumps({'backup_root':str(root),'upgraded_databases':len(report['databases']),
                      'status':report['status'],'serving_image':proof['serving_image']}),flush=True)


if __name__=='__main__': main()
