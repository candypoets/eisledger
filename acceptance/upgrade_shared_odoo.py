"""One-off non-serving maintenance worker; exact targets supplied by host proof."""
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from validate_odoo_upgrade import connect, inventory


def fingerprint(database):
    fields = {
        'account_move': 'id,name,ref,date,state,move_type,company_id,currency_id,amount_total,amount_tax',
        'account_move_line': 'id,move_id,account_id,partner_id,date,company_id,currency_id,debit,credit,balance,amount_currency,tax_line_id',
    }
    result = {}
    with connect(database) as db, db.cursor() as cur:
        for table, columns in fields.items():
            cur.execute('SELECT to_regclass(%s)', (table,))
            if cur.fetchone()[0] is None:
                result[table] = {'absent': True}; continue
            cur.execute(f'SELECT {columns} FROM {table} ORDER BY id')
            count = 0; digest = hashlib.sha256()
            while True:
                rows = cur.fetchmany(1000)
                if not rows: break
                for row in rows:
                    digest.update(json.dumps(row, default=str, separators=(',', ':')).encode() + b'\n')
                    count += 1
            result[table] = {'count': count, 'sha256': digest.hexdigest()}
    return result


def main():
    root = Path('/maintenance')
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['approval'] == 'upgrade_existing_test_phase_client_databases'
    assert sorted(inventory()) == sorted(proof['inventory'])
    targets = proof['targets']
    assert targets and len({t['database'] for t in targets}) == len(targets)
    report = {'status': 'running', 'databases': []}
    def save(): (root / 'report.json').write_text(json.dumps(report, indent=2))
    save()
    try:
        for target in targets:
            database = target['database']; modules = target['modules']
            assert database in proof['inventory'] and re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,62}', database)
            assert database not in ('postgres', 'template0', 'template1')
            assert modules and all(re.fullmatch('[a-z][a-z0-9_]+', m) for m in modules)
            assert all((Path('/opt/eisledger-addons') / m / '__manifest__.py').is_file() for m in modules)
            with connect(database) as db, db.cursor() as cur:
                cur.execute("SELECT name FROM ir_module_module WHERE state='installed' AND name=ANY(%s)", (modules,))
                assert sorted(r[0] for r in cur) == sorted(modules)
            row = {'database': database, 'modules': modules, 'before': fingerprint(database), 'status': 'upgrading'}
            report['databases'].append(row); save()
            config = configparser.ConfigParser(interpolation=None)
            config['options'] = {'db_host': os.environ['ODOO_DB_HOST'], 'db_port': os.environ.get('ODOO_DB_PORT','5432'),
                                 'db_user': os.environ['ODOO_DB_USER'], 'db_password': os.environ['ODOO_DB_PASSWORD'],
                                 'dbfilter': '^' + database + '$', 'workers': '0', 'max_cron_threads': '0',
                                 'http_enable': 'False', 'data_dir': '/var/lib/odoo',
                                 'addons_path': '/opt/eisledger-addons,/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons'}
            path = Path('/tmp') / (database + '.conf')
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'w') as stream: config.write(stream)
            log_path = root / (database + '.private.log')
            with log_path.open('w') as log:
                subprocess.run(['odoo', '-c', str(path), '-d', database, '-u', ','.join(modules),
                                '--stop-after-init', '--no-http', '--without-demo=all', '--log-level=warn'],
                               stdout=log, stderr=log, check=True, timeout=1200)
                checks = """import json
names=['l10n_lu_ecdf','l10n_lu_ecdf_annual_accounts']
installed=env['ir.module.module'].search([('name','in',names),('state','=','installed')])
if 'l10n_lu_ecdf' in installed.mapped('name'):
 assert 'lu.annual.vat.declaration' in env.registry.models
 assert callable(getattr(env['lu.annual.vat.declaration'],'action_prepare',None))
if 'l10n_lu_ecdf_annual_accounts' in installed.mapped('name'):
 assert callable(getattr(env['lu.annual.accounts'],'action_prepare_xml_package',None))
print('VERIFIED_MODULES='+json.dumps(installed.read(['name','installed_version'])))
env.cr.rollback()
"""
                subprocess.run(['odoo', '--addons-path=' + config['options']['addons_path'], 'shell', '-c', str(path),
                                '-d', database, '--no-http', '--log-level=warn'], input=checks, text=True,
                               stdout=log, stderr=log, check=True, timeout=120)
            lines = log_path.read_text(errors='replace').splitlines()
            row['versions'] = json.loads(next(s.split('=',1)[1] for s in lines if s.startswith('VERIFIED_MODULES=')))
            row['after'] = fingerprint(database)
            assert row['after'] == row['before'], 'Accounting fingerprint changed'
            row['status'] = 'passed'; save()
            print('Upgraded ' + database, flush=True)
        assert sorted(inventory()) == sorted(proof['inventory'])
        report['status'] = 'passed'; report['inventory_unchanged'] = True
    except Exception as exc:
        report['status'] = 'failed'; report['error_type'] = type(exc).__name__
        raise RuntimeError('Shared upgrade stopped; services must remain paused until reviewed') from None
    finally:
        save()


if __name__ == '__main__': main()
