# Odoo record operations

Use `eisledger-odoo call MODEL search_read` to inspect business identifiers and states before mutation. Request only
the fields needed for the decision, and use a reasonable limit.

## CLI calls and efficient batches

The outer `--args-json` array contains separate method arguments. For a standard
recordset write, IDs and values are two arguments, not one mixed array:

```sh
eisledger-odoo call res.partner write --args-json '[[17],{"name":"Example"}]'
eisledger-odoo call res.partner read --args-json '[[17], ["name", "vat"]]'
```

Use actual returned IDs, not the example ID. `[[17,{"name":"Example"}]]`
is malformed. The CLI rejects malformed positional writes before connecting;
other method signatures and accounting validity remain Odoo's responsibility.
Inspect the installed method contract when uncertain. Prove a new mutation shape
on one intended record and read it back before expanding it across a batch.
If a signature fails, fix that call before trying the same shape on more records.

For dependent operations, use [RPC execution](rpc-execution.md): a JSON plan avoids
nested shell escaping, references actual earlier results, and records each outcome
in a one-use receipt. The batch stops on failure; it does not undo earlier RPCs.

Read compatible records together with selected fields. Use a supported recordset
operation for identical changes where its semantics permit it; do not assume every
method supports multiple records. Filter by current state before transitions: do
not repost already posted records. Avoid repetitive full-record discovery output.

For interdependent journal-line corrections, use the supported parent operation
with relational commands in one transaction, rather than separate writes that
temporarily unbalance the entry. Inspect that model's supported correction workflow
first; never disable balance checks to make a sequence work. Separate CLI calls
are separate transactions, not an atomic batch (see completing-work.md).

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

An absent dedicated model does not establish that Odoo cannot represent a treatment.
Check ordinary invoice lines and configured native taxes before declaring a gap.
Where sources explicitly separate taxable and untaxed pricing components, preserve
those components as distinct inputs and let Odoo calculate the applicable tax,
including a price-inclusive tax where supported. Never derive a missing component
by subtraction. Verify source totals, native tax lines and reporting tags; retain
any source discrepancy rather than altering inputs to force agreement.

For a margin-VAT sale with explicitly printed acquisition-price and gross-margin
components, ordinary `account.move` invoice lines can preserve the untaxed price
component and the VAT-inclusive margin component separately. Use the installed
sales tax and its native price-inclusive variant for that margin, with supported
accounts and reporting mappings. Read Odoo's resulting tax base and tax lines;
verify the total, VAT reporting treatment and source discrepancies. No dedicated
model named "margin" is required for this representation. If either component or
its applicable tax is unsupported, retain that precise gap without fabricating it.

## Complete drafts before immutable transitions

Resolve the related company/employee records before recording their evidence.
Inspect the destination's accepted selections and provenance requirements: a
record valid in isolation may not yet be usable by its consumer. Complete the
draft's facts, effective dates, document classification and relationship links,
then read it back. Copy source path/hash and returned IDs from those records using
batch `$ref` results; do not reconstruct a second copy of the same provenance.

Use `eisledger-odoo evidence-apply` for evidence needed immediately by a destination
record/configuration; its syntax is in [RPC execution](rpc-execution.md). It invokes
the installed atomic operation without hand-built positional arrays. Consumer
rejection leaves newly recorded drafts editable; do not fall back to separately
sealing a rejected draft. This changes neither permissions nor review authority.

Configure applicable inputs, not every discovered field. Optional exception flags
and evidence links can activate additional requirements. Establish applicability
from source evidence and field help before setting them; never invent a fact or
remove an applicable safeguard merely to make validation pass.

After rejection, inspect state before fixing the existing draft. An idempotent
ingest retry must carry the same payload; it is not an update API. If already
recorded, use the documented linked correction without altering original evidence
or pretending an extraction correction is a newly received authority letter.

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
