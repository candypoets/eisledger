"""Isolated scoring of the frozen POS subset after native snapshot capture."""
import json,re,sys
from pathlib import Path
from collections import Counter
from state_expectations import evaluate
out=Path(sys.argv[1]);expected=json.loads(Path(sys.argv[2]).read_text())
snapshot=json.loads((out/'odoo-snapshot.json').read_text());report=json.loads((out/'execution/report.json').read_text())
invoices={k:v for k,v in expected['invoices'].items() if v['source'].get('pos') is True}
def refers(text,ref):return re.search(r'(?<![\w])'+re.escape(ref)+r'(?![\w])',text) is not None
bank=[r for r in expected.get('bank',[]) if any(refers(r['reference'],key) for key in invoices)]
comparison=evaluate({'invoices':invoices,'bank':bank},snapshot)
sales=[r for r in comparison['results'] if r['group']=='invoice'];banks=[r for r in comparison['results'] if r['group']=='bank']
source_matched=[r for r in sales if r['status']=='matched' or r['status']=='mismatch' and set(r['mismatch'])=={'move_type'} and r['mismatch']['move_type']=={'expected':'out_invoice','actual':'out_receipt'}]
comparison['representationNote']='Source-field coverage counts native out_receipt separately; original out_invoice oracle mismatches remain unchanged.'
comparison['sourceFieldsMatched']=len(source_matched);comparison['expectedPosSales']=len(invoices)
comparison['saleOracleCounts']=dict(Counter(r['status'] for r in sales));comparison['bankOracleCounts']=dict(Counter(r['status'] for r in banks))
comparison['observedReceiptCount']=len(snapshot['invoices']);comparison['nativePaidSaleCount']=sum(r['amount_residual']==0 for r in snapshot['invoices'])
comparison['nativeReconciledBankCount']=sum(r['is_reconciled'] for r in snapshot['bank'])
comparison['saleStatuses']=dict(Counter(r['status'] for r in report['results'] if r['phase']=='sale'))
actual_receipt_hashes={r['sourceSha256'] for r in report['results'] if r['phase']=='sale' and r.get('reference') in invoices}
comparison['tenders']=dict(Counter(r['tender'] for r in report['receipts'] if r['sourceSha256'] in actual_receipt_hashes))
comparison['settlementStatuses']=dict(Counter(r['status'] for r in report['results'] if r['phase']=='settlement'))
comparison['saleBlockers']=[r for r in report['results'] if r['phase']=='sale' and r['status'] not in ['posted_verified','existing_source_verified']]
latest={r['sourceSha256']:r for r in report['results'] if r['phase'] in ['settlement','settlement_pending']}
comparison['remainingSettlementStates']=[r for r in latest.values() if r['status']!='settlement_reconciled_verified']
comparison['selectedRevenueAccounts']=dict(Counter(json.loads((Path(r['evidence'])/'result.json').read_text()).get('treatment',{}).get('account',{}).get('code','unselected') for r in report['results'] if r['phase']=='sale' and (Path(r['evidence'])/'result.json').exists()))
checks=[]
for r in report['results']:
 if r['phase']!='settlement' or r['status']!='settlement_reconciled_verified':continue
 d=json.loads((Path(r['evidence'])/'result.json').read_text());sale=next((m for m in snapshot['invoices'] if m['id']==d['saleId']),None);b=next((m for m in snapshot['bank'] if m['id']==d['id']),None)
 ids={m['id'] for m in d['reconciliation']['after']};lines=[m for m in snapshot['journalItems'] if m['id'] in ids]
 checks.append({'sourceSha256':r['sourceSha256'],'saleId':d['saleId'],'bankId':d['id'],'nativeFullMatch':bool(sale and sale['amount_residual']==0 and b and b['is_reconciled'] and len(lines)==2 and all(l['reconciled'] and l['amount_residual']==0 and l['amount_residual_currency']==0 and l['full_reconcile_id'] for l in lines) and len({l['full_reconcile_id'][0] for l in lines if l['full_reconcile_id']})==1)})
comparison['finalSettlementChecks']=checks
comparison['failure']=report.get('failure');comparison['budget']=report['budget'];comparison['elapsedMs']=report['elapsedMs']
(out/'expected-state-comparison.json').write_text(json.dumps(comparison,indent=2))
print(json.dumps({k:comparison[k] for k in ['expectedPosSales','sourceFieldsMatched','saleOracleCounts','bankOracleCounts','nativePaidSaleCount','nativeReconciledBankCount','saleStatuses','tenders','settlementStatuses','selectedRevenueAccounts','failure']}))
