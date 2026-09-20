"""Synthetic concurrent Odoo transactions; no external model or accounting service."""
import json, threading, time
from concurrent.futures import ThreadPoolExecutor
from odoo import api, Command
from odoo.service.model import retrying
company=env.company
account=lambda kind: env['account.account'].search([('company_id','=',company.id),('account_type','=',kind)],limit=1)
income=account('income');receivable=account('asset_receivable')
partner=env['res.partner'].create({'name':'Synthetic Concurrent Customer','property_account_receivable_id':receivable.id})
bank=env['account.journal'].search([('company_id','=',company.id),('type','=','bank')],limit=1)
if not bank:bank=env['account.journal'].create({'name':'Synthetic Concurrent Bank','code':'SYNB','type':'bank','company_id':company.id})
rule=env.ref('eisledger_bank_reconcile.unique_reference_match')
env['account.reconcile.model'].search([('id','!=',rule.id),('company_id','=',company.id)]).write({'auto_reconcile':False})
def invoice(ref):
 m=env['account.move'].create({'move_type':'out_invoice','partner_id':partner.id,'ref':ref,'invoice_date':'2026-01-15','invoice_line_ids':[Command.create({'name':'Synthetic service','account_id':income.id,'quantity':1,'price_unit':100,'tax_ids':[Command.clear()]})]})
 m.action_post();return m
invoices=[invoice('PARALLEL-'+str(91000+i)) for i in range(32)]
contested=invoice('CONTESTED-99000')
company_id=company.id;bank_id=bank.id;registry=env.registry;uid=env.uid
refs=[m.ref for m in invoices];invoice_ids=[m.id for m in invoices];contested_id=contested.id
# Each statement has explicit source balances; Odoo alone computes totals.
statements=env['account.bank.statement'].create([{'name':'Synthetic parallel '+str(i),'balance_start':0,'balance_end_real':100} for i in range(32)])
statement_ids=statements.ids
env.cr.commit()
# Match lab's 32 transaction slots, eight in-flight RPC slots and short per-journal
# import critical section. Reconciliation does not hold that journal lock.
rpc_slots=threading.Semaphore(8);import_lock=threading.Lock();counter_lock=threading.Lock();active=0;peak=0

def rpc(fn):
 global active,peak
 with rpc_slots:
  with counter_lock:active+=1;peak=max(peak,active)
  try:
   with registry.cursor() as cr:
    e=api.Environment(cr,uid,{'allowed_company_ids':[company_id]})
    return retrying(lambda:fn(e),e)
  finally:
   with counter_lock:active-=1

def transact(args):
 ref,statement_id=args
 with import_lock:
  line_id=rpc(lambda e:e['account.bank.statement.line'].with_context(eisledger_defer_rules=True).create({'journal_id':bank_id,'date':'2026-01-16','payment_ref':ref,'amount':100,**({'statement_id':statement_id} if statement_id else {})}).id)
 result=rpc(lambda e:e['account.bank.statement.line'].browse(line_id).eisledger_apply_reconcile_rules())
 return {'id':line_id,'result':result}
start=time.monotonic()
with ThreadPoolExecutor(max_workers=32) as pool:
 results=list(pool.map(transact,zip(refs,statement_ids)))
elapsed=time.monotonic()-start
checks=[]
def check(name,value):
 assert value,name
 checks.append(name)
env.cr.rollback();env.invalidate_all()
lines=env['account.bank.statement.line'].browse([r['id'] for r in results])
check('32 independent lines reconciled',len(lines)==32 and all(lines.mapped('is_reconciled')))
check('32 expected invoices paid',all(m.payment_state=='paid' for m in env['account.move'].browse(invoice_ids)))
check('native source statement balances',all(s.balance_end==100 and s.is_complete for s in env['account.bank.statement'].browse(statement_ids)))
check('native calls actually overlap',peak>1)
# Two different movements race for the same open invoice. Distinct dates/identities
# avoid treating these as a duplicate import; only one may consume the receivable.
with import_lock:
 race_ids=rpc(lambda e:e['account.bank.statement.line'].with_context(eisledger_defer_rules=True).create([{'journal_id':bank_id,'date':date,'payment_ref':'CONTESTED-99000','amount':100} for date in ['2026-01-17','2026-01-18']]).ids)
barrier=threading.Barrier(2)
def contend(line_id):
 barrier.wait(timeout=10)
 return rpc(lambda e:e['account.bank.statement.line'].browse(line_id).eisledger_apply_reconcile_rules())
with ThreadPoolExecutor(max_workers=2) as pool:race=list(pool.map(contend,race_ids))
env.cr.rollback();env.invalidate_all()
race_lines=env['account.bank.statement.line'].browse(race_ids)
check('competing invoice reconciles once',len(race_lines.filtered('is_reconciled'))==1)
check('competing loser remains unresolved',sum(r[0]['status']=='unresolved' for r in race)==1)
check('contested invoice residual native zero',env['account.move'].browse(contested_id).amount_residual==0)
# Concurrent replay of the same already-completed line cannot add accounting effects.
before=env['account.move.line'].search_count([])
with ThreadPoolExecutor(max_workers=8) as pool:
 replay=list(pool.map(lambda _:rpc(lambda e:e['account.bank.statement.line'].browse(lines[0].id).eisledger_apply_reconcile_rules()),range(16)))
env.cr.rollback();env.invalidate_all()
check('concurrent completed replay no new journal items',env['account.move.line'].search_count([])==before and all(r[0]['status']=='already_reconciled' for r in replay))
print('PROBE_PASSED '+json.dumps({'checks':checks,'transactions':32,'peakRpc':peak,'elapsedSeconds':elapsed,'race':race,'replayCount':16,'modelRequests':0}))
