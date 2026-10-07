---
name: accounting-workbench
description: Operate tenant accounting with source inspection, evidenced native batches and audited handoff. Code generates reports.
---

# Accounting workbench

Follow AGENTS.md: Sol establishes facts/treatment; Odoo calculates. Use the Odoo skill for unfamiliar native contracts and Luxembourg references for
localization gaps. Reuse supplied contracts.

## Establish evidence and independent work

Reuse prepared context; otherwise run
`eisledger-odoo intake --prepare --output internal/JOB/intake`.
Reuse its request/clock, sources, prior questions, native state and contracts.
`assigned_work` pins inputs; `source_index` gives actual text IDs (CSV/plain text:
`sN-text`). Prior summaries prove neither source facts nor current readiness.
Inspect every relevant original page; extraction is not visual review. Preserve
conflicts, identifiers and actual unreadable/unreviewed coverage. Empty-ledger
intake uses returned `compose_stdin.argv`; mutations use native work.

Scope blockers to affected operations: unknown invoice tax may block posting while
supported collections, fees and clearing proceed. Reviewed sources are not proof
of recorded transactions. Retain dispositions/native references; use [completion boundaries](../odoo-accounting/references/completing-work.md) for mixed work.

For bank ownership, uncertain tax dependencies, deadlines and partner forms, read
[conditional work](references/conditional-work.md) before the affected operation.

## Inspect only what the decision needs

`workbench-help TOPIC --brief` lists actual section pointers without RPC; load the
needed `--field`. Use knowledge for unfamiliar treatment.

Read `records MODEL --fields FIELD ... --where FIELD OP VALUE` (e.g. `code =like '61%'`,
`name ilike deposit`); filters AND using native field types. Pages hold at most 100.
Saved responses give `result_handle`; `result HANDLE --model MODEL --fields FIELD ...`
reads retained evidence without RPC. Optional `--operation KEY` narrows selection;
omit selectors to discover keys/models.

To choose an account, prefer `inspect --candidates purchase|sale --account-code 61`
(or names/IDs) over browsing the chart: it adds reporting consequences. Scope by
`--candidate-section partners|history|accounts|taxes|bank`. `--accounting-date` pins
reporting context; `--reporting-search LABEL` finds annual labels without a report.
Rows join native purpose, history pointers, PCN, statement lines, effective annual mappings and
selection reasons. History/defaults establish no treatment. Record reporting
overrides with reason/evidence; reassess `lu_reporting_review_required` gaps.
For bank balances use `inspect --bank-context --accounting-date YYYY-MM-DD`.
`inspect --capabilities deferred asset revenue` discovers metadata, not proven support.

Choose taxes by installed mappings/reporting tags and source treatment, not rate
or abbreviation alone; check active and price_include. Copy the source unit/net/gross input required by Odoo. Never substitute a total
for unit price, infer a discount or repair a calculation yourself.
Find copy handles with `inspect --source TEXT_ID --literal 'EXACT VALUE'`, then
`--copy FIELD HANDLE`. `--as-number FIELD` copies exact numeric literals without
formulas. For delimiter failure follow the returned `recovery_argv`.

## Apply, verify and recover

Mutation details: [native work](references/native-work.md).
Use `work - --output internal/JOB/work-01` with a quoted text heredoc. Sol supplies
source IDs and literals; use `--set FIELD VALUE` / `--expect FIELD VALUE` with native
types. The helper owns JSON, hashes and receipts. Batch independent records. Inspect returned invoice IDs
before selecting bank items. Native APIs remain available.

`verified_expected_fields` passed native comparisons with the request;
`observed_fields` were only returned. Compare relevant source facts and treatment.
Reuse readbacks until affected by changed work; inspect saved fields before querying.
Reconciliation requires links/residuals, not just paid flags.

Proven zero-RPC rejection permits correction to a new path. Failed reads need
correction/disposition; uncertain writes need receipt/native-state inspection
before retry. Never replay batches or change keys to bypass uncertainty.
`receipts --pending --save NEW_FILE` exposes unresolved calls; wait for running
calls and refresh historical snapshots. Follow [RPC recovery](../odoo-accounting/references/rpc-execution.md#failure-is-not-rollback)
for unfamiliar failures. Successful stale receipts need no failure review.

## Record decisions and finish once

Use `decide --record - --output NEW_DIR` for source judgments. Identity provenance
uses `note field_sources TEXT`, retained at `/decisions/notes/field_sources`.
Reuse returned archive paths/hashes, provenance pointers and exception references.
Pinned `--previous PATH --previous-sha256 SHA` carries decisions into later deltas
and completion. `review TEXT` records source limits; final review is separate.
Add `document --fact` only for gaps in supplied source/receipt data.

Use `finish --output NEW_DIR`, with pinned `--previous` for your source checkpoint.
It discovers receipts and checks native prerequisites. Resolve returned account/input
gaps from evidence or own a precise exception; provider limits stay explicit. `completion.view` joins source decisions and submitted native work;
it cannot detect unsubmitted source transactions or establish accounting completeness.
Own every returned native gap before handoff. Use returned `command_shapes` and `compose_argv`; reprepare after changed work. Supply source/page, ownership and exception judgments once.
Helper owns audit/result envelopes, hashes and originals. Author a plain UTF8 reply; `reply --language fr|en|de|lb` sets the language for code-owned delivery notices.

Code generates/checks/delivers VAT and year-end drafts after the session. Routine completion needs no Sol report review or per-report readiness assessment. Retain accounting blockers. A valid handoff ends
composition; revalidate only changed inputs or a precise issue. Draft delivery and
external review/filing are separate states.

For an ordinary invoice, the sequence is source review → targeted candidate lookup
→ native work → receipt/source comparison → finish. A work block looks like this
(example IDs/literals only; substitute inspected IDs and source values):

```sh
eisledger-odoo work - --output internal/JOB/work-01 <<'WORK'
invoice phone-v1 --source 7 --type in_invoice --partner 16 --currency 126 --invoice-date 2026-05-31 --date 2026-05-31 --ref 'SOURCE_REF' --post --total 117 --tax-total 17
line --name 'SOURCE_DESCRIPTION' --qty 1 --price 100 --account 411 --tax 51
WORK
```

Use source-copy handles for printed identifiers/numbers. `--post` requires supported
treatment; otherwise retain a draft and precise scoped exception. Generic native
APIs remain available. `finish` is canonical completion; `decide --prepare` is a
compatibility alias. Full result schema 2 and file handoff schema 1 are distinct.

Details: [completion](../odoo-accounting/references/completing-work.md),
[explicit exports](../odoo-accounting/references/artifact-export.md),
[archives](../luxembourg-accounting/references/evidence-archive.md).
