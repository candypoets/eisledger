"""Read-only assertions on the first GrandRoute document email, no arithmetic.

Uses frozen source/native evidence, never changes the worker or connects to Odoo.
Native/source semantics still require accounting review beyond these assertions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from eisledger.accounting_workbench import transport_contract
from goal_parallel_workloads import save
from goal_workload_verify import ledger_projection, reconciliation_projection


def read(path):
    return json.loads(path.read_text())


def commands(path):
    seen, segment, result = set(), 0, []
    if not path.exists():
        return result
    for line in path.read_text().splitlines():
        event = json.loads(line)
        if event['type'] == 'turn.started': segment += 1
        if event['type'] != 'item.completed': continue
        item = event['item']
        identity = segment, item.get('id')
        if identity in seen: continue
        seen.add(identity)
        if item['type'] == 'command_execution': result.append(item)
    return result


# Fixture expectations belong to the evaluator, never operator tooling/prompts.
FIRST_DOCUMENT_INVOICES = {
    '05_Facture_Achat_BMW_AutoStock.pdf': ('ASL-2026-1187', 'in_invoice'),
    '14_Facture_Vente_BMW_B2B.pdf': ('GRM-2026-0031', 'out_invoice'),
    '03_Facture_Achat_Immeuble_Showroom.pdf': ('AIK-2026-0410', 'in_invoice'),
    '04_Facture_Notaire_Frais_Droits_Enregistrement.pdf': ('NOT-2026-3391', 'in_invoice'),
}


def invoice_completion(native, documents, expected, bank):
    rows = []
    for filename, (reference, kind) in expected.items():
        matches = [move for move in native.get('moves', [])
                   if move.get('ref') == reference and move.get('move_type') == kind]
        move = matches[0] if len(matches) == 1 else {}
        sources = [doc for doc in documents if Path(doc['source_path']).name == filename]
        bound = len(sources) == 1 and any(link.get('source_bound') and link.get('receipt_file_verified')
            and any(record.get('model') == 'account.move' and move.get('id') in record.get('ids', [])
                    for record in link.get('readback_records', []))
            for link in sources[0].get('native_links', []))
        connected = bool(move) and any(move['id'] in row['connected_invoice_ids'] for row in bank['bank_movements'])
        passed = (len(matches) == 1 and move.get('state') == 'posted'
                  and move.get('payment_state') == 'paid' and move.get('amount_residual') == 0
                  and bound and connected)
        rows.append({'source_filename': filename, 'reference': reference, 'expected_move_type': kind,
                     'matching_record_count': len(matches), 'record_id': move.get('id'),
                     'state': move.get('state'), 'payment_state': move.get('payment_state'),
                     'native_residual': move.get('amount_residual'), 'source_bound': bool(bound),
                     'bank_graph_connected': connected, 'passed': bool(passed)})
    return rows


def assess(campaign):
    fixture = read(campaign / 'sources/grandroute.json')
    index = next(index for index, mail in enumerate(fixture['mails']) if mail['attachments'])
    folder = campaign / 'grandroute/candidate'
    manifest = read(folder / 'manifest.json')
    stage = next((stage for stage in manifest['stages'] if stage['index'] == index), None)
    if stage is None or stage['status'] == 'running':
        return {'status': 'not_finished', 'document_stage_index': index, 'assertions_passed': False}
    job = folder / stage['job_directory']
    missing = [name for name in ['evidence-audit.json', 'after.json'] if not (job / name).exists()]
    if missing:
        return {'status': 'not_finished', 'document_stage_index': index,
                'assertions_passed': False, 'stage_status': stage['status'], 'missing_artifacts': missing}
    audit = read(job / 'evidence-audit.json')
    native = read(job / 'after.json')
    frozen = job / 'frozen-evidence'
    shell = commands(job / 'codex-events.jsonl')
    successful = [item for item in shell if item.get('exit_code') == 0]
    work = [item for item in successful if re.search(r'eisledger-odoo\s+work\s', item.get('command', ''))]
    queries = [item for item in successful if re.search(r'eisledger-odoo\s+records\s', item.get('command', ''))]
    typed = [item for item in queries if '--where' in item['command']]
    saved_queries = [item for item in queries if '--save' in item['command'] and '--field' in item['command']]
    writers = [item for item in shell if re.search(r'\bpython(?:3)?\b', item.get('command', ''))
        and re.search(r'json\.dump(?:s)?\(', item['command'])
        and any(token in item['command'] for token in ['write_text(', "'w'", '"w"'])]
    batches, invalid = [], []
    for request_path in (frozen / 'internal').rglob('request.json'):
        receipt_path = request_path.with_name('receipts.json')
        if not request_path.with_name('commands.txt').exists() or not receipt_path.exists(): continue
        request, receipts = read(request_path), read(receipt_path)
        if 'operations' not in request: continue  # bank batches use their separate native receipt contract
        by_key = {row['key']: row for row in receipts.get('receipts', [])}
        verified = []
        for operation in request['operations']:
            row = by_key.get(operation['key'])
            if not row or row['request_sha256'] != transport_contract().digest(operation):
                invalid.append(operation['key']); continue
            if row['state'] == 'verified' and row.get('readbacks'): verified.append(row['key'])
        batches.append({'path': str(request_path.parent.relative_to(frozen)), 'verified_keys': verified,
                        'request_sha256': hashlib.sha256(request_path.read_bytes()).hexdigest()})
    expected = {(item['filename'], item['sha256']) for item in fixture['mails'][index]['attachments']}
    documents = audit.get('sources', {}).get('documents', [])
    preserved = {(Path(row['source_path']).name, row['sha256']) for row in documents
                 if row.get('original_verified') and row.get('archive_verified')}
    ledger = ledger_projection(native)
    bank = reconciliation_projection(native, native.get('partials'))
    invoice_expectations = {filename: expected for filename, expected in FIRST_DOCUMENT_INVOICES.items()
                            if filename in {row['filename'] for row in fixture['mails'][index]['attachments']}}
    invoice_checks = invoice_completion(native, documents, invoice_expectations, bank)
    # Two unequivocal BMW invoice documents and their payments are in this packet.
    # These minimum counts detect a global freeze, not complete accounting accuracy.
    checks = {
        'first_document_email_completed': stage['status'] == 'execution_completed',
        'work_cli_used_successfully': bool(work),
        'source_bound_work_receipts_verified': any(batch['verified_keys'] for batch in batches) and not invalid,
        'every_admitted_original_and_archive_verified': expected <= preserved,
        'at_least_two_posted_invoices': ledger['observed_counts']['posted_invoices'] >= 2,
        'at_least_two_native_bank_invoice_links': bank['readback_available']
            and bank['observed_graph_connected_bank_count'] >= 2 and not bank['partials_with_missing_line_or_move'],
        'no_duplicate_active_source_references': not ledger['duplicate_active_source_refs'],
        'no_unreviewed_native_call_failures': not audit.get('pending_receipts'),
    }
    if invoice_checks:
        checks['all_expected_invoices_posted_paid_source_bound_and_matched'] = all(row['passed'] for row in invoice_checks)
    return {'status': 'passed' if all(checks.values()) else 'failed', 'document_stage_index': index,
        'assertions_passed': all(checks.values()), 'checks': checks,
        'tool_use': {'successful_work_shell_items': len(work), 'successful_records_shell_items': len(queries),
            'new_typed_queries': {'count': len(typed), 'state': 'exercised' if typed else 'not_exercised'},
            'new_saved_query_projections': {'count': len(saved_queries), 'state': 'exercised' if saved_queries else 'not_exercised'},
            'python_json_writer_candidates': [{'id': item['id'], 'command_sha256': hashlib.sha256(item['command'].encode()).hexdigest()}
                                            for item in writers],
            'writer_limit': 'Heuristic flags require inspection: evidence-processing scripts are not automatically request writers.'},
        'verified_work_batches': batches, 'invalid_work_receipt_keys': invalid,
        'expected_original_count': len(expected), 'verified_original_and_archive_count': len(expected & preserved),
        'ledger': ledger, 'native_reconciliation': bank,
        'mechanical_audit_errors': audit.get('errors', []),
        'expected_invoice_completion': invoice_checks,
        'quality_limit': 'Tool/source/native structural assertions only. Counts do not certify treatment, reporting meaning, supported-work completeness or visual coverage.',
        'accounting_calculations': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign', type=Path)
    args = parser.parse_args()
    result = assess(args.campaign)
    save(args.campaign / 'first-document-assertions.json', result)
    print(json.dumps({key: result.get(key) for key in ['status', 'checks', 'tool_use']}))
    if result['status'] != 'passed': raise SystemExit(1)
