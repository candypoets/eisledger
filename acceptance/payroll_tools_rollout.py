"""Opt-in compatible payroll view/docs rollout plus mandatory paired images."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess

import model_comparison as comparison
from year_scenarios.suite import write_json


def manifest(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}


def execute(native):
    if os.getenv('EISLEDGER_RUN_COMPARISON_ROLLOUT') != '1':
        raise ValueError('Explicit controlled rollout gate required')
    os.umask(0o077)
    native = native.resolve()
    assert native.parent == comparison.focused.LIBRARY.resolve() and native.name.startswith('payroll-pdf-native-')
    proof = json.loads((native/'report.json').read_text())
    assert proof['status'] == 'passed' and proof['inventory_unchanged'] and proof['protected_ledger_unchanged']
    module = 'eisledger_lu_payroll'
    repo = comparison.REPO/'odoo_addons'/module
    live = Path('/root/odoo-docker/odoo-addons')/module
    assert manifest(repo) == manifest(native/'frozen-addons'/module)
    old, new = manifest(live), manifest(repo)
    changes = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    assert changes <= {'__manifest__.py', 'knowledge/payroll-documents.md',
                       'report/payslip_report.xml', 'tests/test_payroll_case.py'}
    with (comparison.focused.LIBRARY/'focused-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        comparison.idle()
        run = secrets.token_hex(10)
        destination = comparison.focused.LIBRARY/('payroll-tools-rollout-'+run)
        destination.mkdir(mode=0o700)
        backup = Path('/root/odoo-docker/backups')/('payroll-tools-'+run)
        backup.mkdir(mode=0o700)
        stage = live.parent/('.payroll-tools-'+run)
        shutil.copytree(repo, stage, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for path in (stage, *stage.rglob('*')):
            assert not path.is_symlink()
            path.chmod(0o755 if path.is_dir() else 0o644)
        assert manifest(stage) == new
        frozen = comparison.source_manifest(); write_json(destination/'source-manifest.json', frozen)
        report = {'status': 'preflight', 'native_evidence': str(native), 'backup': str(backup),
                  'paid_jobs': 0, 'existing_client_databases_upgraded': False,
                  'new_odoo_server': False, 'changed_addon_files': sorted(changes)}
        def progress(status):
            report['status'] = status; write_json(destination/'report.json', report)
            print(json.dumps({'status': status, 'rollout_evidence': str(destination)}), flush=True)
        identity = comparison.command(['docker','inspect','--format','{{.Id}} {{.Image}}','odoo-app'])
        try:
            progress('pausing_idle_services')
            comparison.command(['docker','compose','stop','orchestrator','orchestrator-test'])
            comparison.idle()
            comparison.command(['docker','stop','odoo-app'])
            report['protected_inventory'] = comparison.inventory()
            report['ledger_before'] = comparison.fingerprints(report['protected_inventory'])
            progress('installing_compatible_report_and_guidance')
            live.rename(backup/module); stage.rename(live)
            assert manifest(live) == new
            comparison.command(['docker','start','odoo-app'])
            assert comparison.command(['docker','inspect','--format','{{.Id}} {{.Image}}','odoo-app']) == identity
            progress('paired_deployment')
            env = dict(os.environ, EISLEDGER_TEST_CODEX_MODEL='gpt-5.6-luna',
                       EISLEDGER_TEST_CODEX_REASONING_EFFORT='low')
            with (destination/'deploy.private.log').open('x') as log:
                result = subprocess.run(['sh','scripts/deploy.sh'], cwd=comparison.REPO, env=env,
                                        stdout=log, stderr=subprocess.STDOUT, timeout=1200)
            assert result.returncode == 0
            assert comparison.source_manifest() == frozen
            report['inventory_unchanged'] = comparison.inventory() == report['protected_inventory']
            report['protected_ledger_unchanged'] = comparison.fingerprints(report['protected_inventory']) == report['ledger_before']
            assert report['inventory_unchanged'] and report['protected_ledger_unchanged']
            comparison.idle()
            progress('passed')
        except BaseException as error:
            report['failed_phase'] = report['status']; report['error_type'] = type(error).__name__
            progress('stopped_requires_inspection')
            raise RuntimeError('Rollout stopped; inspect retained private evidence; no paid job launched') from None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-evidence', type=Path, required=True)
    execute(parser.parse_args().native_evidence)
