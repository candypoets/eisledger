# Synthetic native POS operation pack

Sixteen authored extracted-text cases: fourteen supported operations and two
intentional missing-evidence cases. `prestate.json` is explicitly synthetic
pre-operation setup. Monetary values are source literals; Odoo calculates.
`private-expectations.json` is evaluator-only and never enters Jev context.
The frozen full-year source pack is unchanged. This pack does not test OCR.

Cases cover split and partial payment, grouped settlement with fee, reserve
withholding/release, paid/unpaid full refunds, customer-liability chargeback,
retained float, approved cash loss/gain, grouped deposits, and simple/grouped FX.
The chargeback remains an open disputed receivable after its supported posting.
Unknown cash losses and amount-only partial refunds must cause zero writes.
Foreign no-tax original receipts isolate currency mechanics; they do not certify
real-world tax treatment. No fixture identifiers or amounts belong in executors.

Run only against an explicitly enabled owned disposable integration tenant:

    python experiments/jev/workflows/run_pos_executors.py <new-run> <latest-budget-report> experiments/jev/fixtures/pos-execution-v1

Evaluate separately:

    python experiments/jev/evaluation/pos_executors.py <run>/execution <run>/odoo-snapshot.json experiments/jev/fixtures/pos-execution-v1/private-expectations.json

Final evidence is under `../../runs/pos-executors-v3`. Earlier failed attempts
remain retained. Universal layout parsing, multiline partial returns, credit
netting and arbitrary FX/fee combinations are outside this pack's coverage.
