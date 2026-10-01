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
