# Odoo record operations

Use `search_read` to inspect business identifiers and states before mutation. Request only
the fields needed for the decision, and use a reasonable limit.

## Core models

- `res.partner`: customers, suppliers, authorities, and other counterparties.
- `account.move`: customer invoices, supplier bills, credit notes, and journal entries.
- `account.move.line`: journal items, tax tags, residuals, and reconciliation state.
- `account.payment`: payments.
- `account.journal`: sales, purchases, bank, cash, and miscellaneous journals.
- `account.tax`: configured tax records.
- `account.account`: chart-of-account records.
- `account.fiscal.position`: tax and account mappings where configured.
- `res.company`: company accounting settings and lock dates.

Additional localization models may exist. Inspect `ir.model` and installed modules before
assuming a model or field is available.

## Duplicate keys

- Partner: VAT/registration identifier first; otherwise normalized legal name plus address.
- Customer invoice: company, move type, customer, invoice number/reference, date, currency,
  and total.
- Supplier bill: company, move type, supplier, supplier invoice reference, date, currency,
  total, and tax breakdown.
- Payment: journal, partner, direction, amount, currency, date, and reference.
- Journal entry: journal, date, external reference, balanced lines, and source evidence.

An exact match usually means reuse or verify. A partial match means inspect; it is not
permission to create a duplicate.

## Creation and posting

1. Resolve the existing partner, product/category, journal, accounts, currency and
   fiscal context from source evidence. Use installed localization guidance for input
   classification and configured product/account taxes and fiscal-position mappings
   for tax selection. Check that the selected records describe the actual transaction.
2. Populate source-stated quantity, unit price, discount and other required inputs.
   Let Odoo compute tax lines, rounding and totals. Preserve explicitly stated source
   net/tax/gross amounts for comparison, without independently deriving missing values.
   A missing or contradictory tax mapping is a configuration exception, not permission
   to invent a percentage or calculate the tax yourself.
3. Create the record with a stable reference that can be searched on a repeated job.
   Capture the IDs actually returned by the successful call. Never predict IDs from
   a sequence or a previous failed creation: rolled-back transactions can consume
   sequence numbers. After an error or uncertain response, search by the business
   identifier before retrying or referring to a record.
4. Preserve the source document date in `invoice_date`. Use a different accounting `date`
   only when the period treatment requires it, and record the reason; never substitute the
   due date or month-end merely for convenience.
5. Read it back and confirm company, type, partner, invoice date, accounting date, due date,
   currency, selected expense or revenue accounts, lines, taxes, and total.
6. Post it when the evidence supports posting and the job calls for completed bookkeeping.
7. Read it back again and capture its name/reference, state, amount, and residual.

Do not infer an invoice from payment proof. When a document is genuinely an invoice but a
material fact needed for posting is unresolved, create a draft only if that preserves useful
work and clearly record what blocks posting.

## Corrections

- Correct an unposted draft directly when the evidence is clear.
- Correct a posted customer or supplier document with the appropriate reversal or credit
  note, preserving links and dates.
- Correct a posted journal entry through a documented reversal and replacement when
  appropriate.
- Do not backdate a correction merely to make a report agree; use the legally and
  accounting-appropriate period established from evidence and localization guidance.

## Verification

After mutation, verify:

- exactly one intended record exists;
- debit and credit totals balance where applicable;
- posted state and dates are correct;
- partner, currency, taxes, accounts, and totals agree with evidence;
- source reference is searchable;
- downstream residual, reconciliation, and tax-report effects are plausible.
