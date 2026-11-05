"""Helper for scripts/pipeline_live_check.sh: one live staged-pipeline job.

    python scripts/pipeline_live_check.py prepare <out>   tenant secrets, workspace, job.json, codex home
    python scripts/pipeline_live_check.py run <out>       DockerAgentRuntime.run, the orchestrator's call
    python scripts/pipeline_live_check.py summary <out>   story statuses, usage, result, Odoo records

Synthetic, simulation-mode tenant only. Runs as root on the host so it can give
files the uids production uses (workspace and job dir 10001, bootstrap secret 101).
Everything Docker sees is named by the shell script (EISLEDGER_LIVE_PREFIX).
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'src'))

RUNNER_UID = 10001
VAULT_GID = 10002
ODOO_UID = 101

COMPANY = {
    'name': 'Moselle Synthetic Trading S.à r.l.',
    'rcs': 'B999017',
    'vat': 'LU99901700',
    'manager': 'Anna Testmann',
}
SUPPLIER = {'name': 'Papeterie Synthetique S.à r.l.', 'vat': 'LU88804411'}
INVOICE_NUMBER = 'SYN-2026-0042'


def lu_vat(first6: str) -> str:
    """A checksum-valid synthetic LU VAT number (last two digits = first six mod 89)."""
    return f'LU{first6}{int(first6) % 89:02d}'


COMPANY['vat'] = lu_vat('999017')
SUPPLIER['vat'] = lu_vat('888044')


# ------------------------------------------------------------------ minimal PDF

def _escape(text: str) -> bytes:
    data = text.encode('cp1252')
    return data.replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')


def make_pdf(lines: list[tuple[int, str]]) -> bytes:
    """One A4 page; each (size, text) line in Helvetica, top to bottom."""
    stream = [b'BT', b'50 800 Td']
    previous = None
    for size, text in lines:
        stream.append(b'/F1 %d Tf' % size)
        if previous is not None:
            stream.append(b'0 -%d Td' % int(previous * 1.6))
        stream.append(b'(' + _escape(text) + b') Tj')
        previous = size
    stream.append(b'ET')
    content = zlib.compress(b'\n'.join(stream))
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
        b'/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
        b'<< /Length %d /Filter /FlateDecode >>\nstream\n' % len(content) + content + b'\nendstream',
    ]
    out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)
    for offset in offsets:
        out += b'%010d 00000 n \n' % offset
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, xref)
    return bytes(out)


def invoice_pdf() -> bytes:
    return make_pdf([
        (16, 'SYNTHETIC TEST DOCUMENT - NOT A REAL INVOICE'),
        (14, f'INVOICE {INVOICE_NUMBER}'),
        (10, SUPPLIER['name']),
        (10, '12, rue de l\'Exemple, L-1111 Luxembourg'),
        (10, f'VAT number: {SUPPLIER["vat"]}'),
        (10, ' '),
        (10, 'Bill to:'),
        (10, COMPANY['name']),
        (10, '5, route du Test, L-5555 Remich'),
        (10, f'VAT number: {COMPANY["vat"]}'),
        (10, ' '),
        (10, 'Invoice date: 06/10/2026          Due date: 05/11/2026'),
        (10, f'Invoice number: {INVOICE_NUMBER}'),
        (10, ' '),
        (10, 'Description                              Qty   Unit price   VAT    Amount excl. VAT'),
        (10, 'A4 copy paper, box of 5 reams             10       25.00 EUR   17%       250.00 EUR'),
        (10, 'Printer toner cartridge, black              2       75.00 EUR   17%       150.00 EUR'),
        (10, ' '),
        (10, 'Total excl. VAT                                                           400.00 EUR'),
        (10, 'VAT 17% on 400.00 EUR                                                      68.00 EUR'),
        (12, 'Total incl. VAT                                                           468.00 EUR'),
        (10, ' '),
        (10, 'Payment by bank transfer quoting the invoice number. SYNTHETIC.'),
    ])


def statement_pdf() -> bytes:
    return make_pdf([
        (16, 'SYNTHETIC TEST DOCUMENT - NOT A REAL BANK STATEMENT'),
        (14, 'Banque Synthetique Luxembourg - Account statement'),
        (10, f'Account holder: {COMPANY["name"]}'),
        (10, 'IBAN: LU19 9990 0001 2345 6789      Currency: EUR      (synthetic account)'),
        (10, 'Statement no. 10/2026      Period: 01/10/2026 - 31/10/2026      Page 1 of 1'),
        (10, ' '),
        (10, 'Opening balance on 01/10/2026                                         5,000.00'),
        (10, ' '),
        (10, 'Date         Description                                                 Amount'),
        (10, f'20/10/2026   SEPA transfer to {SUPPLIER["name"]} {INVOICE_NUMBER}        -468.00'),
        (10, '31/10/2026   Account maintenance fee October                              -12.50'),
        (10, ' '),
        (10, 'Closing balance on 31/10/2026                                         4,519.50'),
    ])


def mail_body() -> str:
    return (
        'Hello,\n\n'
        'please book the attached purchase invoice from Papeterie Synthetique and our '
        'October 2026 bank statement.\n\n'
        'Our company details, for your records:\n'
        f'- Legal name: {COMPANY["name"]}\n'
        f'- RCS Luxembourg: {COMPANY["rcs"]}\n'
        f'- VAT number: {COMPANY["vat"]}\n'
        '- VAT returns: quarterly\n'
        '- Fiscal year: calendar year, 1 January to 31 December\n'
        f'- Manager (gérant): {COMPANY["manager"]}\n'
        '- Company size: small\n\n'
        'This is a synthetic test scenario.\n\n'
        f'Kind regards,\n{COMPANY["manager"]}\n'
    )


# ------------------------------------------------------------------ prepare

def _own(path: Path, uid: int, gid: int, mode: int) -> None:
    os.chown(path, uid, gid)
    os.chmod(path, mode)


def prepare(out: Path) -> None:
    from eisledger.models import InboundAttachment, InboundMail
    from eisledger.workspace import WorkspaceManager

    out.mkdir(parents=True, exist_ok=True)
    data = out / 'data'
    tenant_id = 'tnt_' + secrets.token_hex(10)
    database = f'acct_{tenant_id}'
    job_id = 'job_' + secrets.token_hex(10)
    created = datetime.now(timezone.utc).isoformat()
    tenant = {'id': tenant_id, 'email': 'client@synthetic.invalid', 'legal_name': COMPANY['name'],
              'created_at': created}

    # Secrets as OdooProvisioner._provision_live writes them (odoo.py:240-280).
    folder = data / 'secrets' / 'tenants' / tenant_id
    folder.mkdir(parents=True, exist_ok=True)
    values = {
        'version': 1, 'tenant_id': tenant_id, 'url': 'http://odoo:8069', 'database': database,
        'username': f'agent+{tenant_id}@eisledger.internal', 'password': secrets.token_urlsafe(36),
        'admin_username': f'admin+{tenant_id}@eisledger.internal', 'admin_password': secrets.token_urlsafe(42),
        'company': {'name': COMPANY['name'], 'email': tenant['email']},
    }
    service = {k: values[k] for k in ('version', 'tenant_id', 'url', 'database', 'username', 'password')}
    (folder / 'odoo.json').write_text(json.dumps(service, indent=2) + '\n')
    (folder / 'bootstrap.json').write_text(json.dumps(values, indent=2) + '\n')
    os.chmod(folder, 0o711)
    _own(folder / 'odoo.json', RUNNER_UID, RUNNER_UID, 0o400)
    _own(folder / 'bootstrap.json', ODOO_UID, ODOO_UID, 0o400)

    # Workspace and inbound mail through the orchestrator's own WorkspaceManager.
    workspaces = WorkspaceManager(data, data, RUNNER_UID, RUNNER_UID, VAULT_GID)
    workspace = workspaces.create(tenant)
    message_id = f'<{secrets.token_hex(8)}@synthetic.invalid>'
    attachments = [
        InboundAttachment('papeterie-invoice-SYN-2026-0042.pdf', 'application/pdf', invoice_pdf()),
        InboundAttachment('bank-statement-2026-10.pdf', 'application/pdf', statement_pdf()),
    ]
    body = mail_body()
    raw = (f'From: {tenant["email"]}\nTo: books@eisledger.invalid\nMessage-ID: {message_id}\n'
           f'Subject: October bookkeeping\n\n{body}').encode()
    mail = InboundMail(message_id=message_id, from_email=tenant['email'], subject='October bookkeeping',
                       text=body, attachments=tuple(attachments), raw=raw,
                       to_emails=('books@eisledger.invalid',))
    raw_path, stored = workspaces.store_inbound(tenant_id, mail)
    workspaces.prepare_for_agent(tenant_id)
    for attachment, source in zip(stored, attachments):
        (out / source.filename).write_bytes(source.content)   # a host copy to look at

    # store.get_message row shape (migrations/001_baseline.sql messages + provenance)
    message = {'id': 1, 'tenant_id': tenant_id, 'external_message_id': message_id,
               'sender': tenant['email'], 'subject': 'October bookkeeping', 'body': body,
               'raw_path': raw_path, 'attachments': stored, 'created_at': created,
               'to': ['books@eisledger.invalid'], 'cc': [],
               'raw_sha256': hashlib.sha256(raw).hexdigest(), 'delegation': None}
    job_dir = workspaces.job_directory(job_id)
    # service.py:1018-1035
    payload = {
        'id': job_id, 'preparation_context': {}, 'previous_preparations': [], 'prior_recoveries': [],
        'workspace': str(workspace),
        'tenant': {'id': tenant_id, 'email': tenant['email'], 'legal_name': COMPANY['name'],
                   'odoo_database': database, 'odoo_provisioner': 'live', 'simulation_mode': True,
                   'reply_language': 'en'},
        'message': message,
    }
    try:
        from eisledger.filing_preparation import preparation_context
        payload['preparation_context'] = preparation_context()
    except Exception as error:   # keep going; recorded for the report
        payload['preparation_context'] = {'unavailable': type(error).__name__}
    (job_dir / 'job.json').write_text(json.dumps(payload, indent=2) + '\n')
    workspaces._ownership(job_dir / 'job.json')

    # Disposable Codex profile, as setup_odoo_boundary.sh lays it out (0700 10001).
    codex = out / 'codex'
    codex.mkdir(exist_ok=True)
    source = Path(os.environ.get('EISLEDGER_LIVE_AUTH', '/srv/eisledger-test/codex/auth.json'))
    shutil.copyfile(source, codex / 'auth.json')
    shutil.copyfile(REPO / 'docker' / 'codex' / 'config.toml', codex / 'config.toml')
    _own(codex, RUNNER_UID, RUNNER_UID, 0o700)
    for name in ('auth.json', 'config.toml'):
        _own(codex / name, RUNNER_UID, RUNNER_UID, 0o600)
    (out / 'live.json').write_text(json.dumps({
        'tenant_id': tenant_id, 'database': database, 'job_id': job_id, 'data': str(data),
        'auth_sha256': hashlib.sha256((codex / 'auth.json').read_bytes()).hexdigest()}, indent=2) + '\n')
    print(json.dumps({'tenant_id': tenant_id, 'database': database, 'job_id': job_id}))


# ------------------------------------------------------------------ run

def run(out: Path) -> int:
    from eisledger.runtime import DockerAgentRuntime
    from eisledger.workspace import WorkspaceManager
    live = json.loads((out / 'live.json').read_text())
    data = Path(live['data'])
    workspaces = WorkspaceManager(data, data, RUNNER_UID, RUNNER_UID, VAULT_GID)
    job_dir = workspaces.job_directory(live['job_id'])
    runtime = DockerAgentRuntime(
        os.environ['EISLEDGER_LIVE_AGENT_IMAGE'], 'codex', os.environ['EISLEDGER_LIVE_NETWORK'],
        os.environ['EISLEDGER_LIVE_EGRESS'], int(os.environ.get('EISLEDGER_AGENT_TIMEOUT_SECONDS', '900')),
        out / 'codex', out / 'codex')
    secret = data / 'secrets' / 'tenants' / live['tenant_id'] / 'odoo.json'
    started = datetime.now(timezone.utc)
    try:
        result = runtime.run(job_dir / 'job.json', job_dir, workspaces.host_workspace(live['tenant_id']), secret)
    except Exception as error:
        (out / 'run-error.txt').write_text(f'{type(error).__name__}: {error}\n')
        print(f'agent run FAILED: {type(error).__name__}: {str(error)[-3000:]}', file=sys.stderr)
        return 1
    finally:
        (out / 'elapsed.txt').write_text(str((datetime.now(timezone.utc) - started).total_seconds()) + '\n')
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print('agent run ok: status', result.get('status'))
    return 0


# ------------------------------------------------------------------ summary

def summary(out: Path) -> None:
    live = json.loads((out / 'live.json').read_text())
    job_dir = Path(live['data']) / 'jobs' / live['job_id']

    def load(name):
        path = job_dir / name
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return None
    prd, run_state, progress = load('prd.json'), load('run.json'), load('progress.json') or []
    lines = [f'job {live["job_id"]} tenant {live["tenant_id"]}']
    if prd:
        for item in prd['stories']:
            reason = (run_state or {}).get('blocked', {}).get(item['id'], '')
            lines.append(f'  {item["id"]:<10} {item["status"]:<8} tries {item["tries"]}/{item["max_tries"]}'
                         + (f'  ({reason})' if reason else ''))
    total = {'input_tokens': 0, 'cached': 0, 'output_tokens': 0}
    for entry in progress:
        usage = entry.get('usage') or {}
        for key in total:
            total[key] += int(usage.get(key) or 0)
        lines.append(f'  round {entry.get("round")} {entry.get("story")} {entry.get("status", "")} '
                     f'failed={len(entry.get("failed") or [])} answer={entry.get("answer")} usage={usage or "-"}'
                     + (f' crash={entry["crash"]}' if entry.get('crash') else ''))
    lines.append(f'  tokens: {total}')
    if run_state:
        lines.append(f'  run state {run_state.get("state")} error {run_state.get("error_type")}')
    print('\n'.join(lines))


def main() -> int:
    command, out = sys.argv[1], Path(sys.argv[2]).resolve()
    if command == 'prepare':
        prepare(out)
        return 0
    if command == 'run':
        return run(out)
    if command == 'summary':
        summary(out)
        return 0
    raise SystemExit(f'unknown command {command}')


if __name__ == '__main__':
    raise SystemExit(main())
