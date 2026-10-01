---
name: accounting-workbench
description: Operate the tenant accounting workbench with compact source inspection, evidenced native batches, fixed-point settlement, artifact inspection and result handoff. Use for the continuous Sol accounting operator; detailed accounting treatment comes from installed Odoo knowledge.
---

# Accounting workbench

Sol establishes source facts and decides accounting treatment. Helpers execute
and verify that decision through the existing tenant Odoo boundary. Odoo alone
calculates. AGENTS.md owns the authority, evidence and external-action policy.

Use `eisledger-odoo workbench-help` to discover the interface. Request one topic
for exact inputs, outputs, schema and failure/recovery behavior: `inspect`,
`records`, `bank`, `reports`, `audit`, `apply`, `settle`, `status`, `artifacts` or `result`.
This command makes no RPC.
Several explicit topics may be requested together, for example
`workbench-help inspect records bank audit`; reuse the returned contracts.
The `reconcile` topic exposes JEV's selected-ledger-item execution/readback helper.
Use these public contracts rather than inspecting helper implementation code.
Unfamiliar native accounting operations still need installed `knowledge` or
targeted `fields`; a helper contract is not accounting-treatment guidance.

One session normally follows inspect → apply → settle → inspect artifacts →
finish. Choose the operations needed for the current work, reuse current facts
and verified receipts, and load detailed guidance only for a concrete question.

- Inspect `--prepare` first for current sources/excerpts, native company/history,
  open items/drafts and trusted request/clock in one bounded projection.
  Use its actual native account-field names; unfamiliar fields require targeted
  metadata before read/write. Do not invent localization aliases. Reuse included
  request/manifest metadata unless a concrete field/channel is omitted or truncated.
  Request token handles only for the required lines. Follow pagination when relevant.
  `records` preflights fields: a blocked/no-query result is no data, never an
  empty ledger or accounting capability gap. Choose actual names explicitly;
  dispatched native failures remain failed/uncertain and need explicit review.
  For a tabular field, use the exact literal separator/column selector from
  inspect help; do not guess character offsets or an ambiguous repeated prefix.
  Historical matches/ranks are candidates, never
  decisions. Inspect every relevant original input page and retain actual visual
  coverage, source-stated facts and all alternatives in one private source audit.
  Use `source-audit --template --receipts SELECTED_FILES --output ...` to build
  the mechanical intake/text/receipt inventory. Supply compact explicit decisions
  via `source-audit DECISIONS --template-file TEMPLATE --output ...`; the audit
  help gives exact fields. Decide every source's archive, disposition, actual
  pages and facts.assessment; template makes no judgments. It owns mechanical archiving/hash/receipt composition;
  template already retains bounded source text and all selected verified native
  readbacks. Write each distinct treatment/comparison once, without another copy
  of those excerpts/native fields/amounts. Add exact selections for uncovered
  source content, genuine differences or unresolved facts; no omitted judgment.
  Saved template inventory is inside `.plan`; compact decisions use the five
  audit fields directly. Prefer committing the complete audit once after actual
  source/preview/native-validation review. If an early checkpoint is needed,
  commit it then update only changed findings with `--previous`; keep all
  unchanged source decisions and unknown reviews, no full-plan rewrite.
  No custom audit-formatting script is needed. Inspect retained facts through
  `inspect --facts` or exact JSON Pointers. For multiword source text use the
  literal `after`/optional `before` selector from `inspect` help, never guessed
  character offsets. Keep owner/source-specific exceptions in the audit.
  For the same intake, `source-audit --previous` accepts only changed fields and
  new native receipt keys/review findings. Reuse established facts; do not write
  them or the archive loops again. New intake sources get their own inventory.
  For extra facts beyond the template, select `$source_excerpt` and `$native_fields` from the audit
  contract instead of retyping dates, names, lines and native amounts. Add explicit
  treatment/comparison findings and owner-specific ambiguities alongside them.
  After opening artifact previews, acknowledge actual reviewed preview paths or
  all supplied previews with explicit findings in `review_limits.preview_review`.
  The audit helper retains exact reviewed/remaining pages and inspection evidence;
  do not write repeated per-PDF page/metadata loops or claim unseen pages reviewed.
- Apply source-bound declarative batches. The `apply` help supplies the exact
  schema, including required `kwargs` and readbacks. Sol supplies supported facts
  and selected native IDs; helpers must not classify again. Ambiguous or
  unsupported classification yields one precise source-keyed blocker before
  mutation. Continue unaffected work; no speculative repair permutations.
  For routine native create/write/post/configuration, prefer `records` recipes:
  write the selected native inputs as JSON, and let the CLI generate transport
  envelopes and source/native readbacks. Check stable business identity before
  explicit create. Include every invoice line in `children`; never aggregate
  source inputs. Use `bank` for an explicitly proven native bank/item match.
  Use helper `--save` to retain native receipts immediately. Audit/reference
  selections accept that file or exact-key saved status directly; do not issue
  extra status reads or write receipt-envelope conversion scripts for saved work.
  Combine inspected native records in one multi-ID write only when the actual
  source-supported input values are identical; preserve distinct inputs otherwise.
  These contracts answer routine execution; no helper-code browsing, broad field
  dumps or custom Python execution scaffolding is necessary. Generic apply/call
  remains available for novel native operations and supported helper gaps.
- Settle affected native drafts after ledger changes, with `--save` to retain
  full receipts while displaying compact deltas. Unchanged fingerprints reuse
  versions/files. Missing inputs, capability limits and human review remain
  separate. Configure supported evidence and inspect native diagnostics before
  assigning a client owner; payroll follows this same method for every employee.
  Use `inspect --preparation MODEL --ids ...` for several native preparation
  records; the helper calls each singleton correctly.
  Reuse its exact diagnostics and advertised fields; unfamiliar field names need
  targeted metadata, never invented aliases. Settlement's compact state proves
  native validation already performed; annual developer-schema limits still
  come from the exact validation report. Repeat validation only for a concrete
  failure, changed inputs/artifact or uncertainty.
- Inspect artifacts with the `artifacts` helper. It compares native financial
  fields and every page's text/bounds, preserves hashes and prepares previews.
  Open visual previews/flagged pages, investigate discrepancies and record actual
  visual coverage. Mechanical checking is not expert review or authority approval.
- Finish using the `result` scaffold and built-in checker. The scaffold retains
  all native artifact metadata; readiness starts unknown. Sol supplies source
  audit references, evidenced checks, precise assessments/blocker ownership and
  one consolidated business reply. Prefer `result-compose` with the small explicit
  decisions contract to retyping/mutating a giant result in a custom script.
  Generate its compact editable template with `result-scaffold --decisions-output`.
  Fill shared `case_defaults` checks/assessment once, then explicit per-scope
  `check_overrides`, blockers and state for differences. Select actual native
  references via `$draft_refs`/`$readback_refs`; no model-name retyping. Select
  check evidence with `$evidence` for audit files and `$case_artifacts`
  for exact-scope native exports; no path/hash retyping or metadata guesswork.
  Write a concise business reply and summary referring to the full source audit and
  inspection evidence, rather than repeating their history in prose. Keep every
  exception and actual review limitation in that retained evidence.
  Keep shared assessments concise; exact result status/state/blocker shapes are
  in the result help. Read full result schema for novel payroll/correction fields
  or a precise validation question. Routine summary arrays, native reference macros and
  strict empty `odoo_context` are documented in result help.
  The checker catches pending native call reviews
  before handoff; proven zero-RPC syntax failures need no ledger review.
  Write compact JSON inputs. Use shared `check_evidence` and explicit status maps
  to avoid repeated path wrappers; every judgment remains explicit. Reuse source
  comparisons verified in apply, JEV reconciliation readbacks and immutable
  settlement/validation/inspection evidence. Further reads address a concrete
  discrepancy, new change, native blocker or uncertain outcome. Original-page and
  preview review, full artifacts and precise owner exceptions remain required.
  Reuse the small checksum-bound handoff when result-compose succeeds;
  it already checked the exact file and pending native
  reviews. Repeat result-check only for an independently created/changed file or
  concrete validation issue. Return the handoff when requested.
  Never print or regenerate the full artifact list/result as prose.

Read `workbench-help call-review` for exact private receipt/review command shapes.
On uncertain mutation, use `status --key KEY` and native record readback. Do not
change keys or replay accounting blindly. `status --deliver` recovers exports
from existing native drafts without recomputation. A missing receipt while the
original request may be running is not proof of failure. Preserve uncertain
outcomes and resolve private RPC receipts with actual native readback evidence.

Account for every input: processed with native links, duplicate with existing
record, excluded with reason or unresolved with exact missing fact. Never infer
absent dates/amounts/treatment, invent a substitute calculation or turn internal
capability/configuration work into client questions. Bank completion needs actual
native reconciliation links/residuals, not paid flags alone. Generic native
  call/batch/evidence operations remain available across accounting domains.

For readiness/corrections, unfamiliar completion checks, archive rules or payroll
package details, consult the [complete operator method](../../agent_context/workbench-operator.md)
and the specific references it identifies. Reuse what has already been read.
