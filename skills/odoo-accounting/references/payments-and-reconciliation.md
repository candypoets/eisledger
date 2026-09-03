# Payments and reconciliation

Treat invoice/bill posting, payment registration, bank evidence, and reconciliation as
separate facts. One does not prove the others.

## Match evidence

Use, together:

- amount and currency;
- payment date and value date;
- payer/payee and bank account where available;
- invoice, communication, end-to-end, or authority reference;
- expected direction and journal;
- outstanding residual and prior partial payments.

Do not force a match based on amount alone. Detect bank charges, grouped payments, partial
payments, overpayments, refunds, currency differences, and transfers between company
accounts.

## Workflow

1. Verify the bank or payment journal and its company/currency.
2. Search for an existing payment or bank line using stable source identifiers.
3. Confirm the related invoice, bill, tax, payroll, loan, transfer, or expense record.
4. Create/import the missing payment evidence once only.
5. Reconcile supported receivable, payable, or suspense lines.
6. Read back residual amounts and reconciliation state.
7. Leave unmatched or ambiguous items open with a precise exception and proposed evidence.

## Controls

- Statement opening balance plus movements equals closing balance.
- Imported source rows equal accepted, duplicated, and excepted rows.
- Transfers between company accounts are represented on both sides without creating income
  or expense.
- Reconciled amounts and currencies agree; partial reconciliation leaves the expected
  residual.
- Payments to ACD, AED, and CCSS reconcile to the correct liability or receivable and tax
  period, not merely to a generic expense account.
- Reversals and refunds do not remain reconciled as ordinary positive payments.
