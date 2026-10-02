# Intake efficiency: failed generalization and next measured iteration

Read-only audit of completed stages in
`runtime/goal-workloads-7f8f535f85877098`, 2026-10-02. No running worker,
application, ledger, deployment or fixture was changed. This plan applies to
onboarding, clarification, irrelevant documents and unresolved treatment across
tenants; it does not encode fixture-specific names, accounts or answers.

The current workbench is **slower on the sampled early intake stages**, despite
its improvement on the original complete invoice/bank/report benchmark. Do not
describe these stages as new speed wins or extend the original 3× claim to them.

## Observed measurements

| Stage type | Reference seconds / input / shell items | Candidate seconds / input / shell items | Candidate input cached / uncached / output |
| --- | --- | --- | --- |
| Branding-only initial request | 169.644 / 379,905 / 29 | 195.192 / 400,842 / 25 | 345,856 / 54,986 / 4,430 |
| Unclassified card statement clarification | 187.891 / 340,391 / 22 | 217.587 / 392,129 / 32 | 339,840 / 52,289 / 4,831 |
| No-attachment business inquiry | 158.423 / 246,011 / 15 | 182.801 / 406,222 / 24 | 352,896 / 53,326 / 4,375 |

Input includes cache. Each stage has one model thread, measured by thread maxima.
Candidate actual native model tool calls are 9, 9 and 10 respectively. Candidate
shell items and actual model calls are distinct; reference native tool rollouts
are not retained, so reference actual model-call counts are unknown. All three
candidate stages completed a single pass, without a validation continuation.
Candidate final output already uses the compact file/path/hash handoff.

The source/native judgments in these stages are appropriate: preserve the source,
classify what is supported, ask precise remaining facts and avoid unsafe postings
or invented report periods. Empty accounting does not excuse missing intake
evidence. Cignite reference later overwrites prior audit artifacts, a separate
auditability failure; later candidate stages retain job-specific paths.

## Established overhead and what remains uncertain

Branding candidate instruction/reference output is 38,708 bytes versus reference
81,828. The card candidate also reads 38,708 instruction/reference bytes, and the
no-attachment inquiry reads 28,641. These reductions did not reduce total input
or sampled elapsed time. Continued turns still carry previous context, and data
assembly/output effort remains. Exact latency or tokens attributable to each
cause are not isolated by these observations.

The initial candidate reads the 7,415-byte workbench skill, then old completion/
artifact references (13,785 bytes) and the broad Odoo skill (6,640). Inspect,
audit, result and settle help return 19,480 bytes before one branding decision.
The card candidate repeats those help topics, reads archive/research references
and broad skills, queries context/company after prepared inspection, and repeats
an unavailable company lookup. Its knowledge reads add treatment context despite
no supported posting. Some reads answer real questions; wholesale repetition is
the optimization target, not removing access or forbidding unfamiliar topics.

The initial candidate prints 10,436 bytes of historical raw MIME, repeating the
request and encoded branding image. Current decoded body, original hashes and
attachment manifest already establish those facts. The private raw message must
remain durable, but its encoded contents need not re-enter accounting context.

Initial manual audit decisions are 4,798 bytes, composed audit 7,594, and result
decisions 3,317. Much of this re-describes the same company, scope uncertainty,
request and questions. Full durable audit detail must remain; its mechanical
parts can come from retained projections instead of new prose/code generation.
The model still supplies source classification, interpretations, exceptions,
review coverage, accounting judgments and the actual client reply.

There is a verified prompt conflict: `src/eisledger/codex_workflow.py` still
unconditionally instructs the operator to use completion and artifact-export
references. The workbench skill instead says to load references only for concrete
questions. `_codex_prompt` also directs use of the full result schema, while the
skill recommends the compact result contract except for novel fields or a
validation question. This establishes conflicting discovery instructions; it
does not establish the exact latency attributable to either instruction.

Later observed stages reinforce that the savings depend on the path. A blocked
supplier invoice candidate took 261.072 seconds / 433,713 input / 6,399 output
versus reference 159.669 / 353,004 / 4,127, with one pass and nine actual model
calls. A narrative clarification candidate took 240.478 / 504,796 / 5,529 versus
reference 350.132 / 690,845 / 9,396: the candidate avoided the reference's formal
failure-receipt validation continuation. That is a real faster completed stage,
but approximately 1.46× rather than 3×, and does not establish a workload speed
win. Both preserve genuine unknowns and do not mutate unsupported inputs.

The reference no-attachment clarification stage separately needed a targeted
validation continuation after correcting an invalid native field but failing to
register its receipt review. Avoiding that query/receipt-contract error can save
recovery effort; removing receipt validation would reduce quality and is rejected.

## Minimal preserved work

An intake/clarification lane is eligible only after **Sol**, using the verified
current projection, judges that no supported ledger/configuration mutation is
ready. The runtime must not classify sources or substitute an automatic accountant.
Sol retains full tenant accounting authority and may leave the lane when supported
work emerges.

Every completed stage retains:

- Exact raw/message/source hashes and source/message IDs; original attachments
  and archive dispositions; facts selected from exact source fields/excerpts.
- Actual visual/page coverage where originals exist, explicit unreadable/unreviewed
  pages, and CSV/text inspection without pretending they are visual PDFs.
- Every relevant date, identifier, amount and printed alternative without invented
  values or independent calculations. Source facts and validated treatment remain
  distinct. Corroborating files do not create duplicate obligations.
- Current native company/configuration, relevant existing records, open movements,
  prior answers, source history, report scopes/fingerprints/readiness/artifacts,
  and precise missing client/review/configuration/capability facts.
- Supported unaffected inputs/preparation, native readback of actual mutations,
  source provenance and durable receipts. Failed or uncertain actual native calls
  receive explicit review; uncertain mutation never becomes blind replay.
- Exact blocked/provisional report registration with native ID/scope/readiness,
  including a blocked uncomputed draft that legitimately has no filing version.
  Unknown legal first-year scope is not replaced by an asserted default boundary.
- A real consolidated client reply answering the request and acknowledging already
  supplied evidence, with only precise remaining questions and material limits.
- Immutable, checksum-bound audit artifacts per job or content hash, validated
  result schema and compact handoff. Prior job evidence is never overwritten.

## Concrete implementation sequence

1. **Reconcile instruction entry points.** Update `codex_workflow.py` and
   `agent_runner.py` so the solo workbench entry uses one maintained compact
   execution contract. Select detailed reference topics for a concrete question,
   not by unconditional completion/export ceremony. Preserve full-schema access
   for payroll/correction/novel fields and real validation failures. Make the
   skill's compact intake guidance discoverable without loading a second broad
   guide. Skill Creator guidance was read: concise mode-specific instructions,
   progressive disclosure, no replacement of user scope or source judgment.

2. **Expose the current native/source context once.** Extend
   `workbench_inspect.prepare_sources` / `inspect --prepare` with compact selected
   prior questions/answers, unchanged source hash handles, explicit capability
   availability and exact needed operation contracts. Reuse current company and
   existing-record projection instead of context/company rereads when complete.
   Keep exact selectors/pagination for truncated data. A saved local projection
   remains checksum-bound; missing/blocked query data must never look like an
   empty ledger. Raw mail inspection remains available for actual discrepancies,
   not routine copying of MIME/base64 already represented in the projection.

3. **Add a compact operator-selected intake contract to existing helpers.**
   Within `workbench_help.py`, `workbench_audit.py`, `workbench_artifacts.py` and
   `odoo_cli.py`, expose only the typed data required for the selected no-mutation
   lane. Extend existing `source-audit --template` to bind verified request/native/
   scope metadata automatically; explicit source decisions provide disposition,
   treatment/ambiguities, actual review coverage and owner blockers. Reuse
   `result-scaffold`/`result-compose` for unknown readiness and correspondence,
   with defaults supplied mechanically and precise Sol overrides. This is a
   public CLI contract within the current boundary, not a second service,
   classifier, event scheduler or set of micro-decisions.

4. **Preserve fixed-point report semantics on unchanged work.** No new ledger
   inputs does not mean no existing affected reports. Inspect the current native
   ledger/configuration fingerprints and prior draft/version state. When all
   affected scopes are already present and fingerprints unchanged, reuse complete
   readiness/artifact evidence without recomputation. Ensure genuinely missing
   affected drafts idempotently through the existing native settlement path.
   If inputs/fingerprints changed or current completeness is unknown, use native
   settlement/readback; do not trust a stale saved snapshot or inferred no-op.
   Blocked drafts retain native IDs/scopes and genuine input/configuration gaps;
   absence of immutable XML on an uncomputed blocked draft is not automatic
   proof of a filing capability failure.

5. **Make evidence file lifecycle safe and cheap.** Default templates, audits,
   settlement/results and decision files to job-specific paths. Validate paths,
   non-overwrite/atomic-save behavior and selected source hashes before writing;
   a pre-existing path must not erase prior evidence. Bind source receipts by
   digest and retain all full files outside context. Failed native operations
   require explicit receipt disposition; syntax/pre-dispatch zero-RPC errors do
   not require a fake ledger investigation. Contract/state guards should block
   invalid fields before native query and preserve null/blocked semantics.

6. **Use one continuous Sol run and ordinary validation.** Sol receives the
   compact context, decides accounting/source treatment and writes only its
   source decisions, genuine blockers, necessary readiness overrides and reply.
   Helpers archive/compose/check full evidence and result metadata. Validate
   schema, source/hash coverage, native outcomes and failed-receipt ownership.
   Allow at most one targeted continuation for a genuine validation failure;
   it consumes exact failing fields/receipts and saved state, not the whole job
   again. Do not add a classification retry, another accountant or trial
   mutation permutations to resolve ambiguity.

## Acceptance and measurement before claiming 3×

Target a completed stage under one-third of its strictly matched completed
reference elapsed, rather than a shell count or sampled byte total. For the
sampled reference stages this is approximately 56.5, 62.6 and 52.8 seconds.
These are targets, not predictions or observed results. Avoid a universal timing
guarantee: substantial source/visual work and provider latency have real floors.

First focused tests should cover immutable prior evidence, exact raw/source
selection, missing capabilities, receipt failure/uncertainty, unknown queries,
blocked draft registration and unchanged versus changed native fingerprints.
Then matched completed cases must include: no attachments; irrelevant/logo
sources; uncertain statement ownership; supplier-company mismatch; a genuine
clarification that unlocks a supported mutation; an established tenant with
unchanged ledger/drafts; an established tenant with a missing affected draft;
and payroll/report blockers with unaffected supported work. No future source or
private evaluator answer enters the worker.

Freeze source hashes, initial native state, configuration, required source/report/
artifact outcomes and model/runtime. Record total and per-stage elapsed,
thread-max input/cache/uncached/output, actual model calls where retained,
shell/file items, output bytes, native calls, completed records/reconciliations,
readiness/artifacts and owner exceptions. Audit each previous trace before the
next iteration. Preserve failed faster samples and unavailable timing attribution.
Eligible speed comparisons require full supported work and durable evidence;
fewer broad reads alone do not close this measured regression.

## Local validation caused needless native receipt recovery, 2026-10-02

The frozen `dab17da` candidate in campaign
`runtime/goal-workloads-899f111bd9983ba8` repeated the same result-contract error
in its first two intake stages. Sol copied runtime-native company context into
`summary.odoo_context`, which the canonical authored result requires to remain
`{}`. The orchestrator attaches native context after handoff. This was a local
schema mistake, not an uncertain accounting mutation or classification.

The first compose dispatched six successful native inspect/count RPCs before
validating that local result. Its failed command therefore acquired a failed
RPC receipt. A corrected compose repeated six successful readbacks but was
properly blocked pending receipt review. Sol inspected receipts, retained a
correction audit, reviewed the earlier failure against the fresh readback, and
composed again. The guard preserved quality, but the dispatch order created
unnecessary recovery work.

| Completed stage | Candidate / reference seconds | Candidate input / cached / uncached / output | Observed local-failure-to-receipt-review window |
| --- | --- | --- | --- |
| First intake | 210.472 / 182.042 | 442,297 / 411,264 / 31,033 / 4,253 | 47.060 seconds |
| Statement intake | 262.431 / 261.629 | 536,980 / 482,688 / 54,292 / 5,084 | 48.222 seconds |

These are measured recovery windows, not an independently measured speedup from
a later fix. Each stage used one Sol attempt. The completed frozen candidate
has not demonstrated the requested threefold treatment-time reduction. Lower
shell-call count did not establish a time or total-input saving.

The next implementation validates all explicit local result and audit decisions
before any accounting RPC: complete result schema and unfinished-scaffold guards,
source/template identity, dispositions and facts, source excerpts, actual page
coverage, archive paths and existing hashes, native-receipt absence, review
selection and final output paths. It then revalidates native empty ledger, bank,
all three report models, company configuration and operation history, and checks
actual uncertain receipts before committing the ordinary audit/result evidence.
No accounting judgment, source coverage, uncertain-RPC guard or immutable evidence
requirement was weakened. The frozen benchmark workers and sources remain
unchanged.

A real CLI regression now demonstrates that invalid native-context fields dispatch
zero RPCs, produce a `ledger_dispatch=not_called` local-failure receipt, and allow
the corrected next compose to succeed without native receipt review. The focused
suite also checks malformed archive/disposition/fact/page/excerpt/preview/output
selections before dispatch and retains the genuine uncertain-RPC tests. All 58
intake tests and 112 related helper/evidence tests pass. Future measured runs must
validate the expected saving; the current failing approach remains recorded.

The same local context-schema mistake occurred in all four frozen stages. The
complete observed recovery windows were **47.060, 48.222, 50.029 and 54.213
seconds**, totaling **199.524 seconds** between failed command receipts and their
reviews. Each stage attempted composition three times and each attempt reread the
six native empty-state proof operations. A valid new compose performs those six
read-only operations once, after local validation. Prepare retains its separate
six-read initial proof; both checkpoints are necessary to detect changes before
committing the audit. No empty settle is needed, and no actual uncertain-RPC
review guard was removed.

The full frozen clarification route used **947.730 seconds**, versus **955.877
seconds** for the matched reference. Its input/cached/uncached/output token totals
were **2,023,655 / 1,840,768 / 182,887 / 18,785**, versus reference
**1,573,395 / 1,317,376 / 256,019 / 21,319**, using maxima within each thread and
summing distinct stage threads. Candidate shell calls were 100 versus 109. This
shows why fewer calls or lower uncached input alone are insufficient: total input
increased and elapsed time barely changed. No speed comparison is certified.

All frozen raw/body and declared audit/source hashes verify, as do the candidate's
job-specific audit files at terminal workspace readback. Both routes recognized
all four sources and narrowed the final questions correctly, without unsupported
posting/reconciliation or invented report scope. Strict artifact caveats remain:
the reference preserves an excluded nonmaterial logo in its immutable inbox
without an archive copy; the candidate assigns fiscal-year folders from printed
dates/default December boundaries without proving relevant native fiscal scope
when entity relevance/ownership/first-period evidence is unresolved. The latter
must use the canonical `undated` policy when no relevant native fiscal year is
established. Neither difference is silently marked verified.

The frozen fourth-stage audit also retained three raw `$source` identifier
selectors despite claiming literal copying. Exact original bytes, excerpts,
coordinates and literals elsewhere remain available, but that expansion was not
performed. The next helper now invokes the existing pure source selector before
RPCs, requires each selection to belong to that document's exact source path and
SHA-256, and retains the original selected plan under its own durable hash. The
committed audit contains actual copied literal facts; malformed/other-document
selectors dispatch no RPC and archive nothing. Canonical archive policy and strict
empty authored runtime context are present in the preparation's compact contract.

The next matched iteration must measure predispatch validation and corrected
contract/prompt behavior, minimize duplicate context/discovery and repeated source
facts across audit/summary/risks/reply, and keep all previous source/exception
answers accessible by exact evidence selection. The target remains a completed,
quality-preserving threefold reduction across varied workloads; this frozen
approach did not achieve it. Private per-stage/full-route judgments are under the
campaign's `private-stage-audits/`, with no private client documents in this report.

## Next general source-history milestone

Read-only GrandRoute trace inspection confirms **25 attachment occurrences and
20 unique original hashes** in each matched route. Five one-page originals recur
in the third email: **17,191 original bytes**, **1,322,624 regenerated extraction
artifact bytes** (including **1,304,401 image bytes**) and **18,213 embedded/OCR
text bytes**. All five source-page image hashes also match across stages. They
account for five of that stage's eighteen initial image inputs. Current source
preparation projects **17,728 JSON bytes**, containing **7,814 text bytes**, for
these repeated sources; one receives no lines after the shared text budget is
exhausted. These are measured opportunity sizes, not established latency/token
savings or proof that an operator actually reviewed a delivered image.

The candidate heavy stage also emitted **62,733 bytes** from initial preparation
inspection, followed by **65,293 bytes** from rereading its manifest, job, context
and help. Its five repeated originals have explicit prior operator page coverage
in the retained audit. That audit binds original/archive bytes and operator
decisions, but does not bind the actually viewed attachment-page image hashes.
Source-image omission therefore remains deferred.

The reusable JEV pieces are trusted manifest/source/artifact SHA-256 validation
and durable page retention in `packages/tenant-workflows/document_manifest.mjs`,
whole-packet/company-context binding for pure source selections in
`jev_context_reuse.mjs`, and exact JSON Pointer inspection in
`src/eisledger/workflow_cli.py`. The corresponding manifest, context-reuse,
document-projection and hybrid field-reader tests preserve unknowns, changed
evidence, history and native decisions. JEV's limitations newsletter records
repeated evidence retrieval and explicitly warns that smaller packets or fewer
calls do not establish savings; its recorded 7.52M hybrid versus 5.70M historical
Sol input remains unmatched starting-state evidence, not a speed result.

`workbench_history.prior_work` now provides shared bounded prior observations for
intake and ordinary inspection. It verifies audit, original, archive and retained
operator-plan bytes, prioritizes hash-matched current occurrences, and exposes
small facts, historical reviewed/unreadable/unreviewed page arrays, and exact
hash-bound field pointers. Limits cover scanned JSON, retained evidence bytes,
audits, documents and output size; unreadable or truncated history remains
explicit. Current email instructions stay fresh and current decisions remain
unassessed. It neither copies accounting treatment/readiness nor reuses visual
review or omits images. The same-message audit-update boundary remains binding.

Focused regression tests verify stale original/archive/operator-plan bytes,
changed audit bytes during inspection, symlinks, exact field escaping, partial
and unknown coverage, projection/evidence limits, and changed instructions with
the same original source. Composition revalidates projected evidence references.
This milestone reduces discovery and repeated fact retrieval opportunities; its
actual performance effect must be measured on a completed matched replay.

## Completed preflight iteration: four-stage clarification

The next frozen Cignite replay, `runtime/goal-workloads-ae16aaa7188e94fc`, used
the same four source emails, original bytes and initial native state for both
routes. The candidate completed in **751.796 seconds**, with stage times
**162.269 / 204.487 / 178.831 / 206.209 seconds**, against reference
**927.383 seconds** (**200.071 / 255.312 / 221.863 / 250.137**). These are observed
processing times; the threefold target remains unmet. Each stage used one Sol
thread and one validated accounting attempt, with no candidate continuation,
failed compose or receipt-review recovery. No JEV or separate classifier/model
run was invoked; reused JEV invariants operate through the existing workbench.

| Observed metric | Reference | Candidate |
| --- | ---: | ---: |
| Sol input, maxima per thread | 1,532,293 | 1,038,970 |
| Cached input | 1,303,808 | 869,760 |
| Uncached input | 228,485 | 169,210 |
| Output | 19,396 | 15,038 |
| Shell commands | 64 | 59 |
| Native RPCs started | 46 | 54 |
| Successful native RPCs | 45 | 54 |
| Failed native receipts | 1, corrected/reviewed | 0 |
| Native model-tool calls | Final count unknown | 26 |
| Explicit image views | Final count unknown | 4 |

Native model-tool calls count model-authored tool invocations, not model inference
requests. The exact model API invocation count is unknown. Reference observer
snapshots lack complete final native tool/image counters; they are never zero.
Candidate complete native metadata records 63 completed command/image tool items;
CLI traces record 59 command items. Token totals use maxima within each of four
distinct threads and are complete. The larger native RPC count reflects the
prepare/compose empty-state checks, rather than less completed accounting work.

Independent read-only source review confirms all four complete pages, exact
printed identifiers and primary facts, and explicit unknown dates/amounts where
absent. Literal identifier selectors were expanded; no raw `$source` or
`$source_excerpt` handles remain in the typed source audits. Every current
original, archive, operator-plan, audit, raw email and decoded body hash verifies,
as do retained previous job evidence references. All candidate archives use
`needs_review/undated`, preserving unresolved relevance and fiscal scope. Native
company configuration is unchanged, and native account moves, bank lines,
periodic/annual reports, versions and reconciliation edges remain empty. The
source evidence supports no unaffected posting, reconciliation, configuration
change or filing scope. The unavailable company-research capability remains an
internal exception; no client configuration question substitutes for it.

The final candidate reply acknowledges the previously received training invoice,
retires the received email-renewal invoice request, and retains precise relevance,
remaining receipt, card ownership, bookkeeping-period and company/tax questions.
No unrelated company was substituted. Zero postings here are justified by this
case's genuine evidence blockers; they cannot stand in for a completed heavy
invoice/bank/report benchmark.

Strict comparative eligibility remains **false**. The reference's ad hoc audit
uses `reviewed_sources` instead of the generic observer's recognized typed
`documents` layout: frozen evidence independently retains hashes, facts and page
coverage, so generic unknown flags do not establish missing sources. Its excluded
branding logo remains unarchived, and its training invoice remains in a 2026
folder without confirmed relevance/native fiscal scope. These actual artifact
caveats are separate from the parser limitation, with no implicit waiver or
retroactive change to frozen results. Private final candidate judgments are in
`private-stage-audits/candidate-final-stage-*.json` and
`candidate-final-route-review.json`.

The next bottleneck is measured repeated context, rather than another predicted
call-count saving: the candidate emitted **65,446 bytes** from three commands
reading whole prior audits, **14,081 bytes** from one whole bundle read,
**53,377 bytes** from four prepare responses, **12,888 bytes** from two general
audit-help reads, and **4,894 bytes** from one general inspection-help read. These
are emitted UTF-8 bytes, not token counts or independent latency attribution.
Four further full manifest reads emitted **5,668 bytes**. The prepared response
omits initial/deferred visual-page paths and manifest version/hash, despite the
prompt requiring manifest review before opening images; those reads are partly
required by the current interface. Prepared company fields omit database,
visible-company count and jurisdiction context, checked through four additional
context RPCs. Prior rows expose assessments/field names but omit actual facts,
page coverage and exact question/status fields, explaining some necessary history
retrieval. Some help and whole-bundle reads still repeat the already supplied
compact contract.

The next generic implementation should supply the existing adapter's bounded
prepared projection before Sol's first discovery turn: current request,
hash-bound source/visual manifest pointers, current native company/isolation
observations, immutable decision-template paths, relevant verified prior facts
and exact prior question/result references. Sol must still select the workflow
and assess current relevance/treatment. Unknown/truncated projection rows require
exact inspection, and failed/uncertain native receipts retain recovery guards.
Preparing context is not automatic classification or no-mutation selection.
Compose must continue validating local decisions before RPCs and revalidating
native/evidence state before archiving. The already implemented shared history
projection is an enabling piece; neither it nor eager preparation has yet
demonstrated a completed end-to-end performance gain. No worker or frozen source
was modified during this audit.
