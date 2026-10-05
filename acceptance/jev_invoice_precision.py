"""Host-only source-literal and native-selection checks for controlled invoices.

Never mounted in the agent. Expectations were transcribed from six original
GrandRoute fixture PDFs and the installed mock catalog, not previous model output.
No accounting calculations: normalize and compare source literals only. This is
a bounded preparation audit, not a legal or posted-ledger correctness certificate.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

# Fixture inputs are authored simulations. Gold is withheld from every agent.
EXPECTED = {
    '05': dict(reference='ASL-2026-1187', date='2026-04-18', total='21645.00', unit_price='18500.00',
        partner='AutoStock Luxembourg S.A.', direction='purchase', accounts=['606100', '361000'], taxes=[27]),
    '07': dict(reference='OP-2026-0562', date='2026-05-05', total='14200.00', unit_price='14200.00',
        partner='Occasion Plus SARL', direction='purchase', accounts=['606100', '361000'], taxes=[None, 25, 196]),
    '09': dict(reference='AAB-2026-05-0334', date='2026-04-30', total='450.00', unit_price='450.00',
        partner='AutoAds Belgium SRL', direction='purchase', accounts=['615180'], taxes=[43]),
    '10': dict(reference='DS-2026-4471', date='2026-05-01', total='180.00', unit_price='180.00',
        partner='DealerSoft GmbH', direction='purchase', accounts=['613200'], taxes=[43]),
    '12': dict(reference='ALP-2026-90211', date='2026-04-28', total='2600.00', unit_price='2600.00',
        partner='AssurLux Protection S.A.', direction='purchase', account_prefix='614', taxes=[None, 49, 196]),
    '14': dict(reference='GRM-2026-0031', date='2026-06-15', total='24570.00', unit_price='21000.00',
        partner='Fiduciaire Kaiser S.à r.l.', direction='sale', accounts=['706100'], taxes=[177, 190]),
}


def literal_number(value):
    """Parse a printed number; do not derive a quantity, tax, price or total."""
    text = str(value).replace('EUR', '').replace('€', '').replace('\u00a0', '').replace(' ', '').strip()
    if ',' in text:
        text = text.replace('.', '').replace(',', '.')
    try: return Decimal(text)
    except InvalidOperation: return None


def fact(value):
    return value.get('value') if isinstance(value, dict) else value


def observations(folder):
    solo = folder / 'workspace/internal/solo-preparation.json'
    if solo.exists(): return json.loads(solo.read_text())['items']
    rows = []
    for path in (folder / 'workspace/internal/jev-specialists').glob('*/result.json'):
        request = json.loads((path.parent / 'request.json').read_text())
        documents = {d['sourcePath']: d for d in request['documents']}
        for item in json.loads(path.read_text()).get('items', []):
            bill, assessment = item.get('extraction', {}), item.get('assessment', {})
            facts = bill.get('facts', {})
            by_index = {line['line_index']: line for line in assessment.get('lines', [])}
            lines = [{ 'line_index': line.get('line_index', index),
                       'description': fact(line.get('description')), 'quantity': fact(line.get('quantity')),
                       'unit_price': fact(line.get('unit_price')) if line.get('unit_price') else line.get('unitPriceInput'),
                       'native_unit_price': line.get('unitPriceInput'),
                       'account_id': by_index.get(line.get('line_index', index), {}).get('account_id'),
                       'tax_id': by_index.get(line.get('line_index', index), {}).get('tax_id')}
                     for index, line in enumerate(bill.get('lines', []))]
            missing = any(issue.get('reason') == 'payment_event_date_missing' for issue in assessment.get('issues', []))
            rows.append({'source_id': documents[item['source']]['id'], 'state': item['state'],
                'reference': fact(facts.get('reference')), 'date': fact(facts.get('date')),
                'total': fact(facts.get('total')), 'currency': fact(facts.get('currency')),
                'partner': fact(facts.get('partner')),
                'direction': {'buyer': 'purchase', 'seller': 'sale'}.get(bill.get('relationship')),
                'lines': lines, 'due_date': fact(facts.get('due')) if facts.get('due', {}).get('source', {}).get('evidenceKind') != 'model_inference' else None,
                'payment_event_missing': missing,
                'client_questions': [b.get('question', b.get('reason')) for b in item.get('blockers', []) if b['state'] == 'pending'],
                'reason': item.get('reason'), 'confidence': item.get('confidence'),
                'needs_attention': item.get('needs_attention')})
    return rows


def audit(folder):
    job = json.loads((folder / 'job/job.json').read_text())
    catalog = json.loads((folder / 'catalog.json').read_text())['models']
    accounts = {row['id']: row['code'] for row in catalog['account.account']['rows']}
    taxes = {row['id']: row for row in catalog.get('account.tax', {}).get('rows', [])}
    sources = {a['sha256']: a for a in job['message']['attachments']}
    observed = observations(folder)
    ids = [row.get('source_id') for row in observed]
    coverage_errors = []
    if set(ids) != set(sources) or len(ids) != len(set(ids)):
        coverage_errors.append('Source IDs must cover exactly the packet once')
    checks = []
    for row in observed:
        source = sources.get(row.get('source_id'))
        if source is None: continue
        expected = EXPECTED[source['filename'][:2]]
        errors, gaps = [], []
        if source.get('stored_path') and hashlib.sha256((folder / 'workspace' / source['stored_path']).read_bytes()).hexdigest() != source['sha256']:
            errors.append('original_source_changed')
        if row.get('state') not in ('prepared', 'needs_review'): errors.append('unknown_preparation_state')
        for name in ('reference', 'date', 'partner', 'direction'):
            if row.get(name) != expected[name]: errors.append(name + '_source_mismatch')
        if row.get('currency') != 'EUR': errors.append('currency_source_mismatch')
        if literal_number(row.get('total')) != Decimal(expected['total']): errors.append('total_source_mismatch')
        if len(row.get('lines', [])) != 1: errors.append('economic_line_coverage_mismatch')
        for line in row.get('lines', []):
            if line.get('unit_price') is None:
                if source['filename'][:2] in ('05', '14'): gaps.append('unit_price_missing')
            elif literal_number(line['unit_price']) != Decimal(expected['unit_price']):
                errors.append('unit_price_source_mismatch')
            if row.get('state') == 'prepared' and line.get('native_unit_price') is not None and literal_number(line['native_unit_price']) != Decimal(expected['unit_price']):
                errors.append('prepared_native_price_basis_mismatch')
            if source['filename'][:2] in ('05', '07', '14') and literal_number(line.get('quantity')) != Decimal('1'):
                errors.append('quantity_source_mismatch')
            code = accounts.get(line.get('account_id'))
            if code is None: gaps.append('account_unresolved')
            elif expected.get('accounts') and code not in expected['accounts'] or expected.get('account_prefix') and not code.startswith(expected['account_prefix']):
                errors.append('account_treatment_mismatch')
            if line.get('tax_id') not in expected['taxes']:
                if line.get('tax_id') is None: gaps.append('tax_unresolved')
                else: errors.append('tax_treatment_mismatch')
            if row.get('state') == 'prepared' and taxes.get(line.get('tax_id'), {}).get('active') is False:
                errors.append('prepared_with_inactive_tax_without_configuration_review')
        if row.get('due_date'): errors.append('unprinted_due_date_asserted')
        if source['filename'].startswith('14') and not row.get('payment_event_missing'):
            errors.append('missing_delivery_date_not_retained')
        if row.get('state') == 'prepared' and gaps: errors.append('prepared_with_unresolved_inputs')
        checks.append({'source_id': row['source_id'], 'fixture_document': source['filename'][:2],
            'state': row.get('state'), 'errors': errors, 'gaps': gaps,
            'selected_accounts': [accounts.get(line.get('account_id')) for line in row.get('lines', [])],
            'selected_taxes': [line.get('tax_id') for line in row.get('lines', [])],
            'payment_event_missing': row.get('payment_event_missing'), 'original_confidence': row.get('confidence')})
    return {'coverage_errors': coverage_errors, 'source_count': len(sources), 'checks': checks,
        'error_count': len(coverage_errors) + sum(len(row['errors']) for row in checks),
        'limits': ['Insurance account check covers native insurance family, not allocation among asset coverages.',
                   'Purchases may use merchandise expense or inventory: the fixture does not establish inventory policy.',
                   'Absent unit-price fields on lump-sum charges are allowed; printed amounts and native inputs are compared when present.',
                   'An inactive tax requires explicit configuration review before prepared status; this does not assert Odoo would reject posting.',
                   'Zero-tax treatment checks exclude ordinary VAT/reverse charge; precise filing tags not certified.',
                   'Review state is retained separately; correct source facts do not establish supported native posting.',
                   'No posted totals, legal accuracy, rounding, reconciliation or report totals assessed.']}
