# Solo accounting operator: audit findings and tools

This work builds on goal commit `7f240e1` in the isolated `worktree/solo-tools`
branch. The accounting path is one continuous Sol operator choosing facts,
identity, relevance, treatment and supported work, with native Odoo calculation.
No Jev/Gemini classifier, decision tree, event runner or second model is added.

## Evidence examined

The inventory in [solo_tooling_audit.json](../acceptance/solo_tooling_audit.json)
pins retained engineering audit summaries and semantic reviews by hash. It covers
the Cignite, SaaS, GrandRoute and full-year consulting/international/payroll solo
series, plus the matched invoice experiment that closed the hybrid direction.
Runtime files contain detailed frozen evidence; the inventory does not copy client
documents, raw model threads or whole native ledgers into operator guidance.

This is an engineering synthesis of those audits, not a fresh accounting sign-off
on every source or a replay of every original page. Different supported outcomes,
reasoning profiles, incomplete runs and corrected mock/grading contracts prevent
many historical speed comparisons. Fewer shell calls alone do not prove lower
tokens, lower time or equivalent precision. Count distinct-thread usage maxima,
uncached Sol input, output and completed supported work; do not add cumulative
token snapshots or call unattributed elapsed time model reasoning.

## Recurring struggles and their disposition

| Audit evidence | Existing foundation at `7f240e1` | Change in this branch |
| --- | --- | --- |
| Python/JSON writers, repeated audit scaffolding and quoting repairs | `work` text commands generate ordinary invoice/line, record/child and bank-match native envelopes; `decide` assembles source audit and completion from explicit judgments | Keep these primary; add typed `records --where` for ordinary reads, so queries also need no Python/JSON writer |
| GrandRoute tax context 47,984 bytes, 127 fiscal mapping rows; repeated source registry | Operator-selected candidate flags, mapping scope, saved exact native evidence, bounded tables and omission pointers | Reuse this rather than add another catalog or selector service; detailed reference now leads with candidate flags |
| International annual VAT read 107,834 bytes; minified file searches print 109,150 bytes | Exact hash-bound saved inspection exists, but saving a generic record query needed a separate JSON query file | `records --save --field` saves the full page/query and returns exact selected data with hash and page coverage; further reads stay local |
| Unsupported `source-text --limit`, guessed CLI flags and wrong projection pointers | Public command contracts and exact missing-pointer diagnostics | Compact argparse errors with command-specific help; no broad usage dump/private value echo. Proven no-RPC input errors stay distinct from already dispatched calls |
| Jev purchase compiler substituted printed gross for extracted net unit price; inactive native tax not surfaced for review | Solo `work` preserves explicit price inputs and native readbacks; candidates already expose active/price_include and signed reporting ancestry | Skill explicitly preserves net/unit/gross distinctions, forbids inferred discounts, and checks tax configuration. Generic reads can explicitly include inactive records |
| GrandRoute equal-rate EU-service tax had wrong native reporting category | Candidate context includes signed repartition tags and installed report ancestry | Skill makes reporting meaning, not rate/abbreviation, part of selection; no hard-coded tax IDs or fixture treatment rules |
| Consulting bank rollback from missing child journal; non-singleton native preparation calls | Typed parent/child contracts, complete batch preflight, exact cardinality readbacks; known preparation inspection runs per singleton | Reuse established contracts; no guessed custom method signature or automatic mutation retry |
| Whole-job/prior-preparation/metadata reads, repeated skills and full knowledge | Runtime supplies complete skill once, bounded current assignment and pinned prior evidence; knowledge overview and exact sections | Keep entrypoint within its existing 8KiB delivery budget; new read detail loads only through optional `query` help |
| Global identity hold suppresses unaffected work; internal mapping gaps presented as client missing facts | Current tenant mandate and workbench skill require source-specific blocker scope/owner and supported unaffected work | Retain that authority model; no new certification, allowlist or permission gate |
| Full-year exported snapshot omissions, overwritten historical audit references, report readiness inferred from files | Immutable paths, source/native hashes, full scope/check inventory, Odoo settlement/fingerprints and guarded completion | Preserve these checks and every unresolved outcome; compact output reduces model context, not retained evidence |

The matched six-invoice preparation experiment found no errors in the solo route's
bounded source/treatment audit, while both hybrid routes had the two preparation
issues above. It did not establish full accounting correctness or a rigorously
matched production latency winner: the solo mock lacked some selectors/product
reads during those timed trials, and the grading contract was corrected afterward.
Those limitations remain in the original experiment evidence.

## Operator interface

Sol receives current assignment/source excerpts and the complete workbench skill
once. It reviews relevant original evidence, reads only missing source lines or
native details, and explicitly chooses treatment. Routine reads can now be:

```sh
eisledger-odoo records account.move.line --fields move_id account_id amount_residual \
  --where partner_id = int:17 --where reconciled = bool:false
eisledger-odoo records account.move --fields ref state --where id in ids:17,18
eisledger-odoo records account.tax --fields name active price_include \
  --where id in ids:27,177 --include-inactive
eisledger-odoo records lu.annual.vat.declaration --fields year ledger_snapshot_json \
  --where id = int:17 --save internal/vat-observation.json --field /records/0/year
```

IDs are examples to replace with observed IDs; they do not select treatments.
`text:00017` preserves a printed identifier; `int:17` is explicitly an integer.
Repeated filters are AND; membership lists require `ids:`. Complex OR domains and
other native list types retain `--domain-json`/`--domain-file`. Full native RPC
continues to support custom methods and configurations. These are convenience
inputs, not an authority restriction or an accounting engine.

Batch independent, already-decided inputs through `work`, with exact source IDs,
native selections and literals. The helper parses text, validates the entire plan,
binds source hashes, dispatches existing native operations and retains readbacks.
Dependents such as bank counterpart selection wait for actual native invoice/item
IDs. All amounts/rates/rounding remain Odoo outputs, never worker arithmetic.

After mutations, settle affected scopes once. Odoo calculates and preserves
supported partial results, precise blockers, fingerprints and immutable versions.
Review artifacts and use `decide` to supply classifications, coverage, readiness,
exceptions and a reply once. Helpers join existing evidence and construct JSON.
Explicit ordinary APIs remain available when an input shape is genuinely novel.

`settle --current --prepare internal/JOB/finish` now retains the native settlement,
exports each unaffected working draft and prepares the completion bundle from
the exact current-job receipt index. Blocked receipts remain present; hashes and
job identity are checked. A partial export preserves the native result and
reports only the affected delivery failure, without repeating native mutations.
The same command now returns `completion.view`: scope/blocker handles, native
state/calculation facts, automatic local provisional snapshot/PDF checks, exact
files/hashes, recorded source exceptions and outstanding decision counts together.
Pass `--previous PATH --previous-sha256 SHA` to validate an established source
checkpoint before native dispatch and carry it into the returned finish argv.
Actual command shapes accompany that argv; Sol need not discover routine finish
syntax or rewrite previous document judgments.

The report page is capped at 12KiB/20 whole rows, with exact saved continuation and
gap pointers. Full evidence remains private and pinned. Mechanical checks do not
establish visual review, source treatment, completeness, ownership or filing
readiness. Complete statutory packages retain explicit full artifact-check argv.
Compose rejects changed inspected files, checkpoint bytes, intake or newly
registered work locally; independent Odoo writes require explicit evidence refresh.
These behaviors are tested with temporary workspaces/mock Odoo and real local PDF
parsing. A new matched GrandRoute agent run is still needed to measure latency and
token savings; no speed gain is claimed from these helper tests alone.

`annual-context RECORD_ID --search 'label'` supplies the installed year/form's
official field labels, profile hashes, mapping contract and current gaps through
Odoo. Sol still selects the classification and supplies the final judgments.

## Recovery and remaining work

- A malformed typed filter or existing save destination fails before credentials
  or RPC; fix only the specified input. No new model, native trial or classifier.
- A missing output pointer after a successful native read returns the saved page
  hash and actual child paths. Inspect that page locally. Its original failed
  command receipt remains; explicit receipt disposition is still required where
  the current receipt policy requires it. No fresh native query is needed merely
  to repair a saved pointer.
- Failed or uncertain native mutations keep ordinary receipt/key/readback guards.
  Do not change the idempotency key or blindly replay. Metadata/query failures
  are not silently converted into empty data or proven zero-RPC input failures.
- Retained evidence is historical. Refresh current native state after dependent
  changes; a saved hash or unchanged report fingerprint alone does not prove
  fiscal mapping freshness or present readiness.
- Native report input validation and payroll case-delta projections still offer
  useful work. Structured native fields require model-owned validation, not a
  guessed generic schema. Case deltas must bind actual source/configuration
  changes and retain employee-specific blockers. Neither is implemented here.
- Original-page review reuse still needs immutable viewed-page delivery lineage
  and current relevance/treatment assessment. Hash equality alone is insufficient;
  this branch does not relax current source review requirements.

## GrandRoute interface recovery iteration

The interrupted seven-document email in campaign
`solo-grandroute-7a87ebbb3dcf50e9` exercised 31 successful typed-filter reads,
four saved inspections and eight successful text work calls. Thirty-three record
reads returned 32,182 bytes combined. Six candidate views returned 63,690 bytes,
including repeated unrelated account/partner sections in tax-specific reads.
Five help calls guessed missing public pointers; the entrypoint itself advertised
`/request` as universal even though contracts differ. Two local batches rejected
exact source copying because layout whitespace was treated as an identifier
error. The bank recovery replaced sixteen copied descriptions with generic
line-number labels. These figures describe the stopped prefix, not completed
token costs or independently certified accounting outcomes.

This iteration keeps one Sol and the same native addons:

- `workbench-help TOPIC --brief` exposes actual section pointers uniformly.
  Missing public fields return compact errors with recovery argv. The skill uses
  returned sections rather than guessed names. Known knowledge/key-conflict
  errors also stay compact without hiding their failed RPC receipts.
- Full-line copies preserve exact text, including layout whitespace, with a 4KiB
  bound; identifier/span constraints remain. Text work also exposes existing
  delimiter/column selectors. Source-copy errors point to the native input field
  and retain the entire rejected batch before any dispatch.
- Tax-only candidates show taxes with signed repartitions, report ancestry and
  fiscal mappings; `--candidate-section` selects additional output sections.
  Full native response/hash and omitted-section pointers remain available. Saved
  evidence is historical; refresh after relevant native changes.
- The authority help topic reads accepted input declarations from the shipped
  native addon and documents existing `ingest_document`, document/fact recipes,
  generated identity fields, consumer application and conflict recovery. Native
  ingestion/projection semantics are unchanged; classifications remain explicit.
- A private live counter file survives a hard stop. It contains only distinct
  thread maxima and call counts, not auth, arguments, source content or a resumable
  session. It is explicitly incomplete and may omit an in-progress response;
  final workflow/CLI counters still determine completed usage.

### Completed first-email measurement

Frozen candidate `3c46854e2132f3ded8bcd145aed6ee28373c5996` completed onboarding
and the seven-document email in campaign `solo-grandroute-d52ed4ea42b003b6`,
with the original fixture/image/model/effort/native addons/initial snapshot and
trusted clock matched to retained candidate `9ad86ff`. The private campaign's
`interface-comparison.json` pins usage, traces, snapshots and assertions by hash.

| Seven-document email | Retained candidate | New candidate |
| --- | ---: | ---: |
| Complete elapsed seconds | 1360.571 | 890.931 |
| Input tokens including cached | 4,568,561 | 3,803,844 |
| Uncached input tokens | 232,305 | 234,564 |
| Output tokens | 27,324 | 19,157 |
| Shell commands | 181 | 118 |
| Shell output bytes | 358,166 | 241,110 |

The new run exercised six brief-help calls, twenty successful typed reads and
three automatic tax-only projections. Public help failures fell from four to
zero; eight other local command failures remained, including source ordinal/text
ID confusion and unsupported candidate-section/ID syntax. All twenty native bank
descriptions match exact substrings of the statement, with no generic line labels.
Two BMW invoices were posted and paid; property/notary inputs remain two native
drafts pending allocation, and two native bank/invoice links were verified.

Runtime validation caught an authority archive filename mismatch: the record
referenced an unprefixed filename, while archival produced a source-ID prefix.
This also prevented identifier comparison. Sol created a recorded superseding
projection pointing at the verified existing archive, preserved the old projection
and ledger work, and finished with zero runtime correction errors. The correction
cost 191.421 seconds and exposed a remaining opportunity to bind mechanical
provenance earlier rather than have Sol rediscover it.

All first-email tool/source/native structural assertions passed and all seven
original/archive pairs were verified. The original grader reported the same three
Q1 errors as the reference; the subsequent scope-matching audit below explains
and corrects that false-positive cascade. Full semantic accounting
review is incomplete. Uncached input did not improve (up 0.97%); total input,
output and elapsed time declined in this single historical comparison. Additional
draft work, stochastic variation and shared load prevent identical-work or
general causal performance/precision claims.

## Automatic working drafts and client ledger audit

The runner now calls native settlement before final acceptance, including current
working periods, even if Sol did not call it. Sol still assesses every observed
scope; omitted scopes enter the existing bounded correction path. A current draft
does not establish a filing obligation, nil activity, complete records or readiness.
`settle --current` lets Sol inspect that same coverage before completion.

Supported periodic TVA calculations survive filing-header/XML failures. Native
Odoo generates provisional working PDFs and JSON snapshots for blocked reports;
annual accounts fallback contains the native comparative trial balance, explicitly
distinguished from incomplete statutory statements. Unsupported figures remain
absent. A PDF renderer failure retains the supported JSON and precise diagnostic.
Attachments and hash-bound exports preserve bytes without placing PDF data or
full financial rows in compact agent responses. Unchanged checkpoints are reused.

The existing authenticated document lane publishes these working copies, labels
them provisional, distinguishes current copies from earlier versions, and supports
downloads on TVA/year-end pages. Scoped preparation
states are now visible in those pages and the accounting overview. Company fields
that are unset remain visible; a configured country alone is no longer presented
as a registered office. Books display posting references and journals, and CSV
includes the journal. Line balance is distinguished from a running account balance.

A read-only audit of the retained dedicated GrandRoute database found 22 posted
moves and 46 posted lines; the line IDs exactly match the retained native snapshot.
Name, RCS, year-end and frequency are configured. Registered address is absent in
Odoo despite the retained RCS evidence; the source VAT was rejected by native
synthetic-number validation. Neither issue was repaired by this read-only audit.
The solo prompt now explicitly calls for supported company-identity completion.
Two draft invoices and 17 open bank movements still prevent completeness.

Q1 was explicitly assessed `not_applicable`, based on the notice specifying Q2 as
the first expected declaration. The old grader excluded that case, then raised
missing-registration/version/blocker errors. Exact non-applicability assessments
now match, while a separate semantic applicability gate remains unresolved and
any existing generated version still requires verified exports. The saved recheck
has zero report-registration errors; the original benchmark artifacts are retained.

These were the limits at that checkpoint: QWeb rendering had only mocked
coverage, and the financial overview still aggregated amounts in application
code. Commit `68668d5` moved the overview calculations into the native Odoo
`eisledger.accounting.financial.summary.generate` service; the application now
validates and presents its projection. The later disposable run described below
also exercises actual QWeb rendering and native summary readback. No deployment
or external filing was performed.
The focused offline regression suite passed 344 tests in 24.63 seconds, including
completion-hook wiring, native savepoint behavior, scope coverage, immutable
provisional export checks, current/earlier copies, authenticated client downloads,
company gaps, and report-registration semantics. QWeb rendering itself is mocked.

## Early decisions and provenance: two-email diagnostic

Commit `aa7bb59` adds source-only `decide --record` checkpoints, reuse of pinned
source decisions at completion, canonical authority archives validated before
dispatch, and bounded source-selector/argument recovery. No classifications or
readiness judgments are inferred by these helpers. The operator skill stays
within the existing 8KiB startup budget.

The fresh GrandRoute campaign `solo-grandroute-2a7447392529fe6d` ran exactly two
emails (onboarding, then seven PDFs) with real `gpt-6.1-sol` at medium effort and
fresh disposable native Odoo. Image, evidence, model, effort, clock and initial
native snapshot match the retained `solo-grandroute-d52ed4ea42b003b6` reference.
The installed addons differ: automatic working drafts and native financial
summary are now present. This is a combined diagnostic, not an isolated interface
comparison or certification of equivalent accounting work.

| Document email measurement | Retained reference | New candidate |
| --- | ---: | ---: |
| Elapsed seconds | 890.931 | 1,498.282 |
| Total input tokens | 3,803,844 | 7,401,924 |
| Cached input tokens | 3,569,280 | 7,181,824 |
| Uncached input tokens | 234,564 | 220,100 |
| Output tokens | 19,157 | 33,601 |
| Shell calls | 118 | 184 |
| Failed shell calls | 8 | 11 |

Uncached input decreased 6.17%, while elapsed time increased 68.17% and output
increased 75.40%. Including onboarding, elapsed time increased from 987.215 to
1,894.676 seconds and uncached input from 261,420 to 323,867 tokens. The original
onboarding needed no report work; the candidate needed a correction when the
automatic completion hook introduced a current-year report scope. These results
do not establish a speed or overall token-efficiency improvement.

Sol used the early source checkpoint twice, retained all seven documents, and
imported the pinned checkpoint at completion. It used 36 typed native queries,
two saved query projections and 11 successful `work` batches; no Python JSON
request writer was detected. All seven original/archive pairs and the authority
archive checksum were verified. Company address fields were filled. Native
readbacks show three posted and paid invoices (BMW purchase/sale plus showroom),
one notary draft, 20 bank rows and three invoice/bank reconciliation links. The
reference posted two invoices and left two drafts, so supported-work equivalence
remains unverified. The showroom uses the fixed-asset account `224110`; allocation
and other treatment/applicability checks still require source semantic review.

Automatic report work exposed an exporter collision: QWeb may produce a new PDF
hash for an unchanged JSON snapshot. The candidate retained two final export
errors and recovered native settlement through the generic API rather than
claiming successful delivery. Commit `7d4732d` stores each working PDF under its
own hash and diagnoses out-of-range source excerpts before reading sources or
dispatching. A separate read-only export check retrieved six existing report
scopes and 12 real native working artifacts with matching hashes; it did not
change the active agent workspace or recompute reports. The actual native
financial-summary service also returned successfully. The fixed exporter has
not yet been exercised by another full Sol run.

Three original mechanical audit errors were traced to exact verified archive
references being rejected where the grader expected inbox references. The
corrected source check accepts only the document's own archive with a matching
retained hash. Wrong paths, wrong hashes and absent archive evidence still fail.
The saved source-provenance recheck has no errors; original audit artifacts are
preserved. All semantic review gates remain unresolved. Both campaign-owned
workers and Odoo/PostgreSQL containers were stopped after readback; state was
retained, and other worktree services were untouched.

The next bottleneck is scope discovery and report completion: current scopes
should be visible before finalization, avoiding a surprise correction on empty
intake. Final source decisions were reused, but the final command still contained
13,124 bytes of report/check/exception judgments. Reuse alone does not eliminate
that report workload. No deployment, external filing or third email occurred.

Offline validation: 597 focused tests passed before the run; the added partial
source test passed in a 38-test targeted rerun. The export/excerpt follow-up
passed 47 tests in 1.30 seconds, and the archive-provenance grader follow-up passed
65 tests in 0.32 seconds. Overlapping suites are not summed as unique coverage.

### Closer review of the missing posting and report friction

The held invoice is `NOT-2026-3391`. Sol explicitly requested `--draft`, despite
four supported lines, verified native totals and the bank statement naming the
same invoice with the same stated EUR 36.064,00 payment. It suspected a duplicated
transcription charge in the fee descriptions; there was no native posting failure
or attempted `action_post` for that bill. This is an overblocking operator decision:
the supplier-charge question should remain a separate exception while supported
invoice recognition and payment matching proceed without changing the printed
amounts. No frozen ledger or source was changed by this review.

Original workspace checkpoint timestamps split the document run at the first
settlement: the reference spent 416.246 seconds before it and 474.685 afterwards;
the candidate spent 570.298 before it and 927.984 afterwards. Thus 453.299 of the
607.351 extra seconds occurred after the first settlement. Recorded native RPC
duration sums were only 24.073 versus 56.208 seconds across the whole job. Command
events lack item timestamps, so individual model-thinking/help-navigation delays
cannot be separated exactly; the checkpoint intervals still establish substantial
workflow overhead beyond native operation time.

The candidate ran 75 shell commands after first settlement versus 48 previously.
It prepared three completion bundles, settled four times explicitly, discovered
annual-VAT mapping needs late, searched addon files, downloaded an official field
list through Python after `curl` failed, and recovered two working-PDF export
collisions. The broad instruction to open generated PDFs in
`skills/odoo-accounting/references/completing-work.md` also led to rendering and
viewing 14 pages of provisional reports; a first rendering script failed because
`fitz` was absent. Q4 was already present in the first settlement, yet received a
later coverage write and another settlement. Current-scope surprise explains
the onboarding correction, not most of this document-email overhead.

Final command writing is not the source of the increased time: the last bundle
to command interval was 163.670 seconds versus 174.374 for the reference's initial
completion, and command text was 12,805 versus 15,145 bytes. The main improvement
targets are retaining native results even when export is partial, returning one
consistent recoverable completion checkpoint, providing annual mapping context
up front, and distinguishing provisional working-copy checks from complete filing
artifact review. Retained runtime `close-run-audit.json` pins the source, receipts,
commands and native readback used here; semantic certification remains separate.

### Replay after the posting and completion fixes

Frozen candidate `395b56f` ran the same two-email prefix and seven-document packet
in a fresh disposable native ledger, campaign `029a75833ec3c51f`. The model,
reasoning profile, agent image, fixture hash, simulation clock and admitted
starting snapshot matched the preceding run. Native addons changed, so this is
an end-to-end diagnostic rather than an isolated interface experiment.

| Document-email measurement | Previous `2a7447392529fe6d` | Current `029a75833ec3c51f` |
| --- | ---: | ---: |
| Elapsed seconds | 1,498.282 | 1,016.948 |
| Sol input tokens, including cached | 7,401,924 | 5,223,334 |
| Uncached Sol input tokens | 220,100 | 177,702 |
| Sol output tokens | 33,601 | 22,149 |
| Shell calls / failed shell items | 184 / 11 | 85 / 8 |
| Model tool calls | 53 | 43 |
| Additional image-view calls | 14 | 0 |
| Posted and paid source-bound invoices | 3 | 4 |

Onboarding took 160.280 seconds versus 396.394, with no correction pass. The
two-email processing total was 1,177.228 versus 1,894.676 seconds. Document-email
time fell 32.13%, uncached input 19.26% and output 34.08%. The older fast run
`d52ed4ea42b003b6` remains faster at 890.931 document-email seconds, but posted
only two of these four invoices and omitted company address fields. The new run
does not establish a universal speed or precision winner.

All four expected invoices, including `NOT-2026-3391`, are posted and paid with
native residual zero and exact verified source/receipt links into the bank
reconciliation graph. All seven original/archive pairs passed verification;
20 bank rows and four partial reconciliation links are retained. Strengthened
fixture-only evaluator assertions now detect a missing, draft, unpaid, unbound
or unmatched expected invoice. Mechanical audit errors and unreviewed native
call failures are empty; source semantics and report applicability remain review
gates. The custom `221000` acquisition account belongs to native group 221 for
land and buildings; allocation and depreciation inputs remain explicitly open.

Sol used three combined settlement/completion checkpoints, no separate prepare
call, and six annual-context shell items. Six report scopes produced 12 verified
JSON/PDF working artifacts; explicit and automatic refresh exports had no errors.
Eight original source-page images were attached initially, with no deferred
pages. Zero additional image-view calls means no report-image tool calls here,
not an absence of source images. Provisional PDF visual review remains unassessed.
Native financial-summary readback succeeded with partial coverage, and the
authority specimen retains its exact source hash and simulation provenance.

Time after the first settlement fell from 927.984 to 484.805 seconds, with 33
following shell items versus 75. Native RPC duration sums stayed similar:
54.639 seconds across 197 calls versus 56.208 across 171. Native trace timing
also shows similar tool roundtrip time; most savings lie outside native execution.
Final command authoring still took 248.833 seconds and 14,523 bytes, so it remains
a material cost. These intervals do not isolate model reasoning or queue time.

Remaining observed friction is specific: five printed synthetic VAT identifiers
failed Odoo's local check-digit validation; the agent retained the evidence and
left rejected native VAT fields empty. A selected annual computed total (`129`)
was rejected and corrected to leaf `771`; two signed tag `458` mapping gaps remain.
Several oversized local inspections and authority-input mistakes required
recovery. Filing identifiers, annual staffing confirmation, period/source
coverage and property/loan/payroll evidence still prevent completed filings.
The unchanged fixture preserves the comparison; future fixture revisions should
use internally valid synthetic identifiers without implying real registration.

Private `completion-comparison-audit.json` pins the measurements, current invoice
checks, draft hashes, native readbacks and limits. No deployment, external filing
or third email occurred. Campaign-owned workers and Odoo/PostgreSQL are stopped
after readback, with state retained. Other worktree services are untouched.

Offline validation for the frozen candidate: 295 focused tests passed in 5.53
seconds; the final guidance adjustment passed a 37-test targeted rerun. Both
changed skills passed their validators and the runtime skill budget check.

## Validation

### Follow-up tools after the measured replay

Four bounded extensions address the remaining observed friction:

- `decide --record` retains established exceptions during work and returns their
  keys. Final native dispositions select `--exception KEY`, scope assessments
  may select `--assessment-exception KEY`, and explicitly selected
  action/missing/risk entries can reuse the same reason. Owner/reason remain
  operator-authored and pinned; state/checks are independently explicit. Unknown
  references and conflicting owner/message selections fail before ledger access.
- `artifact-check SETTLEMENT --working --output NEW_DIR` checks provisional
  snapshot/PDF hashes, native scope and row inventory, and PDF parsing locally.
  Optional company/currency selections compare exact labels. Full evidence
  preserves blockers and delivery errors; visual review, source treatment and
  statutory readiness remain unassessed. Ordinary complete-package checks retain
  their existing behavior.
- `annual-context` exposes `computed_total`, `annual_mapping_allowed` and exact
  formula input IDs from the installed native profile. These mirror the existing
  annual numeric-destination guard, preventing selection of a computed total
  without choosing a source classification or performing worker calculations.
- `inspect --saved FILE --field ARRAY --rows --columns NAME ... --limit 20
  --after 0` pages retained arrays with unchanged full cells, hash references,
  explicit omitted columns and display cursors. A single oversized row reports
  its exact pointer instead of clipping cells or returning a looping cursor.
  Native query completeness/freshness remains separate from display coverage.

The full startup skill remains within its existing 8KiB budget; details are routed
through public help and the existing native-work reference. Validation passed
221 CLI/completion tests and a separate 257-test guidance/native-contract/generator
selection. Both skills passed their validators. An offline check of the replay's
12 actual native working artifacts, copied into a temporary workspace with hashes
unchanged, passed all six scopes in 0.045 seconds with zero RPC. This tests the
helper's mechanical work, not its effect on Sol's latency or accounting precision.
No new agent run, native provisioning or deployment was performed for this follow-up.

Focused offline tests exercise typed filters, literal/type fidelity, native
pagination/context, large saved fields and exact local retrieval, missing-field
blockers, private-file/hash preservation, mixed-domain rejection, compact CLI
errors and post-RPC failure attribution. Existing command, receipt, native
contract, bounded view, operator guidance and help tests are included. Every test
uses temporary workspaces and mocked Odoo; no live provisioning or posting.

The skill validator checks both changed skills; the runtime guidance test checks
the complete skill still fits the existing 8KiB startup budget. No production
deployment is performed in this branch. Speed/token improvement from
these additions is evaluated on a fresh, bounded GrandRoute integration run,
using the corrected mock first and native integration when native accounting
outcomes are the subject. The implementation is ready to review without claiming
a measured new production performance gain.

### GrandRoute replay with the four follow-up helpers

Frozen candidate `0755be5` was replayed in campaign `e856372e5fc6c4bb` against
`029a75833ec3c51f`, using the same onboarding/document email prefix, seven
originals, eight initially attached source-page images, model, reasoning effort,
agent image and trusted preparation clock. A fresh dedicated native Odoo database
was provisioned; no third email, deployment, external email or filing occurred.
The changed native profile metadata is explicitly admitted, so this is an
end-to-end diagnostic rather than an isolated interface experiment.

| Measurement | Previous | Follow-up |
| --- | ---: | ---: |
| Onboarding seconds | 160.280 | 128.485 |
| Document-email seconds | 1,016.948 | 852.889 |
| Total processing seconds | 1,177.228 | 981.374 |
| Document input tokens, including cached | 5,223,334 | 3,988,863 |
| Document uncached input tokens | 177,702 | 163,199 |
| Document output tokens | 22,149 | 17,632 |
| Document model tool calls | 43 | 35 |
| Document shell items | 85 | 129 |
| Failed shell items | 8 | 5 |

Document processing fell 16.13%, total processing 16.64%, uncached input 8.16%
and output 20.39%. Usage is complete. This is one replay on a shared host;
variation and differences in native account/report decisions limit causal and
precision claims. All four expected invoices remain posted, paid with native
residual zero, uniquely source/receipt-bound and connected to the bank graph.
All seven original/archive pairs verify; audit errors and unreviewed native call
failures are empty. There are 20 bank rows and four payment links.

Sol recorded five exceptions during source review and used eight exception
references in the final delta. It used the working-draft checker twice in the
document stage and once at onboarding. Six annual-context commands exposed the
new destination constraints; the prior computed-total rejection did not recur.
Saved-array paging was not exercised, so this replay provides no measured
benefit for that helper. Zero additional image-view calls does not mean source
images were absent; report PDF visual review remains unassessed.

The final authored shell command was 11,240 bytes versus 16,948 bytes under the
same raw-command metric. Last completion bundle to reply-file creation fell
from 248.477 to 153.658 seconds. Time after the first settlement fell only from
484.805 to 438.027 seconds: Sol still performed four settlements versus three,
61 following shell items versus 33, repeated help/record queries and a failed
completion-file `jq` projection. Native RPC duration sums rose from 54.639 to
60.346 seconds; native tool roundtrip time rose from 89.549 to 94.615 seconds.
Most elapsed savings therefore sit outside native execution; those intervals do
not isolate generation, model reasoning or queue time.

All 12 provisional snapshot/PDF hashes verify with no explicit or automatic
export errors; the native financial overview remains partial. Annual VAT native
mapping exceptions are now empty, with printed source deductions assigned to
fields 077 and 081 and native computation invoked. However, the annual working
snapshot contains zero rows and the filing package remains blocked by shared
eCDF allocator/tenant credential configuration. Sol explicitly disclosed that
its download lacks computed figures. Periodic identifiers, annual staffing and
presentation confirmation, source completeness, property allocation, depreciation,
loan maturity/repayment split and payroll evidence remain open. Working artifacts
are not completed statutory filings.

Property cost was provisionally assigned to native non-residential buildings
`221312` rather than the previous combined `221000`; allocation remains pending.
The loan uses provisional `471610` pending maturity evidence. Mechanical invoice
checks do not establish those classifications or comprehensive reporting precision.
Private `completion-comparison-audit.json`, native readbacks and artifact checks
retain the exact evidence and limits. Campaign-owned services are stopped after
readback with disposable state preserved; other worktree services are untouched.

### Annual VAT provisional export correction

The follow-up fixes the plugin gap found in `e856372e5fc6c4bb`. An annual
`action_prepare` can retain native ledger figures and then raise while allocating
a filing reference. Its previous success flag was set only after the entire
preparation returned, leaving the working export empty. Settlement now uses
retained native ledger computation to request `working_draft_values` from the
annual addon, independently of filing readiness.

Draft and filing output share the same evidenced additive-input routine and
native annual/simplified arithmetic functions. The draft includes supported
numeric fields and totals, profile/ledger hashes, source references, adjustments,
expense annex inputs, existing choices and calculation gaps. It never elects
unknown filing facts, refreshes ledger inputs or allocates a reference. Open-year
working scopes remain provisional; filing period, identification, reconciliation
and deposit-status controls remain enforced on the filing path. Unsupported
inputs or absent native computation produce precise gaps rather than stale
figures. A fingerprint revision invalidates previously cached empty working
exports on the next settlement.

Year-end already exports an independent native comparative trial balance when
statutory preparation is blocked. That fallback remains explicitly incomplete;
it does not invent eligibility, staffing or comparative inputs. Regression
coverage now confirms it survives missing filing calculation-success metadata,
and that renderer failure preserves the supported JSON balances.

The completion-view improvement is separate from this draft correction. At that
point the bundle provided scopes and blocker handles; local artifact inspection,
native detailed report facts and final command guidance arrived separately.
After the first settlement the measured run made seven help, seven record,
seven field, two saved-inspection and six `jq` shell items. These 29 of 61 items
include necessary annual classification/configuration work, so they are not all
avoidable. The follow-up interface now joins native calculation state, working
artifact checks, exact evidence pointers and final delta guidance without choosing
accounting judgments or readiness for Sol. Its runtime benefit remains unmeasured.

Validation: 419 focused generator, draft-export, source/native coverage,
completion, CLI help and operator-guidance tests passed in 6.61 seconds. Regression
fixtures execute the actual addon methods/services with mocked Odoo, including
the observed annual base fields and deduction adjustments. Syntax and diff checks
passed. No new live replay, production deployment or external filing was performed.

Completion-view validation: 648 focused completion, evidence, native report,
CLI, workflow and operator-guidance tests passed in 9.66 seconds. Eighteen new
completion-view cases cover one-native-call preparation, source-checkpoint deltas,
pre-dispatch rejection, partial delivery/parser gaps, evidence tampering, new
registered work, mixed packages, bounded continuation and empty intake/scopes.
The skill validator and its 8KiB startup delivery check passed. No new agent
benchmark or deployment was performed for this interface change.

### Live completion-view replay

Frozen candidate `6fa473a` ran the same two-email GrandRoute prefix against
`e856372e5fc6c4bb` in fresh disposable native Odoo, campaign `3c014b41f70f0164`.
Sources, initial state, model, effort, agent image and trusted clock matched.
Native draft addons changed, so this is a combined diagnostic with the annual
VAT fix, not an isolated interface experiment. No third email was dispatched.

| Two-email processing measurement | Previous | Current |
| --- | ---: | ---: |
| Processing seconds | 981.374 | 802.087 |
| Uncached input tokens | 194,829 | 220,700 |
| Output tokens | 20,355 | 24,368 |
| Document-email shell items | 129 | 182 |
| Document-email model tool calls | 35 | 35 |
| Document-email failed shell items | 5 | 8 |

Processing fell 18.27%; uncached input rose 13.28% and output rose 19.72%.
Usage is complete. Sol used the joined view, pinned seven source decisions into
both successful document settlements, reused the returned finish interface and
authored no detected Python JSON request writer. After the first settlement,
help items fell from seven to four, field items from seven to two, and total
shell items from 61 to 54. The final authoring command shrank from 11,240 to
7,190 bytes. The one manual working-artifact check explicitly selected company
and currency, which automatic checks intentionally leave unassessed.

All four expected invoices are uniquely posted, paid with native residual zero,
source/receipt-bound and bank-connected. All seven original/archive pairs verify;
mechanical audit errors and pending native call reviews are empty. Final report
scope keys match the reference. All 12 provisional downloads verify; annual VAT
now contains 62 native figure rows instead of zero. Six working scopes remain
provisional, with source completeness, statutory preparation and visual review
unresolved. These checks do not certify full accounting precision.

The first document settlement failed with the native one-checkpoint guard after
an evidenced incorporation-date edit changed the annual report start to 2 March.
Sol inspected retained state, restored the configured calendar scope and settled
successfully. Native checkpoint lookup by report ID can conflict with multiple
period-keyed checkpoints; the failed transaction's checkpoint state was rolled
back, so that precise failure state is not retained as a native readback. Two
annual-context calls then used the absent old ID before recovery to actual ID 2.
Other failures were local pointer/excerpt/source-copy/receipt-query inputs.
This recovery overhead and stochastic/shared-host variation prevent attributing
the faster run to the view alone. The checkpoint-period path needs a focused fix.

Private `completion-comparison-audit.json`, `completion-view-live-audit.json`,
first-document assertions, frozen evidence and compact usage measurements retain
the observations. Only campaign-owned services were stopped after readback;
disposable state is preserved. No production deployment or external act occurred.

### Native bank defaults and invoice deadline provenance

Odoo identifies generated LU bank/cash accounts using their native journal role
and assigns `lu_default_pcn_code` (bank `5131`, cash `516`). An explicit
`lu_pcn_code` override is preserved and takes precedence. Unlinked/custom account
codes are not inferred. The annual calculation consumes the effective metadata
without changing account IDs, journal defaults or prior postings.

Invoice commands accept a source deadline (`--due-date`), an evidenced installed
term (`--payment-term`) or unknown deadline (`--due-unknown`, also the default).
The helper retains source paths/hashes; Odoo retains the selected fact and its
native term-generated date. `lu_due_date_basis` and `lu_verified_due_date` separate
source evidence from Odoo's required technical date. Changing the native date or
term invalidates stale provenance. Unknown deadlines do not block supported
posting or matching. Paid invoices need no question solely to replace a fallback.

Focused validation: 202 Python tests passed in 2.60 seconds, the accounting skill
validator passed, and all 16 native metadata/VAT/year-end regressions passed in a
fresh disposable ledger. `acceptance/solo_metadata_assertions.py` adds read-only
GrandRoute checks for these safeguards and unchanged native report ownership.

The completed fresh two-email GrandRoute replay (`cf8c9d912110263c`, frozen
`2cf7e1a`) passed the bank/deadline assertions. All four invoices are uniquely
posted, paid and connected to actual bank payments; all 20 bank row dates and
signed amounts match the source-verified reference. Native 513001 maps to 5131,
retains the source closing balance EUR 32,410.76 and produces no PCN/balance
control warnings. Ten current native snapshot/PDF artifacts and 133 frozen
manifest hashes verify. Sol makes no report-generation or report-review calls.

The BMW purchase retains its evidenced native 30-day term and 18 May deadline.
Property, notary and the sale retain unknown calendar deadlines. The sale says
payment at delivery without stating its delivery date: a 15 June invoice date
does not certify that contractual event date. Paid unknown deadlines did not
block work or add client questions.

| Two-email metric | Previous | Current |
| --- | ---: | ---: |
| Processing seconds | 493.786 | 462.365 |
| Total input tokens | 1,681,071 | 1,853,519 |
| Uncached input tokens | 144,431 | 150,735 |
| Output tokens | 14,651 | 12,844 |
| Shell items | 53 | 38 |
| Model tool rounds | 19 | 22 |

Correctness improved; token efficiency is mixed. Runtime fell 6.36%, shell
items 28.30% and output 12.33%, while uncached input rose 4.36%. One retained
comparison does not isolate causality. A preliminary onboarding attempt was
cancelled when the skill exceeded the 8KiB startup limit; the corrected skill
is 7,957 bytes, startup-guidance tests pass and the interrupted run is excluded.

Loan maturity/instalment allocation, missing invoices/payroll, property allocation
and completeness remain legitimate client inputs. Q3 automatic draft selection
remains a separate native scope gap. Legacy report-evaluator errors are retained:
it reads the pre-wrapper handoff and expects strict filing versions. The targeted
audit verifies current post-wrapper working copies independently, without
claiming final filing readiness. Only campaign-owned services are stopped;
state/evidence remain available. No deployment or external action occurred.

### Empty intervening VAT periods

Routine native refresh now includes all monthly/quarterly working periods between
the first recorded activity and the current period. Empty Q3 is therefore visible
alongside Q1, Q2 and Q4. Existing scope configuration, bound coverage and native
authoritative-record controls continue to apply. Filing preparation and explicit
coverage do not infer nil returns from this automatic working-period selection.

Periodic snapshots include a native `posted_move_count`. A zero-activity PDF
states that no posted transactions are recorded and zero figures do not confirm
no activity: documents and period completeness remain unconfirmed. Completeness
stays `unassessed`, filing readiness stays false, and normal ledger downloads
deliver the unchanged native artifacts. The working-draft revision is 5 so old
checkpoints regenerate with this presentation.

Validation: 155 focused tests passed in 4.57 seconds, including monthly/quarterly
gap selection, year transitions, checkpoint reuse, future-posting boundaries and
authenticated zero-Q3 downloads. All 16 native regressions passed in fresh
disposable Odoo. Actual native delivery produced six current cases/six real PDFs
(Q1–Q4, annual VAT and year-end); Q3 snapshot and rendered PDF were checked for
zero posted activity and explicit incomplete status. No Sol calls, export errors,
deployment or external filing occurred. Prior GrandRoute benchmark artifacts
remain frozen and retain their original five-scope result.
