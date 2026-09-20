"""After-run checks of sealed native state; no arithmetic or model inputs."""
import json,sys
from pathlib import Path
from state_expectations import evaluate,source_account_map,account_key,canonical_date
out=Path(sys.argv[1]);report=json.loads((out/'execution/report.json').read_text());snapshot=json.loads((out/'odoo-snapshot.json').read_text())
result=report.get('result') or {};cash=result.get('cash') or {};checks={}
if cash.get('complete'):
    plan=json.loads((out/'execution/cash/cash-plan.json').read_text());lines=snapshot['journalItems'];movements=snapshot['bank'];sales=snapshot['invoices']
    checks['one_sale_three_movements']=len(sales)==1 and len(movements)==3
    checks['sale_paid_native']=len(sales)==1 and sales[0]['state']=='posted' and sales[0]['amount_residual']==0
    checks['all_movements_reconciled']=len(movements)==3 and all(m['is_reconciled'] for m in movements)
    checks['movements_match_source_plans']=all(len([m for m in movements if m['journal_id'][0]==p['journal_id'] and m['date']==p['date'] and m['payment_ref']==p['payment_ref'] and m['amount']==p['amount']])==1 for p in plan['plans'])
    for label,key in [('receipt','receiptReconciliation'),('transfer','transferReconciliation')]:
        ids={l['id'] for l in cash[key]['after']};found=[l for l in lines if l['id'] in ids]
        checks[label+'_native_full_reconciliation']=len(found)==2 and all(l['reconciled'] and l['amount_residual']==0 and l['amount_residual_currency']==0 and l['full_reconcile_id'] for l in found) and len({l['full_reconcile_id'][0] for l in found})==1
    deposit_moves={m['move_id'][0] for m in cash['finalMovements'][1:]};deposit_lines=[l for l in lines if l['move_id'][0] in deposit_moves]
    allowed={plan['transfer']['id'],plan['journal']['default_account_id'][0],plan['bankIdentity']['journal']['default_account_id'][0]}
    checks['deposit_only_cash_bank_transfer_no_revenue_or_vat']=len(deposit_lines)==4 and all(l['account_id'][0] in allowed and l['tax_ids']==[] and l['parent_state']=='posted' for l in deposit_lines)
    checks['replay_no_mutations']=result.get('replayMutationCount')==0 and result.get('cashReplay',{}).get('complete') is True
comparison={}
if len(sys.argv)>2:
    expected=json.loads(Path(sys.argv[2]).read_text());ref=result.get('values',{}).get('ref');bankrefs={r['payment_ref'] for r in snapshot['bank']}
    comparison=evaluate({'invoices':{k:v for k,v in expected['invoices'].items() if k==ref},'bank':[b for b in expected.get('bank',[]) if b['reference'] in bankrefs]},snapshot)
# Preserve raw generic-oracle collisions, but compare cash and bank movements
# independently using source account headers and the native cash journal identity.
if cash.get('complete') and len(sys.argv)>2:
    intake=Path(__file__).resolve().parents[1]/'runs/scenario-comparison-v1/full-year-intake'/Path(sys.argv[2]).parent.name
    bindings=source_account_map(intake);account_checks=[]
    for item in expected.get('bank',[]):
        if item['reference'] not in bankrefs:continue
        binding=bindings.get(account_key(item.get('account'),item['currency'],canonical_date(item['date'])[:7]))
        candidates=[]
        for movement in movements:
            identity=movement.get('bank_account_number')
            if movement['journal_id'][0]==plan['journal']['id'] and plan['journal']['type']=='cash' and plan['journal']['name']==plan['cashIdentity']['text']:
                identity=plan['cashIdentity']['text']
            if binding and identity==binding['accountNumber'] and movement['payment_ref']==item['reference'] and canonical_date(movement['date'])==canonical_date(item['date']) and movement['currency_name']==item['currency']:candidates.append(movement)
        account_checks.append({'identity':item['id'],'matched':len(candidates)==1 and candidates[0]['amount']==item['amount'],'candidateIds':[r['id'] for r in candidates]})
    checks['source_account_scoped_expected_movements']=len(account_checks)==3 and all(c['matched'] for c in account_checks)
    comparison['sourceAccountScopedMovementChecks']=account_checks
comparison.update(cashChecks=checks,scopedCashPass=bool(checks) and all(checks.values()) and not report.get('failure'),completeAccountingPass=False,representationNote='Native out_receipt retained rather than oracle out_invoice; cash journal identity is not a res.partner.bank account.',scope='One sale, cash receipt and paired deposit only; no opening/closing cashbook balance certification.')
(out/'expected-state-comparison.json').write_text(json.dumps(comparison,indent=2)+'\n')
print(json.dumps({'cashChecks':checks,'scopedCashPass':comparison['scopedCashPass'],'oracleCounts':comparison.get('counts')}))
