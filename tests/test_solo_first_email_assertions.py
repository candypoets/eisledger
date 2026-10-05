"""Offline assertion admission: do not mistake outputs/counts for tool proof."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'acceptance'))
from solo_first_email_assertions import assess
from eisledger.accounting_workbench import transport_contract


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def campaign(tmp_path):
    root = tmp_path / 'campaign'
    put(root / 'sources/grandroute.json', {'mails': [{'attachments': []}, {'attachments': [
        {'filename': 'source.pdf', 'sha256': 'a' * 64}]}]})
    folder = root / 'grandroute/candidate'
    put(folder / 'manifest.json', {'stages': [{'index': 1, 'job_directory': 'job-02', 'status': 'execution_completed'}]})
    job = folder / 'job-02'
    put(job / 'evidence-audit.json', {'sources': {'documents': [
        {'source_path': 'inbox/source.pdf', 'sha256': 'a' * 64, 'original_verified': True, 'archive_verified': True}]},
        'pending_receipts': [], 'errors': []})
    put(job / 'after.json', {'moves': [
        {'id': 1, 'move_type': 'in_invoice', 'state': 'posted', 'ref': 'BUY'},
        {'id': 2, 'move_type': 'out_invoice', 'state': 'posted', 'ref': 'SELL'},
        {'id': 3, 'move_type': 'entry', 'state': 'posted'},
        {'id': 4, 'move_type': 'entry', 'state': 'posted'}],
        'bank': [{'id': 1, 'move_id': [3, 'Bank A']}, {'id': 2, 'move_id': [4, 'Bank B']}],
        'lines': [{'id': 1, 'move_id': [1, 'BUY']}, {'id': 2, 'move_id': [2, 'SELL']},
                  {'id': 3, 'move_id': [3, 'Bank A']}, {'id': 4, 'move_id': [4, 'Bank B']}],
        'partials': [{'id': 1, 'debit_move_id': [1, 'A'], 'credit_move_id': [3, 'B']},
                     {'id': 2, 'debit_move_id': [2, 'C'], 'credit_move_id': [4, 'D']}]})
    event = {'type': 'item.completed', 'item': {'id': 'item_1', 'type': 'command_execution',
        'exit_code': 0, 'command': 'eisledger-odoo work - --output internal/work-01'}}
    (job / 'codex-events.jsonl').write_text(json.dumps(event) + '\n')
    work = job / 'frozen-evidence/internal/work-01'
    operation = {'key': 'create-v1', 'sources': [{'reference': 'inbox/source.pdf', 'sha256': 'a' * 64}]}
    put(work / 'request.json', {'operations': [operation]})
    put(work / 'receipts.json', {'receipts': [{'key': 'create-v1', 'state': 'verified',
        'request_sha256': transport_contract().digest(operation), 'readbacks': [{'model': 'account.move', 'records': [{'id': 1}]}]}]})
    (work / 'commands.txt').write_text('retained test input')
    return root, job, work


def test_native_work_pass_does_not_claim_new_query_flags_were_exercised(campaign):
    root, job, work = campaign
    result = assess(root)
    assert result['assertions_passed']
    assert result['tool_use']['new_typed_queries']['state'] == 'not_exercised'
    assert result['tool_use']['new_saved_query_projections']['state'] == 'not_exercised'
    assert not result['accounting_calculations']


def test_wrong_request_digest_fails_even_with_successful_command_and_posted_counts(campaign):
    root, job, work = campaign
    path = work / 'receipts.json'
    value = json.loads(path.read_text())
    value['receipts'][0]['request_sha256'] = 'b' * 64
    put(path, value)
    result = assess(root)
    assert result['status'] == 'failed'
    assert not result['checks']['source_bound_work_receipts_verified']


def test_cleared_flags_do_not_replace_actual_reconciliation_edges(campaign):
    root, job, work = campaign
    path = job / 'after.json'
    native = json.loads(path.read_text())
    native['partials'] = []
    for row in native['bank']: row['is_reconciled'] = True
    put(path, native)
    assert not assess(root)['checks']['at_least_two_native_bank_invoice_links']


def test_bad_archive_or_pending_receipt_cannot_pass(campaign):
    root, job, work = campaign
    path = job / 'evidence-audit.json'
    audit = json.loads(path.read_text())
    audit['sources']['documents'][0]['archive_verified'] = False
    audit['pending_receipts'] = ['uncertain-call']
    put(path, audit)
    result = assess(root)
    assert result['status'] == 'failed'
    assert not result['checks']['every_admitted_original_and_archive_verified']
    assert not result['checks']['no_unreviewed_native_call_failures']


@pytest.mark.parametrize('fault', [None, 'draft', 'unpaid', 'missing', 'unbound', 'no_edge'])
def test_expected_notary_invoice_cannot_hide_behind_two_posted_invoices(campaign, fault):
    root, job, _ = campaign
    filename = '04_Facture_Notaire_Frais_Droits_Enregistrement.pdf'
    path = root / 'sources/grandroute.json'
    fixture = json.loads(path.read_text()); fixture['mails'][1]['attachments'].append({'filename': filename, 'sha256': 'b' * 64}); put(path, fixture)
    path = job / 'evidence-audit.json'; audit = json.loads(path.read_text())
    audit['sources']['documents'].append({'source_path': 'inbox/' + filename, 'sha256': 'b' * 64,
        'original_verified': True, 'archive_verified': True, 'native_links': [{'source_bound': fault != 'unbound',
            'receipt_file_verified': True, 'readback_records': [{'model': 'account.move', 'ids': [5]}]}]})
    put(path, audit)
    path = job / 'after.json'; native = json.loads(path.read_text())
    if fault != 'missing':
        native['moves'].append({'id': 5, 'ref': 'NOT-2026-3391', 'move_type': 'in_invoice',
            'state': 'draft' if fault == 'draft' else 'posted', 'payment_state': 'not_paid' if fault == 'unpaid' else 'paid', 'amount_residual': 0})
        native['lines'].append({'id': 5, 'move_id': [5, 'NOTARY']})
        if fault != 'no_edge':
            native['partials'].append({'id': 3, 'debit_move_id': [3, 'Bank'], 'credit_move_id': [5, 'Notary']})
    put(path, native)
    result = assess(root)
    assert result['checks']['at_least_two_posted_invoices']
    assert result['checks']['all_expected_invoices_posted_paid_source_bound_and_matched'] is (fault is None)
    assert result['expected_invoice_completion'][0]['reference'] == 'NOT-2026-3391'
