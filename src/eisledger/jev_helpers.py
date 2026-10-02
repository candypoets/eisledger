"""Selected JEV execution invariants behind the ordinary tenant workbench.

Adapted from JEV packages/tenant-workflows/accounting/workflows/reconcile.mjs
(reconcileItems). No event graph, classifier, scheduler or calculation engine.
"""
import json
import re
from .accounting_workbench import MODEL, bound_sources, transport_contract


FIELDS = ['company_id','move_id','account_id','partner_id','currency_id','parent_state',
          'reconciled','amount_residual','amount_residual_currency','full_reconcile_id',
          'matched_debit_ids','matched_credit_ids']


def rid(value):
    return value[0] if isinstance(value,list) and value else value or False


def reconcile_items(client, selection, workspace):
    """Sol selects/proves the relationship; JEV's structural guards execute it.

    Native apply provides atomic source-bound receipts and uncertain-outcome
    recovery; readbacks preserve native partial/full results without arithmetic.
    """
    if set(selection) != {'key','sources','item_ids','require_full'}:
        raise ValueError('Selection needs key, sources, item_ids, require_full')
    ids = selection['item_ids']
    if (not isinstance(ids,list) or not 2<=len(ids)<=100 or len(ids)!=len(set(ids))
            or any(type(x) is not int or x<=0 for x in ids) or type(selection['require_full']) is not bool):
        raise ValueError('Select 2..100 distinct positive native item IDs and explicit require_full')
    if not isinstance(selection['key'],str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}',selection['key']):
        raise ValueError('Stable source-bound key required')
    bound_sources([{'sources':selection['sources']}],workspace)
    intent = transport_contract().digest(selection)
    status = client.execute_kw(MODEL,'status',[],{'keys':[selection['key']]})
    previous = status['operations']
    if previous:
        request = client.execute_kw('eisledger.accounting.operation','read',[[previous[0]['id']],['request_json']],{})
        request = json.loads(request[0]['request_json'])
        if request['steps'][0]['kwargs'].get('context',{}).get('workbench_selection_sha256') != intent:
            raise ValueError('Idempotency key belongs to a different source selection; no mutation')
        if previous[0]['state']!='verified':
            return {'owner':'review','reason':'prior_selected_reconciliation_blocked','receipt':previous[0],'mutation_performed':False}
    companies = client.execute_kw('res.company','search_read',[[]],{'fields':['id'],'limit':2})
    if len(companies)!=1:
        raise ValueError('Selected execution needs exactly one visible tenant company')
    company = companies[0]['id']
    before = client.execute_kw('account.move.line','read',[ids,FIELDS],{})
    mismatch = (len(before)!=len(ids) or {r['id'] for r in before}!=set(ids)
        or any(rid(r['company_id'])!=company or r['parent_state']!='posted' for r in before)
        or any(len({rid(r[field]) for r in before})!=1 for field in ('account_id','partner_id','currency_id')))
    if mismatch:
        return {'owner':'internal','reason':'selected_reconciliation_helper_relationship_mismatch',
                'native_capability':'not_assessed','generic_native_api_available':True,'mutation_performed':False}
    account = client.execute_kw('account.account','read',[[rid(before[0]['account_id'])],['company_id','reconcile']],{})
    if len(account)!=1 or rid(account[0]['company_id'])!=company or not account[0]['reconcile']:
        return {'owner':'internal','reason':'selected_reconciliation_helper_requires_native_reconcile_flag',
                'native_capability':'not_assessed','generic_native_api_available':True,'mutation_performed':False}
    def complete(rows):
        return (all(r['reconciled'] and r['amount_residual']==0 and r['amount_residual_currency']==0
                    and r['full_reconcile_id'] for r in rows)
                and len({rid(r['full_reconcile_id']) for r in rows})==1)
    already = complete(before)
    if previous:
        return {'status':'existing_full_reconciliation' if already else 'existing_native_reconciliation',
                'receipt':previous[0],'readbacks':before,'mutation_performed':False}
    if not already and any(r['reconciled'] for r in before):
        return {'owner':'review','reason':'selected_items_already_reconciled_require_review','readbacks':before,'mutation_performed':False}
    expected = {'company_id':company,'account_id':rid(before[0]['account_id']),
                'partner_id':rid(before[0]['partner_id']),'currency_id':rid(before[0]['currency_id']),
                'parent_state':'posted'}
    if selection['require_full'] or already:
        expected.update(reconciled=True,amount_residual=0,amount_residual_currency=0)
    op = {'key':selection['key'],'sources':selection['sources'],
          'steps':[{'id':'selected','model':'account.move.line','method':'read' if already else 'reconcile',
                    'args':[ids,FIELDS] if already else [ids],
                    'kwargs':{'context':{'workbench_selection_sha256':intent}}}],
          'verify':[{'model':'account.move.line','ids':ids,'fields':FIELDS,'expected':expected}]}
    receipt = client.execute_kw(MODEL,'apply',[[op]],{})
    native = receipt['receipts'][0]
    rows = native.get('readbacks',[{}])[0].get('records',[])
    # Only native flags/residuals and shared native reconciliation identity;
    # no balance arithmetic, conversion or independently inferred settlement.
    state = ('fully_reconciled_native' if rows and complete(rows) else 'partially_reconciled_native') if native['state']=='verified' else 'blocked_native'
    return {'receipts':receipt['receipts'],'status':state,
            'mutation_requested':not already,'intent_sha256':intent}


def validate_bank_selection(selection):
    """Pure shape validation shared by single and batched selected relationships."""
    required = {'key','sources','bank_id','counterpart_id','item_ids','account_id','partner_id','require_full'}
    if not isinstance(selection,dict) or set(selection)!=required:
        raise ValueError('Bank selection needs key,sources,bank_id,counterpart_id,item_ids,account_id,partner_id,require_full')
    for name in ('bank_id','counterpart_id','account_id','partner_id'):
        if type(selection[name]) is not int or selection[name]<=0:
            raise ValueError('Select actual positive native bank/item/account/partner IDs')
    ids=selection['item_ids']
    if (not isinstance(ids,list) or not 1<=len(ids)<=99 or len(ids)!=len(set(ids))
            or any(type(x) is not int or x<=0 for x in ids) or selection['counterpart_id'] in ids
            or type(selection['require_full']) is not bool):
        raise ValueError('Select distinct actual items and explicit require_full')
    if not isinstance(selection['key'],str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}',selection['key']):
        raise ValueError('Stable source-bound key required')


def match_banks(client, selection, workspace, checkpoint=None):
    """Execute Sol's pre-decided matches with unchanged per-source JEV guards.

    All local selections and source bytes are checked before the first RPC. Each
    native operation retains its own atomic receipt and recovery key. Dispatch
    is sequential; an unexpected/uncertain RPC stops immediately, never retries.
    A caller checkpoint persists each completed outcome before the next match.
    """
    if not isinstance(selection, dict) or set(selection) != {'matches'}:
        raise ValueError('Bank batch needs matches only')
    matches = selection['matches']
    if not isinstance(matches, list) or not 1 <= len(matches) <= 100:
        raise ValueError('Select 1..100 explicit source-bound bank relationships')
    for match in matches:
        validate_bank_selection(match)
    for field in ('key', 'bank_id', 'counterpart_id'):
        if len({match[field] for match in matches}) != len(matches):
            raise ValueError('Each bank batch needs distinct keys, bank IDs and counterpart IDs')
    bound_sources(matches, workspace)
    items, receipts, checkpoints = [], [], []
    for index, match in enumerate(matches, 1):
        outcome = match_bank(client, match, workspace)
        item = {'key': match['key'], 'bank_id': match['bank_id'], 'outcome': outcome}
        if checkpoint is not None:
            checkpoints.append(checkpoint(index, item))
        items.append(item)
        # Keep exact receipt envelopes. Saved recovered status receipts are
        # normalized by the same source-audit reader as single-match results.
        from .workbench_receipts import native_receipts
        if outcome.get('receipts') or outcome.get('receipt'):
            receipts.extend(native_receipts(outcome))
    return {'items': items, 'receipts': receipts, 'checkpoints': checkpoints,
            'selection_count': len(matches), 'dispatch': 'sequential atomic native matches; no retry'}


def match_bank(client, selection, workspace):
    """Execute an explicitly selected bank relationship, without amount math.

    JEV's ledger-item guards plus the existing proven native suspense-line
    reclassification batch. Unsupported shapes remain helper gaps; generic
    native APIs remain available. Every mutation is verified atomically in Odoo.
    """
    validate_bank_selection(selection)
    ids = selection['item_ids']
    bound_sources([{'sources':selection['sources']}],workspace)
    intent=transport_contract().digest(selection)
    previous=client.execute_kw(MODEL,'status',[],{'keys':[selection['key']]})['operations']
    if previous:
        request=client.execute_kw('eisledger.accounting.operation','read',[[previous[0]['id']],['request_json']],{})
        request=json.loads(request[0]['request_json'])
        if request['steps'][0]['kwargs'].get('context',{}).get('workbench_selection_sha256')!=intent:
            raise ValueError('Idempotency key belongs to different source selection; no mutation')
        if previous[0]['state']!='verified':
            return {'owner':'review','reason':'prior_bank_selection_blocked','receipt':previous[0],'mutation_performed':False}
    def gap(reason):
        return {'owner':'internal','reason':reason,'native_capability':'not_assessed',
                'generic_native_api_available':True,'mutation_performed':False}
    companies=client.execute_kw('res.company','search_read',[[]],{'fields':['id'],'limit':2})
    if len(companies)!=1:
        return gap('bank_helper_requires_exactly_one_visible_company')
    company=companies[0]['id']
    bank=client.execute_kw('account.bank.statement.line','read',[[selection['bank_id']],
        ['company_id','move_id','journal_id','partner_id','payment_ref','date','amount','is_reconciled']],{})
    if (len(bank)!=1 or bank[0]['id']!=selection['bank_id'] or rid(bank[0]['company_id'])!=company
            or rid(bank[0]['partner_id'])!=selection['partner_id']):
        return gap('bank_helper_record_identity_mismatch')
    bank=bank[0]
    journal=client.execute_kw('account.journal','read',[[rid(bank['journal_id'])],
        ['company_id','default_account_id','suspense_account_id']],{})
    if len(journal)!=1 or rid(journal[0]['company_id'])!=company:
        return gap('bank_helper_journal_identity_mismatch')
    journal=journal[0]
    amount_fields=['balance','debit','credit','amount_currency']
    fields=FIELDS+amount_fields
    items=client.execute_kw('account.move.line','read',[ids,fields],{})
    bank_items=client.execute_kw('account.move.line','search_read',[[['move_id','=',rid(bank['move_id'])]]],
        {'fields':fields,'limit':4})
    counterpart=[r for r in bank_items if r['id']==selection['counterpart_id']]
    if (len(items)!=len(ids) or {r['id'] for r in items}!=set(ids) or len(counterpart)!=1
            or len(bank_items)!=2 or any(rid(r['company_id'])!=company or r['parent_state']!='posted' for r in items+bank_items)
            or any(rid(r['account_id'])!=selection['account_id'] or rid(r['partner_id'])!=selection['partner_id'] for r in items)
            or len({rid(r['currency_id']) for r in items+bank_items})!=1):
        return gap('bank_helper_selected_relationship_or_currency_mismatch')
    counterpart=counterpart[0]
    liquidity=[r for r in bank_items if r['id']!=counterpart['id']][0]
    if (rid(liquidity['account_id'])!=rid(journal['default_account_id'])
            or rid(counterpart['account_id']) not in {rid(journal['suspense_account_id']),selection['account_id']}):
        return gap('bank_helper_requires_selected_suspense_counterpart_and_unchanged_liquidity')
    account=client.execute_kw('account.account','read',[[selection['account_id']],['company_id','reconcile']],{})
    if len(account)!=1 or rid(account[0]['company_id'])!=company or not account[0]['reconcile']:
        return gap('bank_helper_requires_native_reconcilable_selected_account')
    def full(rows):
        return (all(r['reconciled'] and r['amount_residual']==0 and r['amount_residual_currency']==0
                    and r['full_reconcile_id'] for r in rows)
                and len({rid(r['full_reconcile_id']) for r in rows})==1)
    group=items+[counterpart]
    complete=full(group)
    if previous:
        if (not bank['is_reconciled'] or rid(counterpart['account_id'])!=selection['account_id']
                or rid(counterpart['partner_id'])!=selection['partner_id'] or selection['require_full'] and not complete):
            return {'owner':'review','reason':'prior_verified_bank_selection_current_readback_changed',
                    'receipt':previous[0],'readbacks':group,'mutation_performed':False}
        return {'status':'existing_full_reconciliation' if complete else 'existing_native_partial_reconciliation',
                'receipt':previous[0],'bank':bank,'readbacks':group,'mutation_performed':False}
    if bank['is_reconciled'] or any(r['reconciled'] for r in group):
        return {'owner':'review','reason':'bank_or_items_already_matched_inspect_prior_source_identity',
                'bank':bank,'readbacks':group,'mutation_performed':False}
    expected={'company_id':company,'account_id':selection['account_id'],
              'partner_id':selection['partner_id'],'currency_id':rid(counterpart['currency_id']),'parent_state':'posted'}
    if selection['require_full']:
        expected.update(reconciled=True,amount_residual=0,amount_residual_currency=0)
    checks=[{'model':'account.move.line','ids':ids+[counterpart['id']],'fields':fields,'expected':expected},
        {'model':'account.bank.statement.line','ids':[bank['id']], 'fields':list(bank),
         'expected':{k:rid(v) if k.endswith('_id') else v for k,v in {**bank,'is_reconciled':True}.items()}}]
    checks.append({'model':'account.partial.reconcile','ids':[{'$ref':'links','path':[0,'id']}],
                   'fields':['debit_move_id','credit_move_id','amount','max_date'],'expected':{}})
    # Copy native observed amounts verbatim; no balance, allocation or FX math.
    for row in items+bank_items:
        unchanged={name:row[name] for name in amount_fields}
        if row['id']==liquidity['id']:
            unchanged.update(account_id=rid(row['account_id']),partner_id=rid(row['partner_id']))
        checks.append({'model':'account.move.line','ids':[row['id']],
                       'fields':list(unchanged),'expected':unchanged})
    op={'key':selection['key'],'sources':selection['sources'],
        'steps':[{'id':'selected','model':'account.move','method':'write',
            'args':[[rid(bank['move_id'])],{'line_ids':[[1,counterpart['id'],
                    {'account_id':selection['account_id'],'partner_id':selection['partner_id']}]]}],
            'kwargs':{'context':{'workbench_selection_sha256':intent}}},
            {'id':'match','model':'account.move.line','method':'reconcile','args':[ids+[counterpart['id']]],'kwargs':{}},
            {'id':'links','model':'account.partial.reconcile','method':'search_read',
             'args':[['|','&',['debit_move_id','=',counterpart['id']],['credit_move_id','in',ids],
                      '&',['credit_move_id','=',counterpart['id']],['debit_move_id','in',ids]]],
             'kwargs':{'fields':['id'],'limit':100}}],
        'verify':checks}
    validate=transport_contract().validate_operations([op])
    result=client.execute_kw(MODEL,'apply',[validate],{})
    receipt=result['receipts'][0]
    rows=receipt.get('readbacks',[{}])[0].get('records',[])
    state=('fully_reconciled_native' if rows and full(rows) else 'partially_reconciled_native') if receipt['state']=='verified' else 'blocked_native'
    return {'receipts':result['receipts'],'status':state,'intent_sha256':intent}
