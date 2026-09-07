# Period close

## Quarterly close

1. Inventory and classify all source evidence for the exact period.
2. Confirm sales invoices, supplier bills, credit notes, expenses, and bank statements are
   complete or listed as exceptions.
3. Reconcile supported receipts and payments; list unmatched bank lines.
4. Review draft, unposted, duplicated, reversed, and out-of-period entries.
5. Review receivables, payables, payroll/social charges, taxes, fixed assets, and material
   balance-sheet accounts.
6. Complete the TVA review when the period is a VAT filing period.
7. Produce reproducible control totals, assumptions, and an exception report.

## Annual close

1. Confirm opening balances and continuity from the prior approved year.
2. Confirm all in-scope periods and bank accounts are complete.
3. Reconcile receivables, payables, bank, VAT, payroll/CCSS, and direct-tax balances.
4. Review fixed assets, depreciation, disposals, inventory when applicable, accruals,
   deferrals, provisions, loans, shareholder/current accounts, and foreign-currency items.
5. Review cut-off around the fiscal-year end and subsequent evidence affecting estimates.
6. Produce the final trial balance and closing exception list.
7. Prepare annual accounts and filing artifacts using
   [annual-accounts-lbr.md](annual-accounts-lbr.md) only after the ledger is supported.

When a takeover or close is blocked, preserve useful preparation in a dated
workpaper under `reports/annual_accounts/<fiscal-year>/`: supported source totals,
the provisional opening-balance bridge, discrepancies, and the precise schedules
needed from the previous accountant. Label unresolved amounts and mappings as
provisional; they do not authorize opening postings or a completed filing. Create
this workpaper as part of the initial request, without waiting for the client to
ask again for the calculations already performed.

## Exception record

For every unresolved item, record:

```text
period, source_path, issue_type, date, counterparty, amount, currency,
odoo_model, odoo_reference, proposed_action, owner, status
```

A period is ready only when every source is classified or explicitly under review, all
supported ledger work is complete, control totals are reproducible, and remaining
exceptions are precise enough for a client or expert to resolve.
