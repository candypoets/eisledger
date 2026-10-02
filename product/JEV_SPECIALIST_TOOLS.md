# Direct Jev specialist tool rewrite

Implemented on `worktree/specialist-tools`, independently of the active goal
checkout. No production deployment or changes in the abandoned Jev checkout.

Sol calls `eisledger-jev invoice`, `pos`, `bank`, and `reconcile` directly. Public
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

`EISLEDGER_SPECIALIST_TOOLS=1` explicitly selects the hybrid profile. Default Sol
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

Measure elapsed time, Sol and all-provider input/cache/output, tool/navigation
work, native semantic outcomes, precise exceptions, delivered artifacts and
incorrect confident acceptances. A successful job, tool-call count, native row
count or smaller Sol context alone does not establish equivalent completion or
an efficiency improvement. Failed attempts and unknown usage remain visible.
