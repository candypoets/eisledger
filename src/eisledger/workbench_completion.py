"""Current-job receipt discovery and one recoverable completion checkpoint.

No judgments, financial arithmetic, event-history scan or native retry.
"""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import private_path


def _identity(job):
    raw = (Path(job) / 'job.json').read_bytes()
    data = json.loads(raw)
    return {'job_sha256': hashlib.sha256(raw).hexdigest(),
            'message_id': data.get('message', {}).get('message_id')}


@contextmanager
def _index(job, workspace):
    identity = _identity(job)
    path = private_path(workspace, 'internal/native-work/' + identity['job_sha256'] + '.json')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = private_path(workspace, str(path) + '.lock')
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        data = json.loads(path.read_bytes()) if path.exists() else {'identity': identity, 'receipts': []}
        if data.get('identity') != identity or not isinstance(data.get('receipts'), list) or len(data['receipts']) > 100:
            raise ValueError('Current-job receipt index identity/coverage changed')
        yield path, data
    finally:
        os.close(fd)


def register(job, workspace, ref):
    """Index the exact saved outcome, including blocked or partial native work."""
    from .vault import _write_atomic
    verified_bytes(Path(workspace).resolve(), Evidence(**ref))
    # Registration is provenance only. Preparation validates the full native
    # receipt contract; malformed/legacy responses cannot acquire verified facts.
    if not (Path(job) / 'job.json').exists():
        return {'state': 'not_indexed', 'reason': 'current_job_identity_unavailable'}
    with _index(job, workspace) as (path, data):
        previous = [row for row in data['receipts'] if row['path'] == ref['path']]
        if previous and previous != [ref]:
            raise ValueError('Previously indexed native receipt changed')
        if not previous:
            if len(data['receipts']) == 100:
                raise ValueError('Current-job receipt coverage exceeds 100 files; select explicit receipt files')
            data['receipts'].append(dict(ref))
        _write_atomic(path, json.dumps(data, sort_keys=True).encode())
        path.chmod(0o600)
    return {'state': 'indexed'}


def snapshot(job, workspace, *, verify=True):
    with _index(job, workspace) as (_, data):
        refs = list(data['receipts'])
    for ref in refs if verify else []:
        verified_bytes(Path(workspace).resolve(), Evidence(**ref))
    return refs


def receipts(job, workspace):
    return [row['path'] for row in snapshot(job, workspace)]


def prepare(job, workspace, settlement, selected, destination, *, previous=None, previous_sha256=None):
    from .workbench_decisions import prepare as prepare_decisions
    result = prepare_decisions(job, workspace, settlement, selected, destination,
                               previous=previous, previous_sha256=previous_sha256)
    # Full source/native details stay in the pinned inventory; never replace
    # them with synthetic successful outcomes or a readiness default.
    result['documents'] = [{'id': row['id'], 'verified_key_count': len(row['verified_keys'])}
                           for row in result['documents']]
    result['receipt_file_count'] = len(selected)
    return result
