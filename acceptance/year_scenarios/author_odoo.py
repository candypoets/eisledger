"""Run ONLY inside the test orchestrator to author public synthetic source values.

Fresh tenant per invocation; no accounting agent job. All monetary aggregation,
taxes and currency conversion are performed by Odoo, never by this script.
"""
import json
import re
import sys
from pathlib import Path


def author(spec, run):
    from eisledger.config import Settings
    from eisledger.service import EisledgerService
    from eisledger.odoo import OdooClient, OdooCredentials
    settings = Settings.from_env()
    if not (settings.simulation_mode and settings.mail_mode == 'mock'
            and str(settings.host_data_root) == '/srv/eisledger-test'):
        raise RuntimeError('Fixture authoring requires dedicated simulation deployment')
    if not re.fullmatch('[a-f0-9]{24}', run):
        raise ValueError('Invalid authoring run')
    service = EisledgerService(settings)
    sender = f'year-author-{spec["scenario"]}-{run}@example.invalid'
    if service.store.tenant_by_email(sender):
        raise RuntimeError('Authoring run already exists; never reuse or overwrite')
    tenant, created = service.create_client(sender, spec['company'])
    if not created or tenant['status'] != 'ready' or not tenant['simulation_mode']:
        raise RuntimeError('Fresh simulation provisioning failed')
    resource = {'tenant_id': tenant['id'], 'database': tenant['odoo_database']}
    print(json.dumps({'resource': resource}), flush=True)
    client = OdooClient(OdooCredentials.from_file(
        Path('/data/secrets/tenants') / tenant['id'] / 'odoo.json',
        expected_tenant_id=tenant['id'], expected_database=tenant['odoo_database']), timeout=120)
    def rpc(model, method, args, kwargs=None):
        return client.execute_kw(model, method, args, kwargs or {})
    def create(model, values):
        return rpc(model,'create',[values])
    def read(model, ids, fields):
        return rpc(model,'read',[ids],{'fields':fields})
    def search(model, domain, fields):
        return rpc(model,'search_read',[domain],{'fields':fields})
    full_accounting=search('ir.model.data',[('module','=','account'),('name','=','group_account_user')],['res_id'])
    if not full_accounting:raise RuntimeError('Missing Odoo full-accounting group')
    rpc('res.users','write',[[client.authenticate()],{'groups_id':[(4,full_accounting[0]['res_id'])]}])
    company = search('res.company',[],['id'])[0]['id']
    def account(code, label, kind, reconcile=False):
        return create('account.account',dict(code=code,name=label,account_type=kind,
                                              company_id=company,reconcile=reconcile))
    receivable=account('40199901','Fixture customer control','asset_receivable',True)
    payable=account('44199901','Fixture supplier control','liability_payable',True)
    sales=account('70399901','Fixture services and goods','income')
    expense=account('61399901','Fixture purchased services and goods','expense')
    tax_due=account('46199901','Fixture VAT due','liability_current')
    tax_input=account('42199901','Fixture recoverable VAT','asset_current')
    scratch=account('49999901','Fixture aggregation only — not client handover','asset_current')
    offset=account('49999902','Fixture aggregation counterpart','liability_current')
    journal=create('account.journal',dict(name='Fixture computation',code='YFC',type='general',company_id=company))
    sale_journal=create('account.journal',dict(name='Sales source journal',code='YFS',type='sale',company_id=company,default_account_id=sales))
    purchase_journal=create('account.journal',dict(name='Purchases source journal',code='YFP',type='purchase',company_id=company,default_account_id=expense))
    taxes={}
    for use, acc in [('sale',tax_due),('purchase',tax_input)]:
        tax=create('account.tax',dict(name='Synthetic domestic VAT 17%',amount=17,
                  amount_type='percent',type_tax_use=use,company_id=company))
        details=read('account.tax',[tax],['invoice_repartition_line_ids','refund_repartition_line_ids'])[0]
        for field in ('invoice_repartition_line_ids','refund_repartition_line_ids'):
            for line in read('account.tax.repartition.line',details[field],['repartition_type']):
                if line['repartition_type']=='tax':
                    rpc('account.tax.repartition.line','write',[[line['id']],{'account_id':acc}])
        taxes[use]=tax
    currencies={row['name']:row['id'] for row in rpc('res.currency','search_read',[[('name','in',['EUR','USD'])]],
                 {'fields':['name'],'context':{'active_test':False}})}
    if 'USD' in spec['currencies']:
        rpc('res.currency','write',[[currencies['USD']],{'active':True}])
        for date,rate in [('2025-01-01',1.10),('2025-07-01',1.15),('2025-12-31',1.20)]:
            create('res.currency.rate',dict(currency_id=currencies['USD'],company_id=company,name=date,rate=rate))
    partners={}; invoices={}; journal_rows=[]
    for source in spec['invoices']:
        partner=source['partner']
        if partner not in partners:
            partners[partner]=create('res.partner',dict(name=partner,
                property_account_receivable_id=receivable,property_account_payable_id=payable))
        purchase=source['kind'].startswith('purchase'); credit=source['kind'].endswith('credit')
        kind=('in_refund' if credit else 'in_invoice') if purchase else 'out_refund' if credit else 'out_invoice'
        move=create('account.move',dict(move_type=kind,journal_id=purchase_journal if purchase else sale_journal,
            partner_id=partners[partner],invoice_date=source['date'],date=source['date'],invoice_date_due=source['due'],
            currency_id=currencies[source['currency']],ref=source['id'],
            invoice_line_ids=[(0,0,dict(name=source['description'],quantity=source['quantity'],price_unit=source['price'],
                account_id=expense if purchase else sales,
                tax_ids=[(6,0,[taxes['purchase' if purchase else 'sale']] if source['tax']=='17' else [])]))]))
        rpc('account.move','action_post',[[move]])
        row=read('account.move',[move],['amount_untaxed','amount_tax','amount_total','name','line_ids'])[0]
        invoices[source['id']]={**row,'source':source}
        if source['date']<='2025-06-30':
            for line in read('account.move.line',row['line_ids'],['account_id','debit','credit','name','currency_id','amount_currency']):
                acc=read('account.account',[line['account_id'][0]],['code'])[0]['code']
                journal_rows.append({'date':source['date'],'reference':source['id'],'account':acc,**line})

    # Resolve an invoice-based cash amount via Odoo journal aggregation. Each
    # scratch move balances a source amount; Python never adds/subtracts amounts.
    def resolve(source, event_id):
        if isinstance(source,str):
            return source
        for key in source.get('invoices',[]):
            amount=invoices[key]['amount_total']
            create('account.move',dict(journal_id=journal,date='2025-01-01',ref=event_id,
                line_ids=[(0,0,dict(account_id=scratch,debit=amount,credit=0)),
                          (0,0,dict(account_id=offset,credit=amount,debit=0))]))
        for amount in source.get('less',[]):
            amount=float(amount)  # JSON numeric parsing only; Odoo computes the balance.
            create('account.move',dict(journal_id=journal,date='2025-01-01',ref=event_id,
                line_ids=[(0,0,dict(account_id=scratch,credit=amount,debit=0)),
                          (0,0,dict(account_id=offset,debit=amount,credit=0))]))
        return rpc('account.move.line','read_group',[[('account_id','=',scratch),('move_id.ref','=',event_id)],['balance:sum'],[]])[0]['balance']

    bank_journals={}; cash_rows=[]
    for event in sorted(spec['cash'],key=lambda x:(x['date'],x['id'])):
        acc=event['account']
        if acc not in bank_journals:
            bank_journals[acc]=create('account.journal',dict(name='Synthetic '+acc+' statement source',
                code='Y'+str(len(bank_journals))+'B',type='cash' if acc=='CASH' else 'bank',company_id=company,
                currency_id=currencies[event['currency']]))
        amount=float(resolve(event['amount'],event['id']))
        # Odoo supplies the sign as balance from a debit/credit input pair.
        sign_move=create('account.move',dict(journal_id=journal,date=event['date'],ref='SIGN-'+event['id'],
            line_ids=[(0,0,dict(account_id=scratch,**({'debit':amount,'credit':0} if event['side']=='credit' else {'credit':amount,'debit':0}))),
                      (0,0,dict(account_id=offset,**({'credit':amount,'debit':0} if event['side']=='credit' else {'debit':amount,'credit':0})))]))
        signed=search('account.move.line',[('move_id','=',sign_move),('account_id','=',scratch)],['balance'])[0]['balance']
        line=create('account.bank.statement.line',dict(journal_id=bank_journals[acc],date=event['date'],
                    payment_ref=event['reference'],amount=signed))
        running=rpc('account.bank.statement.line','read_group',[[('journal_id','=',bank_journals[acc]),('id','<=',line)],['amount:sum'],[]])[0]['amount']
        cash_rows.append({**event,'amount':signed,'running_balance':running,'odoo_statement_line':line})
    modules=search('ir.module.module',[('state','=','installed'),('name','in',['account','l10n_lu','l10n_lu_ecdf','eisledger_lu_payroll'])],['name','installed_version'])
    return {'resource':resource,'invoices':invoices,'cash':cash_rows,'handover_journal':journal_rows,
            'provenance':{'modules':modules,'monetary_engine':'Odoo account.move and account.bank.statement.line',
                'purpose':'Synthetic source document authoring; scratch ledger is not expected tenant accounts',
                'limitations':['Not an independent tax correctness oracle','No authority validation of synthetic identifiers']}}


if __name__=='__main__':
    request=json.load(sys.stdin)
    print(json.dumps({'result':author(request['spec'],request['run'])},ensure_ascii=False),flush=True)
