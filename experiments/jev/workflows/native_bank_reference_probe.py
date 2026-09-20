import json
from odoo import Command
company=env.company
if not env['account.account'].search_count([('company_id','=',company.id)]):
 env['account.chart.template'].try_loading('lu',company)
account=lambda kind: env['account.account'].search([('company_id','=',company.id),('account_type','=',kind)],limit=1)
income=account('income'); receivable=account('asset_receivable')
assert income and receivable
partner=env['res.partner'].create({'name':'Synthetic Native Rules Customer','property_account_receivable_id':receivable.id})
bank=env['account.journal'].search([('company_id','=',company.id),('type','=','bank')],limit=1)
if not bank: bank=env['account.journal'].create({'name':'Synthetic Bank','code':'SYNB','type':'bank','company_id':company.id})
rule=env.ref('eisledger_bank_reconcile.unique_reference_match')
env['account.reconcile.model'].search([('id','!=',rule.id),('company_id','=',company.id)]).write({'auto_reconcile':False})
checks=[]
def check(name,value):
 assert value,name
 checks.append(name)
def invoice(ref,amount=100):
 m=env['account.move'].create({'move_type':'out_invoice','partner_id':partner.id,'ref':ref,'invoice_date':'2026-01-15','invoice_line_ids':[Command.create({'name':'Synthetic service','account_id':income.id,'quantity':1,'price_unit':amount,'tax_ids':[Command.clear()]})]})
 m.action_post();return m
def line(ref,amount=100):
 return env['account.bank.statement.line'].with_context(eisledger_defer_rules=True).create({'journal_id':bank.id,'date':'2026-01-16','payment_ref':ref,'amount':amount})
def item(m):return m.line_ids.filtered(lambda l:l.account_id.account_type=='asset_receivable')

# Identifiers are arbitrary synthetic source facts, not matching implementation rules.
for ref in ['S-01','EU-01','0007','AB/0009','Réf-007']:
 m=invoice(ref);bank_line=line('Settlement '+ref)
 before=bank_line.payment_ref
 result=bank_line.eisledger_apply_reconcile_rules()[0]
 check('embedded exact '+ref,bank_line.is_reconciled and item(m).reconciled)
 span=result['reference_spans'][ref][0]
 check('original byte span '+ref,before.encode()[span['startByte']:span['endByte']].decode()==ref and bank_line.payment_ref==before)
# Similar IDs must not become a shorter invoice or a numeric-only match.
short=invoice('S-02');long=invoice('S-020');suffix=invoice('S-02-A')
for ref,m in [('S-020',long),('S-02-A',suffix)]:
 b=line('Settlement '+ref);b.eisledger_apply_reconcile_rules()
 check('whole identifier '+ref,b.is_reconciled and item(m).reconciled and not item(short).reconciled)
leading=invoice('007');plain=invoice('7');b=line('Payment 007');b.eisledger_apply_reconcile_rules()
check('leading zeros preserved',b.is_reconciled and item(leading).reconciled and not item(plain).reconciled)
dup1=invoice('DU-01');dup2=invoice('DU-01');b=line('Settlement DU-01');r=b.eisledger_apply_reconcile_rules()[0]
check('duplicate reference abstention',not b.is_reconciled and r.get('reason')=='ambiguous_business_reference')
one=invoice('GR-01');two=invoice('GR-02');b=line('Settlement GR-01 and GR-02');r=b.eisledger_apply_reconcile_rules()[0]
check('multiple invoice refs abstention',not b.is_reconciled and r.get('reason')=='ambiguous_business_reference')
wrong=invoice('DIR-01');b=line('Settlement DIR-01',-100);r=b.eisledger_apply_reconcile_rules()[0]
check('wrong direction abstention',not b.is_reconciled and r.get('reason')=='business_reference_relationship_conflict')
m=invoice('CUR-01');usd=env.ref('base.USD');usd.active=True
m.button_draft();m.currency_id=usd;m.action_post()
b=line('Settlement CUR-01');r=b.eisledger_apply_reconcile_rules()[0]
check('wrong currency abstention',not b.is_reconciled and r.get('reason')=='business_reference_relationship_conflict')
# Import identity must be present only in its dedicated field and cannot match an invoice.
key='jev:bank:synthetic-identity-only'
m=invoice(key)
b=env['account.bank.statement.line'].with_context(eisledger_defer_rules=True).create({'journal_id':bank.id,'date':'2026-01-16','payment_ref':'Unidentified movement','amount':100,'eisledger_import_key':key})
b.eisledger_apply_reconcile_rules()
check('import key is not a business ref',not b.is_reconciled and not b.ref and b.eisledger_import_key==key and not item(m).reconciled)
# Missing/changed punctuation is not an excuse to normalize source identifiers.
m=invoice('NO-001');b=line('Settlement NO001');b.eisledger_apply_reconcile_rules()
check('identifier punctuation retained',not b.is_reconciled and not item(m).reconciled)
# Cross-company invoices must never be selected (no chart/template copied).
other=env['res.company'].create({'name':'Other Synthetic Company','currency_id':company.currency_id.id})
other_recv=env['account.account'].create({'name':'Other receivable','code':'OR','account_type':'asset_receivable','reconcile':True,'company_id':other.id})
other_income=env['account.account'].create({'name':'Other income','code':'OI','account_type':'income','company_id':other.id})
other_journal=env['account.journal'].create({'name':'Other Sales','code':'OS','type':'sale','company_id':other.id})
other_partner=env['res.partner'].with_company(other).create({'name':'Other Customer','property_account_receivable_id':other_recv.id})
foreign=env['account.move'].with_company(other).create({'move_type':'out_invoice','company_id':other.id,'journal_id':other_journal.id,'partner_id':other_partner.id,'ref':'OTHER-01','invoice_date':'2026-01-15','invoice_line_ids':[Command.create({'name':'Other source','account_id':other_income.id,'quantity':1,'price_unit':100,'tax_ids':[Command.clear()]})]})
foreign.action_post();b=line('Settlement OTHER-01');b.eisledger_apply_reconcile_rules()
check('other company excluded',not b.is_reconciled)
print('PROBE_PASSED '+json.dumps({'checks':checks,'modelRequests':0}))
env.cr.rollback()
