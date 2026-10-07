"""Independent recovery evidence after a rejected/unfinished operator session.

Never load candidate result claims or replay a native operation. Historical native
receipts prove only their recorded comparisons, not complete source processing.
"""
import hashlib
import json
from pathlib import Path

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import save_private
from .workbench_completion import snapshot
from .workbench_receipts import native_receipts


def preserve(job_dir, workspace, job, client, error):
    job_dir, workspace = Path(job_dir), Path(workspace).resolve()
    raw = (job_dir / 'job.json').read_bytes()
    admitted = json.loads(raw)
    if admitted.get('id') != job['id'] or admitted.get('tenant') != job['tenant']:
        raise ValueError('Recovery job identity mismatch')
    record = {'schema_version': 1, 'state': 'recovery_required', 'accepted_result': False,
        'job_id': job['id'], 'tenant_id': job['tenant']['id'],
        'database': job['tenant']['odoo_database'], 'job_sha256': hashlib.sha256(raw).hexdigest(),
        'failure_type': type(error).__name__, 'operations': [], 'unresolved': [],
        'meaning': 'Native historical receipts only; source completeness and current record state are not certified. Inspect uncertain operations before retry. No operations were replayed.'}
    try:
        refs = snapshot(job_dir, workspace, verify=False)
    except (OSError, ValueError, TypeError):
        refs = []
        record['unresolved'].append({'code': 'receipt_index_unavailable'})
    selected = {}; conflicts = set()
    for ref in refs:
        try:
            receipts = native_receipts(json.loads(verified_bytes(workspace, Evidence(**ref))))
        except (OSError, ValueError, TypeError):
            record['unresolved'].append({'code': 'receipt_evidence_invalid'})
            continue
        for receipt in receipts:
            key = receipt['key']
            if key in selected and selected[key][0] != receipt:
                conflicts.add(key)
            selected[key] = (receipt, ref)
    for key in conflicts:
        selected.pop(key)
        record['unresolved'].append({'code': 'conflicting_operation_evidence', 'key': key})
    keys = sorted(selected)
    for offset in range(0, len(keys), 100):
        batch = keys[offset:offset + 100]
        try:
            if client is None: raise ValueError('Native status unavailable')
            observed = client.execute_kw('eisledger.accounting.workbench', 'status', [],
                                        {'keys': batch, 'limit': 100})
            rows = {row['key']: row for row in native_receipts(observed)}
            # Retain only exact-key native operation evidence, not unrelated
            # draft/report histories returned by the native status envelope.
            native_ref = save_private(workspace, workspace / 'internal' / job['id'] / 'recovery' /
                ('native-' + str(offset) + '.json'), {'operations': observed['operations']})
        except (OSError, ValueError, RuntimeError, TypeError, KeyError):
            rows = {}; native_ref = None
        for key in batch:
            receipt, ref = selected[key]
            native = rows.get(key)
            if native is None or any(native.get(k) != receipt.get(k)
                    for k in ('key', 'state', 'request_sha256', 'sources', 'readbacks')):
                record['unresolved'].append({'code': 'native_outcome_unconfirmed', 'key': key, 'receipt': ref})
                continue
            record['operations'].append({'key': key, 'state': native['state'],
                'request_sha256': native['request_sha256'], 'receipt': ref, 'native_status': native_ref,
                'records': [{'model': readback['model'], 'ids': [row['id'] for row in readback['records']]}
                            for readback in native.get('readbacks', [])]})
    from .odoo_receipts import summaries
    try:
        record['rpc_outcomes'] = summaries(job_dir, workspace)
    except (OSError, ValueError, TypeError):
        record['rpc_outcomes'] = {'state': 'unavailable'}
    ref = save_private(workspace, workspace / 'internal' / job['id'] / 'recovery' / 'summary.json', record)
    (job_dir / 'recovery.json').write_text(json.dumps({'evidence': ref}, sort_keys=True) + '\n')
    return ref


def load(job_dir, workspace, job_id, tenant_id):
    """Host validates attribution/hash; failed jobs never gain accepted results."""
    path = Path(job_dir) / 'recovery.json'
    if not path.is_file() or path.is_symlink(): return None
    ref = json.loads(path.read_bytes())['evidence']
    value = json.loads(verified_bytes(Path(workspace).resolve(), Evidence(**ref)))
    raw = (Path(job_dir) / 'job.json').read_bytes()
    job = json.loads(raw)
    if (value.get('job_id') != job_id or value.get('tenant_id') != tenant_id
            or job.get('id') != job_id or job.get('tenant', {}).get('id') != tenant_id
            or value.get('database') != job['tenant'].get('odoo_database')
            or value.get('job_sha256') != hashlib.sha256(raw).hexdigest()
            or value.get('accepted_result') is not False or value.get('state') != 'recovery_required'):
        raise ValueError('Recovery attribution mismatch')
    return {'state': 'recovery_required', 'evidence': ref,
        'verified_operation_count': sum(row['state'] == 'verified' for row in value['operations']),
        'unresolved_outcome_count': len(value['unresolved']), 'accepted_result': False}
