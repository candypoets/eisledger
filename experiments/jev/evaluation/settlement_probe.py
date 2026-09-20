"""Independent post-run assertions over sealed snapshots, never model inputs."""
import json,sys
from pathlib import Path
from decimal import Decimal
from state_expectations import evaluate
out=Path(sys.argv[1]);expected_path=Path(sys.argv[2])
report=json.loads((out/'execution/report.json').read_text());snapshot=json.loads((out/'odoo-snapshot.json').read_text());result=report.get('result') or {};settlement=result.get('settlement') or {}
expected=json.loads(expected_path.read_text())
identity=(settlement.get('facts',{}).get('receiptReference') or {}).get('text') or result.get('values',{}).get('ref')
reference=settlement.get('bankRow',{}).get('reference',{}).get('value')
selected={'invoices':{k:v for k,v in expected['invoices'].items() if k==identity},'bank':[b for b in expected.get('bank',[]) if b['reference']==reference]}
comparison=evaluate(selected,snapshot)
comparison['representationNote']='Frozen oracle requires out_invoice; native out_receipt mismatch deliberately retained.'
checks={};lines=snapshot['journalItems'];sales=snapshot['invoices'];banks=snapshot['bank']
if settlement.get('complete'):
 fee_id=settlement['feeAccount']['id'];bank_move=settlement['finalBank']['move_id'][0]
 bank_lines=[l for l in lines if l['move_id'][0]==bank_move]
 fee_lines=[l for l in bank_lines if l['account_id'][0]==fee_id]
 checks['one_sale_one_bank_movement']=len(sales)==1 and len(banks)==1
 checks['one_fee_original_amount']=len(fee_lines)==1 and Decimal(str(fee_lines[0]['debit']))==Decimal(settlement['facts']['fee']['text']) and fee_lines[0]['credit']==0
 checks['fee_expense_not_revenue']=settlement['feeAccount']['account_type'] in ['expense','expense_direct_cost']
 checks['no_fee_input_vat_claim']=len(fee_lines)==1 and fee_lines[0]['tax_ids']==[]
 checks['sale_native_zero_residual']=sales[0]['amount_residual']==0
 checks['bank_native_reconciled']=banks[0]['is_reconciled'] is True
 ids=[r['id'] for r in settlement['reconciliation']['after']];matched=[l for l in lines if l['id'] in ids]
 checks['both_items_zero_shared_full_reconciliation']=len(matched)==2 and all(l['reconciled'] and l['amount_residual']==0 and l['amount_residual_currency']==0 and l['full_reconcile_id'] for l in matched) and len({l['full_reconcile_id'][0] for l in matched})==1
 checks['replay_no_mutations']=result.get('replayMutationCount')==0 and result.get('settlementReplay',{}).get('complete') is True and result['settlementReplay']['id']==settlement['id']
 checks['posted_bank_split']=len(bank_lines)==3 and all(l['parent_state']=='posted' for l in bank_lines)
comparison['settlementChecks']=checks
comparison['scopedSettlementPass']=bool(checks) and all(checks.values()) and not report.get('failure')
comparison['completeAccountingPass']=False
comparison['limitations']+=['Fee VAT entitlement unassessed; no input VAT claimed.','One sale and bank movement only, no full monthly statement or opening balance acceptance.']
(out/'expected-state-comparison.json').write_text(json.dumps(comparison,indent=2))
print(json.dumps({'oracleCounts':comparison['counts'],'settlementChecks':checks,'scopedSettlementPass':comparison['scopedSettlementPass']}))
