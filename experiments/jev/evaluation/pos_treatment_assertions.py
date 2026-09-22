"""Private evaluator assertions, independent of handler choices and native IDs.

An oracle explicitly declares the expected source-backed treatment. No amounts
are calculated and no source-authoring database IDs are reused.
"""


def relation_id(value):
    return value[0] if isinstance(value, list) and value else value


def retail_fixture_oracle(expected, scenario_name, stage):
    """Reviewed oracle for the prepared retail fixture, never a routing rule."""
    if scenario_name != 'retail':
        return []
    result = []
    for invoice in expected.get('invoices', {}).values():
        source = invoice['source']
        if source['stage'] > stage or not source.get('pos'):
            continue
        # The supplied stock register identifies purchased ACCESS-1 goods
        # resold through these paid receipts; company evidence states PCN and
        # ordinary VAT. Changed fixture semantics require an oracle review.
        if (source.get('kind') != 'sale' or source.get('tax') != '17'
                or source.get('description') != 'Bicycle accessory sale; POS receipt'):
            raise ValueError('Retail POS fixture treatment oracle requires review')
        result.append({'reference': source['id'], 'accountCode': '706100',
                       'taxTemplateSuffix': 'lu_2015_tax_VB-PA-17'})
    return result


def verify_pos_treatments(oracle, snapshot):
    if snapshot.get('scope') != 'complete_tenant_snapshot':
        raise ValueError('Complete tenant snapshot required')
    company = snapshot.get('companyId')
    rows = []
    for expected in oracle:
        result = {'reference': expected['reference'], 'status': 'not_scored'}
        moves = [m for m in snapshot.get('invoices', []) if m.get('ref') == expected['reference']]
        if len(moves) != 1:
            result.update(reason='invoice_identity_unresolved', matches=len(moves))
            rows.append(result)
            continue
        if not {'accounts', 'taxBindings', 'journalItems'} <= snapshot.keys():
            result['reason'] = 'native_treatment_metadata_unavailable'
            rows.append(result)
            continue
        taxes = [b['res_id'] for b in snapshot['taxBindings']
                 if b.get('module') == 'account'
                 and b.get('name') == f"{company}_{expected['taxTemplateSuffix']}"]
        if len(taxes) != 1:
            result.update(reason='native_tax_template_identity_unresolved', matches=len(taxes))
            rows.append(result)
            continue
        accounts = {a['id']: a for a in snapshot['accounts']}
        move = moves[0]
        items = [line for line in snapshot['journalItems'] if relation_id(line.get('move_id')) == move['id']]
        income = [line for line in items
                  if accounts.get(relation_id(line.get('account_id')), {}).get('account_type') in {'income', 'income_other'}]
        mismatches = []
        if move.get('move_type') not in {'out_invoice', 'out_receipt'} or move.get('state') != 'posted':
            mismatches.append('posted_sale_required')
        if len(income) != 1:
            mismatches.append('one_source_sale_line_required')
        for line in income:
            account = accounts[relation_id(line['account_id'])]
            if relation_id(account.get('company_id')) != company or account.get('code') != expected['accountCode']:
                mismatches.append('revenue_account_mismatch')
            if sorted(line.get('tax_ids', [])) != taxes:
                mismatches.append('native_tax_template_mismatch')
        result.update(status='mismatch' if mismatches else 'verified', moveId=move['id'],
                      expectedAccountCode=expected['accountCode'], expectedTaxTemplate=expected['taxTemplateSuffix'],
                      nativeTaxId=taxes[0], issues=mismatches,
                      observedLines=[{'id': line['id'], 'accountId': relation_id(line['account_id']),
                                      'taxIds': line.get('tax_ids', [])} for line in income])
        rows.append(result)
    return rows
