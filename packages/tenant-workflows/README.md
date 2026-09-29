# Tenant event execution

Python invokes `run.mjs` with trusted tenant configuration. The outer
**coordinator** owns verified email intake, accounts, isolated workspaces and
outbound delivery. The **JS runner** in `engine.mjs` supervises accounting and
vault loops through `packages/workflow-runtime/events.mjs`, then dispatches the
final Codex correspondence handler outside both loops.

Other accounting and vault interpretation tasks may use `gpt-6-luna`; the final
email-drafting handler uses `gpt-6-sol`. Invoice structure is read first by the
OpenRouter `google/gemini-3.1-flash-lite` visual adapter. Invoice assessment then
uses the Jev account hierarchy and native tax selector. An unresolved invoice
accounting choice stays in review and does not launch a second visual accounting
pass. The separate source-cited Luna account interpreter remains available for
legacy non-Gemini paths in `account_interpreter.mjs`.

## Focused invoice replay

For a retained tenant run, replay the Jev account/tax path directly, without
mail intake, visual extraction, or Odoo writes:

```sh
node --experimental-sqlite scripts/replay_invoice_jev.mjs \
  --workspace /path/to/tenant/workspace --out /tmp/invoice-jev-replay
```

Use `--reference TEXT` for one invoice or `--include-receipts` to add expense
receipts. The report is `report.json`; each case also retains its Jev calls.
New runs save the exact `invoice-jev-input.json` and `invoice-jev-trace.json`
under the private accounting workspace. The replay prefers those exact inputs.
For older runs it reconstructs the input from retained structured events and
one saved invoice assessment catalog, so Odoo configuration may differ from
the original decision. An invoice without valid structured source lines cannot
enter this path; its visual extraction must be fixed first.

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

An invoice with otherwise complete visual structure but no printed currency
parks its existing `invoice.structure_blocked` event as a client request. The
correspondent asks for the invoice reference and three-letter currency code.
A source-quoted `hint.invoice` in the next run wakes that event. Its handler
accepts only a unique Odoo currency explicitly linked to that reference (or
an explicitly numbered range), retains the email quotation as currency
evidence, and emits the ordinary `invoice.extracted` event. Unrelated or
conflicting hints leave the invoice parked. A currency printed on the source
but unavailable in Odoo remains an internal configuration blocker.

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

`invoice_structure.mjs` sends every hash-verified original page, tenant company
context, client request and supplementary extracted text to Gemini in one
structured-output call. Gemini identifies every invoice, owns multi-page
grouping, extracts lines and discounts, and supplies the tax facts required by
the later selector. This replaces the preliminary Jev page-boundary calls and
the separate OpenRouter tax-field call. Strongly supported normalized or
inferred values remain explicit as `model_inference` evidence rather than being
rejected because their normalized value is not a literal substring of a quote.
The provider's strict JSON schema supplies the wire contract; the former
verbatim-substring validator and its correction retry are not in the production
path. Printed totals and line amounts are still checked through Odoo's native
calculation and readback stages. Incomplete structures remain blocked before
accounting treatment.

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

#### Bounded PCN account selection

`invoice_account_hierarchy.mjs` makes three Jev decisions for **one invoice
line**. Production account selection uses that line's cited page and exact
source quote; tax selection receives the complete identified invoice. Bundle-wide
attachment text is not a valid substitute. The purchase/sale direction first
restricts the eligible company chart.
Jev then chooses a broad accounting kind, a four-digit PCN parent, and one exact
Odoo account ID. The parent choice uses the official PCN parent and child labels;
the final choice shows each account's full labelled ancestry and Odoo leaf name.
The caller supplies those labels from a versioned Odoo/PCN reference; the
standalone diagnostic used the [eCDF PCN mapping](https://ecdf.b2g.etat.lu/ecdf/pcnMappingTables).
All three decisions include `NONE` and `AMBIGUOUS`; every decision has at
most 125 real candidates (127 choices including those exits). The unique
highest-scoring choice advances at each stage, even when its confidence is
low. `NONE`, `AMBIGUOUS`, or a tied highest score stops selection. The result
returns each stage's leading choice, model choice, confidence and full score
distribution for the audit trail. The final leaf choice contains **every
eligible account in the chosen parent**, not merely sector-profile recommendations. Ordinary
purchase-invoice candidates currently cover PCN
families 20–23, 30–32, 36–37, 60–61, and 64–65. The invoice's account
choice describes what was bought or sold. If its expense belongs partly to a
later period, Odoo handles that timing in a separate deferred-expense operation;
prepayment accounts do not compete in this selection. Payroll, depreciation,
direct taxes and clearing accounts stay in their own workflows; a purchase
outside this diagnostic scope needs the full-chart recovery. The selector does
not choose a tax or write to Odoo.

The selected ID is valid only if it belongs to the current company's eligible
chart, all three stages have unique leading scores, and the final account is
in the chosen parent. A missing fit, a leading exit or tied score, incomplete
chart, or more
than 125 candidates stops this path as unresolved. The caller retains that case
for review. It must not pick the closest leaf, book to suspense, or request a
client clarification merely because the shortlist failed. A genuine missing
source fact or configuration gap remains reviewable.

Sector profiles and tenant posting history may rank choices in a future
version, but cannot remove valid installed accounts from the broader recovery.
The standalone Actino diagnostic compares selections with previous ledger
entries; matching an earlier entry alone does not prove its treatment correct.
In the 2026-09-28 offline Actino diagnostic, real Jev evaluated seven invoice
lines using retained source text, Actino's exported live Odoo chart, and eCDF
parent labels. The rail ticket reached the correct `6152` travel parent. With
the relaxed leaf rule and only the invoice/email context, it picked `615212`
staff travel at 0.41 probability; with dated evidence that the traveler was
Actino's founding manager, it picked `615211` management travel at 0.78. The
other six previously stopped at the broad kind choice. After removing deferred
charges and allowing the leading family into stage two, a six-line replay
selected the earlier account codes for the spice shelves (`618520`), both
event tickets (`618200`), and Dropbox (`613200`). The towels and Nexus
participation reached stage two but stopped at its previous confidence gate;
their leading parents scored 0.40 and 0.65, respectively. This prompted the
leading-parent rule and use of invoice-specific text in the next replay. In
that replay, the towels' pages 3–4 contained no spice-rack text; Jev still
preferred `6038` other consumable supplies at 0.40 and selected installed
`603800`, rather than the earlier ledger's `603500` office supplies. The
whole-file text was an input-boundary error, but removing it did not change
the leading towel parent or its score in this sample. Nexus selected `618200`,
matching the earlier ledger. Any Dropbox deferral remains a separate Odoo
operation. The rail result shows why available company-role evidence should
be supplied before selecting an exact code. It does not prove
the historic manager appointment remained effective in 2026. These
observations preceded the production handoff and do not establish a posting outcome.

With `NONE` and `AMBIGUOUS` added to the leaf choice, a seven-line, page-scoped
replay selected all seven leaves. Five matched the earlier ledger. The two
differences were towels (`603800` instead of `603500`) and rail (`615212` staff
travel instead of `615230` business assignments). The rail leaf led with only
0.47 probability and 0.38 model confidence; its next choice scored 0.21. These
scores are recorded per stage, so a leading-score selection remains reviewable.
The seven-line replay supplied only the company's name. Replaying rail with the
earlier 2013 incorporation record's historical manager role changed the leaf to
`615211` management travel (0.46 leading probability, 0.37 model confidence).
The prior role-aware diagnostic had also selected `615211`, but with 0.78
probability; that score did not repeat under the current prompt and page-scoped
evidence. The 2013 record does not establish the traveler's role in 2026.

A separate account-only probe used the original Actino contractor PDFs 027–029
and the exported Actino chart. Six representative paid descriptions (two per
invoice, including work on the second page of invoice 028) all selected
`613200` IT services. Their leading leaf probabilities were 0.90–0.96.
The 18 Jev decisions did not assess every invoice line or determine the
missing billing currency, so these invoices remain unpostable on that evidence.
The standalone account probe passed the complete invoice-scoped text rather
than silently truncating later pages at 12,000 characters. Production account
selection now uses each line's exact source quote so another charge or invoice
cannot dominate that line's PCN choice.

`invoice_treatment_hierarchy.mjs` composes the account decision
with `invoice_tax_selection.mjs`. The tax step narrows installed company taxes
using a source-printed positive rate and the selected account's supported
goods/services scope. A seller-section Luxembourg VAT identifier plus a
printed positive rate can establish a domestic candidate. If Odoo has selected
a fiscal position, the step can propose a mapped tax from an Odoo
account/company base tax. The invoice must still support that proposal before
selection. A printed zero supplier tax amount does not imply a
0% Odoo tax; a foreign purchase may need a reverse-charge tax. One Jev choice
checks a mapped proposal or chooses among remaining native candidates using
the full invoice and tax metadata. Low-support or ambiguous choices remain
unresolved.

`invoice_jev_assessment.mjs` is the first invoice-assessment path after visual
structure and Odoo catalog retrieval. It applies the account and tax decisions
to every charge, uses the configured unallocated RDR account for a bare
invoice-level discount with uniform tax treatment, and validates the result
against source-citation and native-ID checks. If the staged result is
incomplete, the invoice stays reviewable. Odoo's configured purchase default
can narrow the rate among native intra-Community acquisition taxes when the
invoice supports that regime.

The Gemini structure result already contains seller and buyer roles, VAT
identifiers, supply kind, printed VAT rate, goods movement and printed tax
wording. The separate tax-field enrichment pass has been removed. Jev and the native
tax selector consume the persisted Gemini fields directly.

An Odoo source-total or source-line mismatch first enters bounded deterministic
repair inside the recording stage. The workflow retains the selected account
and semantic tax IDs and tries only source-backed representations: an explicit
printed extended line amount and the net or price-included variant of the same
native tax. Odoo calculates every candidate. A unique candidate must match the
printed line, net, tax and total values exactly; every unsuccessful draft is
verified and removed. The accepted representation continues directly to
posting without another model decision.

Before recording, an explicit discount returned both as an invoice line and as
a separate discount object is merged when its source description and amount
match. This prevents the same printed reduction from reaching Odoo twice.

If no deterministic representation matches uniquely, the workflow gives
Gemini the original invoice pages together with Odoo's verification flags and
readback. The corrected structure is a new immutable revision. A second
mismatch remains under review; the workflow never loops or leaves a rejected
candidate draft in the ledger.

`accounting/workflows/tax_code_context.mjs` builds a shared description of
each installed Odoo tax for both the Jev selector and the invoice tax
interpreter. It follows that tax's invoice or refund repartition lines to the
ledger accounts and eCDF report tags, preserving the full report path and box
number. Recognized report paths also yield a short explanation of the Odoo
effect, such as supplier-invoiced input VAT versus customer-accounted VAT.
These descriptions explain the configured treatment; the invoice and company
evidence still determine whether it applies. Missing Odoo report metadata
stays missing rather than being guessed from a tax ID or percentage.
When an invoice explicitly establishes an EU goods movement, a zero-VAT
intra-community supplier exemption, the seller and buyer VAT identities, and
Luxembourg delivery, the unique Odoo EU-goods candidate is selected without
Jev. A sole candidate without that supporting source evidence remains subject
to interpretation; its uniqueness alone does not establish VAT treatment.

The 2026-09-28 saved Actino probe selected account `618200` and Odoo tax ID
`51` for the Nexus event fee in three Jev account calls and no tax call.
In a focused seven-line replay, only Nexus resolved its tax. Rail, two German
Amazon goods lines, two French Weezevent fees and Irish Dropbox remained
unresolved after one Jev tax call each. A fresh isolated synthetic Odoo tenant
was acquired in 4.38 seconds. Its five selected expense accounts had no
account-level default tax; the company purchase default was service tax `51`.
Odoo assigned position `2` to a synthetic Luxembourg supplier and position
`4` to synthetic French, Irish and German suppliers with country/VAT fields.
Position `4` maps service `51` to `43` and goods `27` to `19`. These are
synthetic scenario results, not proof of Actino's stored partner configuration.
Given position `4` for the Amazon towel line, the selector proposed `19`, but
Jev did not support it sufficiently from the invoice, so no tax was selected.
Contractor
invoice 027 had no printed currency and no tax ID from a standalone Jev tax
probe. The saved Actino Odoo fiscal mapping shows that, **if Odoo selects**
Extra-Community fiscal position 5 and the service base tax is 51, it maps to
native purchase tax 35; the probe did not establish that position or base tax
on a partner, or record any invoice. Tax-ID selection does not independently
establish VAT registration or deduction rights. This composed path is used by
production invoice handlers and remains subject to native Odoo verification
before posting.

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
