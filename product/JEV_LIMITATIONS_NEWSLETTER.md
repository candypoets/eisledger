# JEV decision tree limitations newsletter

This journal gives engineering agents a durable record of decision-tree limitations, recurring causes, proposed fixes, and the evidence needed to close them. Read the current priorities before continuing JEV work; update it after each campaign, material discovery, or attempted fix. The priority index includes historical reports; the active checkpoint and dated detailed findings below supersede earlier provisional measurements. A proposed or unit-tested fix is not a claim of live resolution.

## Goal and acceptance evidence

The requested goal is to validate and improve the decision tree and its Sol operator so equivalent supported accounting work completes faster and with less model usage than a full Sol run, while preserving accounting correctness, evidence and durable recovery. The active JEV agent owns the goal and its existing replay work. Record the live goal state, campaign checkpoint and next action here when available; a long-running test or an exhausted budget does not establish completion.

Compare the same source inputs, Odoo starting state, required artifacts and unresolved exceptions. Report elapsed time, completed-work coverage, Jev calls, Sol calls, input/cached/output tokens, and API cost assumptions for each route. Separate queueing, extraction, decision calls, Odoo operations, exception recovery and final correspondence where measurable. Record model, image revision and cache conditions. A small packet or a focused probe is insufficient evidence of an end-to-end improvement; incomplete accounting cannot count as a speed gain. The user has not specified a numeric speed target or token budget.

## Current priorities

| Issue | Status | Evidence and recurrence | Next useful action |
| --- | --- | --- | --- |
| JEV-L001 Runtime advantage remains unproven | Open measurement gap | Verified original campaign: 7,520,961 hybrid input versus 5,704,974 historical full-Sol input; see cached/uncached/output receipt below. Initial state differs, so this is not a strictly matched baseline. | Retain receipts for the active replay and measure an equivalent full-Sol route. Attribute elapsed time before choosing an optimization. |
| JEV-L002 Repeated evidence retrieval and tax screening | Recurring; current status needs validation | [Reinforcement report](EVENT_REINFORCEMENT_20260922.md), Round 23: 443 evidence-retrieval calls, 408 tax-screening calls, 305 chart-navigation calls and 27 identical initial payroll packets in batch 19. Round 46 reports 318–1,167 Jev requests per account in the first fifth-email pass, with retrieval and paged tax choices dominating invoice-heavy jobs. | Group requests by decision node and evidence version; identify repeated unchanged inputs and candidate paging. Measure any reuse or projection change on complete jobs. |
| JEV-L003 Sol exception work and navigation may erase tree savings | Open hypothesis | [Hybrid operator instructions](../agent_context/hybrid/AGENTS.md) specify grouped exceptions, targeted inspection and a compact resume memo. The active pane is monitoring a replay and inspecting operator usage; no timing attribution has yet been added here. | Have the active agent retain observed shell/model usage, repeated reads, exceptional direct work and the exact operator/tree boundary. Compare routine and exceptional jobs separately. |
| JEV-L004 Final correspondence can dominate runtime | Historically recurring; fixes require current validation | [Reinforcement report](EVENT_REINFORCEMENT_20260922.md), Rounds 39 and 41–42: final Sol timeouts and reply-only recovery without accounting replay. Round seven later reports a 28 MB snapshot and a smaller current-run projection, longer outer timeouts and recovery of a valid completed draft. | Measure current drafting input and latency, confirm reply retry preserves native records and accounting attempts, and retain full evidence outside the working projection. |
| JEV-L005 Fixed points and fixture counts can conceal unsupported work | Open capability gaps | [Reinforcement report](EVENT_REINFORCEMENT_20260922.md), rounds six through eight: stock, payroll, opening-classification and loan-maturity corrections park as internal gaps. Native fixture equality does not establish their semantic completion. Round 46 explicitly reports no native contracts or payslips for the payroll account. | Enumerate every unresolved capability and its event/node, supported inputs, precise blocking operation and regression case. Complete unaffected work; never present internal gaps as missing client evidence. |
| JEV-L006 Evidence retention and harness defects recur | Recurring; several historical fixes | [Reinforcement report](EVENT_REINFORCEMENT_20260922.md), Rounds 24, 37, 41–42 and 46: reporting projections omitted required bookkeeping/envelope fields, retained extraction associations disappeared, and repeated attachments collided with immutable envelopes. | Keep separate issue records for independent causes; verify old evidence references, duplicate admission and complete immutable-envelope comparisons on the fresh replay. Do not mark historical failed campaigns as passed after a probe. |
| JEV-L007 Operator cannot directly select needed event fields | Fix implemented; end-to-end verification pending | On 2026-10-01 the active JEV pane reports a bank exception requiring a few statement fields, while inspection offered pages of a large event payload. It shows a JSON Pointer field-selection change in `src/eisledger/workflow_cli.py` and 15 passing focused tests. Durable focused-test receipts and exact checkpoint are attached below; no end-to-end pass yet. | Verify `inspect KEY --field /content/statement` retrieves exact requested evidence and reduces operator reads on the actual bank exception. |
| JEV-L008 Active hybrid replay exceeded an execution timeout | Investigating | On 2026-10-01 the active pane shows `subprocess.TimeoutExpired` for the Grandroute `codex exec --model gpt-6.1-sol` replay. Retained receipt establishes a 1,700-second timeout and failed document job; final operator usage is unknown because its completed receipt is absent. | Retain the full receipt, distinguish provider latency from operator work and host limits, and verify recovery without repeated ledger effects. |

## Recording and updating findings

Assign every newly discovered limitation a stable `JEV-L` ID. Split independent causes; add new occurrences under the existing ID when the evidence establishes the same cause. Record first/last observation dates and actual run/case references. Count distinct occurrences only from retained evidence; repeated polling of one failure is one occurrence. Distinguish observed symptoms, established causes and hypotheses.

Each detailed finding must include the affected decision node or operator command, trigger, expected and observed behavior, impact on correctness/time/usage, evidence locations, recurrence, current workaround, proposed fix, owner or unassigned status, next action, and closure test. Reference retained receipts and sanitized engineering evidence rather than copying client documents or credentials into this journal. Identify ephemeral evidence paths and preserve the relevant receipt before treating them as a durable handoff.

Use statuses `open`, `investigating`, `fix implemented`, `verified resolved`, and `reopened`. A fix is verified resolved only after its relevant end-to-end regression passes; keep failed attempts and previous occurrences. Distinguish client evidence gaps, Odoo capability/configuration gaps, tree defects, operator interface problems, provider problems and test-harness defects. Record all newly found limitations, including unaffected work and issues outside the active fix scope.

## Issue update template

### Issue title

- ID and status:
- First observed and last observed:
- Node or operator command and trigger:
- Expected behavior and observed limitation:
- Evidence and distinct occurrences:
- Correctness impact, elapsed time and token/call impact:
- Established cause or hypothesis:
- Workaround and proposed fix:
- Owner and next action:
- Verification required and actual result:

## Edition for 2026 10 01

The user requests goal-based JEV follow-through and a newsletter that future agents can use to identify recurring limitations and eventually fix them. Speed and model usage are central concerns. The clean GrandRoute replay failed its document-job timeout and remains retained for recovery. Restart recovery and exact field selection have passing focused tests; provenance projection reduces retained invoice request bytes by approximately 27%. Detailed evidence and missing findings follow. None demonstrates a completed runtime improvement.

## Active checkpoint — 2026-10-01

Owner: current JEV engineering agent (`/root`). Codex goal created on this thread and **active**: improve and validate the existing JEV decision tree and hybrid Sol operator so equivalent supported accounting work completes faster with less model usage than full Sol, preserving correctness, tenant isolation and durable recovery; continue retained checkpoints and maintain this journal. No goal token budget is set. Completion has **not** been achieved.

The clean retained GrandRoute campaign is `/srv/eisledger-jeff-test-library/benchmarks/20261001-compact-hybrid-grandroute/grandroute`, tenant `tnt_1d94e003ed7e4599c5a4`. Onboarding `job_cd281d8c7a124a709ed5` succeeded; document job `job_ed170a792dff408aad3e` failed at the 1,700-second Codex subprocess timeout; the third source email was not admitted. No agent-job containers were running at this checkpoint. Its existing `internal/operator-state.json` records posted/reconciled work, active key `186ec0fabab7`, vehicle treatment, rejected VAT evidence and next native-account discovery. This memo is an operator assertion, not a substitute for native readback. Preserve ledger/workspace state; reconcile native outcomes and outstanding uncertain operations before any retry. Do not launch a fresh campaign or restart an active replay to apply a patch.

Immediate next actions: finish restart recovery tests; retain deployment status separately from unit results; review the failed job's native state and pending events through exact field selection; recover supported remaining work from this checkpoint without duplicate writes. Obtain a completed, matched comparison before claiming any savings. Current JSON Pointer and restart-preservation changes are **not deployed**. Earlier persistent cache, compact work-list and publication changes were deployed before the clean campaign; the changed compaction scope is unverified.

### Measurement receipt and comparison

Evidence locations are private engineering-library references, not attachments to this repository:

- Original completed campaign: `/srv/eisledger-jeff-test-library/benchmarks/20261001-hybrid-grandroute/grandroute/{hybrid-report.json,ledger-final.json,manifest.json}`. Historical main sources: `job_c53935012f18490da012`, `job_69eb77b6f19147a79ba7`, `job_3bf87cf0448945349d71` under `/srv/eisledger/jobs`. Hybrid counterparts: `job_7199e1756574485fa4c3`, `job_5dce2c845a3448bbbf0e`, `job_9820727511e442b7918d` under `/srv/eisledger-jeff-test/jobs`.
- Clean failed campaign: directory above, `manifest.json` and corrected `compact-report.json`; raw model traces in the corresponding test job directories. Its report's recorded usage is incomplete and early shell counts are not final.
- Invalidated intermediate campaign: `/srv/eisledger-jeff-test-library/benchmarks/20261001-tight-hybrid-grandroute/grandroute`. Job `job_99f3c357123f46178522` suffered overlapping workers and corrupted trace; aggregate usage cannot be trusted. Earlier jobs retain their individual completed receipts.
- Durable diagnostics: `/srv/eisledger-jeff-test-library/benchmarks/20261001-hybrid-diagnostics/` retains clean timeout log, intermediate controller logs and focused Node test receipts. Raw evidence stays in private tenant/job state. Current Python verification receipt will be added here.

| Route, original campaign | Input including cached | Cached input | Uncached input | Output | Coverage / elapsed evidence |
| --- | ---: | ---: | ---: | ---: | --- |
| Historical full Sol, three threads | 5,704,974 | 5,403,008 | 301,966 | 30,427 | Historical job-time results; initial onboarding state differs from fresh hybrid. Not a perfectly matched experiment. |
| Hybrid Sol operator | 5,956,644 | 5,660,800 | 295,844 | 34,952 | Operator phases approximately 157 / 654 / 814 seconds from trace file timestamps; not complete end-to-end timing. |
| Hybrid Jev, 175 calls | 1,372,409 | 0 reported | 1,372,409 | 126,995 | Account, tax, retrieval and source decisions. |
| Hybrid Gemini, 9 calls | 85,171 | 0 reported | 85,171 | 14,577 | Provider receipt reports $0.0427266675; no other price assumptions applied. |
| Hybrid batch Codex, 7 threads | 106,737 | 50,176 | 56,561 | 832 | Independent batch payment interpreters. |
| **All recorded hybrid models** | **7,520,961** | **5,710,976** | **1,809,985** | **177,356** | 13 posted / paid invoices, 20 bank lines / 17 reconciled; semantic exceptions retained. No speed or cost advantage established. |

Codex `turn.completed` usage is cumulative within a thread: use thread maxima, never sum resumed snapshots. `scripts/summarize_codex_usage.py` implements this. Zero reported cache for provider receipts is not proof that upstream caching is impossible. Failed threads without a completed usage receipt are **unknown**, never zero.

The clean campaign's successful onboarding alone used 365,072 input / 301,056 cached / 64,016 uncached / 5,107 output tokens and 23 shell calls. That does not improve on the earlier onboarding's 357,532 input. The timed-out document operator lacks a completed usage receipt. Its trace exceeded forty shell interactions; exact aggregate must be reconstructed before attribution. The partial report's 887,073 recorded input excludes that operator's missing usage and cannot be compared to a completed route.

## Detailed findings and attempted fixes — 2026-10-01

All entries below are owned by the active JEV agent. First/last observation for this edition is 2026-10-01 unless historical evidence is identified above. A unit pass does not close an end-to-end performance issue.

### JEV-L001 — No demonstrated end-to-end advantage

- Status: **open**. Recurrence: original completed campaign plus two unsuccessful optimization campaigns.
- Established evidence replaces the initial user-only estimate: 7.52M hybrid input versus 5.70M historical Sol; operator uncached input is almost unchanged and extra tree calls add substantial work. Starting-state mismatch and incomplete phase timing prevent a strict performance conclusion.
- Impact: user goal unmet. Fix/next action: compare identical inputs, starting ledger, completed outcomes, exception coverage and artifacts; attribute queue, extraction, tree, native operations and operator separately. Verification: no matched faster/cheaper complete replay yet.

### JEV-L002 — Identical pure decisions repeated across runner invocations

- Status: **fix implemented**, end-to-end gain unverified. Historical recurrence in index remains; original GrandRoute has 27 filing calls over only seven packet hashes (counts 5,5,5,3,3,3,3), plus four identical balance packets. Its 36 invoice-context packets are distinct, so caching cannot explain away those calls.
- Established cause: previous memo lived only within one runner invocation. Fix: hybrid tenant-local pure-source cache keyed by the entire packet/version; failed/native/account/tax decisions are not cached. Account/tax wire projection removes repeated Gemini fingerprints, retaining facts, quotes and normalization explanations.
- Evidence: `jev_context_reuse.mjs` and tests; retained 67 packets measure 1,140,255 → 833,775 bytes (26.878% reduction). Clean campaign has one balance call and recorded reuse; incomplete work prevents a total saving claim.
- Next/verification: completed replay must show reuse with unchanged evidence and miss on changed company facts. Focused tests pass; byte reduction is not runtime evidence.

### JEV-L003 — Fewer tools do not imply fewer model tokens

- Status: **investigating**. Original operator 164 shells; first-document job 96 calls. Intermediate completed first-document job used 30 shells but 2,327,865 input tokens, only about 11% less input than its original counterpart.
- Cause established: repeated turns carry cached history; reducing call count alone did not remove the working set. Hypotheses: bulky native outputs, retained context and compaction reloads amplify this. No attribution yet to a single dominant cause.
- Fix: compact exception work-list, grouped native operations, selective evidence, durable resume memo; arbitrary call targets removed. Next: trace input growth, repeated output and actual native work per turn. Verification remains incomplete.

### JEV-L004 — Correspondence working-set inflation

- Status: **open**, historical evidence retained in index. User/session report: GrandRoute final correspondence read about 11 MB, emitted about 1.3 MB over ten shell reads and accumulated 858,220 input tokens. This earlier report needs its raw receipt attached before treating the numbers as independently remeasured here.
- Current hybrid combines recovery and reply in one operator; ordinary production final correspondence remains outside scheduler loops. No evidence that combining alone solved consumption.
- Next: retain a separate completed reply-phase attribution and verify retries preserve existing native work. Avoid rereading successful event history; preserve full evidence outside the working projection.

### JEV-L005 — Coverage includes native exception work, not just invoice counts

- Status: **open capability/verification gaps**. Original hybrid recovered margin-tax, inventory release, property capitalization and source payroll bookkeeping through native Odoo. Source payroll bookkeeping does not establish calculated contracts/payslips.
- Retained outcomes: 13 posted/paid invoices; VW margin VAT 435.90, Peugeot 523.08 versus source 522.86 discrepancy retained; three unmatched loan lines require supported principal/interest evidence. Zero aggregate closing stock alone does not prove every source disposition is correct.
- Next: native per-record readbacks and exception trail for each treatment. Preserve missing evidence separately from an adapter capability gap. Historical unsupported payroll/report operations remain open until demonstrated; no fabricated completion.

### JEV-L006 — Evidence and campaign projections can mislead

- Status: **open**, historical independent causes retained in index. New occurrence: copied reporter notes incorrectly claimed canonical-path repair in the clean campaign; report status and early shell counts lagged final failure.
- Established cause: campaign-specific reporting reused earlier notes/snapshots. Fix: clean `compact-report.json` now labels `failed_incomplete`, missing operator usage and no repair. Invalidated trace is excluded from valid totals.
- Next: regenerate terminal reports only from retained receipts, preserving missing usage and corrupt trace diagnostics. Verification: corrected clean report, not a successful replay.

### JEV-L007 — Event monolith forces irrelevant inspection

- Status: **fix implemented, not deployed**. One retained clean bank exception exposed 167 JSON fragments; operator navigated offsets to find a few statement fields. This adds turns and context without advancing accounting.
- Established interface defect: section/page reading lacked exact field selection. Fix: `inspect KEY --field /content/statement` and repeatable JSON Pointers, overview field sizes, exact lossless selection with paging only when required.
- Evidence: `workflow_cli.py`, `test_hybrid_workflow.py`, clean job trace. Next: apply in retained recovery and measure necessary reads; tests verify exact fields/escaped pointers and avoid expanding 293-row provenance. Live speed improvement unverified.

### JEV-L008 — Aggressive compaction experiment timed out

- Status: **investigating**. One clean document attempt exceeded 1,700 seconds, versus about 654 seconds for the original operator phase (timestamp estimate). No completed operator usage receipt; no speedup.
- Established facts: command used total-context `model_auto_compact_token_limit=24000`; navigation and native work continued until timeout. Repeated compaction/reload as cause is a **hypothesis**, not proven from receipt.
- Proposed experiment: growth-after-prefix compaction scope, preserving compact memo; scope change is supported by installed Codex but not deployed/live tested. Next: examine trace compaction and native state before retry. Do not present threshold as a hard token cap or cost guarantee.

### JEV-L009 — Coordinator restart duplicates accounting workers

- Status: **fix implemented, not deployed**. One invalidated campaign, with multiple overlapping worker starts within the same follow-up job `job_99f3c357123f46178522`.
- Established cause: startup requeues running jobs; runtime created another worker while the earlier container survived. Shared trace opened for overwrite, leaving NUL holes and missing thread data; competing drafts failed durable finalization. Usage from this campaign is unreliable.
- Fix: adopt the uniquely labelled matching worker, validate workspace/job mounts, preserve existing original `job.json` and AGENTS instead of regenerating them; duplicate workers stop further creation and remain for inspection. No tenant Docker authority added.
- Evidence: invalidated campaign traces/controller logs, `runtime.py`, `service.py`, `test_runtime_recovery.py`, service preservation test. Next: safe dedicated restart regression after paired deployment, never by restarting current work. Mock tests pass; live restart recovery not yet verified.

### JEV-L010 — Publication races with ordinary event completion

- Status: **fix implemented**, deployed; full replay verification pending. One intermediate document run hit publication rejection after referenced events finalized between enqueue and dispatch.
- Established cause: publish assumed every referenced key still needed resolution. Fix: verify retained event/native evidence; preserve already-finalized keys as provenance without reopening them; resolve only eligible outstanding keys. Ambiguous/missing keys and actively executing conflicts still fail precisely.
- Evidence: `operator_tool.mjs` and race test; operator repaired intermediate payload manually before this fix. Next: actual retained exception publication without a second repair. Unit regression passes.

### JEV-L011 — Valid receipt rejected for noncanonical local location

- Status: **fix implemented**; code-only recovery verified in intermediate onboarding `job_cec842f1136440148ed1`.
- Established cause: finished Sol output referenced a root workspace receipt outside canonical artifact folders. Strict path validation failed despite matching durable bytes.
- Fix: copy existing in-workspace SHA-matching receipt to `internal/operator-evidence`, rewrite result reference, reuse finished model checkpoint; wrong hashes/external files are not adopted. No additional model work needed.
- Evidence: `hybrid_workflow.py`, focused test, retained onboarding trace and repaired result. Next: preserve this regression; clean onboarding succeeded without invoking the workaround. Performance claim excludes manual repair delays.

### JEV-L012 — Read-back incorrectly invalidates report epoch

- Status: **fix implemented**, deployed; isolated live effect unmeasured. Original workflow revision included ordinary Odoo read receipts, making readback appear like new ledger mutation and triggering refresh work.
- Established code cause: hashing all receipts rather than dispatched mutations. Fix: ignore known pure native reads/company-context operations; unknown/potential writes, including uncertain dispatched writes, still dirty the epoch.
- Evidence: `workflow_cli.py` and tests. Next: count actual refreshes/native changes in completed replay. Unit tests distinguish read and uncertain create; no measured end-to-end saving yet.

### JEV-L013 — Simulation/company evidence not consistently available to operator

- Status: **investigating**. Clean operator memo records rejected VAT `LU32847651` and simulation true; intermediate document operator also spent work on rejected VAT/native partner repair. Native constraint rejection is expected; it must not abort unrelated supported work.
- Established symptom: tenant fixture mode and supplied identity facts did not reliably yield usable native company context at the point of decision. Exact contribution of prompt versus company handler/context projection remains a hypothesis.
- Next: compare supplied job context, persisted hints and actual native company/partner fields; explicitly preserve simulation evidence and rejection reason; test continuation and replay without a second full manual audit. Do not silently imply VAT validity outside authorized fixture mode.

### JEV-L014 — Imported bank source still has unresolved source-balance decision

- Status: **investigating**. Original campaign repeated the same balance selection four times and retained a pending bank exception despite native transaction work. Clean campaign operator needed statement fields and native bank inspection; it did not settle.
- Cause not yet established: distinguish incomplete source-balance evidence from parser failure, already imported source and stale event status. Pure cache removes repetitions but cannot resolve an unsupported answer.
- Next: inspect exact source/header/statement/native balance fields, preserve uncertainty, resolve only through verified native operations. Verification: no isolated complete retained-bank recovery yet.

### JEV-L015 — Benchmark polling interrupted by deployment

- Status: **open harness limitation**. Intermediate controller hit connection reset during paired deployment and resumed polling the same job; subsequent duplicate workers are tracked separately under L009.
- Established cause: deployment restarted HTTP application during live test. Impact: distorted elapsed time and invalid campaign; not an accounting/model failure.
- Workaround/next: apply image updates only after checking active workers and controllers; preserve existing attempt IDs and model/image revisions. Dedicated paused-or-finished regression required; no interrupted campaign is recast as passed.

### Verification checkpoint

`tests/test_runtime_recovery.py`, `tests/test_hybrid_workflow.py` and `tests/test_service.py`: **33 passed**, using temporary workspaces and mock Odoo. Receipt: `/srv/eisledger-jeff-test-library/benchmarks/20261001-hybrid-diagnostics/python-recovery-tests.txt`. This verifies worker selection/mount isolation, preservation of recovered job inputs, exact event-field reading and ordinary service behavior. It does not establish live restart recovery or improved runtime. No deployment or new replay was started for this checkpoint; goal remains active.

### JEV-L016 — Stale brief reintroduces completed exception work

- Status: **fix implemented**, deployed on 2026-10-01. Cause established in `workflow_cli.py`: `brief` loaded only the previous batch snapshot, although `record` can finalize cases afterward. This could present resolved work as outstanding until another batch run; the time/token contribution is not isolated.
- Fix: reconstruct exceptions and outcome events from current durable buckets; keep original source inventory/evidence. Do not claim this read is a new settlement. Unit regression covers finalized removal, changed pending reasons and newly failed events.
- Next/verification: retained GrandRoute recovery should use the live work-list and avoid revisiting completed writes; no end-to-end result yet.

### JEV-L017 — Retrying incomplete operator erased attempt receipts

- Status: **fix implemented**, deployed. Cause established in `run_hybrid_job`: a new incomplete-job attempt opened the same trace and stderr with `w`, replacing evidence needed to account for failed usage and diagnose uncertainty.
- Fix: append independent thread traces; usage summarizer reports each unfinished thread even when a later thread succeeds in the same file. One thread's completed receipt cannot fill another thread's missing usage.
- Verification: regression with a timed-out thread plus successful retry passes. Retained recovery starts a new independent attempt; historical missing usage remains unknown. Actual provider usage for killed threads still needs provider-side receipts if available.

### Recovery checkpoint update

Paired deployment completed with no active agent workers: application image `sha256:e23626614c3a1630024e85c0ff53e2ef870f835f332be2c356534bd837a10a5e`, vault `sha256:b78ef44123be5172e7e7bba208f4156d958031d0e35c380b22b8a3a73e468109`. Exact field selection, restart preservation, live work-list and append-only traces are now deployed. Codex uses default compaction; the unverified growth-after-prefix proposal was **not** adopted. Focused Python tests: **37 passed**, receipt `python-retained-recovery-tests.txt` in the diagnostics directory.

Native readback saved as clean campaign `ledger-timeout.json`: **three** posted invoices, two paid, 20 bank lines, zero bank statements. This corrects the earlier provisional count of four invoices; the memo itself reported three. Pending bank event explicitly says source balances missing; do not invent opening/closing balances. Operator trace reconstruction: 42 completed shells and 207,532 output bytes; there is no completed usage receipt. Retained failed job `job_ed170a792dff408aad3e` is being retried in the same tenant and ledger, with logs appended and test mock delivery. Controller receipt: diagnostics `retained-recovery.log`. This is recovery from partial work, **not** a fresh matched performance baseline.

### JEV-L018 — Fiscal dating rejects the active visual extraction format

- Status: **fix implemented, not deployed**. Recurrence: four invoice/charge documents in the retained GrandRoute job; a fifth pending bank period has no matching accepted evidence and remains distinct.
- Established cause: `downstreamDocumentDates` requires text hashes and exact OCR byte offsets for every fact. The Gemini pipeline instead emits accepted canonical dates with document/source identity, page/image fingerprint, printed quote and normalization provenance. Invoice posting consumes that format successfully; archive dating incorrectly parks the same supported dates as `fiscal_period_resolution_required`.
- Fix: reuse accepted image-backed dates from matching downstream events, retaining image/page/quote provenance and source identity. No new OCR/model call; legacy byte-span checks remain applicable to legacy facts. Invalid calendar dates or another document's provenance do not resolve a period.
- Evidence: `document_period.mjs`; diagnostics `retained-period-probe.json` is a read-only probe against the actual registry and resolves four source dates to 2026 April/June. The bank period remains unresolved. Unit tests cover visual reuse, invalid dates, mismatched identity and existing legacy behavior.
- Impact: unnecessary internal exceptions sent to Sol, repeated native/source discovery and potential incorrect client questions. Runtime saving is not measured. Next: finish current recovery before paired deployment; then drain the retained registry through ordinary dependency notifications. Never edit old envelopes or mark the bank source resolved without evidence.

### Live recovery observations

Isolated Docker adoption regression **passed** in 8.21 seconds, receipt `live-worker-adoption.json`: runtime adopted the sole already-running labelled worker and consumed its result; no Odoo access or existing accounting replay restart. This verifies actual Docker adoption, not the full coordinator crash/restart lifecycle.

The retained accounting recovery is still live (worker `crazy_meninsky`, independent Sol thread `01a0f773-cc37-7512-8605-9d160a7eb164`). It exceeded sixty shell interactions while handling classification, native reconciliation, company/report configuration and opening capital entries. No complete token receipt yet. Selective bank-field reads produced a 278-byte answer, but that local reduction does not establish aggregate savings. The current operator still loads several full skill/reference documents and discovers contracts by multiple metadata calls; track this under L003, not a completed optimization.

### Exact continuation checkpoint

Read `recovery-job-state.json` / HTTP job state and Docker label `com.eisledger.job=job_ed170a792dff408aad3e` before further action. At last confirmed live observation this same recovery had 76 completed shells, 277,712 output bytes and no completed token receipt. Observer `/tmp/observe-retained-recovery.py` polls this exact job (never requeues it); after authoritative terminal state it saves `recovery-report.json`, `ledger-recovery.json` and updates manifest recovery status. Its durable log is diagnostics `recovery-observer.log`; accounting controller log is `retained-recovery.log`. Transient HTTP errors are observation errors, not permission to restart.

Next: inspect terminal native/usage receipt, including unfinished prior thread; then deploy the tested image-backed period fix only after workers stop. The five focused period tests pass, including legacy byte-span and fiscal-boundary tests, receipt `visual-period-tests.txt`. Do not confuse the successful read-only four-document probe with published period outcomes. After retained recovery is verified, run a fresh equivalent complete comparison with matched starting state; report full extraction/tree/operator usage and elapsed time. Goal remains active and savings unproven.

### Retained recovery completed — 2026-10-01

Job `job_ed170a792dff408aad3e` succeeded in **772.31 seconds**. Completed recovery operator thread: **2,530,001 input / 2,413,440 cached / 116,561 uncached / 16,123 output** tokens, **77 shells / 277,901 output bytes**. Native readback `ledger-recovery.json`: four posted invoices, all paid, 20 bank lines, 25 moves total, zero bank statements. Showroom/vehicle/capital corrections and exact residual risks remain in job result/native evidence. This is supported recovery progress, not a valid total savings comparison: prior 1,700-second attempt still lacks its token receipt. Append-only accounting retains that missing thread explicitly.

No worker remains for this job. The source follow-up email has not been admitted yet; manifest now records recovered success and `ready_for_remaining_email` rather than silently dropping the failed history. Final result requests genuinely missing documents referenced by bank activity, while retaining native VAT and report configuration gaps. It signs “Eisledger” rather than Jeff; correspondence tone/identity remains a separate limitation under the existing correspondence issue.

### JEV-L019 — Imported bank dates invisible to fiscal dating

- Status: **fix implemented**, deployment pending. Same retained bank document as L018's fifth period blocker, but independent adapter compatibility cause.
- Established cause: date reuse queries only `bank_statement.mapped`; the current adapter emitted `bank_statement.imported`. Its source fact quotes a full verified PDF row plus the literal date, while the old reader expects the byte span to contain the date alone.
- Fix: accept native-readback-matching dates from imported row evidence when full row bytes/source hashes match and contain the literal field. Preserve original provenance; date availability does not establish statement opening/closing balances or completion. New immutable dependencies include imported outcomes; existing subscriptions are unchanged.
- Verification: dedicated native-row date regression passes, including an ambiguous slash literal with already-established DMY convention. Next: read-only retained probe, paired deployment after no active workers, ordinary wake/replay and verify archive outcome. No new model call or opening balance invention.

### JEV-L020 — Native company context omits available identity/configuration

- Status: **fix implemented**, deployment pending. Retained operator repeatedly discovers company registry, address and VAT filing regime after receiving a minimal name/VAT/country context.
- Established code cause: `company_context` requests fiscal fields only, although native identity/context fields are already installed. Contribution to Jev abstention or total latency remains unmeasured.
- Fix: request installed registry/address/partner/filing-regime fields through the existing metadata and company read, expose them to operator and tree. No additional discovery RPC or invented manager/activity facts; absent fields stay absent.
- Verification: mock test verifies selected installed fields and preserved native values. Next: native readback and remaining replay; measure whether this removes rediscovery and changes classifier decisions rather than assuming it does.

Trusted fixture handling: earlier explicit user authorization allows printed fake VAT values to be used normally in simulation. The hybrid prompt now describes Odoo's supported `no_vat_validation` context only when the coordinator-owned profile enables simulation. The email cannot enable that instruction. This records fixture evidence without inventing a replacement VAT ID; production behavior is unchanged. Focused regression covers the trusted-profile boundary. Native use is not yet verified.

### JEV-L021 — Historical main baseline has materially different state and model

- Status: **open measurement defect**. Established from main onboarding result and `codex-model.json`, not a hypothesis: main had 42 moves, including 25 posted Coiffure invoices, and ran `gpt-5.6-sol`. Hybrid began in a fresh GrandRoute ledger and runs `gpt-6.1-sol`. Retiring old company activity is additional/different work; “just a different company name” understates this confounder.
- Evidence: `/srv/eisledger/jobs/job_c53935012f18490da012/result.json`; main document job `codex-model.json` explicitly records requested model `gpt-5.6-sol` and eight images. Main production's currently installed execution profile agrees. Historic token measurements remain real but cannot establish an equivalent-work speed ratio.
- Fix under preparation: simulation-only `sol-baseline` comparator using the same application/agent image, model/effort, source preparation and result contract as hybrid; no JS delegation. Provision both ledgers fresh; never use existing client databases as templates. Preserve the same requests and preparation coverage.
- Verification: comparator boundary/result-checkpoint tests and context/runtime tests **26 passed** (`comparator-unit-tests.txt`); agent resource validation passes. Comparator is **not deployed** while remaining GrandRoute replay is active. No matched live run has started; no performance claim.

### Current continuation — remaining email

Paired date/context deployment: app `sha256:ca5df7e2f0b6acddc869d93cf4f733e2ffa3c71e4f3eb284212098dd1dcccbdb`; vault `sha256:4a1f55180c42a2c315f00a295fa983cc518ddcd539b30a524cc0962b179b7b0f`. Context/recovery Python suite: 44 passed. Period tests: six passed. Read-only retained bank probe now accepts all 20 native-verified movement dates and assigns March–June 2026, while still preserving the separate missing statement opening balance (`retained-bank-period-probe.json`).

Source follow-up `job_3bf87cf0448945349d71` admitted as **`job_a6e0ea03ef854dbc9a01`** in retained tenant `tnt_1d94e003ed7e4599c5a4`. Controller `remaining-email-controller.log`, session 31554, continues this exact job; do not restart it. Inspect authoritative HTTP/Docker state before deploying the comparator. Next: native period outcomes and remaining accounting coverage, complete model/tree receipts, then deploy comparator only after worker completion and run the fresh matched campaign. Goal remains active.

### Terminal remaining-email result — 2026-10-01

`job_a6e0ea03ef854dbc9a01` succeeded from 12:56:07.796787 to 13:20:05.466297 UTC (**1,437.67 seconds**). Operator receipt: **4,507,027 input / 4,374,784 cached / 132,243 uncached / 24,061 output**. This is slower and larger than the original follow-up operator; no gain is claimed. Native final state has **10 posted/paid invoices and two draft margin sales**, not 12 posted invoices. VW private acquisition was recorded through a journal instead of a supplier bill; compare its native substance, not invoice-count equality. Margin sales GRM-2026-0037/0042 remain drafts and unreconciled. Source balance and loan-allocation gaps remain; company VAT/RCS were finally persisted in the authorized simulation. Precise native/result evidence: retained campaign `ledger-final.json`, third job `result.json` and trace. Campaign controller ended; no existing replay was restarted.

L018/L019 verification evidence: diagnostics `published-retained-periods.json` captures the five earlier period events, their durable buckets and newly emitted period outcomes with actual current-run provenance. Check this before claiming closure; newly created period exceptions for other documents are independent cases, not recurrence of the fixed provenance-format issue.

### JEV-L022 — Operator mistakes lack of a dedicated model for lack of native representation

- Status: **investigating**. Latest run says margin calculation is unavailable and leaves two sales drafts. Original successful hybrid used ordinary source-backed invoice components with configured native VAT-inclusive tax: untaxed printed purchase-price component plus printed gross-margin component. It did not require a model named “margin”.
- Evidence: original follow-up `hybrid-events.jsonl` commands create native invoice lines from printed DOC15/16 amounts (9500 + source margin 3000; 14200 + source margin 3600) and verify Odoo tax output, retaining Peugeot's source-tax discrepancy. New result cites missing margin capability. The broader cause is not proven: Gemini/schema may omit auxiliary source pricing facts, operator may lack the operation recipe, or both. Do not independently subtract prices to fabricate the absent component.
- Next: compare complete source pages and structured extraction for the drafts; establish whether those source-stated pricing components reached the operator. Document supported native representations in shared accounting guidance only from actual source facts. Verify native source totals, VAT reporting tags and retained discrepancies before posting. Missing capability names alone are insufficient evidence of an internal calculation gap.

### Fresh matched comparison now live

Comparator is deployed only as an opt-in simulation route; production remains on its configured JS scheduler. Both fresh ledgers were verified empty (zero moves, bank lines, statements and payments). Same 25 original attachment bytes / three email bodies, same preparation policy, application and agent images, and model `gpt-6.1-sol`. Both run with trusted `EISLEDGER_OPERATOR_REASONING_EFFORT=low` as an experiment; normal default remains medium. Low reasoning is not assumed correct or faster; native coverage and artifacts must match.

- Durable campaign: `/srv/eisledger-jeff-test/benchmarks/20261001-matched-sol-hybrid/results`.
- Full Sol: tenant `tnt_8ebedced5182130d805d`, first job `job_e05227c464b347e6ae5a`.
- Hybrid: tenant `tnt_e5fcfa86cc4e76453f4e`, first job `job_4e5289e64f58455f9167`.
- Controller: `scripts/benchmark_native_vs_hybrid.py`, session 12439; durable log diagnostics `matched-comparison-controller.log`. It observes an existing running job and never retries a failed one automatically.
- Paired deployed app: `sha256:9fb765c47c347ef3325667ae11dfcb0c4a3acfd2a91e56a07ae3d655f7ed437a`; vault `sha256:c7e5aed0cfb500e06b00dc39c6e7ff74af568066bf2f29eba2818ef0e9502219`.
- Comparator/context boundary tests: 27 passed, receipt `comparator-unit-tests.txt`. Resource validation and diff check pass. Both routes confirmed live in separate agent-job containers; do not deploy/restart while active.

Goal remains active. Next action: observe these exact jobs and successive source steps, retain completed model/tree usage including cache/output and missing attempts, normalize native accounting comparisons by source reference/account code/tax treatment, and audit reported preparation/exception coverage. No partial low-effort run is counted as a speedup.

### JEV-L023 — Comparator falsely claims tools absent without checking installed locations

- Status: **fix implemented, not deployed**. Full-Sol comparison second job `job_1b419ba8a1e94b1a945a` finished a valid reply in 148.54 seconds but posted nothing, claiming Odoo tools/accounting skills absent. They exist in the same image and were used by its preceding job; the third job finds and invokes them again. This is missing work, not an accounting speed result.
- Established cause of discovery failure: comparison instructions name the skills/tools without their installed paths. The model searched /workspace and /run/job only, then inferred absence. Low reasoning as a contributor is a hypothesis. Native availability itself is not a host/permission problem.
- Fix: explicit executable and absolute skill paths in both comparator AGENTS and prompt, plus verify those commands before declaring absence. Regression asserts paths reach the model. No active worker restarted; patch awaits safe paired deployment.
- Next: audit terminal native coverage of the whole source sequence. The third job may recover earlier omissions from retained files, but a valid reply alone cannot establish completed accounting. Preserve these failed claims and their usage; if the route remains incomplete, recover retained work rather than recasting it as a fast baseline.

Period closure clarification: the five earlier period events are finalized, but their expected child period outcomes are absent in `published-retained-periods.json`. Sol resolved them through generic native publication. Therefore **L018/L019 are not end-to-end verified resolved** despite passing read-only probes. Current generic `respectOperatorResolution` wraps every handler and finalizes referenced stages without emitting their required successors. This is a scheduler/dataflow defect, not a missing client input; investigate separately under L024.

### JEV-L024 — Generic operator completion swallows stage successors

- Status: **investigating**. Five original `document.period_required` events became finalized through verified-native publication, with no `document.period_resolved` outcomes. Ledger posting proof does not itself supply archive fiscal facets.
- Established code cause: `respectOperatorResolution` finalizes any referenced kind and returns, bypassing the handler's successor enqueue. Direct native bookkeeping can replace a ledger operation, but other stages still require meaningful durable outcomes. The finalized bucket cannot stand in for those outputs.
- Evidence: `operator_tool.mjs` wrapper, all-handler wrapping in `event_catalog.mjs`, diagnostics `published-retained-periods.json`. Potential analogous impact on other stages remains unverified; do not claim every kind is broken without inspecting its outcome contract.
- Next: distinguish native completed operations from stages requiring downstream propagation; preserve old immutable envelopes and publish current-run outcomes with actual evidence. Do not reopen finalized old work or merely finalize more keys. Verify period outcomes, archive placement and downstream artifacts, not only absence of pending events.

### Continuation checkpoint — 2026-10-01, 14:20 UTC

Goal remains **active**, without a token budget. Root owns this journal. Fresh matched controller continues its existing hybrid follow-up **job_8a979a3a5d704d90b82b**, tenant **tnt_e5fcfa86cc4e76453f4e**, with no restart or deployment. Full Sol finished all three source steps. Its second step falsely claimed missing tools; the third recovered the retained invoices. Native final readback: **13 posted/paid invoices, 20 bank lines, one statement**; the margin sales contain native VAT 435.90 and 523.08, with the latter source discrepancy retained. Native preparation artifacts exist, but their completeness and semantic equality with hybrid remain unverified.

Full Sol receipts: **6,539,486 input / 6,212,736 cached / 326,750 uncached / 27,830 output**, three completed threads, **68 shell calls / 449,608 output bytes**. Sum of per-job processing time **1,523.36 seconds** excludes initial provisioning. Evidence: matched campaign `sol-baseline/ledger-final.json`, job `job_7a1bdd078ee646f0b64c/result.json`, diagnostics `matched-sol-baseline-usage.json`. No hybrid gain is claimed while its final step is running. Future comparator output now names execution completion separately from `equivalent_work_verified:false`; the already running controller uses the previous label and must be annotated when terminal, not restarted.

L024 prevention implemented locally: `document.period_required` always executes its real handler rather than accepting ledger proof as source dating. Correspondence keeps unresolved period work visible even if native publication names it as resolved. Unit regression verifies successor emission despite native resolution; combined publication/period suite **10 passed**, receipt `operator-publication-regressions.txt`. This is **not** closure: five previously finalized stages still need new evidence-backed outcomes; other stage contracts require audit. Changes are not deployed while the comparison worker runs.

L022 guidance now explains the general native representation principle in `skills/odoo-accounting/references/record-operations.md`: missing dedicated models do not prove inability; explicitly printed taxable/untaxed pricing components may be native inputs, with Odoo computing tax and reporting effects. No missing component may be derived by independent arithmetic. Live use of this guidance remains unverified.

### JEV-L025 — Repeated source publication collides with immutable archive envelopes

- Status: **fix implemented locally; not deployed**. Recurs across the retained follow-up and fresh matched hybrid follow-up.
- Established cause: publisher emits a stable source archive ID again with a different current email case/run tag. Registry correctly rejects the conflicting immutable envelope. A new native outcome needs current-run provenance, but the original archive envelope retains its creation provenance.
- Evidence: fresh hybrid `job_8a979a3a5d704d90b82b/hybrid-events.jsonl`, inspection key `7d82256b3b88`, explicit `Event operator:archive:… already exists with a conflicting envelope`; source is retained under document `eddd302133f4e588c179e4789cf649d75758ef7483ab7b5b24fca035af8c7587`. This failure forced further inspect/publication/settlement calls. Exact marginal tokens/time are not yet attributable.
- Fix: reuse the existing archive envelope and publish the new verified native outcome with its own current-run tags. Do not rewrite the old event or recopy an unchanged source solely for publication.
- Verification: regression publishes the same source from two different email cases, checks unchanged original envelope and a new current-run native outcome; **passes** in the 10-test suite. Next: paired deployment only after active jobs finish, then retained publication retry and verify current artifacts without repeating ledger writes.

### JEV-L026 — Routine tax path posts ordinary VAT on a source-backed margin sale

- Status: **open correctness and performance defect**. Related to L022, but this concerns an incorrect automated posting rather than the operator's capability diagnosis.
- Evidence: matched hybrid follow-up native move **43**, ref **GRM-2026-0042**, posted/paid with ordinary included VAT **2,586.32**. Source-backed margin treatment in full Sol/native earlier run produces **523.08**, retaining the printed **522.86** discrepancy. Hybrid operator detected the incorrect treatment and created posted reversal **44**, unmatching/restoring the bank line. Evidence is in that job's `hybrid-events.jsonl` and native readback commands.
- Established failure: ordinary tax selection/recording admitted this sale and correct gross total did not establish correct taxable basis. Whether special-treatment wording was missing from Gemini output or ignored downstream is **not yet established**. Neither route is certified correct by these totals alone.
- Proposed fix: retain source special-treatment facts in structured extraction/decision context and route treatments the ordinary adapter cannot represent to supported native recovery before posting. Do not substitute an ordinary tax merely because its total matches, and do not invent an absent pricing component.
- Next: inspect this invoice's retained Gemini tax-context/assessment packet and decision receipts, locate where margin evidence was dropped or ignored, then test the general route against ordinary and special-treatment invoices. Verify reversals, replacement record, reporting tags and bank matching at terminal state. The running operator is correcting its own ledger; do not race it with independent writes.

L026 narrowed by read-only native registry inspection: Gemini **did extract** `tax_wording="Régime particulier de la marge bénéficiaire"`, and the source context retains that same quotation. The tax decision nevertheless selected ordinary sales tax **177**, confidence **0.74**, from the installed list. This is not an absent OCR/visual wording field. The selector can choose a rate but its ordinary one-line representation cannot express the separately taxable margin; the passed evidence did not prevent that unsupported basis. Fixing parser text alone would not address this instance. Preserve the actual decision packet before changing selection/recording contracts.

### Matched campaign terminal checkpoint — 2026-10-01, 14:25 UTC

Both routes finished; controller session 12439 exited. Existing jobs were never restarted. Hybrid final job **job_8a979a3a5d704d90b82b** succeeded in **1,606.86 seconds**. The goal remains **active and unachieved**. No numeric budget or performance target has been added.

| Measure | Full Sol | Hybrid |
| --- | ---: | ---: |
| Sum of job processing seconds, excluding provision | 1,523.36 | 2,832.15 |
| Sol operator input tokens | 6,539,486 | 8,316,166 |
| Sol cached input tokens | 6,212,736 | 8,034,688 |
| Sol uncached input tokens | 326,750 | 281,478 |
| Sol output tokens | 27,830 | 46,381 |
| Sol shell calls | 68 | 116 |
| All model input, including tree | 6,539,486 | 10,552,370 |
| All model output | 27,830 | 197,880 |
| Recorded bank rows | 20 | 20 |
| Reconciled bank rows | 18 | 15 |

Hybrid tree receipts: **263 Jev calls**, 1,929,644 input / 131,285 output; **14 Gemini calls**, 108,864 input / 18,964 output, provider-reported cost **$0.05510538**; **13 auxiliary Codex threads**, 197,696 input / 26,112 cached / 1,250 output. Jev reports no cache usage, so hybrid's **2,491,570 input minus reported cache** is not an established fully uncached total. Jev elapsed time summed across calls is **78.85 seconds**, not the critical-path elapsed time because calls can overlap. Missing Codex usage receipts: none in these captured threads. Tree receipts were captured near terminal and should be rechecked for final file-count stability before publication outside engineering.

Full Sol final native state: 13 posted/paid invoice obligations, both margin sales included. Hybrid: **10 posted/paid invoice obligations**, one private purchase recorded as a journal, and an incorrect Peugeot invoice plus its linked reversal; both intended margin sales remain unfinished. Gross posted document count would incorrectly count the reversed sale and its refund as success. Five hybrid bank rows remain open versus two in full Sol. Full Sol produced periodic/annual draft preparation artifacts; hybrid final result retains partial preparations with no Q2 filing PDF/XML. Semantic verification of accounts, taxes/reporting tags, journal representations, inventory releases and report controls remains outstanding, so `equivalent_work_verified` stays false. This campaign establishes **no speedup**: hybrid is slower, consumes more aggregate input, and completes less work.

Attribution supported so far: archive publication collision forced additional recovery calls; incorrect margin posting forced native unmatching/reversal; operator then falsely declared native margin calculation unavailable (L022 recurrence), despite full Sol completing that representation in the same image. Fewer uncached Sol input tokens do not offset the extra cached/operator turns, tree calls and unfinished work. Exact per-cause token contribution remains unmeasured; distinguish these observed operations from hypotheses about their proportional impact.

Evidence: matched route manifests and `ledger-final.json`; diagnostics `matched-comparison-usage.json`, `matched-hybrid-operator-usage.json`, `matched-sol-baseline-usage.json`, `matched-margin-decision.json`; final job `result.json` and `hybrid-events.jsonl`. Terminal `campaign.json` is annotated to distinguish execution completion from accounting equivalence. Original job traces are unchanged.

Next checkpoint: verify final receipt stability and native semantic differences; repair L024 old missing period outcomes using new immutable evidence-backed events; deploy local L023/L024/L025 prevention and shared native representation guidance through the paired deployment only after confirming no other active accounting workers. Investigate the special-tax representation contract before another benchmark. Do not rerun the entire source campaign just to retry a publication or reconstruct known successful ledger work.
