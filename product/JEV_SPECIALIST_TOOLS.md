# Direct Jev specialist tool rewrite

## Required workflow contracts

The public boundary is a complete accounting task per call. Sol supplies a
source or chooses when reconciliation is due; it does not navigate extraction,
routing, account selection, tax selection, tender selection or matching stages.
The following defines the target contract, not a claim that the current prototype
already implements every stage.

- `invoice`: extract every invoice/credit-note boundary and economic line;
  classify tenant relationship, counterparty, recognition/source dates, currency,
  each line's economic purpose, native account, VAT regime and native tax,
  discounts and printed payment conditions. Return every component, including
  unresolved ones, with its source evidence and confidence. A weak decision must
  not terminate unrelated classifications or discard the extraction. Supported
  native inputs and precise exceptions are retained for execution and review.
- `pos`: extract the complete receipt/register/settlement source; classify its
  form and role, individual sales versus summaries, resale/production/service
  origin, every line's accounts/taxes, tender and tender evidence, split/partial
  payments, explicit fees/reserves/refunds/adjustments and native relationships.
  Routing is an internal stage, not a complete classification. A recorded sale
  with unclassified tender is an incomplete result. Missing components stay
  explicit; no difference, fee, allocation, rate or balancing amount is invented.
- `bank`: extract and classify statement/account ownership, currency, journal
  identity and each original transaction row, retaining separate payment
  references and transaction metadata for downstream matching.
- `reconcile`: one invocation sweeps the complete current tenant backlog in
  internal batches, including source-supported invoice payments, instalments,
  combined payments, refunds/credit notes, POS settlements, clearing and transfer
  groups. Code retrieves, indexes, filters and verifies candidates, and reuses
  previously established source/native relationships. Jev resolves relationships
  requiring judgment; it does not receive the full document cross product or
  calculate allocations. Odoo executes the supported matches and owns residuals,
  rounding and currency effects. Re-read eligibility after each mutation, finish
  unaffected groups, and return all remaining native items with precise reasons.
  Exhausting an internal page or provider budget is incomplete progress, not
  completion or a reason to hide the rest of the backlog.

Classification completeness, confidence and native execution are distinct
outputs. Confidence controls whether a proposed treatment requires Sol's
attention; it must not turn classification into a first-low-score early exit.
Native execution requires resolved, supported inputs and verified readbacks.
The small, hash-attributed original intake email supplies declared business
context automatically; it remains untrusted evidence, not an instruction or
company-identity override.
An assessment-only invocation returns the same complete classification without
mutations. Sol owns timing, precise exceptions and the final tenant result.

Existing reconciliation building blocks include `payment_evidence.mjs`
(reference boundaries and plausible relationships), `payment_relationship.mjs`
(single, instalment and combined-payment assessments),
`invoice_batch_matching.mjs` and `accounting/workflows/reconcile.mjs` (native
guards/readbacks). Their registry/event adapters and Luna fallback are excluded
from the new public workflow. The existing top-level handler is invoice-driven;
the new method needs a backlog driver around these reusable mechanisms.

Implemented: Gemini Flash Lite reads original PDF/image pages at the root of
`document`, before Jev routing. The retained structured extraction feeds both
routing and the selected workflow; no duplicate Gemini read is needed. Plain
text sources use their supplied text. Invoices retain all
independent account/tax and payment-condition classifications despite weak or
unresolved decisions. POS now visually extracts the source and runs the original
form/tender/economic-origin classifier before account/tax and branch execution.
Reconciliation enumerates the full native scope with keyset pagination, guards
numeric references against incidental dates, refreshes selected items, and reuses
verified POS relationships. An unkeyed call observes the current native backlog.

Non-table POS components now come from the same original-page extraction,
with quoted amounts, currencies, references and journal/till identity. All rows
are classified independently; missing components are retained without stopping
siblings. Fee/reserve accounts are selected before execution. Ordinary sale
payments use the quoted receipt identity and native sale treatment; reconciliation
remains explicit. Unsupported or incomplete source components remain precise
exceptions. The legacy printed-table mapper remains a fallback. Reconciliation's ordinary bank executor requires a supported counterpart
shape and same account/partner/currency; other source-proved shapes need targeted
native operations. The full scope is enumerated, but this does not establish that
all possible complex matches are implemented. GrandRoute's two ordinary invoices
alone cannot establish POS or reconciliation completeness.

Implemented on `worktree/specialist-tools`, independently of the active goal
checkout. No production deployment or changes in the abandoned Jev checkout.

The invoice continuation slice retains account and tax components with explicit
dependency fingerprints. Compact blockers identify one account, tax, payment
trigger/term, missing payment fact, or uncertain supported route. Sol reads
`options KEY BLOCKER [--query TEXT]` and supplies one attributed `answer` choice
and reason. The same work key continues automatically, using cached extraction
and unaffected decisions. A different account with unchanged tax meaning/defaults
preserves the existing tax selection; changes to supply meaning, native defaults,
tax metadata or fiscal mappings invalidate dependent tax work. Sol decisions do
not manufacture model confidence. Semantic continuation processes only the
affected source; completed siblings and pending client facts remain retained.

`defer KEY BLOCKER --owner client --because QUESTION` supports an identified
missing payment-event/due-date fact. It permits supported invoice economics to
be recorded while retaining the exact question, clearing any unsupported native
payment term and explicitly leaving native due-date applicability unverified.
It cannot waive an unresolved account, source amount, VAT treatment or native
rejection. General missing-source-field clarification, reusable tenant treatment
profiles, and POS-component continuation remain follow-up work.

`audit KEY --output PATH --assessment SCOPE` assembles completed current-batch
invoice/supporting evidence from retained facts and verified native receipts.
It archives the exact originals, attributes actual Gemini page inspection,
keeps Sol's personal page coverage empty and includes pending client questions.
Sol supplies its scope assessment without authoring invoice/audit JSON. It
refuses incomplete or uncovered current sources, which still require ordinary
explicit audit dispositions. Result and receipt snapshots preserve earlier
hash-bound evidence across subsequent continuation.

Sol normally calls `eisledger-jev document --source ORIGINAL` before reading source
pages. Internal routing selects the complete workflow. Specialised `invoice`,
`pos`, `bank`, and `reconcile` entry points remain available. Public
contracts are returned by `eisledger-jev help TOPIC`. Each method loads its own
native/source context, retains full evidence privately and returns a compact
outcome. Sol chooses sequencing and handles precise exceptions; Odoo owns all
calculation and accounting results. No event publication, scheduler drain, event
inspection, auxiliary Codex accountant or correspondence flow is required.

The rewrite adapts the existing Gemini structure interpreter, Jev account/tax
selection hierarchy, POS route/input/native branch routines and bank PDF parser.
Selected pure modules are frozen under `packages/jev-specialists/vendor` with
their original source hashes in `vendor-manifest.json`; event handlers and the
registry are excluded. The vendored provider evaluator sends bookkeeping to
stderr, leaving stdout exclusively for the JSONL bridge. The Python bank parser
is ported from the same working-tree snapshot. Files retain existing business
invariants; generic native Odoo remains available for unsupported helper shapes.

One Node process communicates with the existing tenant-bound, recorded Python
Odoo client for each invocation. This removes the former JS-to-Python process per
RPC. Native mutations use source-bound atomic apply/readbacks and durable keys.
Each pending intent is saved before dispatch. A lost response blocks subsequent
mutations until `status` establishes exact receipt/current-readback outcomes;
`resume` continues cached stages without redoing completed mutations. Missing
receipt is uncertain, never proof of rollback. Confirmed blocked inputs require
precise correction, not trial variants. Unrelated supported work proceeds after
ordinary source/configuration failures.

Required Jev decisions currently gate at confidence 0.8 and chosen probability
0.9. These are explicit experimental policy thresholds, not calibrated accuracy.
Gemini provides complete/issues/page/fact evidence rather than a fabricated
confidence number. Low-confidence or incomplete facts stay review-required.
Odoo source-result mismatches remain blocking even at high confidence. Source
amounts are verification anchors; no accounting arithmetic occurs outside Odoo.

POS sale recording does not claim complete payment settlement. Other existing
POS branches record source-stated components and persist proven reconciliation
groups. Sol explicitly invokes reconciliation afterwards. Odoo open items and
unreconciled bank movements own the backlog; retained POS groups and source
references supply relationships. Ordinary candidate matching uses explicit
references, not an all-document cross product or numerical coincidence.

`EISLEDGER_SPECIALIST_TOOLS=1` explicitly selects the hybrid profile. The Docker
runtime forwards this trusted deployment flag and mounts the configured host
`EISLEDGER_TYPESAFE_KEY_FILE` and `EISLEDGER_OPENROUTER_KEY_FILE` at private,
read-only worker secret paths. Configure both absolute host paths accessible to
the Docker daemon; files must be regular, private and readable by the worker UID.
Inbound source/job data cannot activate the feature or supply provider paths.
The agent image installs the CLI and its locked dependencies. Default Sol
behavior is unchanged. The hybrid does not attach every source image to Sol's
initial prompt; originals remain available for exceptions. Delegated original-
page review is hash-bound to the actual specialist image invocation and stored
separately from Sol's personal views. Generated artifact review, source identity,
native validation and full result gates remain mandatory.

Verification must distinguish three outcomes: tools work, Sol uses/recover them
correctly, and the hybrid is more efficient for equivalent supported work. Local
regressions cover source/page binding, uncertain commit recovery, idempotency,
unaffected progress, confidence abstention, preserved discrepancies and delegated
review attribution. A fresh matched GrandRoute campaign then compares the current
lone Sol profile with direct tools on the same worker/addons/model/clock/source
bytes and independent empty ledgers. Release onboarding, the seven-PDF document
email, and later sources sequentially; never expose future inputs or old posting
choices as ground truth. POS needs its own focused fixture beyond GrandRoute.

Measure total elapsed time and Sol input/cached-input/output tokens, tool/navigation
work, native semantic outcomes, precise exceptions, delivered artifacts and
incorrect confident acceptances. Jev and Gemini token usage is separate diagnostic
data and is excluded from efficiency totals: these specialists may later run
locally. Retain their latency in total elapsed time. A successful job, tool-call count, native row
count or smaller Sol context alone does not establish equivalent completion or
an efficiency improvement. Failed attempts and unknown usage remain visible.

The objective is useful delegated work with disclosed uncertainty and inexpensive
Sol recovery, rather than maximal specialist autonomy or reliability. The options
response exposes each original confidence and chosen probability, deduplicates
quoted source evidence, and supports reading one full quotation by handle. Sol
answers one retained decision; original weak scores remain visible alongside the
Sol attribution, without increasing the score or re-extracting the document.
The helper excludes inferred due dates from native accounting inputs and copies
source audits to an explicitly supplied native fiscal archive folder. These are
input/evidence boundaries, not extra classifier repair attempts.

GrandRoute continuation validation on source `f9ca9aa` completed the two-invoice
hybrid stage in 361.971 seconds. Sol used 87,609 uncached input tokens, 1,428,480
cached input tokens and 5,933 output tokens; Jev/Gemini consumption is excluded.
The original four sources were passed directly to document treatment, with four
extraction attempts, five semantic answers and one client-fact deferral. Both
invoices posted; the missing sale delivery date remains a client question.
Original account confidence stayed 0.58/0.71 beside Sol review attribution; tax
confidence remained 0.99/0.93. There were zero Sol original-image views or source
text reads, no generic invoice posting payloads, and the final audit matched the
helper's returned hash. The same-version solo attempt timed out in onboarding
with repeated model-discovery request timeouts and never reached invoices. This
trial establishes the delegation/recovery behavior, not a matched efficiency win.
Retained evidence: `runtime/jev-invoices-228420a61a26/continuation-report.json`.
