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
first=invoice('SYN-NATIVE-82001'); movement=line('SYN-NATIVE-82001')
r=movement.eisledger_apply_reconcile_rules();print('FIRST',r)
check('exact reference native match',movement.is_reconciled and item(first).reconciled)
count=env['account.move.line'].search_count([])
check('completed replay is read only',movement.eisledger_apply_reconcile_rules()[0]['status']=='already_reconciled' and env['account.move.line'].search_count([])==count)
unknown=line('UNRELATED-WITHOUT-REFERENCE-93002')
check('missing reference remains unresolved',unknown.eisledger_apply_reconcile_rules()[0]['status']=='unresolved' and not unknown.is_reconciled)
second=invoice('SYN-PARTIAL-82003'); partial=line('SYN-PARTIAL-82003',40)
partial.eisledger_apply_reconcile_rules()
if not partial.is_reconciled: partial.eisledger_reconcile_selected(item(second).id)
check('native partial allocation',partial.is_reconciled and not item(second).reconciled and item(second).amount_residual==60)
a=invoice('SYN-DUPLICATE-82004'); b=invoice('SYN-DUPLICATE-82004'); duplicate=line('SYN-DUPLICATE-82004')
check('duplicate references do not auto post',duplicate.eisledger_apply_reconcile_rules()[0]['status']=='unresolved' and not duplicate.is_reconciled)
result=duplicate.eisledger_reconcile_selected(item(a).id)
check('selected fallback uses existing imported row',duplicate.is_reconciled and item(a).reconciled and not item(b).reconciled)
check('selected fallback replay no duplicate',duplicate.eisledger_reconcile_selected(item(a).id)['status']=='already_reconciled')
late=line('SYN-LATE-82005');check('missing document unresolved',late.eisledger_apply_reconcile_rules()[0]['status']=='unresolved')
later=invoice('SYN-LATE-82005');late.eisledger_apply_reconcile_rules()
check('new invoice unlocks original row',late.is_reconciled and item(later).reconciled)
# Amount-only suggestions must never be applied automatically.
rule.write({'match_text_location_label':False,'match_text_location_note':False,'match_text_location_reference':False})
suggest=invoice('SYN-SUGGEST-82006',177); suggestion=line('NO-MATCHING-TEXT',177)
check('suggestion is not automatic permission',suggestion.eisledger_apply_reconcile_rules()[0]['status']=='unresolved' and not suggestion.is_reconciled)
# Explicit tenant fee rule: source amount remains native, no test arithmetic.
expense=account('expense')
fee_rule=env['account.reconcile.model'].create({'name':'Synthetic fee policy','company_id':company.id,'rule_type':'writeoff_suggestion','match_label':'contains','match_label_param':'SYNTHETIC BANK SERVICE FEE','auto_reconcile':True,'line_ids':[Command.create({'account_id':expense.id})]})
fee=line('SYNTHETIC BANK SERVICE FEE',-3)
fee.eisledger_apply_reconcile_rules()
check('configured fee rule uses native counterpart',fee.is_reconciled and bool(fee.move_id.line_ids.filtered(lambda l:l.account_id==expense)))
rule.write({'match_text_location_label':True,'match_text_location_reference':True})
first_batch=invoice('SYN-BATCH-82007');second_batch=invoice('SYN-BATCH-82008')
batch=env['account.bank.statement.line'].create([{'journal_id':bank.id,'date':'2026-01-16','payment_ref':ref,'amount':100} for ref in ('SYN-BATCH-82007','SYN-BATCH-82008')])
check('guarded multi-create reconciles each own reference',all(batch.mapped('is_reconciled')) and item(first_batch).reconciled and item(second_batch).reconciled)
print('PROBE_PASSED '+json.dumps({'checks':checks,'module':env['ir.module.module'].search([('name','=','eisledger_bank_reconcile')]).state}))
env.cr.rollback()
