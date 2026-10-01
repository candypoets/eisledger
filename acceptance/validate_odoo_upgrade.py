"""Inside a one-off candidate image: upgrade a disposable copy, never serving HTTP."""
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import psycopg2
from psycopg2 import sql


def connect(database='postgres'):
    return psycopg2.connect(host=os.environ['ODOO_DB_HOST'], port=os.environ.get('ODOO_DB_PORT', '5432'),
                            user=os.environ['ODOO_DB_USER'], password=os.environ['ODOO_DB_PASSWORD'], dbname=database)


def inventory():
    with connect() as db, db.cursor() as cur:
        cur.execute('SELECT datname FROM pg_database ORDER BY datname')
        return [r[0] for r in cur]


def ledger_digest(database):
    with connect(database) as db, db.cursor() as cur:
        cur.execute('SELECT id,name,ref,state,move_type,amount_total,amount_tax FROM account_move ORDER BY id')
        rows = cur.fetchall()
        return {'count': len(rows), 'sha256': hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()}


def main():
    proof = json.loads(Path('/evidence/proof.json').read_text())
    source, candidate = proof['source_database'], proof['candidate_database']
    assert re.fullmatch('acct_tnt_[a-f0-9]{20}', source)
    assert re.fullmatch('eisledger_upgrade_[a-f0-9]{24}', candidate)
    assert proof['source_is_simulation'] is True
    before = inventory(); assert source in before and candidate not in before
    report = {'source_database': source, 'candidate_database': candidate, 'protected_inventory': before,
              'source_ledger_before': ledger_digest(source), 'status': 'running', 'cleanup': 'not_created'}
    env = {**os.environ, 'PGHOST': os.environ['ODOO_DB_HOST'], 'PGPORT': os.environ.get('ODOO_DB_PORT','5432'),
           'PGUSER': os.environ['ODOO_DB_USER'], 'PGPASSWORD': os.environ['ODOO_DB_PASSWORD']}
    created = False
    def run(command, **kwargs):
        with Path('/evidence/private-upgrade.log').open('a') as log:
            subprocess.run(command, env=env, stdout=log, stderr=log, check=True, timeout=1200, **kwargs)
    try:
        run(['pg_dump', '-Fc', '--no-owner', '--no-acl', '-f', '/evidence/source.dump', source])
        db = connect(); db.autocommit = True
        with db.cursor() as cur:
            cur.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template0').format(sql.Identifier(candidate)))
        db.close(); created = True
        # The candidate image's newer pg_restore emits a timeout setting absent
        # on the shared PostgreSQL 15 server. Remove only that session setting;
        # retain strict failure on every schema/data statement.
        run(['pg_restore', '--no-owner', '--no-acl', '-f', '/evidence/restore.sql', '/evidence/source.dump'])
        restore = Path('/evidence/restore.sql')
        restore.write_text(''.join(line for line in restore.read_text().splitlines(keepends=True)
                                  if line.strip() != 'SET transaction_timeout = 0;'))
        run(['psql', '-X', '-v', 'ON_ERROR_STOP=1', '-d', candidate, '-f', str(restore)])
        assert ledger_digest(candidate) == report['source_ledger_before']
        config = configparser.ConfigParser()
        config['options'] = {'db_host': env['PGHOST'], 'db_port': env['PGPORT'], 'db_user': env['PGUSER'],
                             'db_password': env['PGPASSWORD'], 'dbfilter': '^' + candidate + '$',
                             'addons_path': '/opt/eisledger-addons,/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons',
                             'data_dir': '/candidate-data', 'workers': '0', 'max_cron_threads': '0', 'http_enable': 'False'}
        config_path = Path('/tmp/candidate-odoo.conf')
        fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream: config.write(stream)
        modules = 'l10n_lu_ecdf_base,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_authority_evidence,eisledger_lu_payroll,eisledger_agent_access'
        run(['odoo', '-c', str(config_path), '-d', candidate, '-u', modules,
             '--stop-after-init', '--no-http', '--without-demo=all', '--log-level=warn'])
        report['candidate_ledger_after'] = ledger_digest(candidate)
        assert report['candidate_ledger_after'] == report['source_ledger_before'], 'Upgrade changed accounting records'
        script = """import json
import odoo.addons.l10n_lu_ecdf as addon
print('UPGRADE_SOURCE='+str(addon.__file__))
print('UPGRADE_MODULES='+json.dumps(env['ir.module.module'].search_read([('name','in',['l10n_lu_ecdf','l10n_lu_ecdf_annual_accounts'])],['name','installed_version','state'])))
print('UPGRADE_MODEL_NAMES='+json.dumps([name for name in env.registry.models if name.startswith('lu.')]))
models=['lu.vat.declaration','lu.annual.vat.declaration','lu.annual.accounts','ecdf.filing.version']
required={'lu.vat.declaration':['action_compute','action_generate_xml','action_generate_pdf'], 'lu.annual.vat.declaration':['action_compute','action_prepare','action_generate_pdf'], 'lu.annual.accounts':['action_prepare_xml_package']}
for model in models: assert model in env.registry.models, model
for model,methods in required.items():
 for method in methods: assert callable(getattr(env[model],method,None)), model+'.'+method
rows=env['ir.module.module'].search_read([('name','in',['l10n_lu_ecdf','l10n_lu_ecdf_annual_accounts'])],['name','installed_version'])
print('UPGRADE_CAPABILITIES='+json.dumps(rows))
env.cr.rollback()
"""
        run(['odoo', '--addons-path=' + config['options']['addons_path'], 'shell',
             '-c', str(config_path), '-d', candidate, '--no-http', '--log-level=warn'], input=script, text=True)
        lines = Path('/evidence/private-upgrade.log').read_text(errors='replace').splitlines()
        report['capabilities'] = json.loads(next(line.split('=',1)[1] for line in lines if line.startswith('UPGRADE_CAPABILITIES=')))
        report['status'] = 'candidate_upgrade_and_capabilities_passed'
    except Exception as exc:
        report['status'] = 'failed'; report['error_type'] = type(exc).__name__
        raise RuntimeError('Candidate validation failed; inspect private log without publishing secrets') from None
    finally:
        if created:
            current = inventory()
            if candidate not in before and set(current) - set(before) == {candidate} and set(before) <= set(current):
                db = connect(); db.autocommit = True
                with db.cursor() as cur:
                    cur.execute('SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()', (candidate,))
                    cur.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(candidate)))
                db.close(); report['cleanup'] = 'exact_candidate_dropped'
            else:
                report['cleanup'] = 'quarantined_inventory_disagreement'
        report['inventory_after'] = inventory()
        report['protected_inventory_unchanged'] = report['inventory_after'] == before
        report['source_ledger_unchanged'] = ledger_digest(source) == report['source_ledger_before']
        Path('/evidence/report.json').write_text(json.dumps(report, indent=2))
        if not report['protected_inventory_unchanged'] or not report['source_ledger_unchanged']:
            raise RuntimeError('Postcondition failed; inspect redacted report')


if __name__ == '__main__':
    main()
