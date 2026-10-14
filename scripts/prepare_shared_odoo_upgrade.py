"""Explicit maintenance preparation: build, pause, verified backups, exact-target proof.

No database is upgraded by this phase. It leaves services paused on success.
EISLEDGER_UPGRADE_SHARED_ODOO=1 .venv/bin/python scripts/prepare_shared_odoo_upgrade.py
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess

REPO = Path(__file__).resolve().parents[1]
ODOO = Path('/root/odoo-docker')
CANDIDATE = 'sha256:bdce2f8642d2a6d1cd58ac9f6d6feb746e6ec6c711ab508df0d1ec84330a3af7'


def run(args, **kwargs):
    return subprocess.run(args, check=True, timeout=900, **kwargs)


def query(database, sql):
    p = run(['docker','exec','odoo-db','sh','-c',
             'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -At -c "$2"', 'sh', database, sql],
            capture_output=True, text=True)
    return json.loads(p.stdout)


def idle():
    for root in ('/srv/eisledger','/srv/eisledger-test'):
        with sqlite3.connect(f'file:{root}/control/eisledger.sqlite3?mode=ro',uri=True) as db:
            assert db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] == 0


def main():
    if os.environ.get('EISLEDGER_UPGRADE_SHARED_ODOO') != '1':
        raise SystemExit('Requires EISLEDGER_UPGRADE_SHARED_ODOO=1')
    idle(); token = secrets.token_hex(12)
    root = ODOO / 'backups' / ('shared-upgrade-' + token); root.mkdir(mode=0o700)
    image = 'eisledger-odoo-serving:upgrade-' + token
    with (root/'build.private.log').open('w') as log:
        run(['docker','build','-f','Dockerfile.odoo','--target','odoo','-t',image,'.'],cwd=REPO,stdout=log,stderr=log)
    export = 'eisledger-addon-export-' + token
    run(['docker','create','--name',export,'--entrypoint','true',CANDIDATE],capture_output=True)
    try:
        addons = root/'candidate-addons'; addons.mkdir()
        run(['docker','cp',export+':/opt/eisledger-addons/.',str(addons)],capture_output=True)
    finally:
        run(['docker','rm','-v',export],capture_output=True)
    versions = {p.parent.name:ast.literal_eval(p.read_text())['version'] for p in addons.glob('*/__manifest__.py')}
    for name, version in versions.items():
        local=REPO/'odoo_addons'/name/'__manifest__.py'
        assert ast.literal_eval(local.read_text())['version']==version, 'Candidate manifest drift'
    inventory = query('postgres', "SELECT json_agg(datname ORDER BY datname) FROM pg_database")
    targets=[]
    for database in inventory:
        if database in ('postgres','template0','template1'): continue
        if not query(database, "SELECT to_json(to_regclass('ir_module_module') IS NOT NULL)"):
            continue
        installed=query(database,"SELECT COALESCE(json_agg(name ORDER BY name),'[]') FROM ir_module_module WHERE state='installed'")
        modules=sorted(set(installed)&set(versions))
        if modules: targets.append({'database':database,'modules':modules})
    assert targets
    proof={'approval':'upgrade_existing_test_phase_client_databases','inventory':inventory,'targets':targets,
           'versions':versions,'candidate_image':CANDIDATE,'serving_image':image,'backups':{}}
    (root/'old-odoo-image.txt').write_text(run(['docker','inspect','odoo-app','--format','{{.Image}}'],capture_output=True,text=True).stdout)
    shutil.copy2(ODOO/'docker-compose.yml',root/'docker-compose.before.yml')
    paused=False; stopped=False
    try:
        idle()
        run(['docker','compose','stop','orchestrator','orchestrator-test'],cwd=REPO,capture_output=True)
        paused=True; idle()
        run(['docker','compose','stop','odoo'],cwd=ODOO,capture_output=True); stopped=True
        assert inventory==query('postgres',"SELECT json_agg(datname ORDER BY datname) FROM pg_database")
        for label, original in [('serving-addons', ODOO/'odoo-addons'),('odoo-data',ODOO/'odoo-data'),('config',ODOO/'config')]:
            shutil.copytree(original,root/label,symlinks=True)
        for label, original in [('production','/srv/eisledger/control/eisledger.sqlite3'),('http-test','/srv/eisledger-test/control/eisledger.sqlite3')]:
            with sqlite3.connect(f'file:{original}?mode=ro',uri=True) as source, sqlite3.connect(root/(label+'.sqlite3')) as backup:
                source.backup(backup)
        with (root/'roles.sql').open('wb') as out:
            run(['docker','exec','odoo-db','sh','-c','exec pg_dumpall -U "$POSTGRES_USER" --globals-only'],stdout=out,stderr=subprocess.PIPE)
        for target in targets:
            database=target['database']; dump=root/(database+'.dump')
            with dump.open('wb') as out:
                run(['docker','exec','odoo-db','sh','-c','exec pg_dump -U "$POSTGRES_USER" -Fc --no-owner "$1"','sh',database],stdout=out,stderr=subprocess.PIPE)
            with dump.open('rb') as inp:
                run(['docker','exec','-i','odoo-db','pg_restore','--file=/dev/null'],stdin=inp,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            proof['backups'][database]={'size':dump.stat().st_size,'sha256':hashlib.sha256(dump.read_bytes()).hexdigest()}
        maintenance=root/'maintenance'; maintenance.mkdir(mode=0o700)
        (maintenance/'proof.json').write_text(json.dumps(proof,indent=2))
        os.chown(maintenance,101,101);os.chown(maintenance/'proof.json',101,101)
        (maintenance/'proof.json').chmod(0o600)
        (root/'prepared.json').write_text(json.dumps({'phase':'backed_up_services_paused','proof':proof},indent=2))
        print(json.dumps({'backup_root':str(root),'database_count':len(targets),'serving_image':image,'phase':'backed_up_services_paused'}),flush=True)
    except Exception:
        if stopped: run(['docker','compose','start','odoo'],cwd=ODOO,capture_output=True)
        if paused: run(['docker','compose','start','orchestrator','orchestrator-test'],cwd=REPO,capture_output=True)
        raise


if __name__=='__main__': main()
