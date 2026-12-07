"""One bench per prd story (map page "Testing the prd").

    sudo .venv/bin/python acceptance/prd_bench.py build
    sudo .venv/bin/python acceptance/prd_bench.py reference pack:payroll [--mails 1-8]
    sudo .venv/bin/python acceptance/prd_bench.py bench post pack:payroll 2
    sudo .venv/bin/python acceptance/prd_bench.py bench-all pack:payroll [--mails 1-2] [--stories post,payroll]
    sudo .venv/bin/python acceptance/prd_bench.py report
    sudo .venv/bin/python acceptance/prd_bench.py down pack:payroll

reference  plays a company's stored mails through the whole pipeline on a
           disposable Odoo, one story at a time (run.json "stop_after"), and
           freezes the job folder and the database after every story.
bench      takes the folder frozen before one story (and the database frozen
           before it, for the stories that use Odoo), runs only that story, and
           compares its output with the folder frozen after it.

Real Codex sessions (the login folder of EISLEDGER_BENCH_AUTH) and a private
PostgreSQL + Odoo per company, built from this checkout's images. The login
folder is mounted, never copied. Never a client
database: every tenant here is created by the bootstrap from a fictional pack.
State lives outside the repository (EISLEDGER_BENCH_ROOT). Needs root, as
scripts/pipeline_live_check.sh does, for production file ownership.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'src'))

ROOT = Path(os.environ.get('EISLEDGER_BENCH_ROOT', '/srv/eisledger-test-library/prd-bench'))
PACK = Path(os.environ.get('EISLEDGER_BENCH_PACK',
                           '/srv/eisledger-test-library/accounting/full-year-20260915-complete'))
AUTH = Path(os.environ.get('EISLEDGER_BENCH_AUTH', '/srv/eisledger-test/codex/auth.json'))
PREFIX = 'eisledger-prd-bench'
ODOO_IMAGE = f'{PREFIX}-odoo:local'
BOOTSTRAP_IMAGE = f'{PREFIX}-odoo-bootstrap:local'
AGENT_IMAGE = f'{PREFIX}-agent:local'
RUNNER_UID, VAULT_GID, ODOO_UID = 10001, 10002, 101
SESSION_SECONDS = int(os.environ.get('EISLEDGER_AGENT_TIMEOUT_SECONDS', '1800'))

STORIES = ('company', 'documents', 'post', 'payroll', 'reconcile', 'close', 'reply')
START = 'start'                       # the boundary before company
# The database a story starts from is the one frozen after this boundary.
DATABASE_BEFORE = {'company': START, 'post': 'documents', 'payroll': 'post',
                   'reconcile': 'payroll', 'close': 'reconcile'}
FROZEN_DATABASES = (START, 'documents', 'post', 'payroll', 'reconcile')


def log(*words: Any) -> None:
    print(datetime.now().strftime('%H:%M:%S'), *words, flush=True)


def slug(case: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', case.lower()).strip('-')


def save(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False, default=str) + '\n', encoding='utf-8')


def load(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def copy_tree(source: Path, target: Path) -> None:
    """A copy that keeps owners and modes (the runner and session uids matter)."""
    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['cp', '-a', str(source), str(target)], check=True)


# ------------------------------------------------------------------ the stored mails

def case_mails(case: str) -> tuple[str, list[dict[str, Any]]]:
    """(legal name, mails) of a stored company; each mail: key, subject, text, files [(name, bytes)]."""
    kind, _, name = case.partition(':')
    if kind == 'pack':
        manifest = json.loads((PACK / name / 'manifest.json').read_text())
        mails = []
        for index, stage in enumerate(manifest['stages'], 1):
            files = []
            for filename in stage['files']:
                content = (PACK / name / 'documents' / filename).read_bytes()
                if hashlib.sha256(content).hexdigest() != manifest['files'][filename]['sha256']:
                    raise ValueError(f'{case}: {filename} does not match the frozen pack')
                files.append((filename, content))
            mails.append({'key': stage['key'], 'subject': f'2025 records · {stage["key"].replace("_", " ")}',
                          'text': stage['text'], 'files': files})
            for reply in CLIENT_REPLIES.get(case, {}).get(stage['key'], []):
                mails.append({**reply, 'files': []})
        return str(manifest['company']), mails
    if kind == 'journey':
        import base64
        sys.path.insert(0, str(REPO / 'acceptance'))
        from goal_workload_fixtures import LEGAL_NAMES, load_workload
        fixture = load_workload(name)
        mails = [{'key': mail['source_job'], 'subject': mail['subject'], 'text': mail['text'],
                  'files': [(a['filename'], base64.b64decode(a['content_base64'])) for a in mail['attachments']]}
                 for mail in fixture['mails']]
        return LEGAL_NAMES.get(name) or name, mails
    if case == 'synthetic:live':   # the one-mail scenario of scripts/pipeline_live_check.py
        sys.path.insert(0, str(REPO / 'scripts'))
        import pipeline_live_check as live
        return live.COMPANY['name'], [{'key': 'october', 'subject': 'October bookkeeping', 'text': live.mail_body(),
                                       'files': [('papeterie-invoice-SYN-2026-0042.pdf', live.invoice_pdf()),
                                                 ('bank-statement-2026-10.pdf', live.statement_pdf())]}]
    raise SystemExit(f'unknown case {case!r}: use pack:<scenario>, journey:<name> or synthetic:live')


# Faked client answers, added to the frozen packs (which stay untouched): the mail the
# client sends after Eisledger's reply asked for company facts. Values match the pack's
# own company.pdf where it has them; the manager and size are fictional, like the pack.
CLIENT_REPLIES: dict[str, dict[str, list[dict[str, str]]]] = {
    'pack:payroll': {'quarter_1': [{
        'key': 'reply_company_facts', 'subject': 'Re: 2025 records · quarter 1',
        'text': 'Hello,\n\nHere are the company details you asked for:\n'
                '- RCS number: B990003\n- VAT number: LU10000053\n'
                '- VAT returns: quarterly\n- Financial year: 1 January to 31 December\n'
                '- Manager: Claire Aulne (gérante)\n- Company size: small\n\n'
                'Best regards,\nClaire Aulne\nStudio Aulne S.à r.l.'}]},
}


def content_type(filename: str) -> str:
    return {'.pdf': 'application/pdf', '.csv': 'text/csv', '.png': 'image/png',
            '.jpg': 'image/jpeg', '.txt': 'text/plain'}.get(Path(filename).suffix.lower(), 'application/octet-stream')


# ------------------------------------------------------------------ one company: its Odoo and its folder

class Case:
    def __init__(self, case: str):
        self.case = case
        self.slug = slug(case)
        self.dir = ROOT / 'cases' / self.slug
        self.data = self.dir / 'data'
        self.name = f'{PREFIX}-{self.slug}'
        self.network, self.egress = f'{self.name}-net', f'{self.name}-egress'
        self.postgres, self.odoo, self.volume = f'{self.name}-db', f'{self.name}-odoo', f'{self.name}-filestore'
        self.state = load(self.dir / 'case.json', {})

    # ----- docker
    @property
    def docker(self):
        import docker
        if not hasattr(self, '_docker'):
            self._docker = docker.from_env(timeout=600)
        return self._docker

    def _network(self, name: str, internal: bool) -> None:
        import docker
        if self.docker.networks.list(names=[name]):
            return
        used = [ipaddress.ip_network(config['Subnet']) for net in self.docker.networks.list()
                for config in (net.attrs.get('IPAM', {}).get('Config') or []) if config.get('Subnet')]
        for subnet in ipaddress.ip_network('10.249.0.0/16').subnets(new_prefix=28):
            if any(subnet.overlaps(other) for other in used if other.version == 4):
                continue
            try:
                ipam = docker.types.IPAMConfig(pool_configs=[docker.types.IPAMPool(subnet=str(subnet))])
                self.docker.networks.create(name, internal=internal, ipam=ipam, labels={PREFIX: self.slug})
                return
            except docker.errors.APIError:
                continue
        raise RuntimeError(f'no free subnet for {name}')

    def container(self, name: str):
        import docker
        try:
            return self.docker.containers.get(name)
        except docker.errors.NotFound:
            return None

    def psql(self, sql: str, database: str = 'postgres') -> str:
        code, output = self.container(self.postgres).exec_run(
            ['psql', '-U', 'odoo', '-d', database, '-v', 'ON_ERROR_STOP=1', '-At', '-c', sql])
        text = output.decode('utf-8', 'replace')
        if code:
            raise RuntimeError(f'psql failed: {sql[:120]} → {text[-400:]}')
        return text.strip()

    def up(self) -> None:
        """Network, PostgreSQL, and the tenant database made by the real bootstrap (once)."""
        self._network(self.network, internal=True)
        self._network(self.egress, internal=False)
        if not self.state.get('tenant_id'):
            self._new_tenant()
        if self.container(self.postgres) is None:
            self.docker.volumes.create(self.volume, labels={PREFIX: self.slug})
            self.docker.containers.run(
                'postgres:15-alpine', name=self.postgres, network=self.network, detach=True,
                environment={'POSTGRES_USER': 'odoo', 'POSTGRES_PASSWORD': self.state['pg_password'],
                             'POSTGRES_DB': 'postgres'}, labels={PREFIX: self.slug})
        elif self.container(self.postgres).status != 'running':
            self.container(self.postgres).start()
        for _ in range(60):
            if self.container(self.postgres).exec_run(['pg_isready', '-U', 'odoo', '-d', 'postgres']).exit_code == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError('PostgreSQL did not start')
        time.sleep(2)
        if not self.state.get('bootstrapped'):
            started = time.monotonic()
            log(self.case, 'bootstrap', self.state['database'])
            secret = self.data / 'secrets' / 'tenants' / self.state['tenant_id']
            output = self.docker.containers.run(
                BOOTSTRAP_IMAGE, ['create', self.state['database']], name=f'{self.name}-bootstrap',
                network=self.network, remove=True, stdout=True, stderr=True,
                volumes={str(self.dir / 'odoo.env'): {'bind': '/run/secrets/odoo.env', 'mode': 'ro'},
                         self.volume: {'bind': '/var/lib/odoo', 'mode': 'rw'},
                         str(secret / 'bootstrap.json'): {'bind': '/run/secrets/tenant.json', 'mode': 'ro'}},
                environment={'EISLEDGER_TENANT_CONFIG': '/run/secrets/tenant.json'})
            (self.dir / 'bootstrap.log').write_bytes(output)
            self.state.update(bootstrapped=True, bootstrap_seconds=round(time.monotonic() - started))
            save(self.dir / 'case.json', self.state)
        self.serve()

    def _new_tenant(self) -> None:
        from eisledger.workspace import WorkspaceManager
        legal_name, _ = case_mails(self.case)
        tenant_id = 'tnt_' + secrets.token_hex(10)
        database = f'acct_{tenant_id}'
        email = f'client@{self.slug}.invalid'
        folder = self.data / 'secrets' / 'tenants' / tenant_id
        folder.mkdir(parents=True, exist_ok=True)
        values = {   # as OdooProvisioner._provision_live writes them
            'version': 1, 'tenant_id': tenant_id, 'url': 'http://odoo:8069', 'database': database,
            'username': f'agent+{tenant_id}@eisledger.internal', 'password': secrets.token_urlsafe(36),
            'admin_username': f'admin+{tenant_id}@eisledger.internal', 'admin_password': secrets.token_urlsafe(42),
            'company': {'name': legal_name, 'email': email}}
        service = {key: values[key] for key in ('version', 'tenant_id', 'url', 'database', 'username', 'password')}
        save(folder / 'odoo.json', service)
        save(folder / 'bootstrap.json', values)
        os.chmod(folder, 0o711)
        for name, uid in (('odoo.json', RUNNER_UID), ('bootstrap.json', ODOO_UID)):
            os.chown(folder / name, uid, uid)
            os.chmod(folder / name, 0o400)
        tenant = {'id': tenant_id, 'email': email, 'legal_name': legal_name,
                  'created_at': datetime.now(timezone.utc).isoformat()}
        WorkspaceManager(self.data, self.data, RUNNER_UID, RUNNER_UID, VAULT_GID).create(tenant)
        password = secrets.token_hex(24)
        (self.dir / 'odoo.env').write_text(
            f'ODOO_DB_HOST={self.postgres}\nODOO_DB_PORT=5432\nODOO_DB_USER=odoo\n'
            f'ODOO_DB_PASSWORD={password}\nPOSTGRES_DB=postgres\n')
        os.chmod(self.dir / 'odoo.env', 0o644)
        self.state = {'case': self.case, 'tenant': tenant, 'tenant_id': tenant_id, 'database': database,
                      'pg_password': password, 'mails': {}, 'next_message': 1}
        save(self.dir / 'case.json', self.state)
        os.chmod(self.dir / 'case.json', 0o600)

    def serve(self, restart: bool = False) -> None:
        """The Odoo server with the production database filter (compose.yaml)."""
        existing = self.container(self.odoo)
        if existing is not None and (restart or existing.status != 'running'):
            existing.remove(force=True)
            existing = None
        if existing is None:
            self.docker.containers.run(
                ODOO_IMAGE, ['-ec',
                             'export HOST="$ODOO_DB_HOST" USER="$ODOO_DB_USER" PASSWORD="$ODOO_DB_PASSWORD"; '
                             'exec /entrypoint.sh odoo --addons-path=/opt/eisledger-addons,/usr/lib/python3/dist-packages/odoo/addons '
                             '--data-dir=/var/lib/odoo --no-database-list --max-cron-threads=0 '
                             '"--db-filter=^acct_tnt_[a-f0-9]{20}$"'],
                entrypoint='/bin/sh', name=self.odoo, detach=True, labels={PREFIX: self.slug},
                environment=dict(line.split('=', 1) for line in (self.dir / 'odoo.env').read_text().split()),
                volumes={self.volume: {'bind': '/var/lib/odoo', 'mode': 'rw'}},
                network=self.network, networking_config=None)
            self.docker.networks.get(self.network).disconnect(self.odoo)
            self.docker.networks.get(self.network).connect(self.odoo, aliases=['odoo'])
        probe = ('import urllib.request as u; u.urlopen(u.Request("http://localhost:8069/web/webclient/version_info", '
                 'data=b"{}", headers={"Content-Type": "application/json"}), timeout=3)')
        for _ in range(90):
            if self.container(self.odoo).exec_run(['python3', '-c', probe]).exit_code == 0:
                return
            time.sleep(2)
        raise RuntimeError('Odoo did not start')

    def down(self) -> None:
        for name in (self.odoo, self.postgres):
            if self.container(name) is not None:
                self.container(name).remove(force=True)
        for network in (self.network, self.egress):
            for item in self.docker.networks.list(names=[network]):
                item.remove()

    # ----- frozen databases: a PostgreSQL template plus the filestore folder
    def template(self, mail: int, boundary: str) -> str:
        return f'tpl_{self.state["tenant_id"][4:12]}_m{mail:02}_{boundary}'

    def _disconnect(self, database: str) -> None:
        self.psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                  f"WHERE datname = '{database}' AND pid <> pg_backend_pid()")

    def _filestore(self, command: str) -> None:
        code, output = self.container(self.odoo).exec_run(['sh', '-ec', command], user='0')
        if code:
            raise RuntimeError(f'filestore: {output.decode("utf-8", "replace")[-300:]}')

    def freeze_database(self, mail: int, boundary: str) -> dict[str, Any]:
        live, frozen = self.state['database'], self.template(mail, boundary)
        started = time.monotonic()
        self.psql(f'DROP DATABASE IF EXISTS "{frozen}"')
        for attempt in range(5):
            self._disconnect(live)
            try:
                self.psql(f'CREATE DATABASE "{frozen}" TEMPLATE "{live}"')
                break
            except RuntimeError:
                if attempt == 4:
                    raise
                time.sleep(1)
        self._filestore(f'cd /var/lib/odoo/filestore 2>/dev/null || exit 0; rm -rf {frozen}; '
                        f'if [ -d {live} ]; then cp -a {live} {frozen}; fi')
        size = int(self.psql(f"SELECT pg_database_size('{frozen}')"))
        return {'template': frozen, 'bytes': size, 'seconds': round(time.monotonic() - started, 1)}

    def restore_database(self, mail: int, boundary: str) -> float:
        """The live database becomes a clone of the frozen one. It keeps the tenant's
        own name: the tenant id, the agent user and the secret are bound to it."""
        live, frozen = self.state['database'], self.template(mail, boundary)
        started = time.monotonic()
        if self.psql(f"SELECT 1 FROM pg_database WHERE datname = '{frozen}'") != '1':
            raise RuntimeError(f'no frozen database {frozen}')
        self.container(self.odoo).stop(timeout=10)
        self._disconnect(live)
        self.psql(f'DROP DATABASE IF EXISTS "{live}"')
        self.psql(f'CREATE DATABASE "{live}" TEMPLATE "{frozen}"')
        self.container(self.odoo).start()
        self._filestore(f'mkdir -p /var/lib/odoo/filestore; cd /var/lib/odoo/filestore; rm -rf {live}; '
                        f'if [ -d {frozen} ]; then cp -a {frozen} {live}; fi')
        self.serve()
        return round(time.monotonic() - started, 1)

    # ----- one mail → one job folder
    def workspaces(self):
        from eisledger.workspace import WorkspaceManager
        return WorkspaceManager(self.data, self.data, RUNNER_UID, RUNNER_UID, VAULT_GID)

    def new_job(self, number: int, mail: dict[str, Any]) -> str:
        from eisledger.filing_preparation import preparation_context
        from eisledger.models import InboundAttachment, InboundMail
        tenant, workspaces = self.state['tenant'], self.workspaces()
        message_id = f'<{self.slug}-{number:02}-{secrets.token_hex(6)}@bench.invalid>'
        attachments = [InboundAttachment(name, content_type(name), content) for name, content in mail['files']]
        raw = (f'From: {tenant["email"]}\nTo: books@eisledger.invalid\nMessage-ID: {message_id}\n'
               f'Subject: {mail["subject"]}\n\n{mail["text"]}').encode()
        inbound = InboundMail(message_id=message_id, from_email=tenant['email'], subject=mail['subject'],
                              text=mail['text'], attachments=tuple(attachments), raw=raw,
                              to_emails=('books@eisledger.invalid',))
        raw_path, stored = workspaces.store_inbound(tenant['id'], inbound)
        workspaces.prepare_for_agent(tenant['id'])
        job_id = 'job_' + secrets.token_hex(10)
        job_dir = workspaces.job_directory(job_id)
        payload = {   # service.py builds the same payload for the agent
            'id': job_id, 'preparation_context': preparation_context(), 'previous_preparations': [],
            'prior_recoveries': [], 'workspace': str(workspaces.workspace(tenant['id'])),
            'tenant': {'id': tenant['id'], 'email': tenant['email'], 'legal_name': tenant['legal_name'],
                       'odoo_database': self.state['database'], 'odoo_provisioner': 'live',
                       'simulation_mode': True, 'reply_language': 'en'},
            'message': {'id': self.state['next_message'], 'tenant_id': tenant['id'],
                        'external_message_id': message_id, 'sender': tenant['email'], 'subject': mail['subject'],
                        'body': mail['text'], 'raw_path': raw_path, 'attachments': stored,
                        'created_at': datetime.now(timezone.utc).isoformat(), 'to': ['books@eisledger.invalid'],
                        'cc': [], 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'delegation': None}}
        save(job_dir / 'job.json', payload)
        workspaces._ownership(job_dir / 'job.json')
        self.state['next_message'] += 1
        self.state['mails'][str(number)] = {'job_id': job_id, 'key': mail['key'], 'attachments': len(stored)}
        save(self.dir / 'case.json', self.state)
        return job_id

    def frozen(self, mail: int, boundary: str) -> Path:
        return self.dir / 'freeze' / f'{mail:02}' / boundary / 'job'

    def run_story(self, job_dir: Path, workspace: Path, story: str, *, odoo: bool) -> dict[str, Any]:
        """Run the agent container on job_dir until `story` has ended (run.json stop_after)."""
        from eisledger.runtime import DockerAgentRuntime
        run_path = job_dir / 'run.json'
        run = load(run_path) or {'version': 1, 'round': 0, 'state': 'started', 'blocked': {}, 'locked': {},
                                 'crashes': {}}
        run['stop_after'] = story
        run['crashes'] = {}   # a rerun of the bench starts with its crash allowance again
        save(run_path, run)
        os.chown(run_path, RUNNER_UID, RUNNER_UID)
        os.chmod(run_path, 0o600)
        (job_dir / 'bench-stop.json').unlink(missing_ok=True)
        before = len(load(job_dir / 'progress.json', []))
        os.environ.setdefault('EISLEDGER_COMPANY_RESEARCH_URL', 'http://company-research.invalid:8080')
        os.environ['EISLEDGER_PIPELINE_TIMEOUT_SECONDS'] = str(SESSION_SECONDS * 4)
        # The login folder itself, as the orchestrator mounts it: a refreshed token is
        # written back. A copy would refresh on its own and invalidate the original.
        runtime = DockerAgentRuntime(AGENT_IMAGE, 'codex', self.network, self.egress, SESSION_SECONDS,
                                     AUTH.parent, AUTH.parent)
        secret = self.data / 'secrets' / 'tenants' / self.state['tenant_id'] / 'odoo.json'
        started, error = time.monotonic(), ''
        try:
            runtime.run(job_dir / 'job.json', job_dir, workspace, secret if odoo else None)
        except Exception as exc:   # a bench stop leaves no result.json: that is the expected end
            if not (job_dir / 'bench-stop.json').exists():
                error = f'{type(exc).__name__}: {str(exc)[-1500:]}'
        seconds = round(time.monotonic() - started, 1)
        prd = load(job_dir / 'prd.json') or {'stories': []}
        item = next((s for s in prd['stories'] if s['id'] == story), {})
        entries = load(job_dir / 'progress.json', [])[before:]
        usage = {'input_tokens': 0, 'cached': 0, 'output_tokens': 0}
        for entry in entries:
            for key in usage:
                usage[key] += int((entry.get('usage') or {}).get(key) or 0)
        blocked = (load(job_dir / 'run.json') or {}).get('blocked', {}).get(story, '')
        return {'story': story, 'status': item.get('status', 'no prd.json'), 'tries': item.get('tries'),
                'seconds': seconds, 'usage': usage, 'rounds': len(entries),
                'failed_checks': [row for entry in entries for row in entry.get('failed') or []][:40],
                **({'blocked': blocked} if blocked else {}), **({'error': error} if error else {})}


# ------------------------------------------------------------------ reference run

def reference(case_name: str, first: int, last: int) -> None:
    case = Case(case_name)
    case.up()
    _, mails = case_mails(case_name)
    host_workspace = case.workspaces().host_workspace(case.state['tenant_id'])
    for number in range(first, min(last, len(mails)) + 1):
        record = case.state['mails'].get(str(number), {})
        if record.get('done'):
            continue
        if number > 1 and not case.state['mails'].get(str(number - 1), {}).get('done'):
            raise SystemExit(f'mail {number - 1} of {case_name} has not finished: mails are sequential')
        job_id = record.get('job_id') or case.new_job(number, mails[number - 1])
        job_dir = case.workspaces().job_directory(job_id)
        record = case.state['mails'][str(number)]
        record.setdefault('stories', {})
        if START not in record.setdefault('frozen', {}):
            copy_tree(job_dir, case.frozen(number, START))
            record.setdefault('frozen', {})[START] = case.freeze_database(number, START)
            save(case.dir / 'case.json', case.state)
        for story in STORIES:
            if story in record['stories'] and not record['stories'][story].get('error'):
                continue
            line = case.run_story(job_dir, host_workspace, story, odoo=True)
            record['stories'][story] = line
            log(case_name, f'mail {number}', story, line['status'], f'{line["seconds"]}s',
                line.get('blocked') or line.get('error') or '')
            copy_tree(job_dir, case.frozen(number, story))
            if story in FROZEN_DATABASES:
                record['frozen'][story] = case.freeze_database(number, story)
            save(case.dir / 'case.json', case.state)
            append_report({'kind': 'reference', 'case': case_name, 'mail': number, **line})
            if line.get('error'):
                raise SystemExit(f'{case_name} mail {number} {story}: {line["error"]}')
        record['done'] = True
        record['frozen']['end'] = case.freeze_database(number, 'end')
        save(case.dir / 'case.json', case.state)


def hand_seed(case_name: str, seed_file: Path) -> None:
    """Stand in for the two model stories of mail 1 with results written by hand.

    Only for proving the Odoo benches when no model session can run. The results
    must pass the production check; prd.json then says company and documents passed."""
    from eisledger.pipeline import prd as prd_file
    from eisledger.pipeline.check import check_story
    from eisledger.pipeline.runner import copy_attachments
    case = Case(case_name)
    case.up()
    _, mails = case_mails(case_name)
    record = case.state['mails'].get('1') or {}
    job_id = record.get('job_id') or case.new_job(1, mails[0])
    record = case.state['mails']['1']
    job_dir = case.workspaces().job_directory(job_id)
    workspace = case.workspaces().host_workspace(case.state['tenant_id'])
    copy_tree(job_dir, case.frozen(1, START))
    record.setdefault('frozen', {})[START] = case.freeze_database(1, START)
    job = load(job_dir / 'job.json')
    (job_dir / 'results').mkdir(exist_ok=True)
    (job_dir / 'attachments').mkdir(exist_ok=True)
    copy_attachments(job, workspace, job_dir)
    for name, value in load(seed_file).items():
        if name.endswith('.json'):
            save(job_dir / 'results' / name, value)
    prd = prd_file.write_prd(job_dir, job)
    # lists/ as the runner writes them at job start, read from this tenant's Odoo.
    secret = case.data / 'secrets' / 'tenants' / case.state['tenant_id'] / 'odoo.json'
    subprocess.run(['chown', '-R', f'{RUNNER_UID}:{RUNNER_UID}', str(job_dir)], check=True)
    case.docker.containers.run(
        AGENT_IMAGE, ['-c', 'import json; from pathlib import Path; '
                            'from eisledger.odoo import OdooClient, OdooCredentials; '
                            'from eisledger.pipeline.lists import write_lists; '
                            'job = json.loads(Path("/run/job/job.json").read_text()); '
                            'write_lists(Path("/run/job"), job, OdooClient(OdooCredentials.from_file('
                            'Path("/run/secrets/odoo.json")), timeout=120))'],
        entrypoint='python', user=f'{RUNNER_UID}:{RUNNER_UID}', network=case.network, remove=True,
        volumes={str(job_dir): {'bind': '/run/job', 'mode': 'rw'},
                 str(secret): {'bind': '/run/secrets/odoo.json', 'mode': 'ro'}})
    record['stories'] = {}
    for story in ('company', 'documents'):
        checked = check_story(story, job_dir, workspace=workspace)
        if not checked.ok:
            raise SystemExit(f'hand seed fails check {story}: {checked.failures}')
        item = prd_file.story(prd, story)
        item.update(status='passes', tries=1)
        record['stories'][story] = {'story': story, 'status': 'passes', 'tries': 1, 'seconds': 0,
                                    'usage': {}, 'hand_seeded': True}
    prd_file.save_prd(job_dir, prd)
    subprocess.run(['chown', '-R', f'{RUNNER_UID}:{RUNNER_UID}', str(job_dir)], check=True)
    for story in ('company', 'documents'):
        copy_tree(job_dir, case.frozen(1, story))
    record['frozen']['documents'] = case.freeze_database(1, 'documents')
    save(case.dir / 'case.json', case.state)
    log(case_name, 'hand seed accepted by check company and check documents')


# ------------------------------------------------------------------ bench: one story alone

def _story_view(job_dir: Path, story: str) -> dict[str, Any]:
    """What a story left behind, in the shape the comparison uses."""
    results = job_dir / 'results'
    view: dict[str, Any] = {
        'observations': sorted((row for row in load(job_dir / 'observations.json', []) if row.get('story') == story),
                               key=lambda row: json.dumps(row, sort_keys=True)),
        'details': (load(job_dir / 'story-details.json', {}) or {}).get(story)}
    if story == 'company':
        view['results'] = {'company.json': load(results / 'company.json')}
    elif story == 'reply':
        view['results'] = {'reply.json': load(results / 'reply.json')}
    elif story == 'documents':
        view['results'] = {path.name: load(path) for path in sorted(results.glob('*.json'))
                           if path.name not in ('company.json', 'reply.json', 'note.json')}
    return view


def _flat(value: Any, prefix: str = '') -> dict[str, Any]:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            out.update(_flat(item, f'{prefix}.{key}' if prefix else str(key)))
        return out
    if isinstance(value, list):
        out = {}
        for index, item in enumerate(value):
            out.update(_flat(item, f'{prefix}[{index}]'))
        return out or {prefix: []}
    return {prefix: value}


def _posted_from(result: dict[str, Any] | None) -> dict[str, Any]:
    """The fields of a document result that code acts on. A session may add any wording
    or extra keys to "work"; those differ from run to run and are not compared."""
    result = result or {}
    work = result.get('work') or {}
    kind = result.get('kind')
    out: dict[str, Any] = {'kind': kind}
    if kind == 'invoice':
        out.update({key: work.get(key) for key in ('direction', 'number', 'date', 'currency', 'total')})
        out['partner_vat'] = (work.get('partner') or {}).get('vat')
        out['lines'] = [{key: line.get(key) for key in ('pcn', 'tax_id', 'amount')} for line in work.get('lines') or []]
    elif kind == 'bank_statement':
        out.update(iban=work.get('iban'), currency=work.get('currency'))
        out['pages'] = [{'page': page.get('page'), 'opening': page.get('opening'), 'closing': page.get('closing'),
                         'lines': [{key: line.get(key) for key in ('date', 'amount')} for line in page.get('lines') or []]}
                        for page in work.get('pages') or []]
    elif kind == 'payroll':
        out['month'] = work.get('month')
        people = []
        for person in work.get('people') or []:
            new = person.get('new') or {}
            people.append({'employee_id': person.get('employee_id'), 'paid_hours': person.get('paid_hours'),
                           'new': {key: new.get(key) for key in ('name', 'date_start', 'hours_per_month', 'wage',
                                                                 'scheme', 'minimum_wage_status')} if new else None,
                           'cannot': sorted((new.get('cannot') or {})),
                           'inputs': [{key: line.get(key) for key in ('code', 'hours', 'amount')}
                                      for line in person.get('inputs') or []],
                           'absences': [{key: line.get(key) for key in ('kind', 'first_day', 'last_day')}
                                        for line in person.get('absences') or []],
                           'contract_change': {key: value for key, value in (person.get('contract_change') or {}).items()
                                               if key != 'source'}})
        out['people'] = people
    return out


def compare(story: str, reference_dir: Path, bench_dir: Path) -> dict[str, Any]:
    """Field-by-field equality of the bench's output with the reference run's. No arithmetic."""
    ref, got = _story_view(reference_dir, story), _story_view(bench_dir, story)
    out: dict[str, Any] = {}
    if story in ('company', 'documents', 'reply'):
        fields = same = 0
        differing = []
        for name in sorted(set(ref['results']) | set(got['results'])):
            a, b = ref['results'].get(name), got['results'].get(name)
            if story == 'documents':
                a, b = _posted_from(a), _posted_from(b)
            elif story == 'company':   # the values, not the evidence wording
                a = {key: (fact or {}).get('value') for key, fact in ((a or {}).get('facts') or {}).items()} | {
                    'cannot': sorted((a or {}).get('cannot') or {})}
                b = {key: (fact or {}).get('value') for key, fact in ((b or {}).get('facts') or {}).items()} | {
                    'cannot': sorted((b or {}).get('cannot') or {})}
            elif story == 'reply':
                a, b = {'language': (a or {}).get('language')}, {'language': (b or {}).get('language')}
            fa, fb = _flat(a), _flat(b)
            keys = set(fa) | set(fb)
            equal = sum(1 for key in keys if fa.get(key, '∅') == fb.get(key, '∅'))
            fields, same = fields + len(keys), same + equal
            if equal != len(keys):
                differing.append({'file': name, 'fields': len(keys), 'equal': equal,
                                  'examples': [{'field': key, 'reference': fa.get(key, '∅'), 'bench': fb.get(key, '∅')}
                                               for key in sorted(keys) if fa.get(key, '∅') != fb.get(key, '∅')][:6]})
        out.update(files=len(ref['results']), fields=fields, equal_fields=same, differing_files=differing[:30],
                   differing_file_count=len(differing))
    else:
        fa, fb = _flat(ref['details']), _flat(got['details'])
        keys = set(fa) | set(fb)
        diff = [key for key in sorted(keys) if fa.get(key, '∅') != fb.get(key, '∅')]
        out.update(fields=len(keys), equal_fields=len(keys) - len(diff),
                   examples=[{'field': key, 'reference': fa.get(key, '∅'), 'bench': fb.get(key, '∅')} for key in diff[:12]])
    out['observations'] = {'reference': len(ref['observations']), 'bench': len(got['observations']),
                           'same': ref['observations'] == got['observations']}
    out['same'] = out['fields'] == out['equal_fields'] and (out['observations']['same'] or story in ('company', 'documents', 'reply'))
    return out


def bench(story: str, case_name: str, mail: int) -> dict[str, Any]:
    case = Case(case_name)
    record = case.state.get('mails', {}).get(str(mail), {})
    before = STORIES[STORIES.index(story) - 1] if story != 'company' else START
    seed, expected = case.frozen(mail, before), case.frozen(mail, story)
    if not seed.is_dir() or not expected.is_dir():
        raise SystemExit(f'{case_name} mail {mail}: no frozen folder around {story}; run the reference first')
    folder = ROOT / 'benches' / story / f'{case.slug}-{mail:02}'
    job_dir = folder / record['job_id']
    copy_tree(seed, job_dir)
    workspace = folder / 'workspace'
    copy_tree(case.workspaces().host_workspace(case.state['tenant_id']), workspace)
    restore = None
    uses_odoo = story in DATABASE_BEFORE
    if uses_odoo:
        case.up()
        restore = case.restore_database(mail, DATABASE_BEFORE[story])
    else:
        case._network(case.network, internal=True)
        case._network(case.egress, internal=False)
    line = case.run_story(job_dir, workspace, story, odoo=uses_odoo)
    reference_line = record.get('stories', {}).get(story, {})
    line.update(kind='bench', case=case_name, mail=mail, restore_seconds=restore,
                reference_status=reference_line.get('status'), reference_seconds=reference_line.get('seconds'),
                compare=compare(story, expected, job_dir))
    line['verdict'] = ('error' if line.get('error') else
                       'pass' if line['status'] == 'passes' and line['compare']['same'] else
                       'pass, differs' if line['status'] == 'passes' else line['status'])
    save(folder / 'report.json', line)
    append_report(line)
    log('bench', story, case_name, f'mail {mail}', line['verdict'], f'{line["seconds"]}s',
        f'{line["compare"]["equal_fields"]}/{line["compare"]["fields"]} fields')
    return line


def append_report(line: dict[str, Any]) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / 'report.jsonl').open('a', encoding='utf-8') as output:
        output.write(json.dumps({'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), **line},
                                ensure_ascii=False, default=str) + '\n')


def report() -> None:
    lines = [json.loads(line) for line in (ROOT / 'report.jsonl').read_text().splitlines() if line.strip()]
    latest: dict[tuple, dict] = {}
    for line in lines:
        latest[(line['kind'], line['case'], line['mail'], line['story'])] = line
    print(f'{"kind":<10}{"case":<22}{"mail":<5}{"story":<11}{"status":<9}{"verdict":<15}{"sec":>7}  {"tokens in/out":<20} same fields')
    for (kind, case, mail, story), line in sorted(latest.items(), key=lambda item: (
            item[0][1], item[0][2], STORIES.index(item[0][3]), item[0][0] != 'reference')):
        usage = line.get('usage') or {}
        fields = line.get('compare') or {}
        print(f'{kind:<10}{case:<22}{mail:<5}{story:<11}{line["status"]:<9}{line.get("verdict", ""):<15}'
              f'{line["seconds"]:>7}  {str(usage.get("input_tokens", 0)) + "/" + str(usage.get("output_tokens", 0)):<20} '
              + (f'{fields.get("equal_fields")}/{fields.get("fields")}' if fields else ''))


def build() -> None:
    for target, tag in (('odoo', ODOO_IMAGE), ('bootstrap', BOOTSTRAP_IMAGE)):
        subprocess.run(['docker', 'build', '-q', '-f', str(REPO / 'Dockerfile.odoo'), '--target', target,
                        '-t', tag, str(REPO)], check=True)
    subprocess.run(['docker', 'build', '-q', '-f', str(REPO / 'Dockerfile.agent'), '-t', AGENT_IMAGE, str(REPO)],
                   check=True)


def _range(text: str) -> tuple[int, int]:
    first, _, last = text.partition('-')
    return int(first), int(last or first)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('build')
    sub.add_parser('report')
    sub.add_parser('recompare')
    command = sub.add_parser('reference')
    command.add_argument('case')
    command.add_argument('--mails', default='1-99')
    command = sub.add_parser('bench')
    command.add_argument('story', choices=STORIES)
    command.add_argument('case')
    command.add_argument('mail', type=int)
    command = sub.add_parser('bench-all')
    command.add_argument('case')
    command.add_argument('--mails', default='1-99')
    command.add_argument('--stories', default=','.join(STORIES))
    command = sub.add_parser('hand-seed')
    command.add_argument('case')
    command.add_argument('--file', type=Path, default=REPO / 'acceptance' / 'prd_bench_hand_seed.json')
    command = sub.add_parser('down')
    command.add_argument('case')
    args = parser.parse_args()
    if args.command == 'report':
        report()
        return 0
    if os.geteuid() != 0:
        raise SystemExit('run as root (production file ownership)')
    if args.command == 'build':
        build()
    elif args.command == 'reference':
        reference(args.case, *_range(args.mails))
    elif args.command == 'bench':
        bench(args.story, args.case, args.mail)
    elif args.command == 'bench-all':
        case = Case(args.case)
        first, last = _range(args.mails)
        for number in sorted(int(key) for key, record in case.state.get('mails', {}).items() if record.get('done')):
            if first <= number <= last:
                for story in args.stories.split(','):
                    bench(story, args.case, number)
        last_done = max((int(key) for key, record in case.state.get('mails', {}).items() if record.get('done')), default=0)
        if last_done:   # leave the company's database where the reference run ended
            case.restore_database(last_done, 'end')
    elif args.command == 'hand-seed':
        hand_seed(args.case, args.file)
    elif args.command == 'recompare':   # judge stored bench folders again, without running anything
        for folder in sorted((ROOT / 'benches').glob('*/*')):
            line = load(folder / 'report.json')
            job_dir = next(iter(folder.glob('job_*')), None)
            if not line or job_dir is None:
                continue
            expected = Case(line['case']).frozen(line['mail'], line['story'])
            if not expected.is_dir():
                continue
            line['compare'] = compare(line['story'], expected, job_dir)
            line['verdict'] = ('error' if line.get('error') else
                               'pass' if line['status'] == 'passes' and line['compare']['same'] else
                               'pass, differs' if line['status'] == 'passes' else line['status'])
            save(folder / 'report.json', line)
            append_report(line)
    elif args.command == 'down':
        Case(args.case).down()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
