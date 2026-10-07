"""Attach recorded source exceptions to this job's draft invoices.

The agent records each source disposition and owner-tagged exception once. The
plan reuses those exact words on the draft invoices created from that source, so
a reviewer sees why a draft is pending without the agent restating the facts.
The runtime applies the plan after an accepted handoff, only to draft invoices
whose note is still empty; it never posts, recalculates or overwrites a note.
"""
import json
from pathlib import Path

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .workbench_artifacts import save_private

INVOICE_TYPES = {'out_invoice', 'out_refund', 'in_invoice', 'in_refund'}
POINTER = 'draft-annotations.json'
MAX_NOTE = 3000


def plan(decisions, template, root):
    """Draft invoice notes from documented dispositions and source-linked exceptions.

    One invoice can be linked to several sources (its own document and, say, a
    processor report). Its note combines every linked source's disposition and
    exceptions, each listed once with its source provenance.
    """
    root = Path(root)
    hashes = {row['path']: row['sha256'] for row in template.get('receipt_evidence', [])}
    files = {}
    moves = {}
    for document in template.get('plan', {}).get('documents', []):
        source_id = document['source_id']
        exceptions = [(key, value['message']) for key, value in sorted(decisions['exceptions'].items())
                      if source_id in value.get('source', [])]
        disposition = (decisions['documents'].get(str(source_id), {}).get('disposition') or '').strip()
        for link in document.get('native_receipts', []):
            path = link['path']
            if path not in hashes:
                continue
            if path not in files:
                files[path] = json.loads(verified_bytes(root, Evidence(path=path, sha256=hashes[path])))
            for receipt in files[path].get('receipts', []):
                if receipt.get('key') != link['key'] or receipt.get('state') != 'verified':
                    continue
                for readback in receipt.get('readbacks', []):
                    if readback.get('model') != 'account.move':
                        continue
                    for row in readback.get('records', []):
                        if row.get('state') != 'draft' or row.get('move_type') not in INVOICE_TYPES:
                            continue
                        move = moves.setdefault(row['id'], {'move_id': row['id'], 'ref': row.get('ref'),
                            'sources': [], 'exceptions': {}, 'dispositions': [], 'receipts': []})
                        if source_id not in move['sources']:
                            move['sources'].append(source_id)
                            if disposition:
                                move['dispositions'].append(f'Source {source_id}: {disposition}')
                        for key, message in exceptions:
                            move['exceptions'].setdefault(key, message)
                        receipt_link = {'path': path, 'key': link['key']}
                        if receipt_link not in move['receipts']:
                            move['receipts'].append(receipt_link)
    annotations = []
    for move in moves.values():
        if not move['exceptions']:
            continue
        note = ('Draft pending review. ' + ' '.join(move['dispositions'])).rstrip()
        note += '\nOpen items: ' + ' | '.join(f'{key}: {message}' for key, message in move['exceptions'].items())
        annotations.append({'move_id': move['move_id'], 'ref': move['ref'], 'source_ids': move['sources'],
            'exceptions': list(move['exceptions']), 'receipts': move['receipts'], 'narration': note[:MAX_NOTE]})
    return annotations


def record(job, root, folder, decisions, template):
    """Save the plan beside the composed result and point the runtime at it."""
    annotations = plan(decisions, template, root)
    pointer = Path(job) / POINTER
    if not annotations:
        if pointer.is_file() and not pointer.is_symlink():
            pointer.unlink()
        return None
    ref = save_private(root, Path(folder) / POINTER, {'schema_version': 1, 'annotations': annotations})
    if (Path(job) / 'job.json').exists():
        pointer.write_text(json.dumps({'evidence': ref}, sort_keys=True) + '\n')
    return ref


def _empty(value):
    if not value:
        return True
    import re
    return not re.sub(r'<[^>]*>|&nbsp;|\s', '', str(value))


def apply(client, job_dir, workspace):
    """Write planned notes to still-empty draft invoices; return a retained outcome."""
    pointer = Path(job_dir) / POINTER
    if not pointer.is_file() or pointer.is_symlink():
        return None
    ref = json.loads(pointer.read_text())['evidence']
    annotations = json.loads(verified_bytes(Path(workspace).resolve(), Evidence(**ref)))['annotations']
    outcome = {'schema_version': 1, 'plan': ref, 'written': [], 'skipped': []}
    ids = sorted({item['move_id'] for item in annotations})
    current = {row['id']: row for row in client.execute_kw('account.move', 'read', [ids],
               {'fields': ['state', 'move_type', 'narration', 'ref']})}
    for item in annotations:
        row = current.get(item['move_id'])
        if row is None or row['state'] != 'draft' or row['move_type'] not in INVOICE_TYPES:
            outcome['skipped'].append({'move_id': item['move_id'], 'reason': 'not_a_current_draft_invoice'})
        elif not _empty(row['narration']):
            outcome['skipped'].append({'move_id': item['move_id'], 'reason': 'existing_note_preserved'})
        else:
            client.execute_kw('account.move', 'write', [[item['move_id']], {'narration': item['narration']}], {})
            outcome['written'].append({'move_id': item['move_id'], 'ref': row['ref'], 'exceptions': item['exceptions']})
    (Path(job_dir) / 'draft-annotation-results.json').write_text(json.dumps(outcome, indent=2, sort_keys=True) + '\n')
    return outcome
