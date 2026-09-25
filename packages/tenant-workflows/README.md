# Tenant event execution

Python invokes `run.mjs` with trusted tenant configuration. The outer
**coordinator** owns verified email intake, accounts, isolated workspaces and
outbound delivery. The **JS runner** in `engine.mjs` supervises accounting and
vault loops through `packages/workflow-runtime/events.mjs`, then dispatches the
final Codex correspondence handler outside both loops.

All Codex calls inside accounting and vault handlers use `gpt-6-luna`.
The final email-drafting handler uses `gpt-6-sol`. Existing Jev decisions
remain on Jev. Tax selection goes directly to the source-cited Luna interpreter
with the complete eligible native tax catalog; no Jev tax screening runs in
production. Account interpretation also uses the Luna provider in
`account_interpreter.mjs`.

## Durable contract

Every event has `{id, timestamp, kind, content, dependencies, tags}`. All fields
are immutable, including broad dependency-kind names and creation `tags.run_id`.
Corrected information creates another event. The subscription view is a faithful,
read-only projection of dependencies; parking never changes subscriptions.
Tags may identify an older resolved event and the actual evidence used through
`resolved_event_id` and `unblocked_by`. A broad wake alone proves no resolution.
Creation ancestry, wake subscriptions and economic operation identity are distinct.

Handlers call `ctx.enqueue`, `ctx.finalize`, `ctx.park(reason, details)` and
`ctx.fail(reason, diagnostics)` directly. Successors and parent finalization commit
atomically. Successors enter ordinary kind dispatch; handlers do not execute
children recursively. Outputs belong in successor content, never handler returns.
Terminal kinds enter finalized immediately. Durable side-effect evidence can also
be committed with a park/failure. Unexpected exceptions and missing dispositions
become failed attempts; internal diagnostics stay in the account audit.

Pending (`replayable`), failed and finalized buckets survive later emails and
sessions. Finalization signals subscribed kinds. Claim-time watermarks preserve
notifications arriving during execution; re-parking creates no signal. Bounded
async dispatch counts handlers through awaited bucket operations. The tenant job
lock excludes competing execution. Fixed-point checks and settlement insertion
share a transaction with intake ordering. Dispatch/handoff budgets produce an
incomplete run, never a settlement assertion.

## Kind catalog

`event_catalog.mjs` and its imported catalogs are authoritative. Principal paths:

After spam routing, Luna extracts an email-stated goal and source-quoted hints.
`hint.company` uses a second focused Luna extraction to identify a quoted name
or RCS, reads the tenant's Odoo company identity, and queries the shared,
read-only STATEC research service. The same recoverable hint handler fills the
assigned Odoo company only when its name is empty or a known placeholder and its
RCS is absent, and verifies the native readback before finalizing. Its
`hint.recorded` outcome retains research and write evidence. Existing named
companies remain unchanged. New work emits no `hint.company_researched` or
`hint.company_updated`; their catalog entries remain for persisted legacy events.

Mail interpretation publishes hints before first-pass document dispatch.
Classifiers may run concurrently with company research. `document.received`
subscribes to `hint.company` at creation and reads current Odoo identity on each
attempt, without changing the case's original company snapshot. Unknown identity
parks classification; finalizing the hint wakes it, including if finalization
races with parking. Finalized classification is not replayed. Public historical
filings establish neither current tax status nor accounting balances. Other hint
kinds retain source-bound context for later domain reconciliation.

TODO: Link `hint.invoice` to a classified attachment or existing Odoo invoice
using explicit source identifiers and a bounded candidate choice. Feed a unique,
source-quoted link into invoice treatment before posting; leave ambiguous links
for review and retry when new evidence arrives. The final correspondent may
describe the hint and settled result but must not reclassify the invoice.

Document-period tasks subscribe at creation to the relevant extraction and payroll/opening kinds. They verify retained date occurrences and publish immutable period outcomes used by vault facets. They do not move originals or change dependencies. Reference-only documents need no mandatory fiscal-period task; broad wakes are never treated as date evidence.

```text
email.received -> email.routed / email.spam
              -> email.interpret_requested -> email.interpreted
                                          -> hint.company (research + native identity write) -> hint.recorded
                                          -> hint.invoice / hint.bank / hint.other -> hint.recorded
              -> email.evidence_import / email.accounting_requested
              -> document.received -> document.classified -> document.archived
                                                         -> document.review_required
                                                         -> document.period_required -> document.period_resolved
                                                         -> accounting admission

invoice / credit_note:
  received -> extracted -> counterparty_resolved -> treatment_selected -> recorded
           -> source_verified                           recorded -> posted / draft_approved
  posted / source_verified -> reconciliation -> reconciled

pos_receipt.received -> pos_receipt.classified -> shared invoice stages above
  -> pos_receipt.settlement -> pos_settlement.sources_selected
  -> pos_settlement.planned -> pos_settlement.recorded -> pos_settlement.completed
pos_exception.received -> classified -> mapped -> recorded -> reconciled -> completed

bank_statement.received -> mapped -> imported -> completed
                                  -> payments.updated (one batch, no reconciliation)

currency_rates.requested -> currency_rates.updated -> subscribed invoice/bank work
  successful acquisition also wakes other pending acquisition requests
opening_balance.received -> opening_balance.recorded
workforce.evidence_received -> workforce.evidence_recorded -> report input replay
administrative_correspondence.received -> administrative_correspondence.interpreted
                                      -> administrative_correspondence.action_required

payroll register -> payroll.employee_period_requested (per employee/month)
payroll_inputs.received -> payroll.identity_resolved -> payroll.employee_recorded
  -> payroll.configuration_resolved -> payroll.input_requested (one native input at a time)
  -> payroll.posting_configuration_requested -> payroll.period_requested
  -> payroll.payslip_requested -> payroll.preparation_requested
  -> payroll.review_package_requested -> payroll.prepared
  register scope completion -> payroll.register_routed

accounting fixed point -> accounting.settled
  -> vault.unmatched_review -> bank.unmatched_finding
  -> vault.plan -> vault.scope_requested -> vault.scope_resolved
                -> vault.report_requested -> vault.report_computed
                -> vault.report_export -> vault.artifact_published
                -> vault.payroll_export -> vault.artifact_published
  -> vault.ledger_work_required -> accounting events -> accounting fixed point
vault fixed point -> vault.settled
outside both loops: correspondence.requested -> correspondence.drafted
```

Payroll input/preparation successors reference a finalized immutable checkpoint
owner instead of copying its evidence and native metadata into every event.
Reference checks preserve case, document and source-hash identity. Legacy events
with embedded checkpoints remain readable; no existing envelope is rewritten.

Company-information documents are classified and archived for context consumers.
The classified `expense_receipt` route currently lacks accounting admission; it
must not be interpreted as completed receipt accounting.

The graph abbreviates conditional routes. Original evidence is saved in the
accounting loop. Invoice/POS handlers own matching against bank lines as candidate
data. Bank import never reconciles or creates replayable reconciliation events
per line. The vault review publishes one current unmatched finding with native
IDs and source details; immutable historical findings remain but do not keep
resolved client requests alive. Unmatched lines can be fees/transfers or other
items, not necessarily missing invoices.

The vault prepares relevant requested/due/stale artifacts, deduplicated by native
identity and ledger fingerprint. Native ledger changes needed for preparation
return through accounting events before affected publication. Handoffs are finite
and budgeted. Native report/localization gaps remain explicit internal failures;
no substitute calculations are fabricated. Payroll files export from verified
native preparations in the vault phase.

The final correspondence handler directly reads buckets, tags, attempts and
available artifacts. It persists a draft artifact and finalizes; the outer
coordinator sends it. Drafting failure can retry without rerunning completed
accounting. Spam/no-reply policy and the distinction between client-owned missing
facts and internal execution failures remain enforced.

## Adapters, recovery and migration

`accounting/` supplies extraction, classification, validation and Odoo helpers.
Production payroll/POS stages use the JS runner, without a nested workflow
scheduler. Odoo owns calculations, rates, rounding and report totals. Durable
mutation intents, exact read-back and recovery predicates guard externally
committed writes; unsupported recovery remains an internal exception. Mock tests
do not establish live treatment or crash-recovery coverage for every operation.

The SDK adapter uses the package lock's pinned dependencies. Provider credentials
are outside evidence. `run.mjs` verifies tenant Odoo identity; decision retries
never blindly repeat mutations. Dossiers retain source/audit links, not a second
scheduler. Historical case/node runtime remains for legacy compatibility and tests.

`legacy_projection.mjs` converts old case/node state once: completed accounting
becomes finalized admission and outcome events carrying legacy output in content;
classification is copied to `document.classified.content.classification`. Unknown
intermediate inputs are not invented. Admitted unexecuted work becomes ready;
backlogs retain fixed dependencies and legacy provenance. Old result columns are
migration data, not a handler-result API.

```sh
node --experimental-sqlite --test packages/tenant-workflows/*.test.mjs
```

See [migration and historical validation](../../product/TENANT_WORKFLOW_MIGRATION.md).
This architecture change does not deploy, merge or establish new live coverage.

Invoice source extraction keeps confident Jev selections. Missing or low-confidence fields
are passed to `invoice_interpreter.mjs` (Luna) with every original prepared page
and supplementary complete invoice text. Bounded Jev extraction failures use the
same fallback. Page bytes are hash-verified and retained in the tenant workspace
for retries. The fallback can supply only requested fields, with either exact
text quotations or page-numbered visual transcriptions. Visual transcriptions
retain the image hash; they are model observations, not OCR-verified quotations.
Luna must explicitly distinguish an absent optional field from an unreadable or
ambiguous printed value. Only confirmed absence can leave a due date to Odoo or
omit net/tax comparison;
printed totals and line amounts are verified against Odoo's native calculations. When
line structure is unresolved, it returns separate source-backed lines through the
same treatment, Odoo recording and readback stages. Incomplete lines remain
unresolved; no quantities, unit prices or amounts are calculated by the extractor.

### PDF bank row extraction

When delimited-text mapping fails, the runner uses `eisledger.bank_pdf` with
pdfplumber on the original, hash-verified PDF. Recognized layouts include dated
transaction blocks with signed movement and balance cells, and conventional
right-aligned amount or debit/credit tables with English, French or German
headers. No bank/customer name, invoice reference or monetary value selects the
parser. Each extracted row is checked against the retained text, with source
hash, exact quotation, page and geometry preserved. Repeated transaction IDs
are retained (refunds can reuse an ID); economic duplicate detection stays in
the workflow runtime.

This is not universal PDF support: image-only PDFs, unknown layouts, ambiguous
cells, and unsupported table continuations remain explicit review cases. This
adapter extracts source inputs only. Account ownership, currency-rate coverage,
Odoo import, native balance verification and reconciliation retain their existing
boundaries. A personal account is not converted into a company bank account by
successfully extracting its rows.

Pending bank relationship events subscribe to `hint.bank`. On their next attempt
they read source-validated hints from SQLite using the **current execution run
ID**, not the statement's original run ID. The existing bank handler uses a
source-bound Luna assessment for this free-text relationship; supporting hint
IDs must belong to the supplied current-run evidence. An applicable clarification produces
the existing `document.classified` event with the hint IDs, quotations and
relationship decision attached as evidence. Normal bank admission/import then
continues; `payments.updated` wakes waiting invoice reconciliation. The original
statement event is immutable. No separate bank-hint accounting handler or
clarification event family is introduced. Unresolved relationships expose a
client-owned question to the final correspondent.

### Invoice batch recovery

Invoice extraction gives Luna a response schema containing only the requested
scalar properties and, when requested, source invoice lines. Accepted facts stay
immutable. Invalid source evidence receives one correction attempt, then a
replayable `invoice_extraction_response_invalid` internal blocker.

Uncertain document kind, category or textual completeness can use the
read-only document interpreter after focused Jev assessment. Its decisions must
use supported alternatives and source passage IDs, resolved to exact source
quotations without model transcription. Classification of an
economic document cannot establish the tenant's role while its company name is
still the provisioning placeholder. Supporting pages and payment slips are
assessed separately from whether the file establishes a billed obligation;
mixed or incomplete documents retain their review boundary.

A tax interpreter claiming a configuration gap receives one independent review
with the full native candidate set, including archived taxes. Candidate indices
keep each ID bound to its scope, repartitions and report meanings. An unresolved
second assessment remains a blocker; this does not create or activate taxes,
select a rate by name, or change Odoo's ownership of calculations.

Tax selection receives the full eligible catalog in one source-cited decision.
The legacy Jev tax questions remain only for callers that intentionally omit
the tax interpreter; the production runner always supplies it.
Mail quote corrections preserve separate process logs for each invocation.
Follow-up job budgets include retained extracted sources, so an email without
attachments can resume the existing batch under the usual bounded limits.

### Bank hints for invoice payment differences

An identified invoice/payment pair with an incomplete native reconciliation plan
emits `invoice.payment_difference`. Its immutable content retains the invoice,
bank line, selected payable item and payment-relationship evidence. The pending
step subscribes to `hint.bank` and reads source-validated hints from the current
execution run, even when the invoice originated in an older run.

The correspondent receives the specific invoice/payment identifiers and Odoo's
unallocated amount as a client-owned clarification request. A scoped confirmation
of full settlement and that the entire difference is a bank transfer fee can
select a native expense account. Generic fee statements, partial explanations,
FX explanations and conflicting evidence do not authorize fee allocation.

Odoo rechecks the selected payable and current difference under native locks.
Its reconciliation UI methods allocate the already-calculated suspense line and
recompute the plan; the runner/model never derives a fee or exchange rate. Full
settlement is verified before the native transaction returns and again on readback.
The outcome retains the current run and exact source hint evidence. This first
recovery path covers a single outgoing supplier-invoice payment. An explicit
mixed fee/FX breakdown can now resolve it: Luna copies positive source amount
literals, explicit ISO currencies and FX gain/loss direction, and selects distinct
native accounts. Odoo converts the fee, recomputes the remainder and checks the
explicit FX component against it. An inconsistent split rolls back under a native
savepoint and requests transfer evidence; vague mixed explanations remain client
questions. FX-only, partial payments and missing account configuration remain
internal work. Neither the model nor runner computes a balancing component.
Completed correspondence snapshots include both native allocation components.
