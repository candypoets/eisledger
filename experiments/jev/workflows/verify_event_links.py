"""Check finalized matching claims against captured native journal-item links.

Controller-only, read-only. This verifies selected counterparts, not accounting
arithmetic, every unmatched movement, or historical states after later reversals.
"""

def verify_reconciled_outcomes(events, job_id, native):
    def rid(value):
        return value[0] if isinstance(value, list) else value

    items = {row['id']: row for row in native['journalItems']}
    banks = {row['id']: row for row in native['bank']}
    checked, unverified = [], []
    for event in events:
        if event['kind'] not in {'invoice.reconciled', 'credit_note.reconciled'} or event['tags'].get('run_id') != job_id or event['bucket'] != 'finalized':
            continue
        content = event['content']
        for applied in content.get('applied', []):
            bank = banks[applied['bankLineId']]
            bank_items = [item for item in items.values() if rid(item['move_id']) == rid(bank['move_id'])]
            selected = applied['reconciliation']['item_ids']
            assert selected, 'Reconciliation outcome has no selected native items'
            for item_id in selected:
                invoice_item = items[item_id]
                assert rid(invoice_item['move_id']) == content['moveId'], 'Selected item belongs to another invoice'
                invoice_links = set(invoice_item['matched_debit_ids'] + invoice_item['matched_credit_ids'])
                bank_links = {link for item in bank_items for link in item['matched_debit_ids'] + item['matched_credit_ids']}
                matched = sorted(invoice_links & bank_links)
                assert matched, 'No native reconciliation link joins the selected invoice and bank movement'
                checked.append({'eventId': event['id'], 'invoiceMoveId': content['moveId'], 'invoiceItemId': item_id,
                                'bankLineId': bank['id'], 'nativePartialReconcileIds': matched,
                                'reportedPartial': applied['reconciliation'].get('partial')})
        if not content.get('applied'):
            unverified.append({'eventId': event['id'], 'reason': 'No applied links in outcome; not scored by this check'})
    return {'verifiedLinks': len(checked), 'partialSteps': sum(row['reportedPartial'] is True for row in checked),
            'unverifiedOutcomes': unverified, 'links': checked}
