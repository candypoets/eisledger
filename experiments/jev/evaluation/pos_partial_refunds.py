"""Evaluate retained native refund state; expectations never enter model inputs."""
import hashlib
import json
import sys
from pathlib import Path

root, fixture = map(Path, sys.argv[1:])
out = root / 'execution'
snapshot = json.loads((root / 'odoo-snapshot.json').read_text())
report = json.loads((out / 'report.json').read_text())
expected = json.loads((fixture / 'private-expectations.json').read_text())
checks = []

def check(case, name, passed):
    checks.append(dict(case=case, check=name, passed=bool(passed)))

for case, exp in expected.items():
    result = next((r for r in report['results'] if r['id'] == case), {})
    check(case, 'completed_refund', result.get('complete') and result.get('route') == exp['branch'])
    check(case, 'replay_zero_writes', result.get('replayMutations') == 0)
    originals = [s for s in snapshot['invoices'] if s['ref'] == exp['original']]
    check(case, 'one_original', len(originals) == 1)
    if len(originals) != 1:
        continue
    original = originals[0]
    check(case, 'original_stays_posted', original['state'] == 'posted')
    check(case, 'source_expected_original_residual', original['amount_residual'] == exp['originalResidual'])
    credits = [s for s in snapshot['invoices'] if s['reversed_entry_id'] and s['reversed_entry_id'][0] == original['id']]
    check(case, 'one_native_reversal', len(credits) == 1)
    if len(credits) == 1:
        credit = credits[0]
        check(case, 'posted_credit', credit['move_type'] == 'out_refund' and credit['state'] == 'posted')
        check(case, 'native_credit_total', credit['amount_total'] == exp['creditTotal'])
        check(case, 'native_credit_tax', credit['amount_tax'] == exp['creditTax'])
        check(case, 'credit_cleared', credit['amount_residual'] == 0)
    mapped = json.loads((out / case / 'mapped-operation.json').read_text())['input']
    source = (fixture / 'documents' / f'{case}.txt').read_bytes()
    span = mapped['refundQuantitySource']
    check(case, 'source_quantity_occurrence', hashlib.sha256(source).hexdigest() == span['sourceSha256'] and source[span['startByte']:span['endByte']].decode() == span['text'] and mapped['refundQuantity'] == exp['returnedQuantity'])
    movements = [b for b in snapshot['bank'] if b['payment_ref'] == mapped['reference']]
    paid = any(r['role'] == 'bank_out' for r in mapped['rows'])
    check(case, 'payout_only_for_paid_refund', len(movements) == (1 if paid else 0))
    if paid and len(movements) == 1:
        check(case, 'source_payout_and_reconciliation', movements[0]['amount'] == -exp['creditTotal'] and movements[0]['is_reconciled'])

evaluation = dict(passed=all(c['passed'] for c in checks) and not report.get('failure'), checks=checks,
    scope='Two single-line source-quantity partial returns; native totals, tax, residuals and payout checks. Quantity occurrence is a mapping check, not an independent native quantity snapshot.',
    arithmetic='Odoo calculates; evaluator compares source-stated literals only.')
(out / 'native-evaluation.json').write_text(json.dumps(evaluation, indent=2) + '\n')
print(json.dumps(dict(passed=evaluation['passed'], checks=len(checks), failed=[c for c in checks if not c['passed']])))
sys.exit(0 if evaluation['passed'] else 1)
