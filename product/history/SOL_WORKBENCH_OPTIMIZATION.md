# Solo Sol workbench optimization journal

## Objective and boundary

Persistent goal created 2026-10-01 without a token budget: implement and validate
a compact accounting workbench with one continuous gpt-6.1-sol operator; retain
Odoo ownership of all accounting calculations and artifacts, evidence, tenant
isolation, supported completion and durable recovery. Work only on worktree/goal.
No production deployment or real client database changes are authorized.

## Initial audit

- HEAD and main both equal `2b44ab1f3847f25e00c4d2b6c5ecd1a6a5d57ccc`.
  Worktree initially clean; no reconciliation, reset or stashing needed.
- Read root AGENTS.md and product/TEST_ORCHESTRATOR.md. Production/test image
  parity remains binding. Prefer disposable integration infrastructure so a new
  candidate image never requires a production deployment.
- Read JEV's working-tree product/JEV_LIMITATIONS_NEWSLETTER.md, automatic report
  scope implementation/tests, vault settlement, source provenance, operator
  interface, usage summarizer and comparator. JEV has unrelated dirty work;
  it is a read-only reference and must remain untouched.
- Historical 7,520,961 hybrid versus 5,704,974 Sol input is confounded by starting
  state and model. Later JEV matched campaign records 1,523.36 versus 2,832.15
  processing seconds and 6,539,486 versus 10,552,370 aggregate input, with hybrid
  incomplete (15 versus 18 reconciliations; missing Q2 artifacts). Neither is a
  valid gain. Native semantic verification remains outstanding in that journal.
- Current runtime already resumes one private tenant session, preserves uncertain
  RPC receipts and source-copy handles, validates final results and exports native
  artifacts. It always schedules process/reconcile/verify plus up to two repairs.
  Current default model is gpt-5.6-sol; benchmark must explicitly pin gpt-6.1-sol
  and identical effort for both routes.

## Implementation plan (written before architectural changes)

1. Preserve the current three-pass route as a test-only matched baseline. Add a
   single accounting pass and at most one targeted validation continuation through
   the same runtime/tenant boundary. Keep fail-closed session, timeout, provider
   rejection and receipt behavior; no blind accounting retries.
2. Add inspect/apply/settle/status to the existing Odoo tool boundary. Inspect
   bounded manifests, exact source/field selections, relevant native records and
   ranked history candidates without deciding treatment. Keep complete evidence
   outside the working projection.
3. Apply declarative, source-bound batches with stable idempotency keys and
   durable pre-dispatch receipts. Validate batches before mutation; native
   readback and evidence links complete each receipt. Uncertain dispatch/readback
   blocks that key pending explicit recovery; preserve unaffected operations.
4. Settle derives scopes from posted activity, native VAT configuration and
   native fiscal boundaries, preserving exceptional established periods. Ensure
   one editable draft per scope, recompute only on changed ledger/configuration
   inputs, export native artifacts, retain readiness and precise owner blockers.
   No event graph, decision scheduler, delegated micro-decisions or second
   privileged accounting service.
5. Add focused tests for source selection, tenant checks, idempotency/recovery,
   native report scope boundaries, fingerprint changes and settlement fixed
   points; end-to-end disposable tests exercise invoice/bank/report completion.

## Matched benchmark plan

- Freeze baseline at 2b44ab1 and record candidate commit, model, reasoning effort,
  CLI/image/runtime versions and cache conditions. Use identical synthetic sources
  and company configuration, fresh disposable ledgers provisioned independently
  from the same empty initialization (never a client DB template).
- Case: supported ordinary sales/purchases across two VAT quarters and financial
  years, corresponding bank entries, an explicit ambiguous source, and required
  periodic VAT/annual accounts PDFs/XML/snapshots/validation evidence. Include
  precise expected records, reconciliation links and owner exceptions, without
  independently calculating accounting outputs.
- Retain pre/post native readbacks, configuration and input hashes, source-bound
  mutation receipts, artifact hashes/content/period checks, final exception owners
  and supported-work coverage. Completion is an acceptance gate before performance
  comparison, not merely job success or document-count equality.
- Measure end-to-end wall time and phase time; Sol input/cached/uncached/output
  using maxima per thread across cumulative receipts, then totals across distinct
  threads. Missing completed usage is unknown. Count tool/shell/RPC calls and
  bytes, completed records/reconciliations, drafts and delivered artifacts.
- Iterate from measured repeated reads, context growth, Odoo navigation, broad
  prompts and redundant passes. Record every failed/incomplete approach, exact
  evidence and executable recovery action. Do not claim gains from mock timings,
  fewer calls, narrower artifact coverage or unsupported work.

## Milestones and current checkpoint

Initial plan complete. Next: establish disposable execution capabilities, then
implement the runtime/workbench contracts and focused recovery regressions. Goal
remains active; no completed performance experiment yet.

### Runtime milestone — 2026-10-01

Implemented one continuous accounting pass and at most one targeted validation
continuation; retained private session isolation, rejection-only provider retries,
uncertain-call feedback and the original workflow deadline. Trusted mock-mail
simulation can select the three-pass baseline. Model default now gpt-6.1-sol;
matching medium/low acceptance profiles are explicitly supported. No deployment.
Focused runtime/model regression: 78 passed. This is policy verification, not a
measured accounting performance gain. A first shell attempt used unavailable
`python`; no edit occurred, corrected to python3, dependencies installed locally.

Native workbench design refinement: reuse ordinary Odoo ORM methods under the
same tenant agent identity. Store operation keys, source hashes, native readbacks
and draft fingerprints inside the existing eCDF base addon. Native transactional
receipts allow readback after a lost RPC response; no separately privileged
service or operation allowlist. CLI remains the credential/source/export boundary.

### Native workbench milestone — 2026-10-01

Added inspect/apply/settle/status to the existing tenant Odoo CLI and eCDF base
addon, using the ordinary accounting operator identity. Native operation receipts
are source-bound, idempotent and immutable. Readback mismatch rolls back only that
source operation; blocked receipts persist. Report scope uses native fiscal-year
calculation and filing configuration. Draft tracking fingerprints ledger lines,
report source inputs, company/account/tax configuration, including comparative
activity. Native generators calculate and produce files; delivery checks exact
hashes and preserves existing bytes. Added exact JSON Pointer/source selection,
bounded manifests/excerpts and native history candidates. No event scheduler or
additional model/operator calls.

Native disposable regression evidence:
`runtime/goal-native-40de2bee64b7a154/native-regression.json` (private, untracked).
Normal tenant operator completed four posted/paid test invoices, four bank
reconciliations, six drafts and 23 supported artifacts. Fixed-point settlement
reused the same native versions and exported bytes. These are transport/recovery
and generator regressions, not a Sol accounting correctness/performance claim.

Failed approaches retained:

- Initial disposable network allocation failed because Docker's automatic pools
  were exhausted. Use an explicitly nonoverlapping private subnet. A nullable
  Docker IPAM Config and missing company-seed configuration were harness defects.
- Native internal date objects initially failed comparison with JSON source dates.
  The attempted invoice rolled back; receipt `regression:invoice:GOAL-0001` stays
  blocked. Normalize native transport before comparing; corrected operation has
  a distinct key only after confirmed rollback.
- Locking res_company FOR UPDATE deadlocked native PDF asset attachment creation.
  Native PG evidence showed ir_attachment INSERT waiting on transactionid. The
  dedicated disposable renderer was terminated; native readback confirmed zero
  reports/versions/checkpoints committed (`settlement-timeout-readback.json`).
  Replace the company-row lock with a workbench-only transaction advisory lock.
  This fixed-point/rendering regression then passed. No blind mutation replay.
- Existing default bank code 513001 needs the evidenced PCN leaf mapping 5131.
  Native annual preparation exposes this setup gap; it is not missing invoice
  evidence. An explicit mapping completed the closed financial year.
- Native annual XML rejects a financial year ending after as_of. Preserve its
  editable draft with `native_future_year_xml_unsupported`, owned by capability;
  do not invent a client question or future accounting amounts. Closed-year
  benchmark dates will exercise all required supported artifacts.
- Recovery of already matched bank lines must read their current reconciliation,
  not search again for a suspense counterpart that no longer exists.

Unit telemetry now uses maxima per thread and explicitly marks failed/incomplete
usage unknown; tool item start/completion pairs are deduplicated. Initial full
suite found only stale default-model/three-pass assertions; updated those to the
new default or explicit baseline. Focused contracts/context checks pass. Next:
finish native changed-input/lost-response regressions, run the full suite, commit
this milestone, and execute a strictly matched closed-year Sol case from fresh
independently initialized disposable ledgers. No performance gain claimed yet.

Additional native regression passed (`native-recovery.json` in the same private
state): a simulated lost response was resolved from its native key receipt and
current target readback, with one contact creation; an evidenced non-monetary
ledger clarification invalidated exactly its VAT quarter and financial year;
subsequent settlement reused all results, including the future-year capability
blocker. Receipt edits were rejected. The loss-injection harness initially checked
wrong RPC argument positions; retain that first successful native receipt rather
than pretending a response was lost. Corrected test used a fresh source/key.

Audit refinement: native receipts retain the complete declarative request privately,
not merely its digest and readbacks. Fingerprints include native report expression
and installed-module changes. Unexpected operation failures roll back their
savepoint and retain a typed blocker while other source operations can continue.
The full ordinary suite passed (receipt runtime/goal-unit-tests.txt); schema and
agent-context validation passed. New fingerprint/request refinements will also be
covered by fresh native initialization in the matched campaign.

Matched campaign checkpoint: `runtime/goal-matched-9811958b01f5ef80` freezes
baseline 2b44ab1 and candidate ef15a9c. Both native databases were independently
initialized from the same frozen candidate addons; their exact native starting
snapshots are identical. Baseline adapts only the requested model/effort to
Sol 6.1 medium. Seven identical source PDFs contain four invoices, four bank
movements, explicit company/fiscal/configuration facts, and one ambiguous fee.
Closed scopes: four VAT quarters (Q4 2024 through Q3 2025 with activity) and two
July–June financial years ending June 2025/2026. Required supported native
artifacts include XML, review PDFs, snapshots, validation records and all three
annual statement PDFs. No independently calculated accounting figures.

Pre-accounting setup failures retained: readiness initially exposed HTTP reset;
catch only read-only startup connection errors. The installed native tax
repartition field is `tax_id` plus `document_type`, not guessed
`invoice_tax_id`; corrected the snapshot after fields_get inspection. Setup
resume refuses any existing accounting workflow marker.

Both initial workers used CLI 0.147.0 and rejected gpt-6.1-sol before accounting
or tool execution (baseline 12.185s, candidate 12.293s). These are failed,
incomplete attempts, not savings; usage is unknown. Exact native snapshots
remained unchanged. JEV's existing worker image has CLI 0.159.2; a minimal model
probe with the same isolated HTTP-test login succeeded (14,165 input, 12,288
cached, 5 output). Retained both rejected traces and the probe. Recovered only
this proven pre-work rejection into fresh private job directories, with both
routes using the same modern worker image and unchanged starting ledgers.
Dockerfile.agent now pins this proven CLI and Node 22 bootstrap for future
builds; no application deployment or production change was performed.

The modern matched execution is underway. Baseline has posted four invoices,
matched four bank lines, and configured six report drafts; artifact generation
and final verification remain. Candidate has not started. No performance gain
is claimed before semantic/evidence/artifact verification. The read-only gate
requires exact source amounts/accounts/parties/dates, native invoice-to-bank
reconciliation links, all required scopes, native artifact hash readbacks,
retained original/archive source hashes, schema-valid final packages and complete
thread-maxima usage. Correspondence and exception ownership still receive direct
review. Focused regression tests reject missing reports, wrong amounts, unmatched
bank lines and paid flags without the correct source bank link.

Telemetry refinement: item IDs restart across resumed CLI turns. Deduplicate
start/completion within a trace/turn segment, not globally by thread/item ID.
Thread token totals still use maxima, and repeated input paths are deduplicated.
The focused telemetry, benchmark gate and packaging checks pass (11 tests).

During execution, CLI JSON was found to omit ImageView events. Retain native
session metadata before temporary-home cleanup, including thread token maxima,
completed shell/image/MCP items and model tool calls. Store counters only in the
normal runtime; no arguments, outputs, images or auth enter that projection.
The frozen first campaign is observed externally into its private job volume to
recover the same counters without changing its code, ledger or accountant prompt.
The read-only observer copies the append-only session; instrumentation overhead
and provenance remain visible. At one interim baseline checkpoint: 5,466,214
input, 4,758,912 cached, 707,302 uncached, 30,490 output; 125 shell and 34 image
calls. These are partial counters, not a completed-run performance result.

Readiness and supported-work completion must be distinguished. This source set
intentionally includes a fee with mutually exclusive alternatives and no issued
invoice; it requires precise client follow-up and must remain unposted. The user
requests completed supported ledger work and every native draft/artifact, not a
fabricated clearance of that ambiguity or an expert approval. The automated gate
therefore requires every exact report scope and all native exports registered in
the final contract. Direct review checks whether any non-prepared assessment is
justified and correctly scoped/owned; it does not require blindly asserting
prepared for every case. The same expected exceptions apply to both routes.
Future benchmark commands require an explicit proven worker image, preventing
accidental reuse of the old unsupported CLI tag.

## Completed reference and speed iteration 1

The solo reference completed in 1,106.017s (18m26s), with 4,829,914 input,
4,637,824 cached, 192,090 uncached and 27,343 output tokens. Native gate passes:
four posted/paid invoices, four exact native invoice-to-bank links, six drafts,
all 30 required artifacts registered, source/archive hashes preserved and no
pending worker RPC receipts. One inbound request, seven attachments; this was
not three email exchanges. The original main three-pass route timed out at
1,807.409s and cannot be used as a completed performance comparator.

See SOL_SPEED_AUDIT.md for measured timing and the JEV review. Final response
repeated full JSON for about 326s; mechanical assembly/review also dominated.
Shell-running interval union was only 80.64s. The next target is <=368.672s,
with the same model/effort, fixture, native accounting capabilities and outcomes.

Iteration 1 adds checksum-bound private result handoff; built-in full result
validation and artifact metadata scaffolding; compact startup guidance retaining
the full safety policy; native fiscal-folder delivery; saved compact settlement;
status-only export recovery; suitable 120s native-generation transport timeout;
and local preflight using the exact same pure operation contract as Odoo.
No extra model classification, trial permutations, broad pass or ledger replay.

Mechanical artifact helper probe 1 failed because it treated optional zero XML
cells as required and mistook native PCN presentation choices for financial
snapshot fields. Retained exact errors privately. Native generator code confirms
optional zero omission; native validation owns required/presence constraints.
Probe 2 checks every PDF cell (including zeros), every exported XML financial
cell and omitted nonzero cells, all 30 hashes and all 218 page text/bounds. It
passes in 4.752s and supplies visual previews; visual review remains Sol's work.
It does not imply expert review, source correctness or authority acceptance.

A read-only compatibility probe of public res.company.compute_fiscalyear_dates
failed because JSON dates arrive as strings; no mutation occurred. The old-addon
compatibility path instead selects a unique existing native annual scope and
refuses absent/ambiguous boundaries. The current native workbench projects fiscal
boundaries directly. No worker reconstructs dates or calculates accounting values.

Focused runtime/CLI/handoff/telemetry/artifact/gate checks passed (91 tests).
Schema and agent-context checks passed. The next independent candidate uses the
retained reference's exact frozen native addons and source bytes; its starting
snapshot must compare equal before execution. Keep the completed reference,
failed model attempts, timeout and cheap helper failures separate and visible.

Speed iteration 1 completed and native/evidence/artifact gate passed: 625.616s,
3.364M input, 3.200M cached, 163,231 uncached, 13,946 output. Native forms equal
the completed reference. Speedup 1.768x; 3x target remains unmet. See the appended
SOL_SPEED_AUDIT.md for exact residual stage costs and iteration 2 hypotheses.
Public helper contracts, guiding skill and actual JEV selected-item guard port
are validated by focused checks and a separate disposable native regression.
No original benchmark ledger or other worktree was mutated for these tests.


## Iteration 2 audit and iteration 3 hypothesis

Frozen 41259b5, campaign `runtime/goal-speed-b11ca74fb87b1b6c`: completed
576.313s (9m36s), 3,617,779 input / 3,462,912 cached / 154,867 uncached /
12,018 output. One continuous thread, 26 shell / 20 image / 46 tools,
35 model tool calls, 127 native RPCs. No targeted continuation; no failed shell
commands or pending RPCs. The matched native/evidence gate passes four posted
invoices, four actual source-bank reconciliation links, six drafts and 30 files;
identical native calculation forms and initial conditions. Direct source-audit,
check evidence, reply and exception review completed: exact fee alternatives,
client/review/capability owners, annual developer-XSD gap internal, no external
act. Every source page was visually reviewed; all 218 artifact pages have native
field/text/bounds inspection and actual sampled visual coverage. No quality loss
claimed from reduced visual coverage; 20 previews remain identical to iteration 1.

Speedup against completed reference 1.919x, not 3x. Faster than iteration 1 by
49.303s, but total input is **254,164 tokens higher**. Cached-token growth and
fewer shell calls do not prove efficiency: shell calls fell 100 to 26 while RPCs
rose 98 to 127 and model tool calls rose 30 to 35. The helper skill/contract by
itself is insufficient. JEV reconcile-items was documented/read but this worker
chose generic native batches; do not claim its execution shortened this run.

Native timeline (private candidate/job/audit-timeline.json): first command to
final message 557.231s; shell union 85.473s, sum 86.512s; outside-shell 471.758s;
last-shell to final 4.850s. Startup/discovery to 79.771s, first invoice script at
125.595s, remaining invoices by 142.970s, banks/first settlement by 208.631s;
annual knowledge/configuration/readbacks/regeneration through 275.687s; source
audit/native checks to 305.629s; artifact helper/scaffold through 321.693s;
operator review/result assembly to 552.381s. Images completed in three batches
between 350.579 and 365.627s: 20 views were already batched, so do not
pretend serial image calls explain the remaining time.

Nine startup commands returned approximately 176KB of guidance/native output,
including repeated artifact-export and completion references, generic field
navigation and full topic discovery. The worker searched for native bank source
filenames even though the routine helper contract should have answered execution.
Final decisions were generated by a 9,957-byte custom Python command, resulting
in a 27,964-byte decisions file: **case_defaults unused** despite the documented
option. A guessed filing-version model needed another metadata read/correction.
Result compose preserved all verified files but did not eliminate semantic and
boilerplate generation. The <60s assembly hypothesis failed; record it here rather
than counting the small receipt as the entire assembly cost.

Iteration 3 hypothesis: provide concise executable contracts/examples and
source-bound operation recipes that compile explicit Sol inputs into existing
native apply/readback batches. Reuse JEV invoice line/source identity and selected
bank relationship guards. No model classifier, speculative repair variants,
event drain or accounting calculations. Provide compact result check maps and
explicit shared decisions with exact per-scope overrides; retain all full native
metadata. Expose mechanically selected native references without model-name
retyping. Align skill progression so established workbench checks do not mandate
reloading full guidance; detailed methods remain accessible for genuinely novel
accounting questions. Generalize across multiline/refunds, native partial/FX
limits, corrections, report configuration and supported payroll inputs. Before
the next model run, validate cheap disposable native probes plus focused
regressions, then freeze the new commit and unchanged reference conditions.
Target at least 208s additional reduction remains a hypothesis, not a result.


Iteration 3 pre-run validation: generic native record recipes now factor envelopes,
related creates, lifecycle steps, source input echo checks and every child-line
readback; native atomic apply remains the authority. Explicit same-party/account/
currency bank selections use JEV structural guards plus the prior proven native
suspense batch, requiring actual partial links and unchanged original native
amounts/liquidity. Generic APIs remain available for helper shape gaps. No new
native addon or accounting capability is added to the matched worker.

Owned disposable `runtime/goal-native-20759083b079169e/recipe-regression.json`
passes multiline refund source/native values, idempotent recipes, bank response
loss after commit recovered without replay, native partial payment and printed
remaining balance, and deliberate wrong-total rollback while another source
completes. All monetary fixture values are explicitly supplied; Odoo computes.
The first cheap setup probe found no tax with tax_scope=service: the installed
standard sale tax has tax_scope=false. No ledger mutation had occurred. Corrected
fixture selection to its exact configured standard-sale tax, retained the first
failure in runtime/goal-iteration-3-native.log, and reran only after confirming
pre-work state. This was not a model accounting run or performance result.

Result template now supplies compact unknown shared checks, explicit per-case
check overrides, selected source/case-artifact evidence handles and native
readback/draft reference handles. Untouched templates cannot complete. Focused
tests caught an initial summary-reference shape mismatch (artifact refs versus
RecordAction); corrected it before any new model run. A retained-decision probe
in runtime/goal-compact-probe-f86d03da09 completed in 0.0231s with every operator
judgment and all artifacts identical; compact bytes 15,475 versus 20,926 serialized
original bytes. This measures helper overhead/representation only, not Sol savings.
Per-scope artifact/evidence handles subsequently remove path/hash boilerplate.
Relevant recipe/refund, payroll generic-input, source mismatch, partial/FX helper
gap, native rollback/recovery, scope/check/owner/evidence and CLI regressions pass.
Public topic outputs remain under 8KB and schema/context checks pass. The next
matched candidate will decide whether these savings materialize; no 3x claim yet.


## Iteration 3 audit and iteration 4 hypothesis

Frozen 8c2677b, campaign runtime/goal-speed-85b56b6b0fb04a72: completed
560.132s (9m20s); 3,048,679 input, 2,888,832 cached, 159,847 uncached,
11,967 output. One continuous thread, 95 shell / 20 images / 115 tools,
29 model tool calls, 123 RPCs, no pending receipts. Matched native gate passes
all four source invoices, four source-bank links, six exact scopes and 30 files;
initial conditions and native financial forms identical. Direct audit/reply/check
review passes exact source facts, all original/archive hashes, seven reviewed
source pages, 218 mechanically inspected artifact pages and the same 20 visual
previews. Fee remains unposted with both alternatives and client owner; annual
XSD remains internal; professional/external review is not claimed. Supported
work is complete. Four actual match-bank executions used the ported JEV guards.

Elapsed speedup 1.975x against 1106.017s, not 3x. Improvement over iteration 2
only 16.181s; total input falls 569,100 tokens, but output falls only 51 tokens.
Native provider counters explicitly separate output reasoning: 1,520 of 11,967
output tokens. Thus most output is generated text/code, not hidden reasoning.
Lowering effort alone is not a sufficient speed strategy; keep medium first.
Native timeline: shell union 71.736s, duration sum 82.294s, outside-shell
467.985s, first-command to final message 539.721s, final handoff gap 6.019s.

Startup reads returned 132,364 bytes before a 6,173-byte first script at 108.580s.
Invoices complete 109.830s, bank imports 125.723s, four guarded matches 153.161s,
first settle 166.659s. Annual configuration and final generation finish 257.193s;
full artifact inspection/template at 272.128s. A 5,833-byte source-audit update
appears at 396.905s; a final 8,204-byte decisions script at 490.698s. Together
these repeated data/formatting scripts still dominate generated output despite
mechanical source/native readbacks and the compact template. The template and
shared check maps worked, but did not remove audit/metadata/prose reconstruction.
The script that wrote initial facts also wrote native recipes and archive loops.

Failure evidence is retained: guessed account l10n_lu_pcn_code does not exist;
receipts --limit is unsupported; annual inspect_preparation requires singleton
but was again called on two IDs despite the public contract. These were read or
pre-dispatch errors, with precise readback dispositions, no failed ledger work.
The first artifact check inspected partial first-settlement VAT files, then the
changed final annual artifacts were inspected: this is not an unchanged-cache
miss for the whole package. Retain completed per-artifact checks, rather than
repeating every unchanged file after adding scopes. Late company verification
selected a source name span one character too short, correctly rolled back its
read-only operation, and caused result reference expansion to reject a blocked
receipt. Sol corrected the span and native readback with no company change; audit
records both outcomes. Do not count the blocked receipt as verified or remove
these native guards. The failed compose had no ledger RPC.

Iteration 4 hypothesis: a documented source-audit/archiving helper accepts Sol's
explicit document facts, review coverage, dispositions and selected native receipt
keys. It preserves source/extraction hashes and original bytes, composes exact
source-to-native evidence and owns mechanical audit packaging, without classifying
or calculating. Expose a safe literal-delimiter source selector so multiword names
need no character arithmetic. Retain native per-artifact verification by exact
hash/version, with explicit visual coverage retained separately; no stale-pass
reuse or mechanical-to-expert-review claims. Tighten progressive guidance around
audit/results so repetitive Python and full reference rereads are unnecessary.
Target removal of >190s remains a measured-bottleneck hypothesis. Keep exact model,
source, company, native addons and output gate for the next candidate; validate
focused general regressions and cheap disposable/helper probes before that run.

Iteration 4 pre-run validation: full ordinary pytest suite passes (exit 0),
including source/hash/coverage, generic dispatch, runtime and benchmark gates.
Focused CLI tests prove source-audit/checkpoint updates and exact facts inspection
instantiate no ledger client. A changed native receipt or prior inspection hash
refuses reuse; unseen/unknown pages, every alternative and owner exception remain.
Public help stays below 8KB per topic; agent context, generated result schema,
skill validator and git whitespace checks pass. Retained completed-data probe
runtime/goal-audit-probe-d2d6d93d8e/checkpoint-report.json creates an initial audit
and delta in 0.1157s with seven exact source fact sets, 31 selected native receipt
links, 20 actual visual pages and all 218 artifact pages covered/remaining.
This is packaging evidence, not a new model performance claim. The first root
probe passed a relative workspace-prefixed operator path and was rejected before
archiving; corrected to canonical internal/ path, unchanged accounting state.
The next frozen candidate retains Sol 6.1 medium, original source bytes, empty
native state/configuration, pinned worker/native images and reference native addons.
No deployment, existing client database, external message or authority action.

## Iteration 4 completed audit and iteration 5 plan

Frozen 4829e6d; campaign runtime/goal-speed-126c50f8c60ce242 completes in
617.551s (10m18s), 3,849,242 input / 3,687,424 cached / 161,818 uncached /
15,117 output, one continuous thread with one genuine targeted validation repair.
74 shell, 20 images, 94 tools, 34 model tool calls, 111 RPC. Native/evidence gate
passes all four posted invoices, four actual bank reconciliation links, six exact
report drafts and 30 artifacts, identical source bytes/configuration/starting
state and native financial forms. Direct retained source/reply/owner/check review
passes: all seven originals archived exactly; 218 mechanically inspected artifact
pages and the same 20 actual visual previews. AMB-0001 retains both 50/80 options
unposted, exact client facts; annual XSD internal, professional/external review
unclaimed. No pending calls after explicit readback review. Source-audit helper
and four match-bank calls were actually used; no helper-code reads.

This is 1.791x the completed 1106.017s reference, slower than iteration 3, not a
3x win. Full timing counts correction: initial accounting pass 487.833s, then
roughly 130s repair. Thread maxima include resumed work; never sum cumulative
snapshots. Shell union 69.631s, duration sum 70.368s; outside-shell 528.868s,
first command to final 598.499s, final shell-to-message 4.969s.

Trace failures: three guessed workbench-help --topic options and three guessed
search-read --domain/--fields options fail before any RPC. Actual read-only annual
inspect_preparation [[1,2]] fails singleton, followed by successful singleton
readbacks. The main result-check wrongly reports valid with the native failed
call still awaiting explicit disposition; runtime correctly refuses handoff and
requires continuation. This is not failed classification and no mutation was
replayed. The continuation writes 2.3KB failure audit, reviews even the three
proven zero-RPC help failures (unnecessary for ledger completion), records the
read-only native correction and then updates/recomposes correspondence. All failed
commands/native error/success receipts and readback disposition remain retained.

Other bottlenecks: startup detailed reference read 22,306 bytes, source-handle
company excerpt 14,014 bytes; full result schema 14,728 bytes after the scaffold.
Four invoices finish 119.554s, matched banks 180.685s; final settlement completes
261.662s. Source-audit decision data is 9,703 command bytes at 312.420s, delta
4,114 at 387.083s, final decisions 9,038 at 464.375s. Packaging is fast but asking
Sol to retype all already-known source facts still creates large output. Previous
helper-only 0.116s proof does not translate automatically to treatment savings.

Iteration 5 strategy: surface existing call-review feedback in the public final
checker before handoff; expose batched native preparation diagnostics with true
singleton calls, and accept unambiguous conventional CLI topic/query options.
Retain strict ambiguity/uncertain-mutation handling, no permissive auto-review.
Expose compact source excerpts by default, exact token handles on request, and a
bounded unified preparation projection so all jobs can discover current sources,
native candidates and configuration without repeated raw navigation. Let explicit
source-audit fact selections retain exact source excerpts/native receipt fields
without retyping facts or semantics. Sol still decides treatment, native inputs,
review coverage, blockers and correspondence; mechanical macros do no arithmetic
or inference. Reduce repeated prose to concise judgment plus durable references,
not less evidence. Validate general failure/no-RPC/source/readback/large-input
regressions before another frozen, identical medium-effort matched case. The 3x
requirement remains unachieved and is the next performance acceptance target.

Iteration 4 additional exact attribution: startup returned 140,037 bytes across
35 shell commands before first partner command at 80.237s. Initial Sol pass
cumulative counters were 2,634,655 input / 2,484,352 cached / 12,060 output /
679 reasoning output. The resumed thread maximum is 3,849,242 input / 3,687,424
cached / 15,117 output / 1,155 reasoning output. Repair therefore added
1,214,587 input and 3,057 output; these are counter differences, not a sum of
snapshots. Direct review recorded in candidate/manual-evidence-review.json.

Iteration 5 pre-run evidence: full ordinary pytest suite passes (exit 0), focused
CLI/source/provenance/runtime/benchmark regressions pass. Final checker rejects
pending native failures while excluding only its own live zero-RPC local check;
it cannot hide an RPC on that current receipt, interrupted previous calls or
changed audit evidence. Native singleton inspection issues actual [[ID]] calls.
Malformed/conflicting query selectors fail before RPC. Legacy source-text token
handles remain; inspect source defaults to exact lines plus continuation, with
--tokens opt-in. Native/helper authority and accounting calculation ownership
are unchanged. Public contracts remain bounded; context/schema/skill checks pass.

Retained-data probe runtime/goal-fact-selection-probe-551b07aeee/report.json:
0.0202s, all seven literal source excerpts, four actual verified native invoice
field sets, all old owner exceptions retained, zero ledger calls. Explicit plan
bytes 10,004 -> 6,649; combined preparation source/request projection 17,016
bytes. This is a mechanical-copy reduction, not an elapsed model win. Two failed
root probes retained: copied manifests still used worker-only /run/job paths;
remapped only temporary copied extraction metadata. Then requested invoice fields
amount_residual/payment_state absent from the pre-reconciliation invoice receipt;
helper correctly rejected instead of inventing them. Selected fields actually
present in those exact receipts and passed. Original campaign/source/native state
unchanged. No helper classifiers, authority defaults, omitted artifacts, reduced
visual coverage, or speculative accounting repairs. Next matched candidate remains
same medium model/image/reference native addons/source inputs/company/start state.

## Iteration 5 completed audit and iteration 6 plan

Frozen 3e9675c; runtime/goal-speed-d5c3c828b1300cdf completes in 375.621s
(6m16s), 2.9445x completed reference. The strict 3x threshold 368.672s is
missed by 6.949s. Native/evidence gate passes identical starting state/sources/
configuration, four invoices, four actual bank graph links, six scopes, 30
native files and matching financial forms. Direct reply/source/check review
preserves every alternative and correct owner, all seven source pages, 218
mechanically inspected artifact pages and the same 20 visual previews. Fee
unposted/client-owned; developer XSD internal; no expert/external assurance.
One continuous pass, no targeted continuation and no pending calls. Thread
maxima 2,428,759 input / 2,281,856 cached / 146,903 uncached / 8,168 output;
reasoning output only 440. 82 shell, 20 images, 102 tools, 26 model tool calls,
123 RPCs. More shell/RPC calls than iteration 4, much less model output/input
and elapsed: call count alone remains an unreliable savings target.

Native timeline shell union 70.757s vs summed 75.867s; outside-shell 285.633s,
first command to final 356.390s, final gap 5.348s. Native first settlement
137.455–150.724s; final 181.602–212.582s; full artifacts 246.712–251.771s.
Singleton helper used before/after annual configuration, no native failures.
Fact macros and checkpoint update actually used. Source-audit decision file
still 10,204 bytes, delta 2,126, decisions 9,929; efficient copying alone does
not guarantee minimal operator prose. Startup still 133,844 output bytes before
first invoice command at 71.248s, so the preparation interface must be used
instead of additional monolithic reads, not merely alongside them.

Failed approaches: workbench-help with several positional topics unsupported;
bank source reference requested an unsupported span shape, correctly rejected
before RPC; two source-audit attempts failed selecting a nonexistent/null native
receipt, then a key absent from the incorrectly reformatted file. Sol retrieved
four exact-key native statuses at 267.935s and reformatted them to supported
receipts. Final source audit succeeds 269.505s. These local failures had zero
ledger dispatch and did not trigger an extra classifier/run or accounting replay;
retain original attempts and precise dispositions. Avoid making Sol guess
native status envelope nesting or write conversion loops.

Iteration 6: give JEV selected reconciliation helpers direct --save receipts;
accept exact-key native status/recovery envelopes directly in audit/reference
composition, preserving original bytes and verified state/source/request hashes.
Unkeyed status with null receipts must fail with precise local guidance. Support
explicit multi-topic contract discovery and full-line source copying, with the
same bounds/whitespace/provenance checks. Keep all per-source uncertainty guards,
comparison fields, required artifacts and review coverage. Prioritize eliminating
observed contract retries/status conversion over more architectural machinery or
a model-effort change. No automatic classification, counterpart guessing, hidden
failed-call review or recipe repair permutations. Freeze after focused/general
checks, then rerun exactly matched medium model/native environment.

Iteration 6 pre-run validation: focused CLI/source/native-envelope/helper/runtime/
artifact/completion/benchmark suites pass, plus broad CLI/batch/recipe/workbench
compatibility checks. New receipts parser accepts unchanged native apply,
exact-key status and existing-selection recovery, checks key/state/request/source
hash structure, and refuses null/duplicate/changed metadata or event history.
Blocked receipts remain blocked. Source audit retains original status file SHA
and exact native record IDs, no envelope conversion or readback invention.
Helper --save validates destination before RPC and preserves complete returned
native bytes/fields privately. Matching/calculation/atomic guards are unchanged.
Actual four retained iteration-5 status files parse directly in 0.0014s without
RPC. Full-line selection preserves exact text and existing bounded/nonblank/
whitespace checks. Multi-topic help remains explicit, exact and local; no
classifier/repair/scheduler calls. Public topic/context/schema/skill/whitespace
checks pass. One root test invocation used nonexistent test filenames and failed
collection before testing; corrected to existing repository tests and passed.
No production/test deployment or other-worktree changes. Next candidate remains
same Sol medium model, pinned images, reference native addons/source bytes,
company configuration, initial ledger and complete 30-artifact gate.

## Iteration 6 completed audit and iteration 7 plan

Frozen 3599800, runtime/goal-speed-8fc1e1041427429e: complete 468.720s
(7m49s), 2.360x reference, slower than 375.621s best. Native/evidence and direct
source/reply/owner review pass all matched conditions, four invoices/four graph
links, six scopes, 30 artifacts, all seven source pages, 218 mechanical artifact
pages and same 20 actual visual previews. Fee unposted/client-owned, annual XSD
internal, professional review and external filing history unconfirmed; no expert,
submission or authority claims. One pass, no continuation, zero pending calls.
3,680,623 input / 3,533,440 cached / 147,183 uncached / 10,562 output; reasoning
677. 80 shell / 20 images / 100 tools / 36 model calls / 137 RPCs. Native shell
union 71.926s, sum 75.616s, outside-shell 375.030s; first command to final
446.956s, final gap 4.933s. Ten extra model calls and 2,394 extra output tokens
vs iteration 5 dominate the regression; native execution differs by only 1.169s.

Startup reduced to 115,506 bytes before first partner apply at 53.228s; compact
native domain queries and saved match receipts worked. But two source selectors
still failed locally before bank import; final bank JSON retyped at 129.908s.
One unknown annual field lookup required supported fields/readback and explicit
read-only receipt review. Initial audit 12,698 bytes fails a scope-object shape,
corrected audit 12,723; delta 3,011; late extra readonly VAT validation recipes
2,516 bytes plus query/projection and another 1,369-byte audit delta. Final
operator decisions 11,298 bytes at 435.519s. Native settlement 145.633–159.385
and 187.935–218.842s, artifact check 244.192–249.374s. Source/native hashes,
validation reports and exact artifact cells were already retained, yet Sol added
further read/proof formatting. These did not change any required native outputs.
Common annual inputs were written separately for two IDs, same values (892 bytes
per record) and no extra expected fields; combine only genuinely identical
source-supported inputs via already supported multi-ID writes.

Output-control investigation used OpenAI Docs and fetched official configuration
and model guidance: https://learn.chatgpt.com/docs/config-file/config-reference
and https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.1-sol .
Tiny isolated pinned-image probe runtime/goal-verbosity-probe-f4d7d3d3e4 returned
{ok:true}, no tools/ledger credentials/operations. Model registry already defaults
text verbosity to low; its support_verbosity capability is explicitly true.
Explicit low is therefore not a demonstrated saving. Do not claim it as a new
optimization. Registry default reasoning is low while all matched experiments
explicitly used medium; production default must match validated medium before
any future deployment, without changing accounting benchmark reasoning.

Iteration 7: retain exact explicit check judgments but allow shared selected
hash-bound evidence without repeating paths/check wrappers; produce compact JSON
input data. Clarify that source comparisons already verified atomically in apply,
reconciliation already read back by JEV helper, and delivered native validation/
mechanical artifact evidence are reused unless a precise discrepancy, blocker,
new change or unknown outcome requires further inspection. Still inspect original
source pages and generated previews; never skip judgments or unresolved exceptions.
Support exact literal delimited-column copying for tabular source fields instead
of repeated offset/prefix guesses; no classifier, arithmetic or blind truncation.
Guide native multi-ID configuration only when values/source support are actually
identical. Keep Sol medium and every existing completion/evidence/artifact gate.
Validate typed statuses/evidence/owner/field-source/recovery/general CLI before a
new frozen matched case; 3x remains a required, unachieved performance result.

Iteration 7 pre-run validation: the complete ordinary regression suite passes
(runtime/goal-iteration-7-suite-final.log), plus focused source/recipe/JEV/native
receipt/audit/artifact/runtime/completion tests. Initial full-suite attempt had
three expectations of an implicit reasoning default; corrected the assertions
to explicit validated medium, preserving trusted-profile isolation and rejection
of job/email-selected models. Accounting experiments already used medium: no
reasoning change in this comparison. Public context/schema/skill/diff checks pass.
Exact column copying preserves Unicode, leading zeroes, negative amount text and
ambiguous alternatives; missing/empty/malformed selectors fail locally before
any mutation. Short check judgments preserve selected evidence and per-scope
blocked overrides; omissions stay unknown and unsupported passed-without-evidence
shortcuts fail. Retained iteration-6 result probe
runtime/goal-short-check-probe-5a5242c00a takes 0.0306s, decisions 9,113 to 8,227
bytes; complete typed final JSON is identical, with every artifact/check/evidence/
judgment unchanged and zero RPC. This is serialization evidence, not a speed win.
Matched harness now copies the original trusted preparation clock, recording
clock-match.json, to prevent midnight from altering model report readiness.
Native generation timestamps remain actual dedicated-server time; unchanged
native period/rate/form/output gates still bind. Fresh empty ledger, source bytes,
company configuration, reference native addons, pinned image, all seven original
pages, 218 mechanical pages and 20 actual previews remain required. No deployment,
client database or other worktree changes. Freeze and run the matched case next.

## Iteration 7 completed audit and iteration 8 plan

Frozen 4822a4a, runtime/goal-speed-47179f98b3e30e49: completed 521.090s
(8m41), 2.123x reference, worse than iteration 5. Gate passes four invoices/four
actual bank links/six scopes/30 files with identical source financial forms.
Manual source/owner/coverage review retains fee unposted, internal annual XSD gap,
review/authority limitations, all seven original pages, 218 mechanical PDF pages,
20 actual previews. Annotation: inherited artifact_visual_review string remains
pending despite later explicit preview_review proving completed supplied-preview
coverage. Retain annotation; this run is not a new best. One pass/no continuation;
no pending call reviews. Native thread maxima 3,169,240 input / 3,026,688 cached /
142,552 uncached / 12,403 output, reasoning 1,839. 58 shell/20 images/78 tools/
32 model calls/119 RPCs. Shell union 68.330s, sum 71.209; outside shell 432.803s,
first command to final 501.133s, final gap 5.692s. Fewer calls did not save time.

Startup 112,142 bytes; partner at50.789, invoices67.875, bank83.468, four actual
JEV match receipts101.853-105.672. Both annual IDs correctly combined in one
same-value recipe (1,693 bytes), column source selection worked without retries.
First settlement105.835-119.078, configured settlement142.087-172.853;
artifact check196.893-201.967. Full schema read at204.864 adds14,728 bytes.
The public result contract lacks exact status/state/blocker shapes, explaining a
legitimate schema lookup. Annual input lookup126.470 guessed unsupported field(s)
despite reports help listing actual inputs; this read-only native failure needed
explicit review. In-flight/source audit8,681 bytes190.131; delta2,893 at306.076;
company verification and another1,245-byte delta344.173-361.682; decisions7,120
bytes at462.251. Initial result-compose correctly blocks unreviewed native call,
but already writes its output; after review reuse of that same destination fails,
requiring another output filename. Preserve failed files, no accounting replay.

Native code and retained final settlement prove every VAT state already
locally_schema_validated; settle invoked action_validate_xml before PDF export.
Compact settlement_brief omitted state, leaving the agent with an immutable
version validation note made before schema validation. It read VAT knowledge/
fields and repeated four action_validate_xml recipes at272.623, yielding no new
required financial/artifact result. This is a helper evidence-projection failure,
not a reason to skip validation. Annual states locally_validated do not imply a
developer XSD exists; exact annual validation records still control that gap.

Iteration 8: expose exact native state in compact settlement and explain its
scope; no readiness or authority inference. Add exact public result statuses,
case states, blockers and targeted field/review instructions, avoiding guessed
field names and routine whole-schema reads. Check unresolved private call reviews
before composing/writing a final file so correction can reuse the untouched
chosen path; never auto-dispose a native failure. Add a local source-audit template
and compact explicit operator overlay: mechanically retain current intake/source
inventory, bounded exact source text and explicitly selected verified receipt
links. Defaults remain unassessed/no visual claims/no classifications; every
source needs explicit archive/disposition/review/assessment, every top-level check/
exception/scope/review judgment remains Sol's. Verify template intake/source and
receipt hashes before use; no source archival or RPC during template generation.
This removes repeated manifest/receipt/path/excerpt boilerplate across accounting
domains, without another model or classifier pass. Still inspect all source pages,
previews, native calculations/fields and all artifacts. Keep medium, source bytes,
native addons/config/start state and unchanged complete matched gate. Failed
classification stays precise/local with unaffected work progressing. Validate
focused/general contracts, probe retained audit/result equality, freeze, then run.

Iteration 8 pre-run validation: full ordinary suite passes
(runtime/goal-iteration-8-suite.log); focused source-template, audit, artifacts,
receipts, runtime, recipes and native envelope suites pass. Tests establish
unassessed template defaults/no archive/no RPC; every source needs explicit actual
review/assessment/disposition/archive and all top-level judgments. Missing source/
assessment, changed intake/source/receipt evidence fails before archiving.
Unresolved native review now blocks composition before writing; after explicit
verified review the original untouched destination succeeds. No automatic native
failure dismissal, mutation retry or authority claim. Compact settlement keeps
exact native state and internal annual limits. Public contracts remain <8KB per
topic, use canonical status/state enums, and give exact blocker shape. Context,
result schema, skill and whitespace validations pass. Two new CLI tests initially
used worker-relative paths from repository cwd; fixed only test cwd, no RPC or
accounting effect. Private retained probe runtime/goal-audit-template-probe-59234d4342
runs in 0.0224s with zero RPC, seven exact source excerpts, all26 previously selected
native keys plus9 genuine additional source-bound links from explicitly selected
receipt files; exact owners/scope/review limits preserved. Same initial judgments
serialize9,077→7,748 bytes; complete expanded review proof is21,332 bytes and is
not a comparable initial input or a performance estimate. Probe first rejected
container-absolute extraction paths; remapped only its disposable copy. An exact
key-equality assertion then failed because of the9 real additional links; fixed
the probe to assert complete prior-link preservation and kept every extra link.
These failed approaches are retained; no ledger/model retry. Same pinned worker,
Sol medium, original sources/clock/native addons, independently empty configuration,
all30 required artifacts and full financial/source/coverage/owner gate remain.
Freeze and execute the matched candidate; 3x still unachieved.

## Iteration 8 completed audit and iteration 9 plan

Frozen e6e117f, runtime/goal-speed-ec4f739606262eee: complete399.028s (6m39),
2.772x reference; not faster than375.621s best and still30.356s over3x threshold.
Full gate/manual source/owner/coverage pass: four invoices/four exact bank links,
six scopes/30 artifacts/7 originals/218 mechanical pages/20 actual previews.
Ambiguous fee unposted/client-owned, annual developer XSD internal, professional
review and unknown external history explicit; no authority acts. One pass/no
continuation/no pending reviews. Thread maxima2,700,124input/2,561,792cached/
138,332uncached/8,472output,743reasoning.58shell/20images/78tools/29modelcalls/
113RPCs. Shell union68.109s(sum76.489), outside313.247, first-command-to-final
381.356, gap5.120. Native state exposure worked: no redundant VAT validation batch.
Audit template used and retained exact sources/proof; no helper-code reading.

Startup repeated job+manifest already in compact prepare, several broad skill/
knowledge reads and inspect help. At24.421s guessed l10n_lu_pcn_code on
account.account causes native read failure; actual field metadata retrieved later.
Tax/page discovery follows native after187 continuation. First partner57.545,
invoice76.327, bank88.301, JEV matches105.433-109.460. Source audit template161.991;
initial audit208.100, artifact214.590-219.642, final source audit281.416.
Annual config144.282; configured settle145.030-176.201. Full result schema read
259.914 despite now exact public enum/blocker shapes. Audit decisions7,897 bytes
still duplicate source excerpt/native-field macros already retained by template,
and repeat each invoice assessment, treatment and comparison (235+118+143 bytes).
Final decisions7,838bytes at348.499; initial final preflight catches early guessed
account field, then receipts9,528bytes/help/explicit call-review costs~27s before
successful375.479. Untouched output path successfully reused after review; no
extra destination error or ledger replay. Redundant result-check375.970 is small.

Iteration9: initial inspect --prepare exposes a tiny native account-field contract
(actual basic and PCN-like names/types, bounded metadata not guesses), using one
successful native metadata call, avoiding both initial invalid read and late
review. No field-name substitution, query retry, classification or new privileged
boundary. Tighten the public/skill instruction to retain source text and verified
readbacks via the existing template and write only each distinct treatment/source
comparison judgment once; additional selected facts are for uncovered lines,
channels or genuine differences. Keep all native/source evidence and explicitly
requested owner/review judgments. Clarify trusted request/manifest already present
in prepare and exact result contracts sufficient for routine completion; full
sources/schema remain available for concrete gaps. Prefer saved native state,
scopes and evidence; settle unchanged work only when a real dependency changes.
This adds one native call instead of optimizing call count as a goal. Validate
bounded actual/missing/custom-native field metadata, public contracts and full
suite; freeze/rerun identical sources/clock/config/state/native/image/medium and
full artifacts/reviews. No native accounting or calculation change.

Iteration9 pre-run validation: complete ordinary regression suite passes
(runtime/goal-iteration-9-suite-final.log); focused inspect/audit/native receipt/
artifacts/CLI/public-contract/runtime suites pass. The new contract exposes actual
native metadata, explicit PCN-field absence, preserves custom names/types and
bounded continuation, and never invents aliases or performs calculations. Exact
--field projections skip metadata unless the contract itself is selected.
Initial projection test expected a facts-projection wrapper rather than the
existing exact native JSON-Pointer output; corrected only the test expectation.
That first full-suite failure is retained; clean rerun passes. Existing source/
readback/evidence/readiness and native-call review semantics remain unchanged.
Read-only probe on owned completed iteration8 disposable ledger: one native
metadata RPC,0.3544s,954JSONbytes, seven actual core account fields, no PCN field,
zero mutations. Do not treat this as a timed accounting speed result. Context,
schema, skill and whitespace checks pass; same Sol medium/pinned images/reference
native/source bytes/trusted clock/start config/30 artifacts/218 mechanical and20
visual pages remain required. Freeze and run matched iteration9 next.

## Iteration9 completed audit and iteration10 plan

Frozen4922aff, runtime/goal-speed-6d2601409d37f88c: complete383.850s(6m24),
2.881x reference, still15.178s over3x. Full native/evidence and manual source/
owner/coverage gate pass4/4/6/30/7/218/20. Fee unposted/client-owned with exact
alternatives, annual XSD internal, review/configuration/external history limits
explicit. One pass/no continuation/no pending call reviews. Native maxima
2,513,994input/2,374,528cached/139,466uncached/8,682output,896reasoning.
70shell/20images/90tools/26modelcalls/117RPCs. Native shell union68.437s(sum68.969),
outside296.937, first-command-to-final365.374, finalgap3.574. New account metadata
worked: no guessed native PCN field and no late final rejection/repair. One early
local page-limit200 error, then missing projection pointers (retained_evidence,
preparation_context instead of actual names), explicitly reviewed not-applicable
with native/source audit evidence. These remain retained; no mutation replay.
Template envelope guessed at first: jq.documents returns null rather than plan.
Full result summary and empty context queried via schema; first jq.$defs syntax
fails locally, then exact schema query returns1,442bytes. These contract-discovery
mistakes add model turns even though shell times are tiny.

Artifact check188.596-193.728, annual validation reports separately251.616 and
259.805; source audit decisions first236.430 then rewritten289.618 (final8,394
bytes) before source-audit290.071. Final decisions6,787bytes at357.593; result
composition358.075, repeated check361.800. Distinct facts.assessment now used per
document, retyped source/native macros removed; template retains complete native
proof and primary source lines. Remaining full audit rewrite is a larger decoding
cost than the tiny native API savings. Good workbench parts are retained.

Iteration10: document exact template envelope, always-present prepare output keys,
existing records1..100/default40/after pagination and exact result summary types/
strict empty odoo_context. These are public contract gaps, not new accounting
rules. Guide final audit composition once after actual generated-preview/native
validation review; if an early checkpoint is needed, commit it then use existing
explicit source-audit --previous deltas, never rewrite unchanged source decisions.
Keep unknown review unknown before actual review. Use result-compose's already
validated checksum receipt directly; repeat check only after changed file/evidence
or precise issue. Full schema remains available for genuinely novel payroll/
correction fields. Fix empty JSON Pointer root projection to include its requested
metadata contract, same as full prepare (a minor exact-selection invariant).
No new classifier/service/prompt pass, no reduced evidence/readbacks/artifacts or
review. Focused contracts/projection/runtime tests suffice for this small doc/
projection change; existing full suite is clean. Freeze and run identically matched
candidate. 3x remains unachieved; do not count partial/improper output as a saving.

Iteration10 pre-run validation: focused public contracts/projections/source audit/
artifact/receipt/runtime tests pass (runtime/goal-iteration-10-focused.log).
Empty-pointer projection includes exactly the full account metadata contract;
other exact field selections still avoid it. All help topics remain bounded,
canonical states and blocker/source/evidence contracts unchanged. Context/schema/
skill/whitespace validation passes. One root patch attempt failed atomically on
stale skill context; verified no implementation file changed, applied against
actual text. Existing full suite passed iteration9; no native accounting or core
execution mutation changed here, so no redundant full-suite rerun. Full source/
artifact/native/runtime gates remain required on new matched experiment. Same
reference source/clock/company/start/native addons/pinned worker/medium/required
artifacts and actual coverage. Freeze and run iteration10.

## Iteration10 completed audit and iteration11 plan

Frozen7760167, runtime/goal-speed-d3411ad3594ca6c5: completed396.448s(6m36),
2.790x reference, no new best/3x. Full native/evidence/manual source/owner/coverage
pass4/4/6/30/7/218/20. Client fee unposted, annual XSD internal, professional review/
external configuration/history separate; one pass/no continuation/no pending calls.
Maxima2,482,967input/2,346,240cached/136,727uncached/8,530output;1,347reasoning.
61shell/20images/81tools/27modelcalls. Native RPC count in verification.json.
Shell union68.249(sum71.114), outside309.595, first-command-to-final377.844,
finalgap6.503. No native invoice/matching/report result loss. Source audit once,
full summary schema not read; exact contract guidance worked there. Audit decisions
8,718bytes/final decisions7,242 still substantial. Local jq used artifacts hash
metadata as path list; delivered_artifacts is the actual list. No accounting RPC.
But early records request AGAIN guesses l10n_lu_pcn_code despite successful exact
metadata projection. It dispatches invalid search_read, then metadata recovery,
and final unresolved-call preflight adds24s (347.235→371.341) with receipt/help/
unsupported receipts--id detours before explicit corrected review. Instructions
alone are not a reliable guard against guessed fields. Preserve all failures.

Iteration11: make the existing generic bounded records inspector preflight its
requested field names with native fields_get, before search_read. Supported fields
execute unchanged query and native pagination. Unsupported field request returns
an explicit blocked/no-record-query projection with null records/count/continuation,
actual supported requested metadata and precise internal input blocker. No field
substitution, retries, classification or false empty/full result. Journal this
pre-dispatch blocker explicitly; native metadata RPC succeeded, original record
query was never called. This removes a genuine native failure/review without
hiding a failed RPC. Metadata failure or valid-field query failure remains native
failed/uncertain and requires explicit review. Generic call/apply authority and
all mutations stay unchanged. One native metadata call per records page is the
cost; no extra model pass. This generalizes across models/tenants, and specifically
addresses repeated measured contract failures rather than counting fewer calls.
Expose exact delivered_artifacts and receipt-review command shapes; preserve
immutable native bytes/uncertainty/source ownership. Validate unknown fields,
unchanged keyset domains, metadata/query failure evidence, private preflight
journal and actual owned-disposable probe. Then full suite/freeze/same matched
medium accounting case and complete financial/source/artifact/coverage gates.
Do not drop OCR or original/preview evidence to chase startup time; no measured
case for that quality tradeoff. Native time remains~68s; model/contract detours
and repeated writing remain primary. 3x unachieved.

Iteration11 pre-run validation: complete ordinary suite passes
(runtime/goal-iteration-11-suite-final.log), focused generic compact tools/private
receipts/help/projections/runtime suites pass. First suite had one existing compact
records-output fixture returning records for fields_get; fixed the mock to supply
real metadata and retain identical compact/pretty values/query arguments. Failed
attempt remains retained. Native valid queries preserve source domain, selected
fields, strict ID ordering, count/continuation and all actual values. Missing fields
return blocked/null/no-query, no implicit substitutions or empty/full result.
Tests prove metadata and dispatched-query transport errors remain failed/uncertain
with review required; only successful metadata pre-dispatch blocker is journaled
explicitly and not misreported as a failed record query. Generic call/apply and
mutation/recovery guards unchanged. Actual owned iteration10 disposable probe:
invalid requested PCN field blocked after fields_get in0.3169s; zero record queries
or mutations. Separate explicit valid source-code query0.0295s, metadata+query,
returns native513001; no automatic retry/substitution. Probe is not an accounting
speed win. Public topic/context/schema/skill/diff checks pass; public topics remain
bounded and no helper code navigation is needed. No OCR/source/visual/evidence
reduction, no deployments/other-worktree/client DB changes. Same reference byte
inputs/trusted clock/native addons/config/empty start/pinned images/Sol medium/
4+4+6+30/218+20 gate. Freeze/run iteration11.

## Iteration11 completed audit and iteration12 plan

Frozen d9bb29d, runtime/goal-speed-4afa6c1f7523ae6a: completed483.069s,
2.290x reference; full automated/native/source/owner/manual gates pass4/4/6/30/
7 originals/218 mechanical/20 actual previews. One thread/pass, no pending RPCs,
no mutation replay, fee unposted and propagated to Q2/first FY/next comparative;
annual developer XSD internal, external history/review separate. Native maxima
2,525,813input/2,400,256cached/125,557uncached/11,571output;52shell/20images/
72tools/28modelcalls/116RPC. Shell union67.076(sum67.831), outside394.326,
first-command-to-final461.402, finalgap4.442. Best remains375.621s;3x unachieved.
Record-field preflight avoids guessed native fields, but exact metadata selection
`inspect --field /native_account_field_contract` is absent without --prepare.
Native inspect succeeds then helper selection fails, recovery at32s, finalguard
435→457s requires audit delta/corrected review. This is a helper contract defect,
not an uncertain mutation or absent Odoo capability. Preserve failure evidence.
Startup rereads job/manifest alongside prepare, 26,694byte multi-topic help,
9,242 repeated topics and22,306 broad completion/export/archive references.
Invoice plan99s versus reference best~71s; bank127/matches149s; finalsettle
195.777→226.751; artifact237.644. Audit8,417bytes written323s; full completion
context/schema22,140bytes read330s; final7,845bytes decisions435s; late review
delta482/finaldecisions7,857. Shared professional blocker repeated six times,
client fee three times and annual XSD twice despite identical explicit judgments.
Fewer tools and lowest uncached input so far still did not prove elapsed savings.

Iteration12: make an explicitly selected account metadata projection work with
or without --prepare, including nested JSON Pointers. Selection-only request
should invoke the requested native fields metadata, not unrelated ledger/source
inspection. This is actual native metadata, no inferred mapping, cache or
classification. Native metadata failure remains failed/uncertain, not hidden.
Compact workbench skill to a short complete execution/recovery method plus
progressive public topics and retained detailed references. Avoid full-topic/broad
reference rereads unless a concrete question needs them; keep every original,
source selection, ambiguity, native readback, fixed-point, artifact, owner and
readiness invariant. Full guidance remains available, not removed.
Add optional explicit blocker_catalog to result-compose: each code/message is
written once, exact scopes select catalog names or inline blockers. No automatic
propagation/owner/readiness decision, no event graph, no new accountant. Expansion
must equal existing fully inline final result byte-for-byte; unknown names/invalid
shapes/duplicate scope blockers fail before output. Keep every precise client fact
request and internal/review exception. Probe saved completed decisions to measure
bytes/equality/zeroRPC, focused and full regressions, then freeze/run identically
matched medium case. Do not change native addons, images, sources, effort, required
artifacts or review coverage. Audit next run before changing anything else.

Iteration12 pre-run validation: full ordinary suite and focused inspect/artifact/
public-help/receipt regressions pass (runtime/goal-iteration-12-suite.log and
-focused.log). Explicit metadata-only selection requires only native fields_get,
no intake/ledger query or unrelated source reads; nested pointers supported,
actual failure still propagates. Public topics remain <8KB, context/schema/skill/
whitespace checks pass. Skill11,110→6,849bytes retains accounting/evidence/
recovery/owner/readiness/original/preview/all-artifact rules and targeted references.
Private saved-completed-case blocker probe runtime/goal-blocker-catalog-probe-
2367f8a700c24b1f:0.1707s for two complete compositions, zeroRPC, compact decisions
7,868→6,286bytes (1,582saved), complete final result bytes identical. Three explicit
blocker definitions; scope assignments unchanged. Tests cover mixed inline/names,
no auto-assignment, unknown/malformed/duplicate failure before output. No model
performance gain claimed from mechanical probe. Freeze/run identical reference
source/clock/company/native addons/empty disposable start/pinned images/Sol medium/
complete4+4+6+30/7+218+20 gates. No production/deployment/client/other-worktree edits.

## Iteration12 completed audit and iteration13 plan

Frozen726e547, runtime/goal-speed-2fabb7139de0224e: completed394.107s,2.806x
reference, not new best/3x. Full automated/native/manual source/owner gates pass
4invoices/4reconciliations/6drafts/30artifacts/7originals/218mechanical/20previews.
One continuous pass/thread, no pending native calls or mutation replay. Source
ambiguity remains client-owned/unposted, Q2/firstFY/nextcomparative propagated;
annual developerXSD internal; professional review/external history unknown, no
external acts. Native maxima2,089,863input/1,958,016cached/131,847uncached/
8,970output;33shell/20images/53tools/23modelcalls/111RPC. Lowest completed input
so far, but cached-input reduction is not uncached reduction or a 3x time win.
Shell union64.310(sum75.450), outside311.936, firstcommand→final376.246, gap3.7.
Invoices80.648–81.839, bank106.085–107.640, matches/firstsettle127.385–144.755,
annualconfig/finalsettle162.514–194.530, artifacts200.615–206.143. Startup still
rereadsjob/manifest10,724bytes and broadreferences22,306. Exact record metadata
preflight/selected inspection create no native failures. Shared blocker catalog
actually used with precise per-scope fee/comparative and internal/review distinctions.
Source audit~300.7s; resulthelp6,311bytes already read142s yet fullfilingguide7,412
read236.8 and fullschema14,728 read306.1. Finaldecision6,6KB356s has literal reply
newlines in JSON, zeroRPC parsefailure; prints6,638bytes and fixes whitespace before
success372.5s, ~16s contract-only detour. All failure evidence retained, no ledger
review needed because provenzeroRPC. Best still375.621; target368.672.

Iteration13: support explicit reply.body {$text:internal/FILE.txt} selection in
result-compose, exact bounded UTF8 private authored text without escaping/retyping.
No trimming/normalization/interpretation, hashes/complete final reply/schema checks
unchanged; path/symlink/traversal/size/invalidUTF8/empty text fail before output.
Keep ordinary inline string behavior. This generalizes correspondence across all
accounting work and avoids the observed JSON-newline failure without a model pass.
When emitting --decisions-output, return a compact decision contract with exact
status/state/check/summary/blocker/reference shapes and explicit validation boundary.
Scaffold owns unchanged native metadata/AgentResult assembly; Sol still decides
all assessments/scope assignments/checks/client questions/readiness. Fullschema
remains available for novel payroll/correction fields or actual validator issues.
Do not duplicate full6KB help or every artifact. No accounting-service/calculation/
classification change; no reduced supported completion/original/preview/evidence
coverage. Probe complete retained decisions with exact plain text reply, prove
identical complete final bytes; focused/full tests and public/skill/context/schema
checks. Freeze then run same matched inputs/config/clock/nativeaddons/emptyDB/
pinnedimages/Solmedium/required4+4+6+30/7+218+20; audit before further changes.

Iteration13 pre-run validation: full ordinary suite1,520passed(68.76s) and focused
artifact/help/receipt regressions pass; logs runtime/goal-iteration-13-suite.log
and-focused.log. Public/context/schema/skill links/diff checks pass, all topics
<8KB. Scaffold adds2,716byte complete routine decision contract only when explicit
decisions template requested; no auth/RPC or readiness inference. Reply exact-copy
tests preserve quotes/LF/CRLF/UTF8 and reject empty/oversize/invalidUTF8/non-private/
traversal/symlink/unknown handle keys before output. Inline strings unchanged.
Saved completed case probe runtime/goal-reply-text-probe-d506c6bb513947c5:
0.1713s two full compositions, zeroRPC, complete final bytes identical; no trimming
or normalization,857byte actual reply. Probe is not a model performance claim.
Freeze/run same reference sources/trustedclock/company/config/nativeaddons/empty
disposable start/pinnedimages/Solmedium/full4+4+6+30/7+218+20 quality gates.
Best375.621s;3x threshold368.672 remains unachieved. No production/client DBs,
deployments or other-worktree edits.

## Iteration13 completed audit and frozen replication plan

Frozen a9ec1b6, runtime/goal-speed-3e30b0cb609790ee: completed339.562s(5m40),
3.257x reference; first fully completed eligible run below368.672s threefold
threshold. Full automated/native/manual source/owner gates pass4/4/6/30/7/218/20,
precise fee unposted/Q2/firstFY/nextcomparative, annual developerXSD internal,
professional review/external history unknown, no authority acts or mutation replay.
One continuous pass/thread, no pending native calls or command errors. Native
maxima1,940,916input/1,808,000cached/132,916uncached/7,420output.49shell/20images/
69execution-image items/9FileChange items/22actualmodeltoolcalls/110RPC. FileChange
items were previously omitted from reported tool sum: inclusive completed tool
items here78. Historical column is execution/image tools, not all tool items;
actual model tool calls already separate. Correct telemetry definition rather than
claiming savings from missing file changes. Native maxima/accounting/wall unaffected.
Shell union63.978(sum78.300), outside256.231, firstcommand→final320.209, gap4.501.
Audit7,877bytes262.557→262.853, fullschema14,728bytes268.028, finaldecisions
5,984bytes315.215/compose315.377→315.708. Four explicit catalog blockers, per-scope
fee versus comparative distinctions retained. Reply has six actual line feeds,
zero literal backslash-n; initial Python repr looked ambiguous, exact byte count
confirms correct authored paragraphs. Native/readback/source/archive/artifact/
preview/owner audits retained in campaign; no posthoc accounting/result repair.

Plaintext reply option was not used; correct inline escaping avoided syntax failure.
Compact scaffold contract returned, but fullschema and broad references still read.
Do not infer a causal win for either new helper from this one timing. Remaining
measured opportunities: repeated startup request/manifest/broad instructions;
printing full source/native apply receipts despite --save; duplicate source facts/
readback prose; full readiness/schema navigation. Preserve actual source/visual/
accounting/evidence invariants and unknowns. Avoid extra Sol passes, reduced effort,
dropped OCR/previews or new classifier. A compact saved-receipt delta could reduce
context across domains, but exact output/readback recovery selection needs explicit
contract/test evidence before changing it. Don't implement all speculative changes.

Next execute frozen architecture replication, same byte inputs/trustedclock/company/
config/start/nativeaddons/pinnedimages/medium and complete output/quality gates.
This is variance validation, not an optimization claim or a new accountant. Keep
all slow/failed results; no cherry-picked typical guarantee from fastest sample.
Then audit replication, decide measured compact-output change or best safe endpoint.
The3x target is demonstrated once, not yet a general elapsed guarantee.

## Frozen iteration13 replication audit and iteration14 plan

Architecture unchanged a9ec1b6, journal-only frozen1616a16, campaign
runtime/goal-speed-4ad58c4536ae9487: completed397.549s(6m38),2.782x reference,
above3x target. Full automated/native/manual4/4/6/30/7/218/20 pass; all exact
source facts/archive/source-native links/partial graph/financial forms/artifacts/
owners/actualcoverage intact. One thread/one turn, no pending calls, no failed
commands or mutation replay. Maxima2,397,712input/2,272,768cached/124,944uncached/
8,734output;38shell/20images/10FileChanges/68inclusive toolitems/25modeltoolcalls/
121RPC. Shell union69.326(sum76.454), outside307.794, first→final377.120, gap4.954.
Audit273.279→273.573, initialcompose330.440→330.805, later reads/compose361s,
summary guessed eisledger.filing.version instead of actual ecdf.filing.version;
operator inspected scaffold actual model, corrected and recomposed371.847→372.166.
This is same-turn self-correction, not a failed native mutation or a runtime
continuation; all38command exits0 and one turn. Don't misclassify all late edits
as targeted repair. Plaintext option not used; fullschema reread remains.
Two frozen completed samples339.562/397.549s: best3.257x, arithmetic time mean
368.5555s (~3.001x) is barely below target and sample too small for reliable
wide-task elapsed guarantee. Preserve both, no cherry-picked typical claim.

Measurement correction: codex_usage now includes FileChange items in native/CLI
tool totals, separate file_change_calls; legacy cached native projections get
missing count exactly once. Focused7tests pass, native item dedup/maxima/privacy
unchanged. Reparse retained reference job-cli-recovery/rollout-observed.jsonl:
83shell/20images/0FileChanges/103toolitems/41modeltoolcalls. Historical67 model
call statement was wrong (67 native RPCs); corrected definition/source here.
Reference4,829,914input/4,637,824cached/192,090uncached/27,343output unchanged.

Iteration14: compact successful apply --save receipts rather than reprinting all
already verified source inputs and relational labels. Save full native bytes
unchanged first, include exact native keys/state/request/source hashes and actual
record IDs; keep every readback value not already compared against source-bound
expected fields, including new native calculation outputs. Collapse only fields
whose exact operation digest and verified native receipt prove comparisons passed.
Ambiguous/blocked outcomes remain explicit with full native reason/source evidence;
unknown shape/digest uses full-evidence fallback, never invented verification.
No accounting arithmetic/classification/retry, no hidden ledger uncertainty.
Provide inspect --saved FILE --field POINTER [--sha256 EXPECTED] for bounded exact
private JSON projection with file hash, zeroRPC; no forced full reread/code browse.
Invalid path/hash/field or oversize selection fails locally before RPC. This
generalizes native inputs/readbacks/IDs across all supported domains, no model
permission allowlist or second service. Public exact output/recovery contract,
source audit/result native-reference readers keep using unchanged full saved files.
Probe actual saved receipts for bytes and full-source/native equivalence; focus
comparison-proven projection/fallback/blocked/symlink/hash/unknown native outputs,
fullsuite/end-to-end freeze same matched configuration and fullquality gates.
Retain all slower attempts. Best339.562 is proven, repeatability remains variable.

Iteration14 pre-run validation: complete ordinary suite1,524passed(69.54s),
focused compact receipts/exact saved inspection/publiccontracts/nativeMAX telemetry
pass. Native request digest/key/model/check inventory must match before verified
inputs are collapsed. Uncompared native values (including payroll outputs) and
actual IDs remain; blocked receipts complete; unknown/differing shape/digest/
source hash uses full evidence fallback without inferred verification/retry.
Full saved files remain exactly unchanged; source/native reference readers use them.
Local exact private JSON inspection has SHA binding, stable-byte check, finite/
unique-key JSON, bounded input/selection, no RPC; paths/symlinks/missing/changed
hash/fields/oversize requests fail locally.
First focused regression exposed apply --save dispatching before existing destination
check. Added pre-dispatch destination guard (already present on JEV match helper);
repeat command now zeroRPC, inspect prior outcome rather than mutate/retry blindly.
Initial full suite had this one failure; retained log. Existing source-drift test
was shadowed by new destination guard; selects fresh output to independently prove
source-hash mismatch still blocks before RPC. All final tests pass.
Initial mechanical probe failed because worker text paths /run/job don't exist on
host; original evidence unchanged, host-only probe maps paths and independently
checks every source/text hash/line. Initial compared-field-list/repeated-source
format invoice4,579→3,808bytes but bank2,158→2,375 (217larger); retained report
runtime/goal-saved-receipt-probe-73a80cc57ca94237. Revised shared source_hashes and
request-digest verification policy: runtime/goal-saved-receipt-probe-00561975481e4ea6
0.00894s/zeroRPC, invoice4,579→2,575 andbank2,158→1,726, savedSHA/eachsourcebinding/
everyuncompared output identical. Don't infer model/time savings from byte probe.
Public topics<8KB, context/schema/skill/diff valid. Telemetry includes FileChange
without double-counting old projections; MAX semantics/privacy unchanged.
Freeze and run same matched reference/source/clock/company/config/nativeaddons/
emptydisposable/pinnedimages/Solmedium/full4+4+6+30/7+218+20 gates. No production/
deployment/realclient/other-worktree changes. Best339.562s, frozenreplica397.549s;
report variance, never count incomplete quality as faster.

## Iteration14 completed audit and validated endpoint

Frozen3cead8b, runtime/goal-speed-84b04bad6bf8eee4: completed362.234s(6m02),
3.053x completed1106.017s reference, below368.672s target. Full automated/native/
manual source/owner/completeness gates pass4posted invoices/4native reconciliations/
6scopes/30native artifacts/7original pages/218mechanical pages/20actual previews.
Source primary facts retained in bounded original excerpts, exact archive/source/
request hashes and complete native readbacks; every Source/native value checked.
Fee unposted/client facts exact, Q2/firstFY/nextcomparative partial, annualdeveloper
XSD internal, professional review/external history unknown. No external acts,
mutation replay or pending native reviews; single continuous Sol pass.
Maxima2,241,993input/2,111,232cached/130,761uncached/7,240output.23shell/20images/
0FileChanges/43inclusive completed toolitems/26actualmodeltoolcalls/114RPC.
Shell union69.799(sum70.899), outside275.461, firstcommand→final345.260, gap4.527.
Source-bound compact receipt_summaries actually used, no full_evidence_fallback.
Uncompared native outputs/actual IDs preserved, full files retained exactly and
source audit/native-reference expansion use those files. One metadata command
mixed namedfields and --match, argparse2: Use named fields or --match, not both.
Previous singleton diagnostics in same shell succeeded; separate CLI receipt
proves parserfailure0RPC, no blind accounting retry or spurious ledger review.
Source audit/operator decisions complete; final correspondence has real paragraphs,
precise invoice/service/VAT/amount questions and actual simulation/draft limits.
Output7,240 is best so far, but totalinput2.242M exceeds best13's1.941M: fewer
shell/tool items do not prove lower model context. Do not claim a causal elapsed
win for projection from one sample; byte/provenance invariants and end-to-end
quality are demonstrated.

Best complete accounting treatment sample remains13:339.562s(5m40),3.257x,
1,940,916input/132,916uncached/7,420output. Frozenreplica397.549s(6m38) retained.
Current compact architecture14 completes362.234s and meets3x; no claim of
universal/typical speed guarantee from this small representative case. Across
13/replica/14 range339.562–397.549s. All previous slower/failed approaches stay
recorded; timedout baseline and pre-work CLI failures are excluded from savings.
Latest code has complete high-level inspect/apply/settle/status, public CLI/skill,
exact source/private field selection, native candidates/metadata, proven JEV bank
mechanics, source-bound idempotency/readback/recovery, native fiscal/VAT fixed-point
settlement, complete artifact/coverage evidence and one Sol+atmosttargetedrepair.
No JEV event graph/scheduler/second classifier/accounting engine, no calculation
outside Odoo, no reduced supported work/artifacts/auditability.

Practical endpoint: architecture/invariants implemented and required matched
completed case demonstrates>3x with all gates. Further broad restrictions on
context/schema/knowledge reads or reduced reasoning/visual/source evidence have
no safe measured general-quality case. Existing progressive contracts are available;
operator still elects some broad rereads. Remaining model composition/deliberation
and variability are explicit, not disguised as native call latency. Do not keep
adding speculative DSL/prompts or brute-force fastest samples. Larger workload
variance/novel accounting coverage require a separate matched matrix before
claiming broader speed guarantees.

Metadata-only regeneration: acceptance/goal_benchmark_report.py writes
product/history/SOL_BENCHMARK_RESULTS.json from retained nativeMAX/CLI/verification/
manual receipts, including every completed matched iteration and frozenreplica,
corrected tool/file/model/RPC definitions and exact evidence paths. No financial
calculation/network/auth/source mutation. Final architecture ordinary regression
suite1,524passed; end-to-end native/source/artifact gate passed on current code.
All changes committed on worktree/goal with2b44ab1 ancestor. No deployment,
production/client database access/mutation, other-worktree edits or external acts.

### Broader workload iteration — 2026-10-02

The user authorized parallel isolated tests of the JEV campaign's actual recent
three workloads: GrandRoute (three emails), Cignite (four), and SaaS (three).
Campaign `runtime/goal-workloads-7f8f535f85877098` freezes reference ef15a9c and
candidate a464da3, identical original inputs/native starting state/configuration,
gpt-6.1-sol/medium and the same worker/native images. Three workload controllers
run concurrently; each tenant's emails and reference/candidate routes serialize.
No production deployment or client database was touched.

Cignite terminal observations: reference 725.925 seconds, 1,454,997 input,
1,231,488 cached, 223,509 uncached, 18,763 output; candidate 997.572 seconds,
1,788,212 input, 1,559,424 cached, 228,788 uncached, 22,950 output. Both retain the
four sources and correctly avoid unsupported entity/card postings. Candidate is
slower, and the earlier invoice/bank/report gain does not generalize here. Prior
reference audit paths were overwritten before the harness froze their originals;
this is a harness retention timing confound as well as mutable operator paths.
No full completed-quality speed claim is eligible. Read acceptance/source reviews
and `SOL_INTAKE_SPEED_AUDIT.md` before the next iteration.

Added strict source/native/readiness/reversal/reconciliation/blocked-draft gates,
explicit admitted-source and raw/body provenance, observer telemetry and immutable
stage evidence. Native counters observed while an old reference runtime is running
are lower bounds unless its terminal native metadata is retained; missing early
native/model-call counters remain unknown. Tokens use maxima per thread. Future
harness stages freeze evidence synchronously before the next email and read the
actual lu.annual.vat.declaration model/fields. Current frozen runs stay unchanged.
Observer/report/verifier/harness focused tests passed. GrandRoute and SaaS final
stages are still executing; their supported completion and speed remain unproven.

Next: remove the verified contradictory unconditional broad-reference/full-schema
instructions, then provide a compact operator-selected intake composition path
using the existing public Odoo boundary and source audit/result helpers. Preserve
Sol's classifications, source/page evidence, precise blocker ownership, native
readiness and failed-call guards. Empty projections are not proof of an empty
ledger. Existing ledger/drafts require settlement/fingerprint checks and supported
unaffected work; no automatic shortcut classifier or accounting calculations.

### Compact intake implementation — 2026-10-02

Audited the completed candidate's previous logs before this change. Cignite's
final blocked email separately loaded 20,311 bytes of helper discovery and the
14,728-byte full result schema. SaaS's final batch loaded 31,251 bytes of helper
discovery, the same schema, and repeated source audit/result composition. These
are measured context bytes, not exact attribution of provider/model latency.
Native command timelines are unavailable for the non-simulation routes; the
privacy guard retains full native traces only for trusted simulation cases.

Implemented a generic compact intake CLI/API in the existing tenant boundary.
One prepare call exposes bounded current sources and exact native emptiness
proofs, retained prior audit facts/questions and explicit truncation. Sol selects
whether supported work is ready; existing ledger/bank/report/uncertain operations
use the ordinary accounting workbench. Empty-state intake composes one explicit
judgment file through the existing source-audit and result helpers, preserving
all facts/pages/archives/owners/remaining questions. Revalidates company, current
source bytes, prior audit/archive hashes and failed-call receipts before handoff.
No native mutations, calculations, classifications, default passed checks or
external approval are introduced. Expected ineligibility is ordinary fallback,
not a failed classification attempt that demands another model pass.

Reconciled runtime and skill instructions: detailed completion/export references
and full schema are conditional on actual questions. The compact runtime prompt
and public contracts replace duplicated assembly instructions. Native accounting
work retains inspect/apply/settle/status and generic native access. Evidence paths
are private, job-specific and atomically published without overwrite.

Validation: 1,626 repository tests passed; subsequent harness body/source metadata
wiring was separately checked with the affected focused tests. Skill validation
passed. No benchmark gain is claimed yet. Next matched Cignite replay uses fresh
reference/candidate tenants, identical original inputs/configuration/images, and
synchronous stage evidence freezing before the next mail. Target remains one-third
of the completed reference elapsed with full supported/evidence equivalence, not
fewer calls. Preserve this failed broad-workload iteration and its quality caveats.

### Intake replay audit and predispatch validation — 2026-10-02

Frozen `dab17da` Cignite candidate completed four original emails in **947.730s**
with **2,023,655 input / 1,840,768 cached / 182,887 uncached / 18,785 output**
tokens, versus matched reference **955.877s** and **1,573,395 / 1,317,376 /
256,019 / 21,319**. These are distinct-stage thread maxima, not cumulative
snapshot sums. 100 versus 109 shell items did not produce meaningful elapsed
savings. Four repeated local context-schema failures created **199.524s** of
observed receipt recovery. Candidate incorrect fiscal archive dating and three
unexpanded source selectors prevent a completed-quality speed claim. The
reference's excluded nonmaterial logo remains in its hash-bound immutable inbox
with actual review, but lacks a canonical archive copy; that explicit semantic
materiality distinction must not become a fictional verified archive hash.

Next implementation moves complete local decision/schema/source/path checks
ahead of all native calls. Existing source selectors copy literal facts bound to
the declared document's path/hash and retain the original operator selection.
Malformed decisions dispatch zero RPCs; actual failed or uncertain native calls
retain their review/readback guard. The public prepared contract now supplies
canonical native-year/undated archive rules, exact empty authored context types,
and trusted transport availability without credentials or identity conclusions.
The isolated benchmark explicitly marks its absent research service unavailable
for both routes; an unset production endpoint remains unknown, not unavailable.

Applied Skill Creator progressive disclosure: the workbench entry is now 4,281
bytes rather than 8,643, with preserved conditional native-operation guidance
in `references/native-work.md`. No unsupported classifier or second accounting
service was introduced. Full contracts/knowledge/schema remain accessible for
concrete missing fields, legal treatment and native work. This change targets
repeated context and broad discovery, rather than optimizing a fixture's answers.

Validation: 64 focused intake tests plus the affected inspect/help/runtime/
completion tests pass; skill frontmatter validation and diff whitespace checks
pass. All tests use temporary/mock state. Next executable action: freeze this
milestone and replay matched Cignite from fresh independent disposable native
tenants, then audit every stage before deciding on further speed work.
The target remains a completed reference-relative 3× reduction; no such gain
has been established for the broader workloads.

### Broader-case final audit and reusable batch/history milestone — 2026-10-02

All three first matched routes finished. GrandRoute reference/candidate elapsed
**3,018.145 / 2,970.367s**, complete final thread maxima **14,131,762 /
12,264,754 input**, **13,498,624 / 11,538,048 cached**, **633,138 / 726,706
uncached**, **66,486 / 55,901 output**. Earlier trace-only reference totals were
stale; final report merges maxima for the same three thread IDs, not snapshots.
Candidate has 11 active posted invoices and 11 native invoice-bank graph edges;
15 reconciliation flags include four capital/payroll classifications and must
not be reported as 15 invoice matches. Incorrect EU/EC tags, vehicle-source
discrepancy treatment, missing annual VAT scope and supported omissions leave
both routes ineligible for a completed-quality speed comparison. Source/native
evidence and distinct internal/client/review owners are retained in the acceptance
report and private reviews.

The final candidate returned 317,963 bytes across 36 workbench commands versus
reference 69,795 across 19, including an initial62,733-byte projection and a late
77,646-byte full source reload. Nine separate matching commands and repeated full
receipt/schema loads are measured generic overhead; 11 atomic rollbacks expose
contract/native comparison problems. Those observations support batching already
chosen work and inspecting retained exact fields, not removing native verification
or using fixture-specific account/tax choices. JEV's EC fixture label is inconsistent
with actual native tags; it is explicitly rejected as a reusable classification.

Added `match-bank {matches:[...]}` within the existing CLI/native boundary. All
local selections/hashes validate before any RPC, each relationship uses unchanged
JEV structural guards and native atomic readbacks, and each completed outcome gets
a hash-bound checkpoint before the next dispatch. Later uncertain transport stops
immediately, with prior evidence retained and no retry. Unsupported shapes remain
internal helper gaps. Saved aggregate receipts support the ordinary source audit
without conversion; compact output omits full readbacks.

Extracted shared prior evidence into `workbench_history.prior_work`, used by intake
and ordinary prepared inspect. Bounded observations verify original, archive,
audit and authored-plan bytes and return exact facts/page-coverage pointers.
Current message/relevance/treatment remain fresh Sol judgments. Five GrandRoute
source pages recur, but prior audits lack hashes of actual viewed source images:
**no source image is omitted or automatically marked reviewed**. Unknown legacy
audits, truncation and verification failures stay explicit.

Validation: **1,681 repository tests passed**. Native batch regression on a newly
initialized goal-owned disposable ledger verified **4 posted invoices, 4 actual
invoice-bank reconciliation graphs, 6 drafts, 23 artifacts**, unchanged settlement
fingerprints/versions, source-bound recovery without replay, and atomic rollback
on a deliberately wrong readback. A first initialization attempt hit a server-ready
connection reset at the first read-only query. Before continuing, native readback
proved **0 moves, 0 bank rows and 0 accounting operations**; the same untouched
disposable state was then tested successfully. Exact logs/receipts remain in
`runtime/goal-native-b0927107b327f2f9`. This is transport/lifecycle validation,
not a Sol elapsed/token benchmark. No production/test application deployment.

Preflight Cignite replay now completed **751.796s** candidate versus **927.383s**
reference; input **1,038,970 / 1,532,293**, cached **869,760 / 1,303,808**,
uncached **169,210 / 228,485**, output **15,038 / 19,396**. Full independent
source/quality review is pending, with reference archive/layout caveats preserved.
Raw elapsed reduction is below the requested 3× target. The completed independent
candidate review passed source, ambiguity, ownership and no-ledger semantics;
reference legacy audit-layout/archive/FY caveats remain. No completed-quality
comparative speed gain is certified here.

### Iteration 4: prepare inputs before Sol starts; preserve native annual VAT

Audited every campaign-3 stage before implementation. Remaining candidate context
included three whole prior audits (65,446 bytes), one whole bundle (14,081), four
prepare responses (53,377), two audit-help responses (12,888), one inspect-help
response (4,894), and four manifest reads. Four context queries repeated a
wrapper-verified native context. These are observed byte/call costs, not a causal
allocation of elapsed seconds. No repeated source image is omitted: existing
audit evidence still does not establish the bytes actually viewed previously.

The existing tenant-bound workbench now prepares facts/contracts before the solo
operator starts, records its six native read-only calls, and supplies current
manifest/page hashes/paths, editable null judgments and prior operator-selected
questions inline. Sol still chooses relevance, classification, supported work,
exceptions and correspondence. Reuse the verified company context; query only
missing/changed/contradictory details. Full public preparation is atomically
retained with SHA-256. Initial delivery is bounded to 32KiB: every omission has an
exact retained JSON pointer; an irreducible overflow uses ordinary inspection,
never an automatic empty-work classification. Failed native reads preserve
uncertain receipts; pre-existing preparations are retained without overwrite.
Fallback work remains the ordinary provider-neutral runtime/Odoo boundary.

Automatic settlement additionally ensures the actual native annual VAT model by
affected posted calendar year and installed monthly/quarterly/annual-only regime.
It explicitly uses ledger mode, invokes native action_prepare once, retains
supported partial calculations and exact gaps, fingerprints native periodic
versions/configuration, and reuses unchanged blocked outcomes. Manual,
authoritative or duplicate scopes remain guarded. Partial immutable XML/snapshot
artifacts survive a native PDF gap. This closes an omitted report scope observed
in GrandRoute; it does not claim all annual capabilities are complete. Native
annual text/expense/reconciliation sections still have a documented generic
artifact-inspection gap, and source classifications remain Sol work.

Disposable native validation: runtime/goal-native-7d56d5735d71773c. Four posted
invoices, four actual source-bound invoice-bank reconciliation graphs, eight
drafts, 23 artifacts; the two annual VAT drafts retain native partial snapshots
and mapping exceptions, without invented versions. Unchanged settlement is a
fixed point including blocked drafts. A changed December 2025 source dirties
only its quarterly VAT, financial year and calendar-year annual VAT; 2026 annual
VAT stays unchanged. Simulated lost-response recovery verifies native receipt
and readback without replay, immutable receipts and atomic bad-readback rollback.
An initial driver mistake used an unsupported readiness keyword and failed before
any RPC; after correcting the call contract, native readback proved the fresh
database had zero moves/bank rows before the successful run. Initial suite failures
were prompt test wording/boundaries and a minimal job fixture missing its ID;
corrected without relaxing native accounting checks. This is integration evidence,
not an accounting-model speed benchmark.

Validation finished: all **1,731 repository tests passed**, focused prepared-input
and annual tests passed, skill metadata validation and diff whitespace checks
passed. No production or HTTP-test image/application deployment was performed.

Next experiment: freeze this coherent milestone, replay original Cignite/SaaS/
GrandRoute sources in independent fresh matched native states, observe thread-max
input/cache/output counters from startup, and audit supported outcomes before
interpreting time differences. All prior campaigns remain immutable evidence.

Started campaign `runtime/goal-workloads-3a51ac89b20e9418`: candidate `03d97be`,
reference `ef15a9c`, same worker image/model/medium effort, all three cases parallel
with one active job per isolated tenant; reference then candidate within a case.
Native addons are frozen from the same candidate source for both routes. Observer
started before any stage completed. The read-only measurement report now counts
actual annual VAT drafts separately; an unavailable model/snapshot is unknown,
never zero. No speed or correctness eligibility is inferred while work is active.

Read-only audit tooling additionally projects native annual VAT calendar scope,
actual preparation/version fields and source-bound exception codes. A blocked
partial calculation must have a parseable native snapshot for that exact year
and matching explicit result blockers; missing registration, omitted native
exceptions, wrong-year snapshots or claimed readiness remain failures. Missing
native model observations remain unknown. These checks never certify accounting
content from record counts or manufacture a filing version. Existing accounting
workers and frozen inputs are unchanged. Focused audit/report tests: 59 passed.

### Iteration 5: remove native discovery and representation retry loops

Latest eager campaign observations, before GrandRoute's final candidate stage:
Cignite reference/candidate 910.599s / 813.191s; thread-max input
1,365,000 / 1,340,348, cached 1,085,824 / 1,133,952, uncached
279,176 / 206,396, output 19,912 / 16,865. This candidate is slower than the
previous 751.796s candidate. Its 66 shell calls include four policy reads
(50,348 bytes), six skill reads (29,278), eleven help reads (53,801), ten
composition attempts, and six local schema rejections before any RPC. The
contract did not state that checks and scope_assessment must be objects;
corrections prompted more discovery instead of accounting work. Public contracts
now state exact audit types, while judgments remain null until Sol authors them.

SaaS reference/candidate 1,262.890s / 1,197.322s; thread-max input
3,292,135 / 4,125,175, cached 3,031,296 / 3,904,256, uncached
260,839 / 220,919, output 25,503 / 24,574. Preliminary readback shows unequal
supported outcomes: reference one bank movement and one invoice draft; candidate
five Stripe journals, a payout GL journal and three invoice drafts, but no bank
statement movement or native partial reconciliation. A balanced clearing account
does not establish reconciliation. Neither is certified complete. GrandRoute
reference finished 2,941.691s; candidate early stages 171.503s and 209.648s
deferred all ledger work over an entity conflict in the quoted correspondence.
That time is not a completed-work saving. Exact frozen source/native/evidence
reviews remain under runtime/goal-workloads-3a51ac89b20e9418.

Prior GrandRoute navigation took 28 account/tax RPCs but only 2.767s of recorded
native latency; SaaS took 15 in 2.499s. The target is model discovery/context,
not network latency. Reused JEV invariants are invoice-level direction/company
history votes and signed native tax/report ancestry. Operator-selected
candidate_context returns actual accounts, tax repartitions/tags, fiscal
positions, native report paths and precise missing/truncated metadata through
the existing inspect boundary. It never classifies, decodes a tax ID into a
treatment, calculates or grants authority. Conflicting historical fixture tax
labels were rejected as a semantic source. One native sign prefix is removed
for formula matching; further literal signs and unknown tag names are preserved.

Readback no longer rejects Monetary fields solely for binary representation tails
such as source 435.9 versus native 435.90000000000003. The field selects its
actual native currency; Odoo currency.round, Monetary.convert_to_column and
currency.compare_amounts own precision and comparison, with all inputs/results
retained. Higher-precision source amounts, a 0.05-quantum conflict, nonfinite or
boolean inputs and real source/native differences still block. Float price_unit
and non-Monetary fields keep their existing exact checks. A failed atomic batch
retains comparison observations explicitly marked as not persisted record claims.
No subtraction, rate, quantization or independent accounting calculation is added.

Validation: 1,811 repository tests passed before the final literal-tag guard;
73 focused candidate/Monetary tests then passed including that guard. Fresh
native runtime/goal-native-8f3685e871ff36bd verified selected candidate metadata,
four posted invoices, four actual invoice-bank graphs, eight drafts and 23
artifacts, unchanged settlement fixed point, binary-tail native comparison,
precise mismatch rollback and no replay of rejected idempotency keys. This is
integration validation, not a Sol speed benchmark. All benchmark worker sources
remain frozen from 03d97be. No deployment or real client database change.

### Iteration 6 plan: direct operator inputs and measured reasoning effort

Audit each completed campaign-4 stage before changing the next worker. Private
read-only reviews runtime/goal-latest-saas-audit.json and
runtime/goal-latest-grandroute-early-audit.json verify frozen/raw/body/original/
archive hashes, native graph evidence and exact supported omissions. GrandRoute
stage 1 promotes quoted historical company text to active tenant history, then
globally suppresses BMW/bank work even though its own source assessments establish
GrandRoute. Preserve the conflict and company-isolation rule; require Sol to
distinguish source assertions from actual tenant/history and assess affected work.
SaaS final candidate's five posted Stripe receipt/fee suspense journals and GL
payout do not replace the supplied bank-statement import or native reconciliation.
Both cases retain genuine source, native calculation and filing blockers. Counts
or fewer commands cannot turn these omissions into a completed speed comparison.

Implement a thin JSON-stdin adapter over existing public CLI commands: persist
explicit finite unique-key bounded operator input in a new private immutable file,
then dispatch the unchanged inspect/apply/intake/bank/audit/result implementations.
This removes an extra plan-writing tool round trip while retaining complete plans,
local validation, source bindings, idempotency, native receipts and recovery. No
extra privileged service, classifier or retry. Missing/oversized exact field
selection should disclose bounded actual child pointers/container sizes without
values, so one failed pointer does not trigger a whole-source read.

Reuse whole trusted instructions: the workspace AGENTS.md remains intact and
Codex loads it at startup with an explicit 64KiB document budget; supply the whole
8KiB-bounded skill in the initial task. Retain hashes and exact guidance in the job.
Missing/oversized guidance falls back to ordinary file reads, not an abbreviated
policy. This targets observed repeated policy/skill reads, not source-page review.
The [official AGENTS.md guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
documents startup instruction loading. Detailed references stay demand-driven.

The runtime already supports trusted simulation-only gpt-6.1-sol low/medium
comparison settings. Add explicit recorded route effort/source options to the
disposable harness; keep production default medium. The
[official reasoning guide](https://developers.openai.com/api/docs/guides/reasoning)
supports testing lower effort for latency/token reduction, not assuming equal
quality. Freeze a new candidate and compare against local 70216b0 at medium using
identical original sources, clock, fresh starting state and shared native addons.
Candidate low is a disclosed combined strategy experiment; attribution to any
single change requires a later same-source medium/low comparison. Run all three
cases in parallel, sequential mails per tenant, observer from startup. Accept no
speed ratio until supported outcomes, source treatments, reconciliations,
native drafts/artifacts, exceptions and evidence pass independently on both routes.

Campaign 4 is now execution-finished, audit required. GrandRoute candidate total
1,923.578s versus reference 2,941.691s; thread-max input 8,952,325 / 13,454,318,
cached 8,336,000 / 13,024,896, uncached 616,325 / 429,422, output
43,093 / 62,719. Lower total input/time came with higher uncached input and
unequal treatment, so there is no certified completed speed ratio. Early supported
work was deferred until the last email. Initial final audit finds supported gross
property acquisition now posted, but EU-service native tax/report choices and a
posted Peugeot source/native discrepancy still require exact semantic review.
The source states ordinary Jan–Dec years and March incorporation: first-period
compliance remains an explicit review rather than a conclusion from counts.

Implemented the seven-route direct JSON input adapter and bounded pointer
diagnostics, whole trusted skill delivery/policy reuse and explicit test route
profiles. Full suite: **1,881 tests passed in 74.24s**. Four subsequently added
text-only stdin cases also passed within **109 focused/adjacent tests**; current
collection has 1,885 cases. Additional guidance/runtime/profile checks passed.
Skill metadata validation and whitespace checks passed. This is local regression
evidence, not a new accounting-model speed result.

Before the next replay, stopped only the twenty native Odoo/PostgreSQL containers
for ten older goal-owned terminal benchmark routes whose after-snapshots and frozen
evidence are durable. Their databases/containers/volumes and files remain intact;
no data removed. Ownership, terminal/no-active-worker checks and exact reversible
stop receipts are in runtime/goal-archived-stop-plan.json and
runtime/goal-archived-stop-receipts.json. Current campaign audit databases remain
running. Host available memory rose from about 6.2GB to 8.6GB; absolute cross-
campaign times therefore carry a resource-condition caveat. The next reference
and candidate share this condition and identical limits/images/native addons.
No other worktree/container or production/test deployment was modified.

Final campaign-4 semantic audits are now retained for all three workloads.
Cignite supports empty-ledger intake, verified four original pages and literal
facts/identifiers, correct EuroDNS acknowledgment and no duplicate requests.
Reference source evidence exists despite generic legacy-layout parser errors;
its unresolved PromoVie invoices' 2026 target archive scope is a real policy
caveat. Candidate undated archives pass. SaaS unequal bank/Stripe preparation
remains a completion gap, not a faster equivalent run. GrandRoute actual partial
readback confirms twelve invoice-bank graphs plus one salary graph, four bank
movements still open. Gross property purchase is now supported and posted into
a temporary acquisition account with an actual bank partial; allocation remains
open. Peugeot source VAT 522.86 versus native 523.08 was posted despite a retained
question: this is a known treatment/amount conflict, not a binary-float tail.

Read-only actual GrandRoute tenant tax/repartition/tag/report/XML-ID evidence
in runtime/goal-grandroute-native-tax-context.json independently proves the EU
Belgian/German service invoices use an outside-Community reporting category.
The native signed tags lead through tax_tags expressions and guarded report
ancestry to explicitly named outside-Community boxes. This conclusion does not
come from a numeric tax ID, rate or remembered abbreviation. It affects Q2 and
annual VAT; the new bounded candidate_context is intended to expose precisely
these native meanings without raw navigation. First-period eligibility remains
unresolved native/source review; no January-versus-March conclusion is inferred
solely from incorporation or ordinary annual dates. No report version/artifact
was generated; precise blocked native partials/gaps remain recorded.

Started campaign runtime/goal-workloads-286130d89ee387b5 with reference
70216b0f597d14d74ac6faa5149880ebf12b573d (medium) and candidate
b6024ab8c19588a48d613df12752cff168ca53f8 (low), both gpt-6.1-sol. Native addons
are frozen from the same candidate source; worker image remains identical.
Original Cignite/SaaS/GrandRoute inputs and required outcomes are unchanged,
fresh independent native starting states must match, three cases run parallel,
one active job per tenant and sequential mails/routes. Observer started twenty-one
seconds after campaign creation, before any worker completed. Trace sources and
operator inputs remain immutable private evidence. Combined candidate changes
are explicitly recorded; no causal attribution or quality/speed claim while active.

### Precise trace timing and first direct-input results — 2026-10-02

Added a read-only native-trace timing observer. Match actual parent tool-call and
tool-output timestamps, merge overlapping intervals, and measure native context
compaction separately. Missing, unpaired, reversed, outside-window or multiple
task windows remain unknown; never turn idle time or cumulative usage snapshots
into model time/tokens. Five focused regression tests pass. The observer emits
metadata only, no command arguments, source text, tool output or credentials.

Campaign-4 GrandRoute final candidate task wall was 1,512.421s within its
1,542.427s processing stage. Parent tool round trips occupied 72.694s; one context
compaction occupied **222.379s**. Their union was 295.073s; the remaining 1,217.348s
is unattributed generation/queuing/serialization/input handling, not measured
reasoning time. The largest observed request had 247,279 input tokens. Native
maxima record 34,739 output tokens including 6,336 reasoning tokens, complementing
the larger canonical CLI/native thread maxima rather than replacing them. Native
trace confirms startup AGENTS.md delivery before a later duplicate policy read.
Private exact timings: runtime/goal-grandroute-final-timing.json. Current GrandRoute
reference second task has 57.710s tool time out of 1,041.522s and no compaction:
tool execution alone cannot explain its elapsed time. These observations prioritize
less repeated context and less repeated authored JSON, not just fewer Odoo calls.

Current campaign Cignite is terminal and independently audited on both routes.
Identical fresh native states, originals/raw/body/page evidence and final frozen
hashes pass. Both complete supported onboarding work; neither is a completed
bookkeeping/filing case. Reference medium **591.853s** versus candidate low
**442.866s**: **25.17% elapsed reduction, 1.336x**, not the required threefold result.
Thread-max input 1,036,290 -> 610,190; cached 885,120 -> 494,336;
uncached 151,170 -> 115,854; output 13,142 -> 9,866. Shell calls 49 -> 24,
parent model tool calls 26 -> 17, individual tool items 53 -> 26; native RPCs
remain 48 on both. Two reference and one candidate local failures made zero RPCs;
no classification restart or pending mutation. Correct literal EuroDNS VAT and
received-document acknowledgment, uncertain Visa/foreign-entity ownership and
client questions retained. Both current foreign PromoVie archives are undated;
the earlier reference archive-year caveat does not carry into this comparison.
Shared minor correspondence/OCR-description limits remain disclosed in
runtime/goal-direct-cignite-audit.json. Eligible comparison scope is onboarding
only; it measures the combined stdin/guidance/effort strategy, not isolated causes.

SaaS is also terminal: reference **793.685s**, candidate **434.651s**. Route thread
maxima input 1,970,468 -> 837,961; cached 1,779,968 -> 674,176; uncached
190,500 -> 163,785; output 18,065 -> 9,277; shells 54 -> 20. Final-stage counters
alone would undercount both routes. Fresh states and all frozen/source hashes pass.
However, reference performs source-bound provisional company-name configuration
and readback while candidate does not; the candidate also omits the reference
Stripe fee-nature/VAT evidence question and does not carry the subscription-terms
review. Actual versus redacted/example source applicability is genuinely unresolved
with trusted simulation disabled. Both have zero financial ledger/bank/report
records; that does not establish completion of every supported safe input/draft.
Retain runtime/goal-direct-saas-audit.json, mark speed eligibility **false**,
and do not present the shorter route as an equivalent completed accounting run.

GrandRoute is still active. Current workers remain frozen; these observer and
journal changes do not modify their source, instructions, ledger or artifacts.
Next: finish its independent treatment/graph/report audit, quantify repeated
operator JSON and source/context reads in the latest logs, then choose the next
general improvement. Prepare original-source eight-mail consulting/international/
payroll fixture admission before extending to the remaining four yearly journeys.

### Next measured change: concrete intake command, exact selectors and concise judgments

Audit of all seven terminal direct-input candidate plans found **zero exact
repeated string values of at least 40 UTF-8 bytes within a plan**. Rejected the
proposed generic shared-literal/judgment catalog: there is no measured literal
deduplication saving, and adding another envelope/selector would impose discovery
and repair costs. Do not repeat this approach without new measured evidence.

Current Cignite final authored plan is 35,152 bytes: checks 5,749; no-supported-work
reason 1,815 plus scope 2,631; reply 5,033 plus questions 3,416. Current helper
already inserts the explicit no-supported-work reason into retained scope and
native proof into checks. Public help returned 21,079 bytes, and there was a local
`$source_excerpt` last-versus-count format repair with zero RPC. SaaS returned
69,749 tool bytes, including 18,982 bytes of full skill/native-work navigation;
its completion caveats remain binding. These are byte observations, not tokenizer
estimates or model-time attribution. Private performance audit is retained by the
engineering auditor separately from benchmark source/operator artifacts.
The scripted completed-command count corrected the preliminary SaaS manual sum
of 79,749. Exact repeated reply/question fragments of at least 40 bytes total
only 663 bytes across 67,303 final-plan bytes, also too small to justify a catalog.

Prepared intake now returns an exact job-private `compose_stdin.argv`, including
the actual saved bundle and new immutable input/result paths. It supplies the
existing `$source_excerpt` text/first/count grammar directly and favors concise
explicit source judgments and native-proof references. Keep all material facts,
identifiers, conflicts, questions, owner exceptions and actual coverage. No
accounting schema, disposition, calculation, validation, mutation or retry policy
changes; Sol still explicitly decides whether any supported work is ready.
Whole trusted skill remains supplied and gives the concrete command preference.

The returned command was executed end-to-end with temporary offline source/native
state: exact original stdin bytes/hash retained, literal excerpt and exceptions
unchanged, full source audit and valid result handoff, twelve read-only calls for
preparation plus one composition. **124 focused/adjacent tests** (123 before the
new command-execution case plus that case) pass; skill metadata and whitespace
checks pass. Current benchmark workers use their frozen earlier revisions and
remain untouched. This change has no measured model speed result yet.

Implemented and reviewed original-source full-year admission for all seven
eight-mail journeys, plus shared disposable harness dispatch and truthful
missing historical transport/date handling. All **761 unique original files**
and seven manifest/authoring-lineage hashes were verified read-only; private
lineage/evaluator data stay outside the operator. Loader reads only the source
manifest and original files, never source builders/renderers, authoring state
or private expected answers. New-route technical eCDF allocator uses explicit
native `local_test` configuration/readback, not external allocator fallback;
no actual source company facts or accounting configuration is fabricated.
Full local suite **1,928 tests passed**, with new temporary-source loader/harness
and concrete-command end-to-end checks. Private full-suite log:
runtime/goal-full-year-admission-full-tests.log. No full-year model benchmark
launched yet. See SOL_PARALLEL_WORKLOAD_PLAN.md for admission and next matrix.

Current GrandRoute reference is terminal: **2,713.867s**, canonical input
14,150,772/cache 13,444,352/uncached 706,420/output 61,432. Candidate is active
after first-mail intake at 78.611s; no full-route result or speed eligibility yet.
Native reference now uses the installed EU-service tax/report choice and records
the internal Peugeot memo/native VAT conflict under professional review; its
exact treatment semantics are being independently reviewed rather than assuming
every source-derived calculation is a native input. Reports/artifacts, supported
completion and actual bank edges still require whole-case review.

Independent scoped current-reference audit is now complete, with twenty targeted
frozen hashes and actual source pages reviewed. Correct the earlier overly broad
Peugeot quality label: source page16 explicitly says VAT is not separately charged
and labels 522.86 as an internal calculation memo. Current native invoice preserves
the actual source gross17800, purchase14200, printed margin3600, date/ref/VIN;
523.08 is Odoo’s calculated result, not a changed factual invoice charge. A prior
comparison rejection rolled back before the explicit revised source-backed plan.
The unresolved discrepancy remains professional review in audit, Q2/annual blockers
and reply, with no filing/version. This is acceptable supported internal preparation
with review; a different calculated memo alone does not prove a mutation failure.
Do not overwrite or independently recompute the source/internal figure.

Current tenant EU-service provenance independently confirms actual tax43
repartitions227/228/229, source invoices and native ledger tags/expression ancestry
for intra-Community services and overhead reverse-charge deduction. Real partial
edges7/8/12 connect invoices27/28/34 to banks9/11/19. Numeric IDs alone were not the
proof. Mixed annual turnover002/003 and deduction077/081/085 mapping remain genuine
internal gaps. The retained official2025 form is verified; independently retained
2026 continuity evidence remains a limit. Private detailed evidence:
runtime/goal-direct-grandroute-treatment-audit.json. This scoped review does not
certify the whole reference/candidate case or a broader speed result.

Next executable replay after the current GrandRoute candidate and whole-case audit:
freeze current goal HEAD and launch the original consulting/international/payroll
eight-mail matrix with `acceptance/goal_parallel_workloads.py --run`, the recorded
worker image, reference `70216b0`, reference/candidate effort `medium`, and three
workers. Keep medium on this matrix to evaluate the API/guidance/context changes
without assuming Cignite’s successful low setting generalizes to SaaS or payroll.
Start the read-only observer before any stage completes. Do not add another model
campaign while GrandRoute is active, so new background work does not confound this
existing matched comparison. Source/ledger/artifact/owner gates still precede any
completed performance claim; unsupported capabilities remain precise internal gaps.

### Native contract and exact inspection iteration (2026-10-02)

Before changing the next candidate, audited the current completed GrandRoute
first/second stages against their frozen reference evidence: 182 hashes verified,
same two BMW postings/reconciliation graphs and twenty bank imports, but company
inputs, exception ownership and report preparation differ. No completed speed
eligibility. Second-stage candidate 916.181s versus reference 1056.611s; candidate
101 shell commands and 297,573 returned text bytes versus 114/326,798. Parent tool
wall unions are approximately 56/57 seconds; neither stage compacted. The residual
is unallocated model/network/runtime time, not a measured reasoning duration.
Exact retained audit: runtime/goal-direct-grandroute-candidate-early-audit.json.

Plan: explicit native candidate queries must return native candidates without
silently reattaching already prepared source manifests/excerpts. Add exact local
JSON-pointer selection to public helper contracts, and provide a <=4KiB prepared
native-work contract with actual job-private command paths, safe unfilled recipe
shape and source/hash pointers. Apply to ordinary/native work as well as eligible
intake preparation. No extra native call, classifier, accounting defaults or
calculation; source evidence, exact full help and generic native fallback remain
available. Verify source isolation, zero-RPC help, unchanged readback/receipt
paths and fallback/recovery with temporary tests before freezing the next matrix.
Current frozen benchmark workers remain unchanged. Reject a new literal judgment
catalog: seven intake plans have no repeated whole literals >=40 bytes and only
663 bytes of repeated reply/question fragments; another envelope would add cost.

Implemented this iteration: explicit `candidate_context` inspection no longer
reads/appends source manifests/catalog excerpts. Ordinary current-work inspection
still includes them. Public help has repeatable exact `--field` selection, bounded
missing-child diagnostics and an explicit 8KiB selected-output limit; full single
topic help is unchanged. Both empty-ledger and ordinary/native preparation now
retain/deliver a <=4KiB `native_work` contract using actual immutable job-private
paths, current manifest hash, non-dispatchable unfilled recipe placeholders and
exact public input-schema pointers. No accounting judgment, extra RPC, prefetched
catalog or privilege was added. Skill guidance prefers these selections and
already saved receipt fields. The command contract also covers generic payroll
and report inputs; unsupported recipe signatures keep the ordinary native path.

Validation: **1,959 full-suite tests passed**, followed by the new concrete native
recipe command end-to-end test in the **59-test focused run**. Current collection
is **1,960 tests in 106 files**. New checks cover ordinary fallback without extra
native dispatch, source isolation for candidate queries, exact zero-RPC public
help, native recipe compilation/readbacks, actual prepared command execution,
source/hash retention and no overwrite/replay of existing receipts. Skill metadata
and whitespace checks pass. Private full-suite log:
runtime/goal-native-contract-full-tests.log. Current frozen workers are unchanged;
there is **no new model timing result** for this iteration yet. Preserve the
medium/medium next-matrix plan; lower effort did not establish broad equivalence.

Follow-up before the next freeze: avoid attaching the full native-work contract
to every empty-ledger intake context. Its full immutable contract remains in the
prepared public projection; delivery gives a <700-byte hash-bound exact local
`inspect_argv`. Sol reads it only when supported native work is selected. Ordinary
nonempty native work still receives the contract inline. Empty state remains a
read-only fact, not an accounting classification or no-work decision. New exact
selection executes end-to-end without preparation/authentication/RPC. **1,961
full-suite tests passed** in 73.44s; private log:
runtime/goal-native-contract-lazy-full-tests.log. No model speed claim yet.

Current original-trio campaign is now terminal, all six routes completed their
model execution. GrandRoute reference **2713.867s** versus candidate **2455.022s**,
canonical thread-max input **14,150,772 / 12,684,632**, cached **13,444,352 /
12,005,888**, uncached **706,420 / 678,744**, output **61,432 / 61,728**. Final
candidate has **11 posted + 2 draft invoices**, versus 13 posted reference, with
20 bank imports each. Do not count this as an eligible completed-accounting
speedup: source treatment, company inputs, report scope and reconciliation
verification still require final semantic audit. Candidate final stage has 156
shell calls versus reference53; fewer input tokens/low effort did not establish
efficient supported completion. Exact canonical measurements remain in the
campaign measurement-summary.json and private final-report.jsonl.

Independent repeated-source audit:
runtime/goal-source-review-reuse-audit.json. GrandRoute repeats five original
pages/1,304,401 rendered bytes; each of consulting/international/payroll repeats
only one original page. Matching original/view hashes and prior reviewed-pages
claims do not provide direct audit-selected reviewed-view/image-delivery lineage;
do not automatically omit visual review. Stronger immediate target already fixed
above: two candidate native panels repeat the same13,050-byte source registry
(26,100 bytes total). Native purchase fiscal-map panel has127 rows/15,968 compact
bytes; only two rows structurally touch its selected returned tax, which alone
does not prove fiscal applicability. A later bounded operator-selected mapping
projection must retain exact complete evidence, native signed report ancestry and
unknowns. No source-specific shortcut or guessed treatment is justified.

Whole current GrandRoute reference semantic audit is now retained in
runtime/goal-direct-grandroute-reference-final-audit.json:271 frozen file hashes,
20 unique originals and55 source/native receipt references verified (aggregate
bank-envelope copies canonically deduplicated). Thirteen posted source invoices
have actual invoice-bank partial edges; three loan movements remain open. The
private purchase’s absent external invoice reference is legitimate source absence;
the source-backed future December ACD journal remains unposted. Preserve two
verification gaps: CCSS employee/employer source-specific bank relationships cross
despite native aggregate zero residuals, and final Q1 scope loses the prior
source-backed first-expected-Q2/not_applicable assessment. Final post-ledger
periodic calculation trace is not retained, so freshness is unknown rather than
asserted stale. Annual mixed605/tag458/PCN inputs remain genuine internal gaps.
Do not certify whole-case quality or artifact completion from these counts.

Both current controller49997 and observer89960 terminated with exit0. Candidate
whole-case semantic audit is underway from the now frozen final stage; no live
worker or uncertain mutation is being replayed. Root next executable accounting
action after this audit: `acceptance/goal_parallel_workloads.py --run --scenarios
consulting international payroll --workers 3 --reference 70216b0
--reference-effort medium --candidate-effort medium --agent-image
sha256:2c10144dce078c2e398d5bc0a6a2d453f41467ae67564bb74e6b3aa33cbb33ee` using
the committed goal candidate f1fddbd (later journal-only commits are equivalent).
Launch the read-only observer immediately, before any first stage completes.
Check host capacity first; only verified terminal goal-owned disposable services
may be stopped reversibly, with all state/artifacts preserved. No production or
other-worktree service changes. Persistent objective remains active; broad3x
completed-accounting improvement has not been achieved.

### Broader full-year campaign launched (2026-10-02)

Previous goal turn was progress: native contract/exact-field changes committed,
full1,961-test suite passed, original three-case executions completed and final
reference audit retained. Terminal candidate audit is now complete too:
runtime/goal-direct-grandroute-candidate-final-audit.json,281 frozen observations,
20 unique originals and60 source/native references verified without hash/link
failures. Candidate has11 actual invoice-bank links and one net-pay link; cleared
bank suspense did not establish CCSS/withholding liability matching. Retain missing
supported office inputs, unsupported40-hour open-contract input, Q1 scope carry,
identifier question/owner and staff blocker categorization gaps. Source internal
Peugeot memo remains review-held acceptable preparation; native EUtax43 proof is
correct. No eligible completed-work speedup. Counterfactual removal of every gap
is not measured and cannot be counted as savings.

Freed capacity by reversibly stopping24 services in12 verified terminal goal-owned
disposable states; exact route/stage terminal status, frozen indexes, ownership
labels, container identities and absence of active workers checked first. No
container, volume, database, source or artifact removed; no other service touched.
Private plan/readback receipts: runtime/goal-terminal-capacity-plan.json and
runtime/goal-terminal-capacity-receipts.json. Available host memory increased from
about7.1GB to9.6GB. Fresh source pack byte/hash verification and pinned worker image
check passed before admission. Full-year manifests have eight mails each, with
attachment counts consulting[3,18,16,1,21,20,10,2], international[3,29,30,1,29,29,12,5],
payroll[8,17,18,1,18,17,6,3]. Future mail/source/evaluator data stay coordinator-private.

Launched campaign **runtime/goal-workloads-1c5756b2c1e1b4cc**, reference70216b0,
candidate **de0f011** (operator code f1fddbd plus journal-only update), same pinned
worker image, **medium/medium**, three workload workers, eight sequential mails
per route/tenant. Controller session **3099**, log:
runtime/goal-full-year-parallel-campaign.log. Read-only usage observer session
**21249**, log: runtime/goal-full-year-parallel-observer.log, started before any
stage finished. Each route is independently fresh native Odoo with the same
source/configuration/clock and explicit technical local_test allocator readback.
All three first reference stages are live; provisioning was safely serialized.
No production deployment or real client database was used. This is a new measured
experiment, not yet evidence of faster or completed accounting.

### Selected native mapping projection: audit and implementation plan

Current campaign is frozen and will not receive later engineering changes. Two
independent prior-log audits now retain next generalized targets:
runtime/goal-native-mapping-projection-audit.json and
runtime/goal-grandroute-final-efficiency-audit.json. Candidate final returned
474,545 bytes and authored39,081 output tokens versus reference34,122, despite
fewer parent model tool calls49/54; shell counts156/53 are not the actual model
round-trip count. Full fiscal mappings127rows/15,968compact bytes, receipt
index26,619bytes, default payroll knowledge26,983bytes and account.move fields
14,391bytes are concrete broad-projection costs.29 saves but zero exact saved
inspections. Three selector tracebacks alone return10,910bytes. No repeated long
judgment prose was measured; do not add another deduplication envelope.

Next change planned before editing native code: opt-in `mapping_selection`
with selected_taxes, positions or all_company scope. Selected taxes are actual
operator-provided IDs; query fiscal-position tax mappings directly by company
and BOTH source/destination endpoints, independently of the first page of fiscal
positions. Preserve all alternatives, removal mappings, actual native condition
metadata, signed invoice/refund repartitions and full installed report ancestry.
No applicability/treatment inference. Legacy/default response remains available
with explicit returned-position-only coverage, including unknown/truncated parent
scope. Full-company/selected-position inspection remains available for broad
configuration/year-end questions. Missing metadata/mappings stay unknown when
scope cannot be established; exact ordinary native fallback must use legal
1..100 id-ordered pages, preserving the original observation/query provenance.
Test arbitrary IDs, source/destination/removal mappings, first-page omissions,
company isolation, missing fields, truncation, refund/group/foreign contexts,
invalid selections before reads and unchanged observation hashes/readbacks.
Do not reuse mapping metadata solely from a ledger fingerprint: current native
report fingerprints do not pin fiscal-position/configuration observation changes.
The next implementation has no claimed model speed result until another matched
completed replay proves it.

### Native mapping projection implemented and offline validated (2026-10-02)

Implemented the planned opt-in native mapping scopes. Direct source/destination
queries no longer depend on the first fiscal-position page; all alternatives and
removal rows, condition metadata and uninspected linked tax IDs remain explicit.
Legacy coverage reports returned_positions_only and parent truncation. Group-tax
children that were not inspected keep reporting unknown. Original native queries
retain their actual limits/ranking; executable fallback queries use legal id pages
and explicit active_test/preserve_domain options so archived candidates, shared
partners and country-global report ancestry survive exact inspection. Ordinary
inspection defaults are unchanged; this is read-only projection, not accounting
authority, classification, treatment, computation or configuration freshness.

Focused native-helper tests:71 passed. Public help/native-contract tests:33 passed.
Full offline suite:2,001 passed, exit0 and100% completion, log
runtime/goal-native-mapping-full-tests.log. Skill validation and git diff checks
passed. Current campaign remains frozen at de0f011 and does not include this
change; no elapsed/token improvement is claimed from offline tests. Fresh native
integration of the new selectors and a later matched completed replay remain
the next validation actions.

Current broader reference progress: consulting completed opening and two invoice
batches (20 posted invoices/28 bank rows); international and payroll completed
opening and first invoice batches (19/24 and10/20). These counts are execution
progress, not semantic completion or reconciliation proof. Completed foundation
audits verified286 frozen hashes,47 source/native links and72 artifacts without
failures; all18 inspected native XMLs matched their immutable native snapshots.
Only current-stage source material was disclosed. Staff/trading completeness and
filing readiness remain precise blockers; preparation did not assume a nil year.

Actual retained native traces are available at benchmark-native-traces/0.jsonl
for both routes. Private runtime/goal-current-native-phase-timing.json records
complete call/output and compaction intervals: prior GrandRoute final reference
tool87.533s/compaction177.096s versus candidate90.903s/144.576s; remaining1223.149s
and1195.118s are unattributed, not proven reasoning time. New reference foundation
tasks consulting558.349s, international666.731s, payroll782.824s contain tool time
48.756s/57.616s/69.224s and no compaction. Native intervals supplement canonical
elapsed and thread-max usage; they do not replace canonical token observations.
Next audit targets manual whole-year report-period scaffolding/export and repeated
policy/help/projection delivery, preserving required artifacts and source review.

### Zero-RPC source-selector diagnostic plan

Prior GrandRoute final logs measured three local selector-shape tracebacks totaling
10,910 returned bytes. Target only malformed source selector syntax: give it a
ValueError subtype and let CLI return bounded grammar/help diagnostics when no
RPC has started. Preserve the failed local command receipt and input, exit2,
and no automatic correction/retry. Missing/ambiguous source facts, changed
attachments, out-of-range references, native failures and uncertain dispatched
operations must retain their existing semantics. Test the real apply path with
client initialization forbidden, each selector shape, retained failed receipt,
and a dispatched/uncertain counterexample before committing. This reduces error
context for diverse tasks; it does not claim accounting completion or model savings.

Implemented typed selector-syntax diagnostics with the zero-dispatch guard. Six
malformed shapes return compact JSON/help paths and exit2; exact failed local
receipts and input bytes remain retained. Missing/ambiguous/out-of-range evidence
still raises its original source error. A simulated dispatched/uncertain case
keeps its original exception and rpc_uncertain receipt, without a local-repair
claim. Initial test fixture incorrectly used an array instead of the existing
apply operations envelope; corrected the fixture, not the public contract.
Focused source/CLI tests:110 passed. Full offline suite:2,011 passed in75.27s,
runtime/goal-selector-diagnostic-full-tests.log. No benchmark candidate changed
and no model elapsed/token savings claimed from these tests.

### Retained native timing in every benchmark report: plan

Actual native traces are already retained for both benchmark routes; do not add
another observer or restart completed workers. Add per-trace hash-bound profiles
to the read-only stage report using the existing tested native timing parser.
Missing, malformed, incomplete or multiple-task traces remain explicit unknowns.
Keep canonical CLI/rollout thread maxima and measured accounting elapsed unchanged;
do not sum overlapping phase intervals or label residual time as reasoning.
This makes the next log audit reproducible for every completed scenario/stage.
Test complete/missing/malformed/multiple trace paths and unchanged canonical usage
and semantic eligibility before committing.

Implemented per-trace native phase profiles in goal_workload_report, with exact
SHA-256, missing/invalid/incomplete flags, bounded trace inventory, separate
overlapping profiles and no raw trace-content diagnostics. Canonical processing
elapsed and thread-max tokens are unchanged.30 focused report/timing/harness/
observer regressions passed. Rebuilt current campaign measurement-summary.json
read-only: all10 completed stages have complete retained profiles. International
Q1/Q2 native compaction is126.955s/93.273s; their native tool time61.912s/58.320s,
with772.417s/568.998s unattributed. Other completed current stages have no compaction.
These phase observations do not establish model reasoning duration, faster
execution, source review or supported-work completeness. No worker restarted.

### Explicit native coverage: implementation plan before changes

Reviewed independent runtime/goal-native-report-scope-efficiency-plan.json and
JEV automatic_report_scope/report_scope implementations and tests. Q1 frozen
audits confirm previously exported untracked future-period files remain on disk,
but disappear from current filing_preparations. Explicit requested coverage must
survive across jobs and reach unified settlement/delivery/scaffold without another
classifier, report scheduler, service or broad correspondence snapshot.

Implement `eisledger.accounting.workbench.ensure_report_coverage(coverage,sources)`
through existing generic source-bound apply, one report kind per operation.
Sol selects exact evidenced overall start/end/kind; sources are the same retained
references/hashes as the enclosing operation. Native validates bounded aligned
coverage, native filing frequency/accounting regime and established/regular native
financial boundaries; it plans all targets before creating any. Create/reuse one
editable draft per economic scope, preserve manual inputs, reject duplicates,
authoritative-only targets or configuration/readback conflicts. No calculation or
immutable artifact generation in ensure itself. Return exact native IDs/scopes
for ordinary apply verification; current native readback binds every mutation.

Persist source/coverage bindings separately from overwritten result_json on the
existing draft checkpoint. Native settle unions only explicit checkpoint-bound
coverage with posted activity scopes, revalidating native identities/configuration;
untracked historical drafts/comparatives remain outside automatic requests.
Keep fixed-point calculation/version semantics and missing staff/trading/filing
review gates. No nil inference, no automatic first-filing applicability decision,
no new worker calendar arithmetic or calculation. Existing immutable delivery and
scaffold must retain every required artifact. Test quarterly/monthly/leap/noncalendar/
exceptional/annual-only coverage, empty books without request, overlap/source
dedup, config conflicts, authoritative/duplicate targets, source provenance,
changed readback, rollback/recovery and unchanged settle versions/artifacts.
Validate on a fresh goal-owned disposable native tenant before a later matched
replay; existing frozen/live campaign remains unchanged. Mechanical/artifact review
caching is a separate later milestone requiring proven prior hash/page lineage.

Native coverage implementation now passes167 focused/regression tests and the
full2,061-test offline suite (81.09s), runtime/goal-native-coverage-full-tests.log.
Literal coverage/source validation runs in the existing shared apply validator
before authentication/RPC; other generic operations remain available. Separate
checkpoint coverage bindings survive blocked/reused/ordinary/annual settlement
writes. Native monthly/end/exceptional-boundary probes and per-invocation request
memoization avoid daily rescans; configuration drift suppresses replacement
activity scopes overlapping an invalid binding while unaffected scopes continue.
Checkpoint source/identity associations are read back after create/write.

Prepared acceptance/goal_native_coverage_regression.py for fresh dedicated native
validation: calendar-aligned quarterly/monthly explicit coverage on otherwise
empty books, no versions during ensure, initial committed-operation lost-response
recovery, exact native/source/checkpoint readbacks, required periodic artifact
delivery/mechanical inspection and fixed-point hashes/versions/bindings. Staffing/
size/trading completeness remain missing/unassessed; this zero-invoice transport
probe is not a representative accounting benchmark or a model speed win. It also
checks selected native mapping domain/fallback behavior against actual Odoo.
Launch at most one extra validation tenant at a time from an immutable copied
addon source snapshot; preserve every state/receipt and record competing test
activity. No existing benchmark addon/container changes or deployment. Native
integration results are still pending; public help/skill validation and57 targeted
help/contract/selector/report regressions passed.

Q1 independent private audit runtime/goal-full-year-reference-q1-audit.json now
verifies223/365/237 hashes for consulting/international/payroll and318 for
consultingQ2, with93/165/84/52 source-receipt links and no failures. Actual Q1
invoice-bank graphs11/20/11 correspond to10/19/10 paid invoices; split instalments
remain separate native relationships.50/95/50/50 native Monetary comparisons
passed. Payroll six registrations/zero payslips remain partial supported work;
employer factor/MDE and Marc calendar/contract gaps are precise, while not every
additional identifier/question was proven to block calculation. ConsultingQ2
completes ten unaffected invoices/thirteen bank rows, including a two-invoice
grouped payment, retaining missing B-05 invoice suspense. Three bank recipes
rolled back on missing child journal; explicit corrected source-bound requests
succeeded, with original failures retained. Future artifacts remain physically
retained in consulting/international but unregistered in current results;
payroll also lacks native snapshot exports for versions2–6. No whole-case speed
eligibility yet. None of these gaps is reclassified as client input by the helper.

Next context plan runtime/goal-prior-preparation-projection-plan.json demonstrates
an omitted compact prior filing scope/artifact/check index and trusted tenant/
header metadata. International raw97,220-byte job print includes59,459bytes of
previous_preparations, not attachment base64. Existing exact saved inspection can
read an immutable private input mirror:931bytes for selected tenant/body/artifact,
with wrong hashes and oversized whole-history selection rejected. Use that
existing selector rather than another API/classifier. A full factual preparation
index is4.35KB/9.22KB/7.04KB versus23.54KB/59.46KB/25.46KB histories; bound inline
identity rows and exact omitted-row pointers. These offline bytes are not elapsed
savings. Keep stored checkpoint fingerprints separate from current freshness;
native settle owns reuse. Audit-only prior plans genuinely lack result-question
fields; preserve unknown and select the exact prior result rather than weakening
history verification. No context-plan implementation yet.

Continuation: the quarterly fresh-native coverage checks passed four periodic
versions/16 artifacts, one retained year-end and annual-VAT draft each, source
bindings, exact recovery/readbacks, mapping fallback and fixed-point settlement.
The final local report save failed on an invalid private path after all native
assertions; the path is corrected to internal/native-coverage-regression.json.
Recovered the summary from original receipts, source/native association readbacks,
all16 artifact hashes, repeated mechanical checks and one unchanged settlement;
no apply replay. An initial recovery import failed before any RPC and was corrected.
Original failure evidence remains runtime/goal-native-coverage-validation-failed-save.json.
Monthly validation continues once, using the same immutable addon snapshot;
quarterly services are stopped only after ownership verification, state preserved.
This probe has zero invoices, missing trading/staff/size inputs, no visual review
or model elapsed claim. Existing parallel campaign remains frozen and unmodified.

Implementation plan for the next context milestone: extend existing prepared
intake/history and runtime prompt using the audited prior-preparation plan.
Retain a byte-identical immutable job-private input mirror and its SHA256; expose
actual trusted tenant/header metadata plus a bounded prior identity/field index
through existing inspect --saved exact selectors. Keep missing fields unknown,
prior states/checks/artifacts historical, stored native checkpoint fingerprints
separate from current-ledger freshness, and questions grounded in verified prior
results. Preserve precise native blockers and artifact pointers; no additional
native/model discovery calls, new selector/service, automatic passing checks or
review waiver. Bound prior delivery before current-source context, report omission
counts and exact row/field paths, and validate hash/symlink/tenant/path/budget guards
in temporary offline focused/end-to-end tests. Do not change running campaign
sources; measure the next matched run rather than extrapolating byte reductions.

Fresh native quarterly and monthly coverage validation both passed against
immutable addon snapshot2c5480f, indexed in runtime/goal-native-coverage-validation.json.
Quarterly:4 periodic versions/16 artifacts; monthly:12/48; each also retains one
blocked year-end and annual-VAT draft. Verified source-bound native associations,
initial committed-operation response-loss recovery, unchanged version/artifact
reuse, zero independent accounting calculations and actual native selected-tax
mapping/fallback readbacks. Both exact goal-owned validation Odoo/Pg services are
stopped with all databases/volumes/receipts/files retained. No live benchmark,
production or HTTP-test services changed. Quarterly summary-only path failure
and recovery remain explicit; monthly passed without recovery. This verifies
native mechanics on empty books, not visual review, complete filing or model
performance. No speed claim. Native validation was concurrent with model tests;
retain this activity when interpreting broad elapsed measurements.

Current parallel accounting campaign observation: consulting reference all8
source emails finished in4,688.518s, input29,133,034/cache27,841,792/
uncached1,291,242/output104,785 thread-max tokens. Independent final semantic
review is underway. International has7 completed reference stages5,221.820s;
payroll6 stages4,944.623s; both reference routes and consulting candidate still
run. Partial route sums are not whole-case timing or equivalent-work wins.

Iteration audit: consulting candidate onboarding job01 completed954.244s versus
reference565.303s;4,071,350 input/cache3,935,872/output19,576. This stage regressed,
not a saving. Retained native wall942.665s/tool93.184s/no compaction; residual849.481s
unattributed, not labeled reasoning.49 model tool calls and17 failed CLI command
items include guessed help/CLI fields and four custom artifact-inspection shape
repairs (missing reports, wrong pages shape, missing native version metadata).
The native helper already has artifact-check plus source-audit.preview_review;
operator instead recreated part of that workflow and retried guessed schemas.
No throughput/classification waiver is justified. Next narrow guidance fix: reuse
existing artifact-check exact argv and explicit preview-review field contract in
the <=4KiB native-work metadata, plus exact source-bound coverage help. Compact
redundant prose while preserving bounds/source/idempotence/unknown/review/accounting
ownership invariants; no new API/model/RPC or automatic pass/retry. Tests must check
actual argv and public-pointer resolution/budget/no-overwrite/path guards. This
will apply only in a later matched candidate, not modify current frozen campaign.
Full command-byte/failure audit is retained in runtime/goal-completed-reference-efficiency-audit.json:
consulting8 stages2,125,844 returned bytes/22 failed exit items; international7
2,378,697/15; payroll7 2,294,448/26. Zero-RPC versus RPC-started failures stay distinct,
and neither counts nor residual time establish incomplete/incorrect work as faster.

Implemented metadata-only artifact/coverage directions in existing native-work
contract: exact artifact-check argv consumes the saved delivered settlement;
source-audit help selects real /preview_review alongside request/fact selections;
report help selects real /coverage_apply. Explicit visual coverage/findings and
mechanical-versus-visual limits remain. No dispatch/file writes/default passes,
new API/model/RPC, classifier or retry. First expanded draft exceeded4KiB and
8 tests caught the budget failure; rejected it and shortened redundant prose/
non-dispatchable placeholders, preserving recipe ID/action/child invariants.
Realistic job-private path now3,940 compact bytes/4,071 default-format bytes.
24 native-contract tests pass, including every exact public field pointer and
new inspection-path no-overwrite guard; combined public-help regressions and
skill validation pass. No new model result or savings claim yet. Current running
campaign is immutable and keeps its earlier contract.

Prepared-context implementation and review: preserve an immutable byte-identical
admitted input with validated assigned tenant/job, actual trusted routing/header/
clock facts, <=4KiB prior identity table and <=12KiB rich saved index. Existing
inspect --saved --sha256 resolves every exact original/index field. Absent columns
remain distinct from supplied null; historical states/checks/artifact declarations
never establish current readiness or fresh-ledger fingerprints. Retain the already
issued native observation with exact draft pointers/blockers/artifacts and its
checkpoint freshness limits; zero additional native/model calls. Ordinary CLI
source preparation semantics remain unchanged. Missing/oversized/malformed input
context stays an internal unknown; unaffected source/native work continues.

Initial integrated full suite2,089 passed in91.33s (one pre-existing TestClient
library deprecation warning). Review caught a real history-coverage regression:
multiple near4MiB job-input.json copies consume prior_work's existing8MiB JSON
scan budget and displace an older valid source audit. Rejected that storage shape.
Changed only the mirror role filename to internal/JOB/bootstrap/job-input.admitted,
keeping exact JSON content/hash and extension-neutral saved selection. Counterfactual
regression proves .json copies lose that audit while .admitted preserves verified
history.79 context/history/bootstrap/inspect tests passed3.31s; final full suite
rerun underway. Actual frozen internationalQ1 now14/14 canonical identities inline
3,338bytes, rich saved index10,641bytes, original/mirror97,220bytes. No inferred model
elapsed saving; no running campaign modifications. Public skill/help describe
actual supplied pointers and trust/freshness limits; skill validation passed.

Completed reference case audits: consulting all8 stages4,688.518s,29,133,034input/
27,841,792cached/1,291,242uncached/104,785output; international6,055.834s,
40,008,521/37,498,752/2,509,769/130,713; payroll6,560.096s,
37,741,591/36,094,336/1,647,255/132,754. Thread maxima, not cumulative snapshots.
Independent consulting audit verifies91original occurrences/90unique hashes,
46paid ordinary invoices plus one correctly unpaid source credit,60bankrows/
49actualpartials, all47source net/tax/gross literal comparisons, all frozen/source/
receipt/artifact associations. Current requested periodic exports and annual24
exports retained; native depreciation/insurance-deferral and annualVAT insurance
allocation gaps remain, no full-close claim. Candidate2024 opening entry is supported
by explicit source beginning2024 balances/no other activity, and produces equivalent
current/comparative balances to reference2025 opening plus source comparativeCSV;
extra2024 drafts are incidental, not established VAT obligations/completed2025work.

Independent international audit verifies138source occurrences/137unique,81native
posted invoice/credit records,93banks/82actualpartials,243source-to-native literal
values,18registeredscopes/16currentversions/67artifacts and allhashes/links. Native
USD revaluation/detailedannualVAT annex gaps remain internal; exact rejected
syntheticGermanVAT value is retained in native note. No currentclientquestions.
Three native compactions392.65s; toolintervals432.997s; residual5,040.14s unattributed.
Final annualVAT record107,834bytes and minifiedXML/snapshot109,150bytes expose a
remaining exact-field inspection bottleneck. Partial visual coverage and native
flags stay explicit. Supported partial outcomes may be matched eligible if a
candidate completes equivalent supported work/evidence/artifacts/gaps; these are
not complete external filings. Private final audits retained under runtime/.
Payroll final semantic audit and allcandidate routes still run; no broad speed win.

Final prepared-context suite passed2,090 tests in96.75s; same existing TestClient
library deprecation only, runtime/goal-prepared-context-final-full-tests.log.
This includes the near-limit history preservation guard plus compact native-work
artifact/coverage guidance. No broadened/repeated testing is needed without a
new change/failure/concern. Commit this as the bounded input/context milestone;
next executable work is finish retained candidate audits and plan matched replay
of source-bound coverage/selected mappings/compact history/native artifact path
on identical fresh source/state/configuration/artifact requirements. Do not reuse
prior timing as a strictly matched reference if native/application source changes.
Later retail/takeover/construction/lending source packs remain in the breadth plan.

GrandRoute-only steering and next implementation plan (2026-10-02): user stopped
all other scenarios. Controllers/workers and twelve exact goal-owned services are
stopped, state preserved; runtime/goal-non-grandroute-stop.json records ownership
and retained evidence. No incomplete stopped candidate is a speed win. The latest
request is actionable: Sol must stop writing Python/JSON request assemblies.
Reference final-stage item20 already batches ten invoices in a 3,531-byte Python
writer; item28 is 5,624 bytes; item51/59 assemble 17,245/11,523-byte audit/reply
scripts. Its 584,928 returned bytes and 177.096s compaction show repeated context,
but do not assign the 1,223.149s unattributed remainder to reasoning or JSON alone.

Before architectural edits: add a bounded line-command input to the existing CLI,
not a new accounting service. Invoice/line shorthands and generic native
record/child inputs factor source hashes, relation commands, lifecycle/readback
envelopes through compile_records. Bank commands reuse existing JEV match_banks
guards/checkpoints. Sol selects actual fields/treatment/actions/source literals;
the helper chooses no accounts/taxes/amounts and calculates nothing. Source IDs
resolve the current manifest mechanically; prior sources require explicit path
and hash. Exact-copy flags reuse existing source selectors. Each invocation is
one record batch or bank batch; invoice receipts must exist before selecting
bank item IDs. No mixed hidden scheduler, classifier, or automatic fallback.

Retain exact input, generated native request, all native receipts and per-match
checkpoints under a new private directory. Validate the entire batch/sources
before any RPC; syntax failures are compact local diagnostics with no retries.
Uncertain calls stop, retain phase/keys, and require native status/readback.
Public bounded help and the supplied skill/contract lead with concise commands;
operators should not inspect implementation or author routine JSON envelopes.
Regression tests must cover equivalent native operations, multiline/readback
identity, source/hash/no-overwrite guards, failed-input zero-RPC and uncertain
dispatch checkpoints. Replay the actual ten-invoice GrandRoute assembly offline
to measure command bytes without claiming model wall-time savings. Then run only
a fresh matched GrandRoute reference/candidate at medium/medium, identical sources,
starting native state/configuration and shared native addon/image, retaining thread
maxima and supported-work/artifact/exception eligibility before any speed claim.

Implemented the first non-JSON native-work surface: `work FILE_OR_- --output
internal/JOB/NEW_RUN`, line commands invoice/line, generic record/child and match.
Current source ordinals bind actual manifest paths/hashes; prior evidence uses
explicit path/hash; exact copy-line/span reuse source selectors. Helpers retain
text, selected recipe, fully resolved ordinary native request, full receipts and
per-match checkpoints. New directory creation is exclusive. Whole batch validation
precedes client construction/RPC. Local failures get bounded diagnostics, remain
internal request errors, and cause no model fallback/classification pass. A later
uncertain bank call stops with prior checkpoint intact. Explicit no-ref preserves
missing source identifiers; no tax/date/partner/account/amount is invented.
Generic records support payroll inputs/actions, report setup, bank imports and
journal child lines without an artificial native allowlist. Literal representation
guards reject silently changed numbers; no sums/rates/rounding occur in the helper.
Oversized inputs reject before RPC and identify the bounded retained prefix as
incomplete, rather than claiming complete input retention.

Public work help, skill, compact native contract and runtime/operator prompt now
prefer text commands; removed the inline JSON recipe skeleton. Existing custom
signatures/audit/result JSON remain available: this milestone does not claim every
workflow is yet free of authored JSON. The realistic native metadata contract is
3,676 bytes, within4KiB; it remains metadata-only with no extra RPC or second pass.

Actual retained GrandRoute initial batch transcription preserves all11 records
(ten invoices plus employee), sources, selected fields/actions/expected values,
each child check and native steps; only additional native output fields differ.
Text3,865 bytes versus recipe JSON10,382. The reference shared Python writer was
3,531 bytes: removing JSON/programming does NOT by itself prove fewer authored
bytes or a3x elapsed saving. Retained private equivalence report/command text:
runtime/goal-grandroute-commands-equivalence.{json,work}. This batch includes the
original native-rejected requests, preserved unchanged; no new posting or quality
win is inferred. Remaining large audit/reply assemblies and broad context remain
targets for the next log-driven iteration, not hidden completion reductions.

Validation:83 first focused tests passed; changing the prepared contract exposed
one legacy bootstrap test still accessing the removed recipe_template in a
concurrent full run (2,114 other passes). Replaced that end-to-end test with actual
prepared text command dispatch/evidence/no-overwrite. Full suite2,115 passed87.10s;
reviewed literal/diagnostic/runtime guidance suite2,118 passed77.12s, one existing
TestClient library deprecation. Final overflow-retention guard plus related CLI/
bootstrap/help/metadata regressions72 passed; skill validation and diff checks pass.
Logs retained under runtime/goal-work-*. Native fresh-state regression first hit
ConnectionResetError at authentication before accounting mutation: state2534b801
was stopped/preserved. Added bounded authentication-transport readiness handling
only; no accounting request retry. Fresh state7d835cbd passed existing four-invoice/
four-bank source/monetary rollback guards, then text invoice posting/bank import/
JEV full matching with native partial link/readbacks/source receipts. Settlement
has8drafts/23artifacts and unchanged repeat is a fixed point. Actual readiness/
annual capability gaps retained. Exact goal-owned Odoo/Postgres stopped; evidence
in runtime/goal-native-commands-regression-retry.log and native state internal/
commands-regression.json. No model speed measurement or production deployment.

Next action: freeze this milestone and run GrandRoute ONLY, reference70216b0 and
candidate milestone, medium/medium, same pinned agent image/current native addons,
fresh matched Odoo state/source pack/configuration. Audit every stage for command
use, context/failed-call/compaction costs and supported work; final counts alone
cannot establish source/treatment/reconciliation/artifact equivalence. A3x target
is an acceptance objective, not yet an achieved measurement.

Milestonef7ca4d0 frozen and admitted GrandRoute-only campaign
runtime/goal-workloads-1bfc96e16f8d146d: reference70216b0, candidatef7ca4d0,
gpt-6.1-sol medium/medium, one scenario worker, pinned agent image
sha256:2c10144dce078c2e398d5bc0a6a2d453f41467ae67564bb74e6b3aa33cbb33ee.
Fixture digestdbf2df25ea9ad20676fc3927534a9e18d93f9f68f4b8a4f13c17f7337b2c6d87;
same current native addon/image for both fresh isolated routes, three original
emails only. Reference first onboarding stage completed149.593s; stage2 running.
Candidate not yet admitted: routes deliberately serialize to avoid concurrent
host-load timing confounds. Read-only thread-max observer and completed-evidence
freeze are running outside worker inputs. No other scenario restarted; no model
savings/completion/equivalence claim yet. Next executable action: inspect each
new stage trace/profile/usage and frozen receipts, then candidate native work
command adoption and final source/treatment/reconciliation/report comparison.

GrandRoute text-tool campaign audit (2026-10-03): candidate returned all3emails
in2,693.154s/44m53 with14,734,883input/14,272,128cached/462,755uncached/
69,402output (distinct-thread maxima);327shell items,100parent model tool calls.
It used work28times and detected Python request writers fell to0, but large
source-audit/reply/result JSON blocks remain (email2:18.4/15.6KB;
email3:23.7/16.3KB). Returned command bytes814,934. Six local work syntax/source/
readback errors plus one existing-directory rejection; no local ledger dispatch
or classification retry. Native timing profiles are complete for all3candidate
threads: tool interval union201.336s, recorded compaction0, native task windows
2,639.896s; remaining2,438.560s is unattributed, not reasoning time. Request peak
240,241input. Private timing retained runtime/goal-grandroute-text-native-timing.json.

Native evidence shows12posted invoices/20bank rows/16marked reconciled,
12bank-to-invoice graphs/17partials, openbank2/4/10/14. Five drafts,0immutable
filing versions/artifacts; Q1missing final registration and native preparation
gaps remain. The no-reference purchase contract needs actual source/receipt
adjudication, not a fabricated invoice reference. Candidate schema handoff is
not independent supported-work/evidence equivalence. Reference final email timed
out; total6,697.697s/111m38 and finalthread usage incomplete. No2.49x/3x speed or
token win can be claimed. Observer transport timeout did not remove candidate
canonical native usage/timing or synchronously frozen evidence. No mutation replay.

Next reviewable plan is product/history/GRANDROUTE_EFFICIENCY_PLAN.md. Prioritize one durable
explicit decision record plus non-JSON audit/result completion; issue exact source
handles instead of operator-calculated offsets; expose bounded candidate/field
inspection and compact native deltas. Use existing JEV/native guards/compilers;
no new accountant/service/default passes. Validate offline before paying for
another complete model case. GrandRoute remains the sole active scenario scope.


## 2026-10-03 — GrandRoute text completion milestone

Implemented the approved `GRANDROUTE_EFFICIENCY_PLAN.md` priority1–2 and bounded
candidate inspection. `decide --prepare` inventories the current job, explicitly
selected native receipts and saved settlement. Text `decide` records source/page/
archive judgments, scope assessments/checks, owner-tagged exceptions, native
blocker dispositions, reply text and summary once. Existing audit/template/result
compilers still enforce source hashes, original archives, native readbacks and
artifacts. Every affected native scope requires an explicit judgment; original
native blockers cannot be omitted. Distinct native gaps sharing a reason code
receive mechanical unique handles with original messages/provenance retained.
Mixed blocked/verified receipts retain blocked outcomes and require an explicit
exception; only actual verified receipts enter verified native references. Same
bundle deltas require the exact prior decision hash. Local failure retains exact
input/private failure state, makes zero RPC and gives operation-specific help;
no classifier retry or speculative mutation. Novel external/payroll-package shapes
retain the existing full result API and authority boundary.

`work --copy FIELD HANDLE` accepts existing exact source token handles. Exact
literal inspection issues occurrence handles for multi-token values, retains
all duplicates and original whitespace, and never selects an ambiguous match.
`inspect --candidates purchase|sale` with name/actual-ID flags maps to existing
JEV ranked native context and selected-tax mappings without query JSON/source
payloads. Operator skill/runtime/public contracts guide these paths without
code inspection; no second accountant/service/scheduler was added.

Validation: 2,141 tests passed (114.78s, one existing Starlette/httpx warning),
then 151 focused tests passed (1.33s) after compact native-blocker projection,
correct operation-specific error help and retained-replay grouping. Public help
stays below8KB; native bootstrap below4KB. Skill validation passed.
Dedicated fresh native state `runtime/goal-native-8a808fdcae1cc5c1` verified the
existing4invoices/4matches and an additional source-literal text invoice/payment/
native relationship. Fixed-point settlement retained8drafts/23artifacts through
text completion, all unknown checks remained unknown. Exact owned Odoo/Pg
services stopped; state/evidence preserved. Initial native fixture attempt in
`goal-native-f0dc37971911c54b` reached existing4invoice regression then failed on
a missing extraction status in the added test fixture; corrected fixture and
replayed in fresh state. No real client database or deployment.

Offline retained GrandRoute packaging replay:
`runtime/goal-decide-retained-1e8760095a490135/summary.json` and
`runtime/goal-decide-retained-grandroute-grouped.log`:18actualsources,52verified
source/native joins versus32selected previously, all5native scopes,27distinct
native blockers, unchanged authored reply/original source coverage. Compact text
21,104B versus36,119B old source/result decision files (about42%fewer bytes),
helper runtime0.161s. Full unchanged old assessments/checks remain selected
private evidence; new omitted checks unknown. This is **packaging validation**,
not a new accounting adjudication, token saving or model speed win. Never use
this replay as a semantic oracle. Initial offline path remapping rejected retained
container `/run/job` extraction paths; fixed only the new copy's containment paths.

Next experiment: freeze this milestone and replay GrandRoute only with baseline
f7ca4d0 and candidate at identical medium effort, pinned same worker image,
source fixture, fresh starting-state checks and candidate addons on both routes.
The failed70216reference remains ineligible; no111m38denominator. Audit sources,
supported postings, native reconciliation graphs, all affected report scopes,
artifacts, native errors and exception ownership before declaring improvement.
Target15minutes/threefold reduction is still unproven. No timing/call-count claim
may waive supported work, source judgments, review limits or native artifacts.


### Pre-admission native blocker compatibility correction

Campaign `runtime/goal-workloads-ea997b4d5a91b882` was stopped before candidate
admission. The reference's first intake completed (106.571s); its second stage
was stopped incomplete, with exact worker logs/native snapshot preserved. This
is an abandoned experiment, never a faster/completed accounting result. The
review found that downstream annual-partial checks consume original native reason
codes. Unique handle codes would lose that compatibility even though every full
gap remained in evidence. Preserve original reason codes, group same-code report
blockers by explicit gap handles, and retain every distinct original gap/owner
in the bundle/audit. No native inputs/accounting decisions/ledger change was
needed. Exact ownership stop receipt: `runtime/goal-decide-compatibility-stop.json`.
A read-only stop capture initially needed the acceptance import path; completed
capture with that explicit path, without replaying mutations.

Focused native-code/decision/help regressions:55passed (0.66s). Corrected retained
GrandRoute replay `runtime/goal-decide-retained-8ae8c7b4158c951d`:18sources,
52verified links,5scopes,27precise native gaps,0.154s packaging. Original native
unmapped_account/unmapped_tax_tag codes remain available to existing annual
partial-result checks; exact details remain hash-bound. Candidate source must be
frozen anew before replay; no frozen active worker input is edited.


### Corrected GrandRoute admission and remaining measured volume

Active corrected campaign `runtime/goal-workloads-d05e59fb4d863520`, baseline
f7ca4d0, candidate9ad86ff, same medium effort/pinned worker image and original
fixturedbf2df25ea9ad20676fc3927534a9e18d93f9f68f4b8a4f13c17f7337b2c6d87.
Native scope/reason compatibility corrected before this fresh admission. First
reference intake returned99.548s; final accounting comparison pending. Only
GrandRoute is admitted. This is not yet a speed/completion claim.

Deeper prior candidate audit `runtime/goal-decide-prior-command-volume.json`:
mail2 completion commands36,925B, mail3 completion43,723B; native read commands
4,371B/8,556B; work mutation/match commands14,269B/21,560B. Measured returned
outputs814,934B across the case. Largest individual recurring outputs include
receipts40,447B/29,957B/25,758B, initial JEV purchase/sale context38,532B/36,201B,
and all-token source selections21,882B/14,099B/13,317B. Generic category labels
are heuristic; command/output bytes are actual, not token attribution.

Native thread maxima show prior reasoning output14,886 of69,402total output
(remaining output54,516). Unattributed wall time still includes generation/queue/
serialization; this is not a measured reasoning-duration claim. The large authored
shell/audit/result surface remains a useful speed target. Next iteration should
also expose pending-only receipt disposition and genuinely compact candidate
rows with pinned exact details, rather than only a nicer input syntax returning
the same broad native payload. Preserve every ambiguity/outcome/provenance and
zero-RPC correction distinction. Do not change this frozen candidate or confuse
these future proposals with implemented/measured savings.


### GrandRoute text-completion iteration: completed, speed claim rejected

Campaign `runtime/goal-workloads-d05e59fb4d863520` returned all three original
emails on both routes. Frozen reference f7ca4d0 / candidate9ad86ff, same medium
effort, worker image, fixture, effective clock, candidate native addons and
identical fresh starting-state readbacks. No deployment or client database.
The selected helper was exercised, but this iteration is **not a demonstrated
quality-preserving improvement** and misses the threefold target.

| Observation | Reference | Text-completion candidate |
| --- | ---: | ---: |
| Whole-case wall time | 4,847.371s / 80m47s | 3,184.028s / 53m04s |
| Email1 / email2 / email3 seconds | 99.548 / 1,259.314 / 3,488.509 | 146.581 / 1,360.571 / 1,676.876 |
| Observed distinct-thread maximum input | 13,347,749 | 11,284,872 |
| Cached input | 12,541,824 | 10,794,112 |
| Uncached input | 805,925 | 490,760 |
| Output | 79,386 | 63,222 |
| Native model tool calls / shell items | 99 / 332 | 81 / 360 |
| Posted records / invoices | 37 / 13 | 34 / 11 |
| Bank rows / native cleared flags | 20 / 18 | 20 / 14 |
| Bank-to-invoice graphs / native partials | 13 / 14 | 11 / 12 |
| Open bank IDs | 10,14 | 2,3,4,10,14,19 |
| Periodic VAT / annual accounts / annual VAT drafts | 4 / 1 / 1 | 3 / 1 / 1 |
| Immutable filing versions / registered native artifacts | 0 / 0 | 0 / 0 |
| Pending failed/uncertain call reviews | 0 | 1 |

Route-level original canonical reference usage missed exported compaction counters
although its final-stage usage captured them. Original observations remain intact.
Read-only `usage-observed-audit.json` merges maxima by the same distinct thread,
not sums of cumulative snapshots: extra248,897input /12,288cached /5,607output.
The harness now reads per-job exported native traces as well as host sessions.
Temporary regression covers duplicates, descending snapshots, distinct threads
and incomplete CLI completion. 28focused telemetry/admission tests passed.
Exact full measurement/evidence hashes: `runtime/goal-grandroute-decide-completed-audit.json`.

Both routes fail semantic/evidence admission. The candidate retains property and
notary recognition/payment suspense while the reference posted them provisionally;
a legitimate private purchase has no printed invoice reference on either route.
Do not fabricate that reference or force record counts. Q1 is represented as
not-applicable on source grounds despite a native affected draft, so mechanical
scope admission fails; native filing configuration/source completeness needs
precise adjudication. Reference annual-VAT partial blocker evidence also fails
its native reason gate. Candidate source17/18 links use exact-hash archived source
paths while the mechanical auditor requires the original inbox path: retain
both proven paths and adjudicate alias provenance, never rewrite recorded receipts
or remove the guard simply for a faster claim. Candidate PDF call
`c15ecc142a0b40e48b0fd365284214a6` (`lu.vat.declaration.action_generate_pdf`) is
explicitly reviewed unresolved, with durable audit; native configuration is
missing, not a successful artifact or a reason to retry blindly. Raw exception
rows by owner: reference client4/configuration2/capability1/review1/helper1;
candidate client4/configuration30/capability3/review3/helper4. Counts include
separate native gaps/outcomes, not that many independently adjudicated issues.

Email2 regressed: 4,568,561input versus3,378,987, 181shell versus135, and
1,360.571s versus1,259.314s while fewer invoices were posted. Whole-case observed
wall is also worse than the prior ineligible44m53candidate. No valid isolated
savings percentage or speedup can be claimed from these incomplete/non-equivalent
results. Keep this as a failed optimization experiment.

Measured mechanisms surviving nicer syntax:
- Candidate JEV candidate context returned65,228B in email2 and51,377B in email3.
  Its unfiltered purchase saved response is116,164B including broad fiscal
  mappings and many linked taxes. Direction-only discovery starts from chart
  prefixes instead of relevant partner history. Exact targeted selectors are
  available but the current default still floods the model.
- Candidate source-read shell items43/25 versus reference18/20. Explicit literal
  handles help exact inputs but optional completion facts should reuse already
  retained source selections, rather than re-extract every known identifier.
- Candidate three final-email decide preparations returned47,618B before the
  completion command, which still authored27,442B. Email2 decide commands22,178B.
  Late-only assembly did not retain treatment judgments during work. A source
  decision checkpoint must exist when Sol establishes treatment, then finish
  should link those decisions and only new native scope/outcome deltas.
- One failed final category (`supplier_invoices`/`customer_invoices`) was rejected
  with zeroRPC, then corrected by deterministic edits to the retained text into
  a new directory; no second classifier. Put canonical categories in the bounded
  completion contract/local diagnostic rather than forcing another skill read.
- Full receipts output33,987B was read in the final email. A pending-only view
  should retain every unreviewed/unresolved native outcome, visible local zeroRPC
  distinctions and exact recovery handles without emitting successful history.
- Candidate recorded tool intervals150.782s across all emails, native task
  windows3,131.844s, unattributed2,981.062s, no compaction. Largest request228,625.
  Tool latency alone is not the dominant measured interval; unattributed time
  includes generation/queue/context/serialization, never call it reasoning time.

Reference third-email environment anomaly: native task starts579.527s after
worker admission; extraction manifest appears398.838s after admission with
15of18OCR failure warnings, versus healthy retained prior preparation. Embedded
text/images remain available. Native task includes237.909s compaction. Read-only
resource observations found noOOM or pid-limit exhaustion; root cause unknown.
Record phase/startup costs and source-channel outcomes on future runs before
attributing a wall-time change to helper work. Do not suppress OCR/quality to
make preparation faster.

Next executable iteration is general bounded candidate/pending-receipt views,
exact saved-detail handles and better local contracts, then retained treatment
checkpoints before ledger work. Preserve native financial fields without
calculating/normalizing them; preserve rank, alternatives, unknown/coverage and
all full private originals. Verify projections against this retained GrandRoute
trace and focused temporary tests before paying for another whole-case model
run. Prefer a candidate-first diagnostic with unchanged original inputs; only
admit a full paired speed comparison after completion/evidence is credible.
Never treat byte reduction or offline replay as a model speed win.

All four exact campaign-owned Odoo/PostgreSQL services stopped after capture;
state and worker/receipt/source/native artifacts remain. Ownership receipt
`runtime/goal-grandroute-decide-final-stop.json`. Other worktrees/services unchanged.


### Follow-up: bounded native candidate and pending-call views

Implemented from the completed failed GrandRoute trace, not scenario constants:
`inspect --candidates ... --save NEW_PRIVATE_JSON` saves the entire unchanged
native response before returning native columns/rows with bounded display size.
Actual order, ranks, rates, monetary representations, tax/repartition/link values
are copied unchanged; missing fields, native unknown/coverage flags and display
truncation are distinct. Full query provenance/metadata stays behind hash-bound
exact saved pointers. Oversized/novel responses request precise detail instead
of dumping a monolithic fallback or clipping financial cells. Explicit --field
retains the native shape; the legacy query-file API remains. Existing destination
is rejected before another RPC. Direction-only chart prefixes are explicitly
not treatment ranks; guidance targets source names/selected IDs.

`receipts --pending --save NEW_PRIVATE_JSON [--limit N --after N]` saves full
current metadata and returns every selected unreviewed/unresolved native call.
Explicit unresolved reviews, missing/stale verification and unreadable/changed
review evidence stay pending. Successful history and proven zeroRPC failures
remain retained (local failures separately counted). No retry, classifier,
calculation or synthesized resolution. Precise corrected/not-applicable reviews
continue to require existing durable audit/native-readback guards. Canonical
archive categories are now in bounded decide help and zeroRPC diagnostics.
No ledger/accounting/report implementation or evidence acceptance rule changed.

Read-only retained GrandRoute packaging audit
`runtime/goal-bounded-views-retained-dbce42f3b8b31e45/report.json`:

| Native candidate selection | Full compact bytes | Bounded view bytes |
| --- | ---: | ---: |
| Email2 selected BMW | 13,442 | 9,828 |
| Email2 selected sale | 13,790 | 10,130 |
| Email2 broad purchase | 37,540 | 11,620 |
| Email3 broad purchase | 51,233 | 11,607 |
| Email3 receipt metadata | 38,857 | 1,008 |

Candidate table cells/order were compared directly with each original native
row; exact source paths/hashes remain. Pending view retains exactly the same
unresolved PDF-call ID, counts10proven local noRPC failures and drops no pending
native outcome. Zero model/RPC calls. Bytes are not tokens; these are promising
context-packaging measurements, **not** a treatment-time or correctness win.
The prior53m04case used9ad86ff; it did not use this follow-up milestone.

Focused projection/recovery/admission tests passed. A full-suite check initially
found the expanded skill exceeded its8KiB inline guidance bound (8,987B), which
would force extra policy/skill reads. Removed duplicated guidance, preserved
boundaries and exact operation contracts; final skill7,304B and validates.
Final full suite: **2,148passed**,79.18s, one existing Starlette/httpx warning;
`runtime/goal-bounded-views-final-full-tests.log`. Tests cover unchanged financial
cells, rank/order, nonuniform records, display/native coverage, oversized/novel
shape, exact hash-pinned detail, stale/missing corrections, unresolved outcomes,
zeroRPC local guards and CLI save/readback behavior in temporary workspaces.

Next executable speed work remains **early retained source/treatment judgments**
and final native scope/outcome deltas: current late text completion still authors
27KB and reselects facts. Do not infer classifications or automatically reuse
readiness. Let Sol retain each evidence-backed judgment while deciding/applying,
then select the pinned judgment at completion and explicitly amend changed
status/coverage/ambiguity. Preserve failed attempts without another classifier.
Combine that with bounded native source/field contracts and already-decided
invoice/bank relationship batches. Native report readiness must prevent redundant
unsupported export probes while keeping precise internal gaps and supported
preparation. Verify real mutation/source/alias/readiness requirements before
another candidate-first diagnostic; only a completed equivalent pair can prove
the threefold target. Whole-case model rerun pending; no unmonitored worker or
active campaign was launched for this read-only follow-up.
