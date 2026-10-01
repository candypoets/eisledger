"""JEV helper execution/recovery on an owned disposable native ledger only."""
import argparse
import hashlib
import json
from pathlib import Path
from eisledger.jev_helpers import reconcile_items
from eisledger.odoo import OdooProvisioningError
from goal_matched_benchmark import ROOT, client_for, save


def run(state):
    state=state.resolve()
    if not state.is_relative_to(ROOT/'runtime'):
        raise ValueError('Owned disposable state required')
    meta=json.loads((state/'manifest.json').read_text())
    if meta['purpose']!='fresh disposable goal tests':
        raise ValueError('Disposable ownership proof required')
    client=client_for(state)
    def rpc(model,method,args,kwargs=None):
        return client.execute_kw(model,method,args,kwargs or {})
    contract=rpc('eisledger.accounting.workbench','contract',[])
    assert contract['schema_version']==1 and 'apply_schema' in contract
    accounts=rpc('account.account','search_read',[[['account_type','=','asset_receivable']]],{'fields':['code','reconcile'],'limit':1})
    cash=rpc('account.account','search_read',[[['account_type','=','asset_cash']]],{'fields':['code'],'limit':1})
    journals=rpc('account.journal','search_read',[[['type','=','general']]],{'fields':['name'],'limit':1})
    source=state/'helper-source.txt'
    source.write_text('TEST ONLY: party Synthetic selected relationship. Journal entry HELPER-A on 2026-08-10: selected party receivable debit EUR 50, bank credit EUR 50. '
                      'HELPER-B on 2026-08-11: bank debit EUR 50, same party receivable credit EUR 50. '
                      'These two receivable items concern the same explicit relationship and fully clear. Odoo owns all calculations.\n')
    sources=[{'reference':'helper-source.txt','sha256':hashlib.sha256(source.read_bytes()).hexdigest()}]
    steps=[{'id':'party','model':'res.partner','method':'create','args':[{'name':'Synthetic selected relationship'}],'kwargs':{}}]
    checks=[{'model':'res.partner','ids':[{'$ref':'party'}],'fields':['name'],'expected':{'name':'Synthetic selected relationship'}}]
    for label,day,debit,credit in [('A','2026-08-10',50,0),('B','2026-08-11',0,50)]:
        # Both debit/credit legs are independently explicit fixture inputs above.
        values={'ref':'HELPER-'+label,'date':day,'journal_id':journals[0]['id'],
            'line_ids':[[0,0,{'name':'Source receivable','partner_id':{'$ref':'party'},'account_id':accounts[0]['id'],'debit':debit,'credit':credit}],
                        [0,0,{'name':'Source bank','account_id':cash[0]['id'],'debit':credit,'credit':debit}]]}
        steps.extend([{'id':label,'model':'account.move','method':'create','args':[values],'kwargs':{}},
                      {'id':'post'+label,'model':'account.move','method':'action_post','args':[[{'$ref':label}]],'kwargs':{}}])
        checks.append({'model':'account.move','ids':[{'$ref':label}],'fields':['ref','state','line_ids'],
                       'expected':{'ref':'HELPER-'+label,'state':'posted'}})
    setup=rpc('eisledger.accounting.workbench','apply',[[{'key':'helper:setup','sources':sources,'steps':steps,'verify':checks}]])
    assert setup['receipts'][0]['state']=='verified'
    ids=rpc('account.move.line','search',[[['move_id.ref','in',['HELPER-A','HELPER-B']],['account_id','=',accounts[0]['id']]]])
    selection={'key':'helper:selected-full','sources':sources,'item_ids':ids,'require_full':True}
    original=client.execute_kw
    def lose_after_commit(model,method,args,kwargs):
        result=original(model,method,args,kwargs)
        if model=='eisledger.accounting.workbench' and method=='apply':
            raise OdooProvisioningError('Test response lost after verified native commit')
        return result
    client.execute_kw=lose_after_commit
    try:
        reconcile_items(client,selection,state)
        raise AssertionError('Expected simulated lost response')
    except OdooProvisioningError:
        pass
    client.execute_kw=original
    recovered=reconcile_items(client,selection,state)
    assert recovered['status']=='existing_full_reconciliation' and not recovered['mutation_performed']
    assert rpc('eisledger.accounting.operation','search_count',[[['key','=',selection['key']]]])==1
    changed={**selection,'require_full':False}
    try:
        reconcile_items(client,changed,state)
        raise AssertionError('Changed source intent cannot reuse the key')
    except ValueError as exc:
        assert 'different source selection' in str(exc)
    report={'status':'passed','native_public_contract':True,'selected_items':ids,
            'native_full_readbacks':recovered['readbacks'],'lost_response_recovered_without_reconcile_replay':True,
            'one_native_operation_receipt':True,'changed_intent_rejected':True,'no_model_classification':True}
    save(state/'helper-regression.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='native_full_readbacks'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('state',type=Path)
    run(parser.parse_args().state)
