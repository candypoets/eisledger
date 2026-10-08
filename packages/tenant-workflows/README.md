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
assigned Odoo company when its identity is empty or a known placeholder. For
an already named company, a verified matching public name may fill a missing
RCS without changing the saved name. Established names and RCS numbers are
never replaced by conflicting research. Native writes are verified by readback;
`hint.recorded` retains the research and write evidence. New work emits no `hint.company_researched` or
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
           -> source_verified                           recorded -> posted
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

Jev's three account-selection steps receive invoice evidence built from the
existing Gemini JSON: the invoice's parties, reference, dates, amounts, tax and
supply facts, context quotes, and the current charge's description, quantity,
printed prices and basis. Quotes retain their page and image/source hashes;
inferences retain their evidence kind. The packet excludes raw PDF/OCR text,
supporting documents and sibling line descriptions. Invoice-wide facts explain
the current line rather than replacing it. Existing company and client-request
context remains available. This adds no extraction call. Gemini context quotes
are persisted in the extracted event as `invoiceContext`.

Visual invoice extraction and invoice assessment park while a company hint for
the originating email is still executing, including for an already named
company. Source-backed tenant VAT evidence is applied before invoice context,
account and tax decisions. The durable `invoice.company_updated` signal remains
available even if a later assessment fails, so subscribed invoices can retry
with fresh Odoo company context. This does not require a successful STATEC match
when none is available and does not bypass Odoo VAT validation. A confirmed VAT
validation rejection preserves the source value, evidence and Odoo reason in
`invoice.company_identity_rejected`, verifies the company remained unchanged,
and continues account and tax assessment. It does not treat the rejected number
as registration. Selected input-VAT, intra-community and reverse-charge treatments
remain under review; supported output VAT and gross expenses can continue.
When the workspace company profile explicitly enables simulation, supplied
fictional VAT evidence remains usable for internal scenario accounting, including
cross-border and deduction decisions. Odoo's rejected company field stays empty;
the decision packet identifies the evidence as simulated, not Odoo-verified.
The simulation setting comes from runner configuration, never an invoice claim.
Connection failures retain mutation-recovery safeguards. Replays reuse confirmed
rejections rather than repeatedly attempting the same rejected company write.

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

### Questions from unresolved accounting cases

Final correspondence receives `blockedCases` with immutable event content,
persisted blocker detail, linked source text and evidence event references.
Invoice Jev failures retain the supplied structured source/company context and
account/tax decision trace. Attempts retain their diagnostic detail.

The final agent may identify a specific missing client fact from this evidence,
after checking the incoming email, company context and hints for an existing
answer. It returns `clarification_requests` with the blocked event ID, missing
fact, why it is needed, exact client question and evidence event IDs. The reply
artifact and `correspondence.drafted` persist those findings; accounting envelopes,
ownership and dependencies are unchanged. The coordinator includes the questions
in missing-information summaries. Existing handler-owned requests remain mandatory.

Validation checks request shape, active blocked-case references, existing evidence
IDs and presence of the question in the email. It does not claim to independently
verify the model's missing-fact interpretation. Classifier abstention, failed OCR,
provider failures and configuration gaps alone never justify client questions.

### Malformed Gemini structure output

The read-only Gemini adapter retries malformed JSON or absent structured content
once with the identical model, prompt, images and schema. It preserves each
provider envelope as `provider-response-N.json` and the attempt status, finish
reason, usage and timing in `invocation.json`, even when both attempts fail.
It does not repair JSON heuristically, invent invoice fields or rerun account/tax
selection. HTTP/provider failures do not enter this malformed-output retry.

An isolated replay of GrandRoute's retained showroom invoice on 30 September
2026 produced valid structures on all three invocations (4.6–5.6 seconds), each
identifying AIK-2026-0410, EUR 385,000.00 and one economic line. This demonstrates
replay recovery on that source, not a guarantee against future provider failures.
The retained original malformed response was unavailable; its exact cause remains
unknown. Evidence: `/srv/eisledger-jeff-test-library/isolated/showroom-gemini-20260930/report.json`.

### Native invoice tax selection and recovery (2026-09-30)

Tax selection first filters the installed native catalog by company, transaction
direction, printed positive VAT rate, supported goods/services scope, evidenced
jurisdiction, source price basis, and applicable Odoo defaults/fiscal mappings.
PCN 703 sales accounts indicate services; 702 and 706 indicate goods. For accounts
without a useful goods/services distinction, the existing Gemini `supplyKind`
provides that distinction when stated. Unknown tax metadata remains eligible;
we do not discard it simply to obtain a smaller menu. Archived installed taxes
remain available for source-dated historical work. No IDs are hardcoded.

The obsolete eight-candidate restriction is removed. A unique, source-supported
native result still needs no model call. Otherwise the normal path makes **one
Jev decision**, with up to 128 native IDs plus NONE, AMBIGUOUS and the existing
supported gross-expense and source-supported no-VAT dispositions. All installed options carry their native
repartition and eCDF explanations. Lossless table compaction is applied before
checking the 128 KB wire limit.

Only when the filtered menu exceeds 128 native IDs or its estimated wire size
cannot fit does Jev first choose a treatment family. Families come from Odoo's
native meanings and accounting effects: supplier-charged VAT, customer-accounted
VAT/reverse charge, import VAT, exempt/outside-scope effects, zero-VAT reporting,
and otherwise unclassified native effects. Geography stays independent context;
a domestic supply can be taxable or exempt. Zero-VAT effects include zero-rated,
exempt and outside-scope treatments; a zero rate alone proves none of those legal
qualifications. Every candidate is represented in one family, including unknown
metadata. The final decision chooses an actual ID within the selected family. A supported
NO_VAT choice can instead return an empty VAT selection directly, including for
net-labelled charges.
A family still too large is an explicit segmentation gap, not arbitrary truncation
or a hidden visual fallback. Family and final-ID scores, filter counts and call
counts are retained in the assessment diagnostics. NONE, AMBIGUOUS and exact ties remain unresolved. A unique leading supported
ID or family is accepted regardless of its confidence, probability or margin;
those scores are retained as review metadata. This is not a new scheduler
or event kind, and neither decision performs accounting calculations.

Source headings matter: a parsed `tax` amount can be an insurance levy, excise,
stamp duty or another non-VAT charge. A VAT registration number in a footer does
not prove supplier-charged VAT on the billed supply. The prompts explicitly
separate those charges from VAT. A successful tax decision does not repair omitted
charges or incorrect invoice structure; Odoo source-total verification still runs.

Focused read-only replay of the retained September 30 benchmark resolves the two
Amazon acquisitions with tax 19 and no model call **using the company's now-saved
VAT**, the GrandRoute notary with one call, and the showroom with two. EXAMPLECO's
sales invoice 21 and insurance still require review after actual model decisions.
These are tax-selection results, not evidence of additional Odoo postings. The
Actino context-size and company-update replay bugs remain separate work.

### Statement date normalization

The PDF adapter retains each printed date and quote, and emits an ISO YYYY-MM-DD
value for downstream transport. An unambiguous slash date in a statement (for
example 16/03/2026) establishes DMY for its other slash dates; a source date such
as 03/16/2026 instead establishes MDY. A symmetric date needs no convention.
Missing or contradictory conventions remain explicit unresolved states; impossible
calendar dates remain invalid. Formatting never changes amounts or accounting
calculations. The retained GrandRoute PDF now passes the JS provenance/date
validator for all 20 extracted rows, including 09/04/2026 → 2026-04-09. This does
not yet establish bank import or reconciliation success.

Gemini's invoice prompt likewise requests ISO `date_iso`/`due_iso` values while
preserving printed date fields and page quotes; unresolved order stays null.
The bank PDF fast path uses pdfplumber and does not need an additional Gemini call.


### Party geography and confidence policy (2026-09-30)

The visual invoice schema now explicitly includes `issuer_address`,
`issuer_country`, `buyer_address` and `buyer_country`, alongside issuer and buyer
names. Each address/country retains its supporting page quote and source/image
hash. A country interpreted from an unambiguous postal address is marked as model
inference; it is not silently promoted to a printed or independently verified
fact. Bank country and shipment destination are not party residence. The previous
schema had no address slots, so Gemini could not return EXAMPLECO's customer address
in structured tax evidence even though it was visible in the PDF and raw text.
These fields flow through the existing materialized `taxContext` into both account
and tax packets; no extra extraction step is introduced.

Invoice assessment reads available native company address/activity fields and,
where installed, the company's own partner industry/NACE/activity metadata. It
also includes quoted current-email `hint.company` events as attributed client
statements. Optional activity lookup failures are recorded and do not abort the
invoice. Missing activity stays missing; a company name is not used to invent an
industry, and activity alone establishes no VAT entitlement.

Both native tax selection and treatment-family selection now accept the unique
highest-scoring admissible choice without numeric confidence, probability or
margin gates. Full scores remain in diagnostics. Explicit NONE and AMBIGUOUS,
exact ties, invalid IDs, missing native configuration, and source/Odoo validation
failures still remain unresolved. This changes tax decisions, not Odoo arithmetic
or source-total verification.

The extraction prompt separates VAT from other statutory charges and fees.
`facts.tax` is printed VAT/GST, not an insurance levy or every amount labelled
Impôts. Other payable charges retain their own economic lines. A premium or
subtotal before additional charges is not a final VAT-exclusive invoice total;
missing final net/VAT amounts are left null rather than independently calculated.


Focused Gemini-image → Jev replay after these changes retains invoice #21's
Scottsdale buyer address and selects native tax 185 from its unique leading
probability (0.40), despite confidence 0.35. No industry was invented or injected
into this fixture. The insurance re-extraction correctly separates the premium,
fee and non-VAT tax, with no invented final net/VAT anchors. Its tax decisions
remain inconsistent: the premium leads to tax 51, the fee ties/abstains, and the
levy produces NONE. This is an unresolved tax interpretation, not a completed
insurance posting. Focused replays make no Odoo writes. Evidence and model scores
are retained under the September 30 benchmark's party-context-and-top-choice
artifact directory.


### Accounting-effect branches and no-VAT obligations (2026-09-30)

The previous location/rate family split is replaced by VAT accounting effects.
Quoted local issuer and buyer locations can narrow the catalog to domestic and
native zero/exempt options, but do not establish that VAT applies. Zero/exempt
candidates are not removed merely because a supply is domestic. Shipment and
reverse-charge evidence can prevent that local narrowing. This uses existing
Gemini fields, without an additional interpretation call.

`NO_VAT` is an explicit choice in both the ordinary native-ID question and the
oversized-menu effect question. A source-supported exempt or outside-scope
obligation returns `tax_id=null`, `tax_disposition=no_vat`; no fictitious rate or
ID is created. This supports purchases and sales with either net or gross source
labels. Native exempt IDs remain available when their VAT reporting is required.
Missing source amounts, a printed positive VAT rate or an already evidenced
acquisition/reverse-charge obligation prevent this disposition. It does not
replace the distinct gross-expense/no-deduction treatment. Both dispositions
retain their source citations and decisions in the assessment trail.

Assessment validation now accepts source-cited no-VAT lines. The existing Odoo
recording adapter already supports empty tax IDs; normal net/tax/total and line
verification still applies to `no_vat`, with no new bypass of source comparisons.
Gemini also preserves the actual supply description from a document title or
contract rather than using a generic premium/fee/monthly-period label alone.

The insurance fixture was replayed through updated Gemini extraction, all three
Jev account/tax assessments, assessment validation, and native Odoo draft/post
verification in the dedicated EXAMPLECO test database. Odoo posted three lines in
account 614800, all with empty tax IDs, and verified the printed total EUR 2147.59
and VAT EUR 0. This matches main's economic total, expense account and VAT result;
main used one consolidated line. No production database or outbound email was
changed. This focused native test did not rerun the orchestrator or rewrite its
older failed event envelopes. Its saved evidence is in the September 30 benchmark
`tax-effect-branch` artifact directory. The focused selector also keeps sales
invoice 21 on native tax 185.

### Bounded invoice relevance and company wake-ups (2026-09-30)

Invoice relevance uses a projection of the existing Gemini extraction: invoice
boundaries, parties, references, source quotes, tax/context facts and line
identities. Monetary line inputs and repeated field hashes are omitted from that
model packet; the full extraction and original sources remain persisted unchanged.
This is a decision-specific projection, not a smaller or incomplete accounting
extraction. A prompt requesting a JSON size cannot enforce a transport limit.

Every relevance request is checked against **30,000 serialized JSON bytes**.
Batches split first; oversized individual sources, primary invoices and company
context split into bounded fields with original JSON paths and string offsets.
Escaped Unicode counts toward the actual wire size. Relevance is the union of
fragment decisions: an exclusion cannot erase an inclusion from another fragment.
Exceptional oversized identifiers/field paths conservatively retain the source
without sending an oversized request. No OCR or extraction model is rerun.

Review-blocked invoice and credit-note stages park with their existing diagnosis
rather than failing permanently. Newly created invoice stages subscribe at
creation to company hints/research/updates and `invoice.company_updated`, including
structure requests and currency blockers. Company-identity review also parks.
Subscriptions on existing envelopes are never rewritten: retained events already
subscribed to `invoice.company_updated` can wake on that kind; older envelopes
without a company subscription still require explicit replay. On wake, unfinished
stages read current Odoo context. Finalized extraction/posting stages stay finalized,
and a blocker that remains unsupported parks again without emitting a wake signal.
Unexpected execution failures and invalid/missing source identities remain explicit
failures; a company update is not an automatic retry of an uncertain mutation.

Regression tests cover the 30 KB boundary, oversized primary/company/supporting
content, exact escaped-string coverage, review parking, immutable envelopes,
fresh company state, current-run outcome provenance and no duplicate postings.

### Invoice admission, transport and native draft recovery

The Gemini structure adapter retries transient network/timeouts, retryable HTTP
responses and malformed structured output within the same bounded extraction
budget (two attempts by default). It repeats the identical read-only request,
retains attempt diagnostics, and never retries ledger mutations through this
mechanism. Permanent HTTP failures remain failures.

Each newly parsed invoice carries a posting status. Preliminary pro formas,
quotes, payment confirmations and documents outside an explicitly requested
period retain their evidence but do not enter account/tax selection or recording.
A pro forma creates a request for the final invoice. Tenant issuer/buyer identity
can correct a contradictory direction. A totals-repair event preserves the
original reference, parties, dates, currency and purchase/sale direction; it may
change the monetary line representation, never swap supplier and customer.

Gemini distinguishes VAT printed for a particular line from invoice-wide VAT.
Tax selection retains exempt/zero-tax alternatives for mixed invoices and can
classify separate statutory charges without applying the header rate to each
line. Explicit line VAT remains binding. Odoo still verifies every line and the
complete invoice net, VAT and gross totals before posting.

Partner resolution first checks source VAT identity and normalized exact names.
Remaining variants use a focused identity decision over existing Odoo candidates;
commercial similarity alone does not merge distinct legal counterparties.
A confirmed deletion of a trial draft invalidates that draft's creation checkpoint.
An unexplained missing native draft becomes a precise review exception rather
than a readback crash or an unverified replacement.

### Automatic report preparation

`EISLEDGER_AUTO_PREPARE_REPORTS=true` makes the orchestrator supply year-end and
VAT preparation policies on each accounting job. The vault loop resolves fiscal
years and VAT periods from posted Odoo activity, existing native report periods
and company configuration, including years still in progress. Empty books do
not fabricate a reporting year. Spam does not trigger preparation. Existing
ledger/source fingerprints keep unchanged report artifacts reusable.

Unknown VAT filing frequency is a precise client-input blocker; quarterly bank
statements are not evidence of quarterly VAT filing. New review drafts use the
installed native sales-VAT regime default; existing declarations preserve their
own regime. Annual-only VAT remains an explicit adapter gap rather than a request
to supply a monthly/quarterly frequency. All monetary report computations and
rendering remain native Odoo operations, with no external filing or submission.

Explicit email-selected reporting periods no longer have a numerical confidence
gate. `NONE` and `AMBIGUOUS` remain unresolved. VAT-frequency and sales-regime
failures have distinct reasons rather than masquerading as period ambiguity.

### Final Sol review and correspondence (2026-10-01)

The runner reviews each unresolved stage at most once per email after ordinary
dispatch has drained. Upstream repairs may expose new failed stages; these are
reviewed in another turn of the same session, without repeating unchanged cases. Recovery sees every active failed/parked accounting kind, including
older work, rather than only Jev invoice abstentions. Superseded document gates,
successful events, recovery bookkeeping and correspondence are excluded. Spam
cannot activate accounting recovery.

The final `gpt-6.1-sol` reviewer first receives a compact backlog and a bundled
briefing: small case facts and diagnostics together, with shared source documents
included once. Briefings up to 128 KB are inlined, avoiding shell output truncation;
larger ones use 16 KB pages. It does not make separate summary,
content, diagnostics and evidence reads for every event. Additional case sections
remain available through a 16 KB reader. Large records remain available as lossless
numbered fragments. Invoice cases offer source-cited assessments; all other cases
offer a supported retry or a precise retained blocker; failed company hints also offer a company-identity interpretation that the normal company handler can consume. This expands
failure visibility, not the set of native accounting operations: margin-sale
recording, unsupported bank layouts and arbitrary input corrections still require
their respective adapters. A retry is appropriate for transient errors or changed
evidence, not an unsupported operation. The runner persists decisions and replays
only selected unresolved stages. Successful mutations and immutable envelopes
are preserved. Source-cited company ownership questions are accepted without
requiring premature account/tax decisions for every line. Company search hints
no longer require character-for-character name/RCS matches against an email
quote. The model supplies the search interpretation; public registry evidence
and the existing Odoo identity still govern enrichment.

Recovery persists an explicit Codex thread ID under the current job. Its Codex
home is job-local and links only the authenticated profile's auth.json, so it
cannot resume another tenant's shared session history. After accounting replay
and vault settlement, correspondence resumes that exact thread and supplies a
compact projection of current verified outcomes. There are two turns in one
session, not two independent investigations. A silently substituted thread is
rejected. Drafting retries retain finalized accounting work.

The correspondence projection contains source references, backlog summaries and
verified records rather than repeated raw events, attempts and diagnostics.
At most 64 KB of the projection is inlined. When it is larger, only the largest
sections receive reader pointers; smaller reply facts remain inline. Recovery
bookkeeping is not repeated as confirmed earlier accounting resolutions, and
drafting must not reread evidence already supplied. The full durable snapshot
remains available for audit.
JSONL receipts retain actual usage. `turn.completed` usage is cumulative within
a Codex thread: summing recovery and resumed drafting receipts counts recovery
twice. Use `scripts/summarize_codex_usage.py` to group by thread, retain its final
total, and derive incremental phase usage. Benchmark comparisons must include all
providers and distinguish cached input. Reduced projection bytes do not establish
model latency, posting parity or token savings without a live replay.

Codex 0.159.2 requires bubblewrap for filesystem-restricted shell execution.
Tenant workers retain the Docker default seccomp policy with explicit namespace
and mount syscall exceptions (`src/eisledger/agent_seccomp.json`, based on the
Apache-2.0 Moby profiles project at https://github.com/moby/profiles). They run
without Docker's AppArmor mount restriction so bubblewrap can mount its nested
read-only filesystem. The workers still run as UID 10001 with no capabilities,
no-new-privileges, a read-only root filesystem, and exactly one tenant's mounts.
A Docker smoke check verified source reads succeed and writes to the otherwise
writable workspace are rejected by Codex's read-only sandbox.
