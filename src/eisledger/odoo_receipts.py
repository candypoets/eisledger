"""Private per-command/RPC receipts: observe failures, never retry accounting.

No arguments, returned values, exception text or credentials are stored. Reviews
are agent-attributed dispositions backed by an audit file, not certification.
"""
from __future__ import annotations

from contextvars import ContextVar
import fcntl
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


def _read(path: Path, *, command=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    active = False
    with os.fdopen(fd) as source:
        if command:
            try:
                fcntl.flock(source.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                active = True
        content = source.read(1_000_001)
    if len(content) > 1_000_000:
        raise ValueError('Receipt exceeds inspection limit')
    # An active writer can be observed partway through its final write. Only
    # complete journal lines are observations; a dead writer stays uncertain.
    if active and content and not content.endswith('\n'):
        content = content.rpartition('\n')[0]
    events = [json.loads(line) for line in content.splitlines()]
    return (events, active) if command else events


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
        # Lifetime lock, released by close or process death; no PID/time guess.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.output = os.fdopen(fd, 'w')
        self.rpc_started = 0
        self.rpc_uncertain = 0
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
            self.rpc_uncertain += 1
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


# Completed calls to these operations cannot leave a partial accounting write, so a
# command that failed afterwards (for example on local validation) needs no review.
READ_ONLY_METHODS = {'search', 'search_read', 'search_count', 'read', 'read_group', 'fields_get',
                     'name_search', 'name_get', 'default_get', 'check_access_rights'}
READ_ONLY_OPERATIONS = {
    'eisledger.accounting.workbench.inspect', 'eisledger.accounting.workbench.status',
    'eisledger.accounting.workbench.contract', 'eisledger.accounting.workbench.completion_check',
    'eisledger.accounting.workbench.completion_validate', 'eisledger.accounting.knowledge.describe',
    'lu.annual.vat.declaration.mapping_context', 'eisledger.authority.document.describe_application',
}


def read_only(operations) -> bool:
    return bool(operations) and all(operation in READ_ONLY_OPERATIONS
        or operation.rsplit('.', 1)[-1] in READ_ONLY_METHODS for operation in operations)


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
        events, active = _read(path, command=True)
        if not events and active:
            # The newly-created locked file may precede its first journal line.
            events = [{'status': 'started', 'receipt_id': path.stem, 'at_ns': None}]
        if not events or events[0].get('receipt_id') != path.stem:
            raise ValueError('Invalid receipt header')
        started = sum(e['status'] == 'rpc_started' for e in events)
        completed = sum(e['status'] == 'rpc_succeeded' for e in events)
        in_progress = (active and events[-1]['status'] not in {'succeeded', 'failed'}
                       and not any(e['status'] == 'rpc_uncertain' for e in events))
        failed = not in_progress and (events[-1]['status'] != 'succeeded' or started != completed)
        state = 'in_progress' if in_progress else 'failed_or_uncertain' if failed else 'succeeded'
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
        operations = list(dict.fromkeys(e['operation'] for e in events if 'operation' in e))
        if failed and started == completed and read_only(operations):
            failed = False; state = 'read_only_completed_then_failed'
        results.append({'id': path.stem, 'failed_or_uncertain': failed,
                        'state': state,
                        'blocked_pre_dispatch':any(e['status']=='preflight_blocked' for e in events),
                        'ledger_rpc_proven_not_called': not_called,
                        'observed_at_ns': events[-1]['at_ns'],
                        'rpc_started': started, 'rpc_succeeded': completed,
                        'operations': operations,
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
    if receipt_id not in rows:
        raise ValueError('Receipt ID is absent from this job; refresh receipts before selecting a review')
    current = rows[receipt_id]
    if current['state'] in {'succeeded', 'in_progress'}:
        return {'receipt_id': receipt_id, 'state': current['state'],
                'outcome': 'no_review_needed' if current['state'] == 'succeeded' else 'wait_for_completion',
                'observed_at_ns': current['observed_at_ns'], 'review_written': False,
                'ledger_dispatch': 'not_called', 'retried': False,
                'next_action': 'This call succeeded; continue supported work.' if current['state'] == 'succeeded' else
                    'Await the running command, then refresh receipts. Do not review or replay it.'}
    if outcome not in ('corrected', 'unresolved', 'not-applicable'):
        raise ValueError('Choose corrected, unresolved or not-applicable')
    if outcome == 'corrected' and (verified_by not in rows
            or rows[verified_by]['state'] != 'succeeded' or not rows[verified_by]['rpc_succeeded']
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


def feedback(job: Path, workspace: Path, *, exclude_current_local_check=False, exclude_current_completed_operations=()) -> list[str]:
    try:
        current=CURRENT.get() if exclude_current_local_check else None
        rows = summaries(job, workspace)
        def is_current_check(row):
            if current is None or row['id'] != current.id:
                return False
            if current.rpc_started == 0:
                return True
            return (bool(exclude_current_completed_operations) and row['rpc_started'] == row['rpc_succeeded']
                    and bool(row['operations']) and set(row['operations']) <= set(exclude_current_completed_operations))
        running = [row['id'] for row in rows if row['state'] == 'in_progress'
                   and not is_current_check(row)]
        pending = [row['id'] for row in rows
                   if row['failed_or_uncertain'] and not row['ledger_rpc_proven_not_called'] and row['review'] is None
                   and not (current is not None and row['id']==current.id and current.rpc_started==0 and row['rpc_started']==0)]
    except (OSError, ValueError, KeyError, TypeError):
        return ['Odoo call receipts are unreadable; inspect private job evidence, do not replay accounting.']
    messages = ['Odoo calls still running: ' + ', '.join(running[:40])
                + '. Await their completion and refresh receipts; do not review or replay active calls.'] if running else []
    if not pending:
        return messages
    return messages + ['Unreviewed failed/uncertain Odoo calls: ' + ', '.join(pending[:40])
            + (f' (and {len(pending) - 40} more)' if len(pending) > 40 else '')
            + '. Use eisledger-odoo receipts --pending --save NEW_PRIVATE_JSON and receipt-review; read back uncertain outcomes before retrying. '
              'Record corrected, not-applicable or unresolved with an audit reference; carry genuine blockers into the final result.']
