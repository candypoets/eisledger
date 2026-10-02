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
