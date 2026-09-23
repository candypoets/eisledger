"""Check finalized matching claims against captured native journal-item links.

Controller-only, read-only. This verifies selected counterparts, not accounting
arithmetic, every unmatched movement, or historical states after later reversals.
"""

import re


def reference_anchor(text, reference):
    return bool(reference) and re.search(r"(?<![^\W_])" + re.escape(reference) + r"(?![^\W_])", text, re.IGNORECASE) is not None


def verify_reconciled_outcomes(events, job_id, native):
    def rid(value):
        return value[0] if isinstance(value, list) else value

    items = {row['id']: row for row in native['journalItems']}
    banks = {row['id']: row for row in native['bank']}
    invoices = {row['id']: row for row in native.get('invoices', [])}
    checked, unverified, recovered = [], [], []
    for event in events:
        if event['kind'] not in {'invoice.reconciled', 'credit_note.reconciled'} or event['tags'].get('run_id') != job_id or event['bucket'] != 'finalized':
            continue
        content = event['content']
        for applied in content.get('applied', []):
            bank = banks[applied['bankLineId']]
            bank_items = [item for item in items.values() if rid(item['move_id']) == rid(bank['move_id'])]
            selected = applied['reconciliation'].get('item_ids')
            if selected is None and applied['reconciliation'].get('status') == 'already_reconciled':
                move = invoices.get(content.get('moveId'))
                invoice_items = [item for item in items.values() if rid(item['move_id']) == content.get('moveId')]
                invoice_links = {link for item in invoice_items for link in item['matched_debit_ids'] + item['matched_credit_ids']}
                bank_links = {link for item in bank_items for link in item['matched_debit_ids'] + item['matched_credit_ids']}
                shared = sorted(invoice_links & bank_links)
                if (move and move.get('state') == 'posted' and move.get('amount_residual') == 0
                        and bank.get('is_reconciled') is not False
                        and reference_anchor(bank.get('payment_ref', ''), move.get('ref')) and shared):
                    checked.append({'eventId': event['id'], 'invoiceMoveId': move['id'], 'bankLineId': bank['id'],
                                    'status': 'already_reconciled', 'nativePartialReconcileIds': shared,
                                    'reportedPartial': False})
                else:
                    unverified.append({'eventId': event['id'], 'bankLineId': bank['id'],
                                       'reason': 'Already-reconciled applied outcome lacks an anchored native bank settlement link and zero-residual posted move'})
                continue
            assert selected, 'Reconciliation outcome has no selected native items'
            assert any(rid(items[item_id]['move_id']) == content['moveId'] for item_id in selected), 'Selected items omit the claimed invoice'
            for item_id in selected:
                invoice_item = items[item_id]
                selected_move = rid(invoice_item['move_id'])
                if selected_move != content['moveId']:
                    invoice = invoices.get(selected_move)
                    assert invoice and reference_anchor(bank.get('payment_ref', ''), invoice.get('ref')), 'Additional selected invoice lacks a bank reference anchor'
                invoice_links = set(invoice_item['matched_debit_ids'] + invoice_item['matched_credit_ids'])
                bank_links = {link for item in bank_items for link in item['matched_debit_ids'] + item['matched_credit_ids']}
                matched = sorted(invoice_links & bank_links)
                assert matched, 'No native reconciliation link joins the selected invoice and bank movement'
                checked.append({'eventId': event['id'], 'invoiceMoveId': selected_move, 'invoiceItemId': item_id,
                                'bankLineId': bank['id'], 'nativePartialReconcileIds': matched,
                                'reportedPartial': applied['reconciliation'].get('partial')})
        if not content.get('applied') and content.get('status') == 'already_reconciled':
            recovered.append(event)
        elif not content.get('applied'):
            unverified.append({'eventId': event['id'], 'reason': 'No applied links in outcome; not scored by this check'})
    for event in recovered:
        move = invoices.get(event['content'].get('moveId'))
        invoice_items = [item for item in items.values() if rid(item['move_id']) == event['content'].get('moveId')]
        invoice_links = {link for item in invoice_items for link in item['matched_debit_ids'] + item['matched_credit_ids']}
        native_links = []
        for bank in banks.values():
            if not (move and reference_anchor(bank.get('payment_ref', ''), move.get('ref'))):
                continue
            bank_items = [item for item in items.values() if rid(item['move_id']) == rid(bank['move_id'])]
            shared = invoice_links & {link for item in bank_items for link in item['matched_debit_ids'] + item['matched_credit_ids']}
            if shared:
                native_links.append({'bankLineId': bank['id'], 'nativePartialReconcileIds': sorted(shared)})
        if move and move.get('state') == 'posted' and move.get('amount_residual') == 0 and native_links:
            checked.append({'eventId': event['id'], 'invoiceMoveId': move['id'], 'status': 'already_reconciled', 'nativeLinks': native_links, 'reportedPartial': False})
        else:
            unverified.append({'eventId': event['id'], 'reason': 'Already-reconciled outcome lacks an anchored native bank settlement link and zero-residual posted move'})
    return {'verifiedLinks': len(checked), 'partialSteps': sum(row['reportedPartial'] is True for row in checked),
            'unverifiedOutcomes': unverified, 'links': checked}
