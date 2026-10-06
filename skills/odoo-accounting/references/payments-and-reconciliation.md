# Payments and reconciliation

Treat invoice/bill posting, payment registration, bank evidence, and reconciliation as
separate facts. One does not prove the others.
Use the [operation boundaries](completing-work.md#scope-a-blocker-to-an-operation)
to distinguish invoice allocation from independently supported cash recording
and processor reconciliation. A draft invoice is not itself a cash-recording blocker.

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

Separate the transaction timeline from a contradiction: recognition, invoice,
due date and settlement can belong to different periods. Establish the balance
at the reporting date and link evidenced later settlement without moving either
event merely to make dates agree. For net settlements, inspect the advice for
supported fees, withholding or partial payment; use Odoo to calculate and verify
the resulting residual. Neither an amount difference nor a date difference alone
proves bad evidence. Tax timing and deduction follow the evidenced regime and
installed localization guidance, not an assumed requirement that every invoice
must already be paid.

## Workflow

Start with the installed configuration, not a remembered journal ID:

```sh
eisledger-odoo bank-context
eisledger-odoo bank-context --journal-id 7
```

The ID is illustrative: choose the actual bank/cash journal matching the source
bank account and currency. The helper chooses nothing and reports missing default
or suspense accounts; it refuses a miscellaneous journal as a bank journal. If no
suitable journal exists, configure one through the supported Odoo workflow from
the available evidence, or retain that precise configuration gap.

Inspect the returned payment-method lines for outstanding accounts. In this Odoo
version, `account.payment.method.line.payment_account_id` overrides the company's
inbound/outbound payment-account defaults; these are not guessed fields on
`account.journal`. A blank journal currency uses the company currency. Discovery
does not authorize an exchange rate or independently calculated FX adjustment.

Prefer the installed bank-statement/payment workflow for bank evidence. Resolve
known counterparties, accounts, currencies and invoice links before posting when
the evidence supports them. Do not create generic journal entries merely to reopen
and reclassify them in the next pass. Suspense is appropriate for genuinely
unresolved items, with the missing evidence recorded; it is not a substitute for
using information already available.

Keep each supported reconciliation group separate. Combining unrelated matches
in one `reconcile` call can net unrelated balances rather than establish the
intended matches. Read back the affected residuals and links, not just the call's
success status.

Before a new reconciliation shape, inspect the intended journal-item group:

```sh
eisledger-odoo reconcile-check 31 32
```

Use actual `account.move.line` IDs. This read-only command reports company,
account, posted/reconciled state, Odoo residuals, and partner/currency differences.
It neither matches evidence nor calculates or reconciles. No structural blockers
does **not** mean the transactions belong together.

`account.move.line.reconcile` operates on same-account posted journal items.
An invoice receivable/payable, payment outstanding account, bank liquidity account
and statement suspense account are different legs—not interchangeable candidates.
When a payment already exists, link the bank evidence through its outstanding leg;
do not record another payment for the same cash movement. When classification is
unfinished, use the supported balanced parent correction described in
[Record operations](record-operations.md), then re-read the resulting lines. Do not
change an account merely to make mismatched reconciliation IDs pass.

Inspect a statement line's `move_id` and that move's lines to identify the actual
legs. Do not assume UI methods such as `button_reconcile` or
`process_reconciliation` are public RPC methods in this installation. Use the
installed knowledge/source contract and actual read-back, not method-name guessing.

Search existing payments and bank lines by stable source identifiers before
importing missing evidence. Read back residuals and reconciliation state after
the supported match. Leave unmatched/ambiguous items open with a precise exception.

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
