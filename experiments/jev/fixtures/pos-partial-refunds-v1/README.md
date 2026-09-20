# Single-line partial-return integration pack

Two authored synthetic sources return one unit from a two-unit original sale.
One original is paid; the other is unpaid. Each source states quantity and credit
total/tax. Odoo's reversal wizard creates a draft credit; source quantity changes
its line, Odoo recomputes, and native posting/reconciliation applies it. The paid
case records an evidenced bank payout; the unpaid case reduces the receivable.

The manifest chooses the actual POS entrypoint. Initial ledger inputs are
explicitly synthetic. No private expectation is read by Jev or the executor.
Sources are extracted text, not an OCR benchmark. The native snapshot omits line
quantity; the evaluator checks its exact source occurrence plus native financial
outputs, and does not claim an independent native quantity assertion.

    python experiments/jev/evaluation/pos_partial_refunds.py experiments/jev/runs/pos-partial-refunds-v1 experiments/jev/fixtures/pos-partial-refunds-v1
