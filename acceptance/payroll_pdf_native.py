"""Opt-in native PDF check on the previously nominated empty synthetic tenant."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3

import docker
import model_comparison as comparison
from year_scenarios.suite import write_json

TENANT = 'tnt_918eb7909be9c169c76e'
DATABASE = 'acct_' + TENANT
TAG = '/eisledger_lu_payroll:TestLuxembourgPayrollPreparationCase.test_cached_payslip_pdf_prints_employer_without_header_configuration'
RUNNER = r'''
import configparser,json,os,subprocess
from pathlib import Path
root=Path('/evidence')
proof=json.loads((root/'proof.json').read_text())
database=proof['database']
assert database=='acct_tnt_918eb7909be9c169c76e'
config=configparser.ConfigParser()
config['options']={'db_host':os.environ['ODOO_DB_HOST'],'db_port':os.environ.get('ODOO_DB_PORT','5432'),
 'db_user':os.environ['ODOO_DB_USER'],'db_password':os.environ['ODOO_DB_PASSWORD'],
 'db_name':database,'dbfilter':'^'+database+'$','list_db':'False',
 'addons_path':'/frozen-addons,/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons',
 'data_dir':'/maintenance-data','workers':'0','max_cron_threads':'0','http_enable':'False'}
path=Path('/tmp/payroll-orm.conf')
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as stream:config.write(stream)
command=['odoo','-c',str(path),'-d',database,'-u','eisledger_lu_payroll',
 '--stop-after-init','--no-http','--without-demo=all','--test-enable',
 '--test-tags='+proof['test_tags'],'--log-level=test']
with (root/'orm.private.log').open('w') as log:
 result=subprocess.run(command,stdout=log,stderr=log,timeout=1500)
(root/'process-result.json').write_text(json.dumps({'returncode':result.returncode,'database':database,'test_tags':proof['test_tags']}))
raise SystemExit(result.returncode)
'''


def main():
    if os.getenv('EISLEDGER_NOMINATED_ORM_READY') != TENANT:
        raise ValueError('Explicit nominated synthetic native-test gate required')
    os.umask(0o077)
    comparison.idle()
    root = comparison.focused.ROOT
    with sqlite3.connect(f'file:{root}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
        assert db.execute('SELECT odoo_database,simulation_mode,status FROM tenants WHERE id=?',
                          (TENANT,)).fetchone() == (DATABASE, 1, 'ready')
        assert db.execute('SELECT count(*) FROM jobs WHERE tenant_id=?', (TENANT,)).fetchone()[0] == 0
    secret = json.loads((root/'secrets/tenants'/TENANT/'odoo.json').read_text())
    assert (secret['tenant_id'], secret['database']) == (TENANT, DATABASE)
    del secret
    destination = comparison.focused.LIBRARY / ('payroll-pdf-native-' + secrets.token_hex(10))
    destination.mkdir(mode=0o700)
    frozen = destination/'frozen-addons'
    shutil.copytree(comparison.REPO/'odoo_addons', frozen, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    (destination/'run.py').write_text(RUNNER)
    data = destination/'data'; data.mkdir()
    filestore = Path('/root/odoo-docker/odoo-data/filestore')/DATABASE
    if filestore.exists(): shutil.copytree(filestore, data/'filestore'/DATABASE)
    inventory = comparison.inventory()
    protected = [name for name in inventory if name != DATABASE]
    before = comparison.fingerprints(protected)
    client = docker.from_env()
    serving = client.containers.get('odoo-app')
    image = client.images.get('eisledger-odoo-native-pdf:20260917')
    assert serving.image.id == 'sha256:8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7'
    report = {'status': 'running', 'database': DATABASE, 'test_tags': TAG, 'paid_jobs': 0,
              'new_server': False, 'image': image.id, 'base_image': serving.image.id,
              'protected_inventory': inventory, 'protected_ledger_before': before}
    write_json(destination/'proof.json', {'database': DATABASE, 'test_tags': TAG})
    write_json(destination/'report.json', report)
    write_json(destination/'source-manifest.json', {str(p.relative_to(frozen)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in frozen.rglob('*') if p.is_file()})
    for path in (destination, *destination.rglob('*')):
        os.chown(path, 101, 101); path.chmod(0o700 if path.is_dir() else 0o600)
    container = None
    try:
        container = client.containers.run(image.id, entrypoint='/bin/sh', command=['-c',
            'command -v pdftotext >/dev/null && set -a && . /run/secrets/odoo.env && set +a && exec python3 /evidence/run.py'],
            name='eisledger-payroll-pdf-native-' + secrets.token_hex(5), network='odoo-docker_default',
            user='101:101', read_only=True, tmpfs={'/tmp': 'rw,nosuid,size=512m'}, cap_drop=['ALL'],
            security_opt=['no-new-privileges:true'], mem_limit='2g', pids_limit=256, detach=True,
            volumes={'/root/odoo-docker/.env': {'bind': '/run/secrets/odoo.env', 'mode': 'ro'},
                '/root/odoo-docker/odoo-addons': {'bind': '/mnt/extra-addons', 'mode': 'ro'},
                str(frozen): {'bind': '/frozen-addons', 'mode': 'ro'},
                str(data): {'bind': '/maintenance-data', 'mode': 'rw'},
                str(destination): {'bind': '/evidence', 'mode': 'rw'}},
            labels={'com.eisledger.role': 'synthetic-orm-maintenance', 'com.eisledger.tenant': TENANT})
        print(json.dumps({'native_evidence': str(destination), 'container': container.name}), flush=True)
        result = container.wait(timeout=1600)
        (destination/'container.private.log').write_bytes(container.logs())
        log = (destination/'orm.private.log').read_text()
        assert result['StatusCode'] == 0
        assert '0 failed, 0 error(s) of 1 tests' in log and 'skipped' not in log.lower()
        report['status'] = 'passed'
    except BaseException as error:
        report.update(status='failed', error_type=type(error).__name__)
        raise
    finally:
        report['inventory_unchanged'] = comparison.inventory() == inventory
        report['protected_ledger_unchanged'] = comparison.fingerprints(protected) == before
        write_json(destination/'report.json', report)
        if container is not None:
            container.reload()
            if container.status == 'exited': container.remove()
        client.close()
        print(json.dumps({'native_report': str(destination/'report.json'), 'status': report['status'],
                          'protected_ledger_unchanged': report['protected_ledger_unchanged']}), flush=True)
    assert report['inventory_unchanged'] and report['protected_ledger_unchanged']


if __name__ == '__main__':
    main()
