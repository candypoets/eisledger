"""Manual three-job comparison; same payroll inputs/harness, fresh tenants.

Deployment is paired, model switches happen only while idle. Ordinary invocation
prints a plan and performs no Docker, database, network or paid-agent activity.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess

import focused_regressions as focused
from parallel_stress import now
from year_scenarios.suite import write_json

REPO = Path(__file__).resolve().parents[1]
PROFILES = (('luna-low', 'gpt-5.6-luna', 'low'),
            ('luna-max', 'gpt-5.6-luna', 'max'), ('sol-low', 'gpt-5.6-sol', 'low'))


def command(args):
    process = subprocess.run(args, cwd=REPO, capture_output=True, text=True, timeout=180)
    if process.returncode:
        raise RuntimeError('Comparison control command failed; output suppressed')
    return process.stdout.strip()


def idle():
    for root in ('/srv/eisledger', '/srv/eisledger-test'):
        with sqlite3.connect(f'file:{root}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
            if db.execute("SELECT count(*) FROM jobs WHERE status NOT IN ('succeeded','failed','cancelled')").fetchone()[0]:
                raise RuntimeError('Deployment not idle; no switch or new job permitted')
    if command(['docker', 'ps', '-q', '--filter', 'label=com.eisledger.role=agent-job']):
        raise RuntimeError('Agent container still active; no deployment permitted')


def source_manifest():
    paths = [p for folder in ('src', 'skills', 'agent_context', 'odoo_addons', 'docker', 'scripts', 'acceptance')
             for p in (REPO / folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts
             and '.env' not in p.name and p.suffix != '.pyc']
    paths += list(REPO.glob('Dockerfile*'))
    paths += [REPO / name for name in ('compose.yaml', '.dockerignore', 'pyproject.toml', 'AGENTS.md')]
    return {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def query(database, sql):
    # Secrets stay inside the already-running database service.
    return json.loads(command(['docker', 'exec', 'odoo-db', 'sh', '-c',
        'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -At -c "$2"',
        'sh', database, sql]))


def inventory():
    return query('postgres', 'SELECT json_agg(datname ORDER BY datname) FROM pg_database')


def fingerprints(names):
    result = {}
    for name in names:
        if name in ('template0', 'template1') or not query(name, "SELECT to_json(to_regclass('account_move') IS NOT NULL)"):
            continue
        result[name] = {table: query(name,
            "SELECT json_build_object('count',count(*),'hash',md5(COALESCE(string_agg(row_to_json(t)::text,E'\\n' ORDER BY id),''))) FROM " + table + ' t')
            for table in ('account_move', 'account_move_line')}
    return result


def usage(job):
    result = dict(input_tokens=0, cached_input_tokens=0, output_tokens=0, completed_turns=0)
    path = focused.ROOT / 'jobs' / job / 'codex-events.jsonl'
    if not path.is_file():
        return {'available': False}
    for line in path.read_text().splitlines():
        event = json.loads(line)
        if event.get('type') == 'turn.completed':
            result['completed_turns'] += 1
            for field in ('input_tokens', 'cached_input_tokens', 'output_tokens'):
                result[field] += event.get('usage', {}).get(field, 0)
    return result


def execute():
    if os.getenv('EISLEDGER_RUN_MODEL_COMPARISON') != '1' or os.getenv('EISLEDGER_RUN_HTTP_ACCEPTANCE') != '1':
        raise ValueError('Explicit comparison and HTTP acceptance gates required')
    os.umask(0o077)
    with (focused.LIBRARY / 'focused-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        idle()
        for module in ('eisledger_authority_evidence', 'eisledger_lu_payroll'):
            def manifest(root):
                return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
            if manifest(REPO / 'odoo_addons' / module) != manifest(Path('/root/odoo-docker/odoo-addons') / module):
                raise RuntimeError('Serving payroll/evidence addon differs from source; controlled rollout required first')
        directory = focused.LIBRARY / ('model-comparison-' + secrets.token_hex(12))
        directory.mkdir(mode=0o700)
        frozen = source_manifest()
        write_json(directory / 'source-manifest.json', frozen)
        config_hash = hashlib.sha256((REPO / '.env').read_bytes()).digest()
        profile_code = 'import json; from eisledger.agent_runner import codex_execution_profile; print(json.dumps(codex_execution_profile()))'
        previous = json.loads(command(['docker', 'exec', 'eisledger-orchestrator-test-1', 'python', '-c', profile_code]))
        if previous != ['gpt-5.6-luna', 'low']:
            raise RuntimeError('Expected the existing Luna-low test configuration; refusing to replace another campaign profile')
        # Same source and fixture throughout, not a reused accounting database.
        expected_fixture = focused.fixture('payroll_month', '0' * 24)
        expected_input = {'body_sha256': hashlib.sha256(expected_fixture['body'].encode()).hexdigest(),
            'sources': {n: hashlib.sha256(b).hexdigest() for n, b in expected_fixture['documents'].items()}}
        write_json(directory / 'input-fingerprint.json', expected_input)
        report = {'status': 'preflight', 'started_at': now(), 'job_budget': 3, 'scenario': 'payroll_month',
                  'profiles': {}, 'external_mail_filing_payment': False, 'deletions': [],
                  'resources': 'fresh simulation tenants retained for diagnosis', 'previous_test_profile': previous}
        def save(): write_json(directory / 'report.json', report)
        def progress(status):
            report['status'] = status; save()
            print(json.dumps({'status': status, 'evidence': str(directory)}), flush=True)
        def deploy(label, model, effort):
            idle()
            assert source_manifest() == frozen, 'Frozen comparison source changed'
            env = dict(os.environ, EISLEDGER_TEST_CODEX_MODEL=model,
                       EISLEDGER_TEST_CODEX_REASONING_EFFORT=effort)
            with (directory / (label + '-deploy.private.log')).open('x') as log:
                p = subprocess.run(['sh', 'scripts/deploy.sh'], cwd=REPO, env=env,
                                   stdout=log, stderr=subprocess.STDOUT, timeout=1200)
            if p.returncode: raise RuntimeError('Paired deployment failed; inspect private log')
            assert json.loads(command(['docker', 'exec', 'eisledger-orchestrator-test-1', 'python', '-c', profile_code])) == [model, effort]
            assert json.loads(command(['docker', 'exec', 'eisledger-orchestrator-1', 'python', '-c', profile_code])) == ['gpt-5.6-sol', None]
        restored = False
        try:
            report['protected_inventory'] = inventory()
            report['protected_ledger_before'] = fingerprints(report['protected_inventory'])
            save()
            parity = None
            for label, model, effort in PROFILES:
                progress('deploying-' + label)
                deploy(label, model, effort)
                os.environ.update(EISLEDGER_EXPECT_CODEX_MODEL=model, EISLEDGER_EXPECT_CODEX_REASONING_EFFORT=effort)
                current = focused.preflight()
                if parity is not None: assert current == parity, 'Images changed between comparison jobs'
                parity = current; report['images'] = parity
                progress('running-' + label)
                before = set(focused.LIBRARY.glob('focused-*/report.json'))
                outcome = focused.execute(['payroll_month'], 1, timeout=1800)
                added = set(focused.LIBRARY.glob('focused-*/report.json')) - before
                assert len(added) == 1
                campaign = added.pop().parent
                assert json.loads((campaign / 'payroll_month/input-fingerprint.json').read_text()) == expected_input
                case = outcome['scenarios']['payroll_month']
                report['profiles'][label] = {'model': model, 'effort': effort, 'campaign': str(campaign),
                    'status': outcome['status'], 'case': case, 'boundaries': outcome.get('boundaries'),
                    'active_jobs': outcome.get('active_jobs')}
                if case.get('job_id'):
                    report['profiles'][label]['usage'] = usage(case['job_id'])
                save()
                assert not outcome.get('active_jobs'), 'Active resources retained; do not switch or retry'
                idle()
                assert source_manifest() == frozen
                assert hashlib.sha256((REPO / '.env').read_bytes()).digest() == config_hash
            progress('restoring-luna-low')
            deploy('restore', *previous); restored = True
            after = inventory()
            report['protected_inventory_present'] = set(report['protected_inventory']) <= set(after)
            report['protected_ledger_unchanged'] = fingerprints(report['protected_inventory']) == report['protected_ledger_before']
            report['new_databases'] = sorted(set(after) - set(report['protected_inventory']))
            assert report['new_databases'] == sorted(r['case']['database'] for r in report['profiles'].values())
            assert report['protected_inventory_present'] and report['protected_ledger_unchanged']
            report['status'] = 'finished'
        except Exception as error:
            report.update(failed_phase=report['status'], status='stopped_requires_inspection', error_type=type(error).__name__)
        finally:
            # Never kill/redeploy underneath an uncertain active job. A failed
            # comparison is retained and requires explicit inspection, not replay.
            report.update(test_profile_restored=restored, finished_at=now())
            save()
            print(json.dumps({'status': report['status'], 'evidence': str(directory / 'report.json'),
                              'profiles_completed': list(report['profiles'])}), flush=True)
        return report


def execute_parallel():
    """Three profiles, one preflight, one fixed deployment; no environment races."""
    if os.getenv('EISLEDGER_RUN_MODEL_COMPARISON') != '1' or os.getenv('EISLEDGER_RUN_HTTP_ACCEPTANCE') != '1':
        raise ValueError('Explicit comparison and HTTP acceptance gates required')
    os.umask(0o077)
    with (focused.LIBRARY / 'focused-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        idle()
        for module in ('eisledger_authority_evidence', 'eisledger_lu_payroll'):
            def manifest(root):
                return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
            assert manifest(REPO/'odoo_addons'/module) == manifest(Path('/root/odoo-docker/odoo-addons')/module)
        registry = command(['docker', 'exec', 'eisledger-orchestrator-test-1', 'python', '-c',
            'import os; print(os.getenv("EISLEDGER_ACCEPTANCE_PROFILE_ROOT", ""))'])
        assert registry == '/data/control/acceptance-profiles'
        directory = focused.LIBRARY / ('model-comparison-' + secrets.token_hex(12))
        directory.mkdir(mode=0o700)
        frozen = source_manifest(); write_json(directory/'source-manifest.json', frozen)
        config_hash = hashlib.sha256((REPO/'.env').read_bytes()).digest()
        report = {'status': 'preflight', 'started_at': now(), 'mode': 'parallel', 'job_budget': 3,
                  'profiles': {}, 'external_mail_filing_payment': False, 'deletions': [],
                  'resources': 'fresh simulation tenants and operator selections retained for diagnosis'}
        def save(): write_json(directory/'report.json', report)
        before_campaigns = set(focused.LIBRARY.glob('focused-*/report.json'))
        report['protected_inventory'] = inventory()
        report['protected_ledger_before'] = fingerprints(report['protected_inventory'])
        save()
        print(json.dumps({'status': 'launching_three_parallel_profiles', 'evidence': str(directory)}), flush=True)
        try:
            profiles = {label: (model, effort) for label, model, effort in PROFILES}
            # Runtime's 1800-second budget plus a bounded finalization margin.
            outcome = focused.execute(list(profiles), 3, timeout=1980, comparison_profiles=profiles)
            added = set(focused.LIBRARY.glob('focused-*/report.json')) - before_campaigns
            assert len(added) == 1
            campaign = added.pop().parent
            report['campaign'] = str(campaign)
            fixture_hashes = []
            for label, model, effort in PROFILES:
                case = outcome['scenarios'][label]
                report['profiles'][label] = {'model': model, 'effort': effort, 'case': case,
                    'usage': usage(case['job_id']) if case.get('job_id') else {'available': False}}
                fixture_hashes.append(json.loads((campaign/label/'input-fingerprint.json').read_text()))
            report['identical_inputs'] = all(item == fixture_hashes[0] for item in fixture_hashes)
            report['boundaries'] = outcome.get('boundaries')
            report['active_jobs'] = outcome.get('active_jobs')
            report['source_unchanged'] = source_manifest() == frozen
            report['config_unchanged'] = hashlib.sha256((REPO/'.env').read_bytes()).digest() == config_hash
            after = inventory()
            report['protected_inventory_present'] = set(report['protected_inventory']) <= set(after)
            report['protected_ledger_unchanged'] = fingerprints(report['protected_inventory']) == report['protected_ledger_before']
            report['new_databases'] = sorted(set(after) - set(report['protected_inventory']))
            expected = sorted(row['case']['database'] for row in report['profiles'].values())
            assert report['new_databases'] == expected
            assert report['identical_inputs'] and report['source_unchanged'] and report['config_unchanged']
            assert report['protected_inventory_present'] and report['protected_ledger_unchanged']
            assert not report['active_jobs']
            report['status'] = 'finished'
            report['accounting_status'] = outcome['status']
        except Exception as error:
            report.update(status='stopped_requires_inspection', error_type=type(error).__name__)
        finally:
            report['finished_at'] = now(); save()
            print(json.dumps({'status': report['status'], 'evidence': str(directory/'report.json')}), flush=True)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--parallel', action='store_true', help='Three concurrent profiles on the existing HTTP-test orchestrator')
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({'profiles': PROFILES, 'scenario': 'payroll_month', 'jobs': 3, 'executed': False}))
        return
    result = execute_parallel() if args.parallel else execute()
    if result['status'] != 'finished': raise SystemExit(1)


if __name__ == '__main__': main()
