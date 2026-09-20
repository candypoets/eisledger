"""Post-run native-state assertions. No model access, sums or FX arithmetic."""
import json,sys
from pathlib import Path
out=Path(sys.argv[1]);snapshot=json.loads(Path(sys.argv[2]).read_text());expected=json.loads(Path(sys.argv[3]).read_text());report=json.loads((out/'report.json').read_text());lines=snapshot['journalItems'];sales=snapshot['invoices'];bank=snapshot['bank'];checks=[]
def record(case,name,ok):checks.append({'case':case,'check':name,'passed':bool(ok)})
bycase={r['id']:r for r in report['results']}
for case,e in expected.items():
 r=bycase.get(case);record(case,'case_executed',r is not None)
 if not r:continue
 record(case,'expected_route',r.get('route')==e['branch']);record(case,'expected_completion_state',r.get('complete')==e['complete']);
 if not e['complete']:
  record(case,'unresolved_no_writes',r.get('mutationCount')==0)
  if e['name']=='unknown_shortage':
   found=[b for b in snapshot['cashBalances'] if b['journal']['name']=='UNKNOWN-CASH'];record(case,'unexplained_cash_not_adjusted',len(found)==1 and found[0]['balance']==117)
  if e['name']=='missing_refund_lines':
   old=[s for s in sales if s['ref']=='EX-PARTIAL-REFUND'];record(case,'no_speculative_credit_note',len(old)==1 and not any(s['reversed_entry_id'] and s['reversed_entry_id'][0]==old[0]['id'] for s in sales))
  continue
 record(case,'replay_no_writes',r.get('replayMutations')==0)
 path=out/case/'operation-result.json'
 if not path.exists():continue
 result=json.loads(path.read_text())
 for rec in result.get('reconciliations',[]):
  ids={l['id'] for l in rec['items']};actual=[l for l in lines if l['id'] in ids]
  record(case,'native_reconciliation_items_present',len(actual)==len(ids))
  if rec['status'] in ['full','existing_full']:
   record(case,'native_full_reconciliation',all(l['reconciled'] and l['amount_residual']==0 and l['amount_residual_currency']==0 and l['full_reconcile_id'] for l in actual) and len({l['full_reconcile_id'][0] for l in actual})==1)
  else:record(case,'native_partial_links',all(l['matched_debit_ids'] or l['matched_credit_ids'] for l in actual))
 for movement in result.get('movements',[]):
  found=[b for b in bank if b['id']==movement['id']];record(case,'movement_exists_once',len(found)==1)
  if found:record(case,'source_movement_amount',found[0]['amount']==movement['row']['amount'])
 if e['name']=='partial':
  s=[s for s in sales if s['ref']=='EX-PARTIAL'];record(case,'source_stated_unpaid_balance',len(s)==1 and s[0]['amount_residual']==67)
 if e['name'] in ['refund','unpaid_refund']:
  old=[s for s in sales if s['ref']==('EX-REFUND' if e['name']=='refund' else 'EX-UNPAID')];credits=[s for s in sales if s['reversed_entry_id'] and s['reversed_entry_id'][0]==old[0]['id']] if old else []
  record(case,'one_native_credit_note',len(credits)==1 and credits[0]['move_type']=='out_refund' and credits[0]['amount_residual']==0 and credits[0]['amount_total']==old[0]['amount_total'] and credits[0]['amount_tax']==old[0]['amount_tax'])
 if e['name']=='chargeback':
  old=[s for s in sales if s['ref']=='EX-DISPUTE'];claim=result.get('openClaim');found=[l for l in lines if claim and l['id']==claim['id']]
  record(case,'original_sale_not_cancelled',len(old)==1 and old[0]['state']=='posted' and old[0]['amount_residual']==0 and not any(s['reversed_entry_id'] and s['reversed_entry_id'][0]==old[0]['id'] for s in sales))
  record(case,'explicit_disputed_claim_open',len(found)==1 and found[0]['amount_residual']==117 and not found[0]['reconciled'])
 if e['name'] in ['float','shortage','overage','deposit']:
  name={'float':'FLOAT-CASH','shortage':'COUNT-CASH','overage':'OVER-CASH','deposit':'GROUP-CASH'}[e['name']];balance={'float':117,'shortage':112,'overage':122,'deposit':0}[e['name']];found=[b for b in snapshot['cashBalances'] if b['journal']['name']==name];record(case,'native_cash_balance',len(found)==1 and found[0]['balance']==balance)
 if e['name'] in ['fx','grouped_fx']:
  record(case,'fx_reconciliation_full',bool(result.get('reconciliations')) and all(r['status'] in ['full','existing_full'] for r in result['reconciliations']))
  source_moves={m['row']['move_id'][0] for m in result.get('movements',[])}
  related={l['full_reconcile_id'][0] for rec in result.get('reconciliations',[]) for l in rec['items'] if l['full_reconcile_id']}
  exchange=[l for l in lines if l['full_reconcile_id'] and l['full_reconcile_id'][0] in related and l['move_id'][0] not in source_moves and l['move_id'][0] not in {s['id'] for s in sales}]
  record(case,'native_exchange_difference_present',bool(exchange))
result={'scope':'Supported explicit synthetic operation shapes, not universal POS/accounting certification','checks':checks,'passed':all(c['passed'] for c in checks) and not report.get('failure'),'failure':report.get('failure'),'arithmetic':'Odoo owns all balances, tax and FX calculations; no independent arithmetic oracle'}
(out/'native-evaluation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'passed':result['passed'],'checks':len(checks),'failed':[c for c in checks if not c['passed']]}))
