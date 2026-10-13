---
name: accounting-workbench
description: Operate tenant accounting with source inspection, evidenced native batches and audited handoff. Code generates reports.
---

# Accounting workbench

Follow AGENTS.md: Sol establishes facts/treatment; Odoo calculates. Reuse contracts;
consult Odoo skill/Luxembourg references for unfamiliar contracts/localization gaps.

## Establish evidence and independent work

Reuse prepared context or run `eisledger-odoo intake --prepare --output internal/JOB/intake`.
Reuse request/clock, sources, questions, native state/contracts. `assigned_work` pins inputs;
`source_index` supplies text IDs (plain text: `sN-text`). Prior summaries prove no readiness.
Inspect every relevant original page; extraction is not visual review. Preserve
conflicts, identifiers and actual unreadable/unreviewed coverage. Empty-ledger
intake uses returned `compose_stdin.argv`; mutations use native work.

Scope blockers to affected operations: unknown invoice tax may block posting while
supported collections, fees and clearing proceed. Reviewed sources are not proof
of recorded transactions. Retain dispositions/native references; see [completion](../odoo-accounting/references/completing-work.md).

For bank ownership, uncertain tax dependencies, deadlines and partner forms, read
[conditional work](references/conditional-work.md) before the affected operation.

## Inspect only what the decision needs

`workbench-help TOPIC --brief` lists actual section pointers without RPC; load the
needed `--field`. Use knowledge for unfamiliar treatment.

Use `records MODEL --fields FIELD ... --where FIELD OP VALUE`: native AND filters,
max100/page. Saved `result_handle` supports `result HANDLE --model MODEL --fields FIELD ...`
without RPC; omit selectors to discover keys/models.

Choose each line's account, then its tax, as successive decisions
([account and tax selection](references/account-selection.md)):
1. `inspect --candidates purchase|sale --account-menu --save NEW_FILE` (once per job;
   reuse it): pick kind > group > parent.
2. `--chart PARENT --accounting-date DATE --save NEW_FILE` lists its accounts; post
   with the row `id`, not the PCN code.
3. `--tax-menu --account-ids ID [--tax-rate R]` groups installed taxes by VAT-return
   effect and marks account/company defaults; pick the family the evidence supports.
4. Run that family's `next_argv`; post with the tax `id`.
Ambiguous choices remain exceptions. Defaults/history prove no treatment; evidence reporting overrides.
For bank balances use `inspect --bank-context --accounting-date YYYY-MM-DD`.
`inspect --capabilities deferred asset revenue` discovers metadata, not proven support.

Choose taxes by installed mappings/reporting tags and source treatment, not rate
or abbreviation alone; check active and price_include. Copy the source unit/net/gross input required by Odoo. Never substitute a total
for unit price, infer a discount or repair a calculation yourself.
Find copy handles with `inspect --source TEXT_ID --literal 'EXACT VALUE'`, then
`--copy FIELD HANDLE`. `--as-number FIELD` copies exact numeric literals without
formulas. For delimiter failure follow the returned `recovery_argv`.

## Currency, years and rejected inputs

Foreign currency: use `fx coverage|acquire|status`, then `fx revalue` for drafts;
see `workbench-help fx`. Odoo owns ECB evidence/conversion. Never manually write
rates or ask clients for them. `posted_activity_outside_financial_year` is agent-owned:
formation entries belong to the deed-defined first year. Never overlap years or
redate sources; see `workbench-help financial-years`. Rejected payroll inputs leave
still-open `client_document` issues declared.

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
Reuse archive paths/hashes and provenance/exception pointers. Pin decisions with
`--previous PATH --previous-sha256 SHA`. `review TEXT` records source limits, not final
review. Add `document --fact` only for source/receipt gaps.

Use `finish --output NEW_DIR`, with pinned `--previous` for your source checkpoint.
It discovers receipts and checks native prerequisites. Resolve returned account/input
gaps from evidence or own a precise exception; provider limits stay explicit. `completion.view` joins source decisions and submitted native work;
it cannot detect unsubmitted source transactions or establish accounting completeness.
Own every returned native gap before handoff. Use returned `command_shapes` and `compose_argv`; reprepare after changed work. Supply source/page, ownership and exception judgments once.
Helper owns audit/result envelopes, hashes and originals. Author a plain UTF8 reply; `reply --language fr|en|de|lb` sets the language for code-owned delivery notices.

Retain blockers. Valid handoff ends composition; revalidate changed inputs or precise
issues only. Draft delivery and external review/filing are separate states.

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
APIs remain available. Full result schema 2 and file handoff schema 1 are distinct.

Details: [exports](../odoo-accounting/references/artifact-export.md), [archives](../luxembourg-accounting/references/evidence-archive.md).
