"""Generic recipes/JEV bank guards on explicitly owned disposable Odoo state."""
import argparse
import hashlib
import json
from pathlib import Path
from eisledger.workbench_recipes import compile_records
from eisledger.jev_helpers import match_bank
from eisledger.odoo import OdooProvisioningError
from goal_matched_benchmark import ROOT, client_for, save


def run(state):
    state=state.resolve()
    if not state.is_relative_to(ROOT/'runtime') or json.loads((state/'manifest.json').read_text())['purpose']!='fresh disposable goal tests':
        raise ValueError('Explicit owned disposable state required')
    client=client_for(state)
    def rpc(model,method,args,kwargs=None):
        return client.execute_kw(model,method,args,kwargs or {})
    if rpc('account.move','search_count',[[['ref','in',['RECIPE-CREDIT','RECIPE-INVOICE','RECIPE-BLOCKED']]]]):
        raise ValueError('Native regression is one-use: inspect retained outcomes instead of replaying')
    source=state/'recipe-source.txt'
    source.write_text('TEST / SIMULATION. Source party Recipe Source Party. '
        'RECIPE-CREDIT issued 2026-08-21: two separate ordinary domestic service lines, each quantity 1, unit price EUR 100, printed tax EUR 17, printed gross EUR 117; printed net EUR 200, VAT EUR 34, gross EUR 234. Refund paid through bank signed EUR -234, exact RECIPE-CREDIT reference. '
        'RECIPE-INVOICE issued 2026-08-22: one service, quantity 1, unit price EUR 200, printed net EUR 200, VAT EUR 34, gross EUR 234. Bank signed EUR 100 is a partial receipt explicitly linked to RECIPE-INVOICE. Printed remaining balance EUR 134. '
        'RECIPE-BLOCKED is the intentionally contradictory regression source: same inputs but impossible comparison gross EUR 999, requiring atomic rollback. Independently supported party Recipe Unaffected must still be created. All calculations belong to Odoo.\n')
    sources=[{'reference':source.name,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}]
    sale=rpc('account.account','search_read',[[['code','=','703300']]],{'fields':['id']})[0]['id']
    tax=rpc('account.tax','search_read',[[['type_tax_use','=','sale'],['name','=','17% S']]],{'fields':['id'],'limit':1})[0]['id']
    company=rpc('res.company','search_read',[[]],{'fields':['currency_id']})[0]
    journals=rpc('account.journal','search_read',[[['type','=','bank']]],{'fields':['suspense_account_id'],'limit':1})
    journal=journals[0]
    def record(key,model,values,expected=None,ids=None,actions=None):
        return {'key':key,'sources':sources,'model':model,'ids':ids,'values':values,
                'actions':actions or [],'expected':expected or {}}
    def invoice(ref,day,kind,price,lines,partner=None):
        value=record('recipe:'+ref,'account.move',{'ref':ref,'move_type':kind,'invoice_date':day,'date':day,
            'currency_id':company['currency_id'][0],'invoice_line_ids':[[0,0,{'name':'Source service '+str(i+1),
                'quantity':1,'price_unit':price,'account_id':sale,'tax_ids':[[6,0,[tax]]]}] for i in range(lines)]},
            {'state':'posted','amount_untaxed':200,'amount_tax':34,'amount_total':234},actions=['action_post'])
        if partner is None:
            value['related']={'partner_id':{'model':'res.partner','values':{'name':'Recipe Source Party'},'expected':{}}}
        else:value['values']['partner_id']=partner
        value['children']={'invoice_line_ids':{'model':'account.move.line','fields':['price_total'],
            'expected':[{'price_total':117} for _ in range(lines)] if lines==2 else [{'price_total':234}]}}
        return value
    credit=invoice('RECIPE-CREDIT','2026-08-21','out_refund',100,2)
    receipt=rpc('eisledger.accounting.workbench','apply',[compile_records({'records':[credit]})])
    assert receipt['receipts'][0]['state']=='verified',receipt
    partner=receipt['receipts'][0]['results']['related_partner_id']
    credit_id=receipt['receipts'][0]['results']['record']
    replay=rpc('eisledger.accounting.workbench','apply',[compile_records({'records':[credit]})])
    assert replay['receipts'][0]['reused'] and replay['receipts'][0]['results']['record']==credit_id
    def bank_for(ref,day,amount,move):
        bank=record('recipe:bank:'+ref,'account.bank.statement.line',{'payment_ref':ref,'date':day,'amount':amount,
                'journal_id':journal['id'],'partner_id':partner})
        bank['fields']=['move_id','is_reconciled']
        result=rpc('eisledger.accounting.workbench','apply',[compile_records({'records':[bank]})])['receipts'][0]
        assert result['state']=='verified',result
        row=result['readbacks'][0]['records'][0]
        counterpart=rpc('account.move.line','search_read',[[['move_id','=',row['move_id'][0]],
            ['account_id','=',journal['suspense_account_id'][0]]]],{'fields':['account_id']})[0]
        item=rpc('account.move.line','search_read',[[['move_id','=',move],['account_id.account_type','=','asset_receivable']]],
                 {'fields':['account_id']})[0]
        return {'key':'recipe:match:'+ref,'sources':sources,'bank_id':row['id'],'counterpart_id':counterpart['id'],
                'item_ids':[item['id']],'account_id':item['account_id'][0],'partner_id':partner,'require_full':ref=='RECIPE-CREDIT'}
    selection=bank_for('RECIPE-CREDIT','2026-08-21',-234,credit_id)
    original=client.execute_kw
    def lose_after_commit(model,method,args,kwargs):
        result=original(model,method,args,kwargs)
        if model=='eisledger.accounting.workbench' and method=='apply':
            raise OdooProvisioningError('Synthetic response loss after bank mutation commit')
        return result
    client.execute_kw=lose_after_commit
    try:
        match_bank(client,selection,state)
        raise AssertionError('Expected lost response')
    except OdooProvisioningError:pass
    finally:client.execute_kw=original
    recovered=match_bank(client,selection,state)
    assert recovered['status']=='existing_full_reconciliation',recovered
    assert rpc('eisledger.accounting.operation','search_count',[[['key','=',selection['key']]]])==1
    normal=invoice('RECIPE-INVOICE','2026-08-22','out_invoice',200,1,partner)
    normal_result=rpc('eisledger.accounting.workbench','apply',[compile_records({'records':[normal]})])['receipts'][0]
    assert normal_result['state']=='verified',normal_result
    normal_id=normal_result['results']['record']
    partial=match_bank(client,bank_for('RECIPE-INVOICE','2026-08-22',100,normal_id),state)
    assert partial['status']=='partially_reconciled_native',partial
    residual=rpc('account.move','read',[[normal_id],['amount_residual']])[0]['amount_residual']
    assert residual==134  # Compare printed source literal; never compute it.
    blocked=invoice('RECIPE-BLOCKED','2026-08-23','out_invoice',200,1,partner)
    blocked['expected']['amount_total']=999
    unaffected=record('recipe:unaffected','res.partner',{'name':'Recipe Unaffected'})
    independent=rpc('eisledger.accounting.workbench','apply',[compile_records({'records':[blocked,unaffected]})])
    assert [r['state'] for r in independent['receipts']]==['blocked','verified']
    assert not rpc('account.move','search_count',[[['ref','=','RECIPE-BLOCKED']]])
    report={'status':'passed','multiline_refund_inputs_read_back':True,'generic_recipe_idempotency':True,
        'bank_lost_response_recovered_without_replay':True,'partial_native_links_and_source_residual_verified':True,
        'source_mismatch_rolled_back_unaffected_work_completed':True,'native_partial_residual':residual,
        'retained_receipts':[receipt,partial,independent]}
    save(state/'recipe-regression.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='retained_receipts'}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('state',type=Path)
    run(parser.parse_args().state)
