"""Read all tenant records needed by the isolated evaluator, without secrets."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'src'))
from eisledger.odoo import OdooClient, OdooCredentials

def capture(manifest):
    if manifest.get('phase')!='ready':
        raise ValueError('Ready lab tenant required')
    if manifest.get('createdBy')=='eisledger-event-test-controller-v1':
        root=Path(manifest['root']).resolve()
        environment_path=Path(manifest['environment']).resolve()
        if not environment_path.is_relative_to(root) or not Path(manifest['secret']).resolve().is_relative_to(root):
            raise ValueError('Owned controller environment required')
        environment=json.loads(environment_path.read_text())
        owned=environment.get('tenants',{}).get(manifest['tenant'],{})
        if environment.get('owner')!=manifest['createdBy'] or environment.get('root')!=str(root) or owned.get('state')!='acquired' or owned.get('run')!=manifest.get('run') or owned.get('database')!=manifest['database']:
            raise ValueError('Acquired isolated controller tenant required')
    elif manifest.get('createdBy')!='jev-branching-lab':
        raise ValueError('Ready lab tenant required')
    c=OdooCredentials.from_file(Path(manifest['secret']),expected_tenant_id=manifest['tenant'],expected_database=manifest['database'])
    client=OdooClient(c)
    def rows(model,fields,domain=None):
        result=[]
        while True:
            batch=client.execute_kw(model,'search_read',[domain or []],{'fields':fields,'limit':200,'offset':len(result),'order':'id'})
            result.extend(batch)
            if len(batch)<200:return result
    company=manifest['companyId'];domain=[['company_id','=',company]]
    invoices=rows('account.move',['ref','move_type','partner_id','invoice_date','invoice_date_due','currency_id','amount_untaxed','amount_tax','amount_total','amount_residual','state','reversed_entry_id'],domain+[['move_type','in',['in_invoice','out_invoice','in_refund','out_refund','in_receipt','out_receipt']]])
    journals={r['id']:r for r in rows('account.journal',['name','type','bank_account_id','currency_id','company_id'],domain)}
    bank_ids=sorted({r['bank_account_id'][0] for r in journals.values() if r['bank_account_id']})
    bank_accounts={r['id']:r for r in client.execute_kw('res.partner.bank','read',[bank_ids,['acc_number','partner_id','company_id']])} if bank_ids else {}
    company_currency=client.execute_kw('res.company','read',[[company],['currency_id']])[0]['currency_id']
    bank=rows('account.bank.statement.line',['date','payment_ref','amount','foreign_currency_id','amount_currency','journal_id','is_reconciled','move_id'],domain)
    payslips=rows('hr.payslip',['employee_id','date_from','date_to','state','contract_id'],domain)
    for r in invoices:
        r.update(partner_name=r['partner_id'][1] if r['partner_id'] else False,currency_name=r['currency_id'][1] if r['currency_id'] else False)
    for r in bank:
        journal=journals[r['journal_id'][0]]
        currency=journal['currency_id'] or company_currency
        r['currency_name']=currency[1]
        r['journal_name']=journal['name']
        r['journal_type']=journal['type']
        account=bank_accounts.get(journal['bank_account_id'][0]) if journal['bank_account_id'] else None
        r['bank_account_number']=account['acc_number'] if account else None
    for r in payslips:r['employee_name']=r['employee_id'][1] if r['employee_id'] else False
    journal_items=rows('account.move.line',['move_id','account_id','partner_id','debit','credit','balance','currency_id','amount_currency','reconciled','parent_state','amount_residual','amount_residual_currency','full_reconcile_id','matched_debit_ids','matched_credit_ids','tax_ids'],domain)
    account_ids=sorted({line['account_id'][0] for line in journal_items if line.get('account_id')})
    accounts=client.execute_kw('account.account','read',[account_ids,['code','account_type','company_id']]) if account_ids else []
    tax_bindings=rows('ir.model.data',['module','name','res_id'],[['model','=','account.tax'],['module','=','account'],['name','=like',str(company)+'_%']])
    return {'scope':'complete_tenant_snapshot','tenant':manifest['tenant'],'companyId':company,'invoices':invoices,'bank':bank,'payroll':payslips,
            'accounts':accounts,'taxBindings':tax_bindings,
            'bankStatements':rows('account.bank.statement',['name','company_id','journal_id','balance_start','balance_end','balance_end_real','is_complete','is_valid'],['|',['company_id','=',company],['company_id','=',False]]),
            'journalItems':journal_items}

if __name__=='__main__':
    data=capture(json.loads(Path(sys.argv[1]).read_text()))
    with Path(sys.argv[2]).open('x') as f:json.dump(data,f,indent=2)
    print(json.dumps({k:len(data[k]) for k in ['invoices','bank','payroll','journalItems']}))
