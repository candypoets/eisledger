"""Private per-command/RPC receipts: observe failures, never retry accounting.

No arguments, returned values, exception text or credentials are stored. Reviews
are agent-attributed dispositions backed by an audit file, not certification.
"""
from __future__ import annotations

from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4


CURRENT = ContextVar('odoo_command_receipt', default=None)
_ID = re.compile(r'^[a-f0-9]{32}$')


def _directory(job: Path, name: str) -> Path:
    directory = job / name
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('Receipt directory must be a private local directory')
    return directory


def _read(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as source:
        content = source.read(1_000_001)
    if len(content) > 1_000_000:
        raise ValueError('Receipt exceeds inspection limit')
    return [json.loads(line) for line in content.splitlines()]


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class CommandReceipt:
    def __init__(self, job: Path):
        self.id = uuid4().hex
        path = _directory(job, 'odoo-calls') / (self.id + '.jsonl')
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        self.output = os.fdopen(fd, 'w')
        self.rpc_started = 0
        self.event('started', receipt_id=self.id)
        _sync_directory(path.parent)

    def event(self, status: str, **values):
        self.output.write(json.dumps(dict(status=status, at_ns=time.time_ns(), **values)) + '\n')
        self.output.flush()
        os.fsync(self.output.fileno())

    def rpc(self, method, operation):
        # Journal before dispatch: interruption/lost response remains uncertain.
        self.rpc_started += 1
        self.event('rpc_started', operation=method)
        try:
            result = operation()
        except BaseException:
            self.event('rpc_uncertain', operation=method)
            raise
        self.event('rpc_succeeded', operation=method)
        return result


class RecordedClient:
    def __init__(self, client, receipt):
        self.client, self.receipt = client, receipt

    def execute_kw(self, model, method, args, kwargs):
        # Only model/method names, never argument values, results or error strings.
        name = '.'.join(str(value) for value in (model, method))
        name = name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,180}', name) else 'invalid_identifier'
        return self.receipt.rpc(name, lambda: self.client.execute_kw(model, method, args, kwargs))

    def company_context(self):
        return self.receipt.rpc('company_context', self.client.company_context)

    def __getattr__(self, name):
        return getattr(self.client, name)


def summaries(job: Path, workspace: Path) -> list[dict]:
    calls, reviews = job / 'odoo-calls', job / 'odoo-call-reviews'
    paths = sorted(calls.glob('*.jsonl')) if calls.exists() else []
    review_paths = sorted(reviews.glob('*.jsonl')) if reviews.exists() else []
    if len(paths) + len(review_paths) > 4096:
        raise ValueError('Receipt count exceeds inspection limit')
    if calls.is_symlink() or reviews.is_symlink():
        raise ValueError('Receipt directory cannot be a symlink')
    latest = {}
    for path in review_paths:
        value, = _read(path)
        key = value['receipt_id']
        if value['at_ns'] > latest.get(key, {}).get('at_ns', 0):
            latest[key] = value
    results = []
    for path in paths:
        if not _ID.fullmatch(path.stem):
            raise ValueError('Invalid receipt identity')
        events = _read(path)
        if not events or events[0].get('receipt_id') != path.stem:
            raise ValueError('Invalid receipt header')
        started = sum(e['status'] == 'rpc_started' for e in events)
        completed = sum(e['status'] == 'rpc_succeeded' for e in events)
        failed = events[-1]['status'] != 'succeeded' or started != completed
        not_called = (started == 0 and events[-1]['status'] == 'failed'
                      and events[-1].get('ledger_dispatch') == 'not_called')
        review = latest.get(path.stem)
        if review:
            try:
                audit = _audit(workspace, Path(review['audit']))
                if audit['sha256'] != review['sha256']:
                    review = None  # Changed evidence needs renewed review.
            except (ValueError, OSError):
                review = None
        results.append({'id': path.stem, 'failed_or_uncertain': failed,
                        'blocked_pre_dispatch':any(e['status']=='preflight_blocked' for e in events),
                        'ledger_rpc_proven_not_called': not_called,
                        'observed_at_ns': events[-1]['at_ns'],
                        'rpc_started': started, 'rpc_succeeded': completed,
                        'operations': list(dict.fromkeys(e['operation'] for e in events if 'operation' in e)),
                        'review': review})
    return results


def _audit(workspace: Path, path: Path) -> dict:
    root = workspace.resolve()
    audit = (root / path).resolve()
    if not audit.is_relative_to(root) or audit == root or not audit.is_file():
        raise ValueError('Review needs an existing audit file inside this tenant workspace')
    if not 0 < audit.stat().st_size <= 4 * 1024 * 1024:
        raise ValueError('Review audit must be nonempty and within the size limit')
    return {'audit': str(audit.relative_to(root)), 'sha256': hashlib.sha256(audit.read_bytes()).hexdigest()}


def review(job: Path, workspace: Path, receipt_id: str, outcome: str,
           audit: Path, verified_by: str | None = None) -> dict:
    rows = {row['id']: row for row in summaries(job, workspace)}
    if receipt_id not in rows or not rows[receipt_id]['failed_or_uncertain']:
        raise ValueError('Review must name a failed or uncertain receipt from this job')
    if outcome not in ('corrected', 'unresolved', 'not-applicable'):
        raise ValueError('Choose corrected, unresolved or not-applicable')
    if outcome == 'corrected' and (verified_by not in rows
            or rows[verified_by]['failed_or_uncertain'] or not rows[verified_by]['rpc_succeeded']
            or rows[verified_by]['observed_at_ns'] <= rows[receipt_id]['observed_at_ns']):
        raise ValueError('Correction needs a successful verification-call receipt; read back Odoo first')
    value = dict(receipt_id=receipt_id, outcome=outcome, verified_by=verified_by,
                 at_ns=time.time_ns(), agent_attributed=True, **_audit(workspace, audit))
    path = _directory(job, 'odoo-call-reviews') / (uuid4().hex + '.jsonl')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as output:
        output.write(json.dumps(value) + '\n')
        output.flush()
        os.fsync(output.fileno())
    _sync_directory(path.parent)
    return value


def feedback(job: Path, workspace: Path, *, exclude_current_local_check=False) -> list[str]:
    try:
        current=CURRENT.get() if exclude_current_local_check else None
        pending = [row['id'] for row in summaries(job, workspace)
                   if row['failed_or_uncertain'] and not row['ledger_rpc_proven_not_called'] and row['review'] is None
                   and not (current is not None and row['id']==current.id and current.rpc_started==0 and row['rpc_started']==0)]
    except (OSError, ValueError, KeyError, TypeError):
        return ['Odoo call receipts are unreadable; inspect private job evidence, do not replay accounting.']
    if not pending:
        return []
    return ['Unreviewed failed/uncertain Odoo calls: ' + ', '.join(pending[:40])
            + (f' (and {len(pending) - 40} more)' if len(pending) > 40 else '')
            + '. Use eisledger-odoo receipts --pending --save NEW_PRIVATE_JSON and receipt-review; read back uncertain outcomes before retrying. '
              'Record corrected, not-applicable or unresolved with an audit reference; carry genuine blockers into the final result.']
