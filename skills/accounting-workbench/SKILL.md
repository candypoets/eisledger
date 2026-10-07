---
name: accounting-workbench
description: Operate tenant accounting with source inspection, evidenced native batches and audited handoff. Code generates reports.
---

# Accounting workbench

Follow AGENTS.md: Sol establishes facts/treatment; Odoo calculates. This skill owns
routine execution, recovery and handoff. The Odoo skill supplies unfamiliar native
contracts; the Luxembourg skill supplies localization guidance. Load references for concrete gaps; reuse supplied contracts.

## Establish evidence and independent work

Reuse prepared context and editable decisions. Otherwise run
`eisledger-odoo intake --prepare --output internal/JOB/intake`.
It supplies request/clock, sources, prior questions, native state and contracts.
Use exact fields/source lines for gaps; `assigned_work` pins inputs. `source_index`
lists actual text IDs, including CSV/plain text (`sN-text`). Historical states and
prior agent summaries are not current readiness or original evidence.
Inspect every relevant original page; extraction is not visual review. Preserve
conflicts, identifiers and actual unreadable/unreviewed coverage. Empty-ledger
intake uses returned `compose_stdin.argv`; mutations use native work.

Treat each meaningful source item and its operations separately. Missing invoice
tax treatment can block posting/allocation while evidenced customer collections,
fees and processor clearing proceed. Scope each blocker to the operation needing
the missing fact. A reviewed CSV is not proof its transactions were recorded.
Keep dispositions and native references in the source assessment. Use [completion boundaries](../odoo-accounting/references/completing-work.md)
for mixed cases and blocker ownership.

Before importing bank/card activity, establish company attribution once per
account/statement from source or retained evidence. Unknown ownership blocks that
import; known company ownership with unclear transaction purpose can use suspense.
Personal payment may support an evidenced company expense/reimbursement, not an
import of the personal account. A cardholder name proves neither ownership.
Creating bank lines can post entries; unreconciled is not draft.

## Inspect only what the decision needs

`workbench-help TOPIC --brief` lists actual section pointers without RPC; load the
needed `--field`. Sections differ by topic. Use knowledge for unfamiliar treatment/configuration. Native APIs remain available; capability gaps stay internal.

Read `records MODEL --fields FIELD ... --eq FIELD VALUE` or `--in FIELD VALUE ...`;
filters AND using native field types. `workbench-help query` covers advanced queries.
Saved responses give `result_handle`; use `result HANDLE --model MODEL --fields FIELD ...` for batch readbacks,
with optional `--operation KEY` to narrow selection.
Omit selectors to discover keys/models. Saved observations are historical.

Target `inspect --candidates purchase|sale` by source name or actual IDs; repeated
ID flags accumulate. `--candidate-section partners|history|accounts|taxes|bank`
selects needed sections. `--accounting-date YYYY-MM-DD` pins PCN/reporting context;
`--reporting-search LABEL` finds annual field labels without a report ID.
`inspect --bank-context --accounting-date YYYY-MM-DD --save FILE` supplies journal
accounts and native balances. `inspect --capabilities deferred asset revenue`
combines metadata discovery; presence does not prove calculation support.

Choose taxes by installed mappings/reporting tags and source treatment, not rate
or abbreviation alone; check active and price_include. Copy the exact printed
unit/net/gross input appropriate to the native contract. Never substitute a total
for unit price, infer a discount or repair a calculation yourself.
Find copy handles with `inspect --source TEXT_ID --literal 'EXACT VALUE'`, then
`--copy FIELD HANDLE`. `--as-number FIELD` copies exact numeric literals without
formulas. For delimiter failure follow the returned `recovery_argv`.

## Apply, verify and recover

Use [native work](references/native-work.md) for the needed mutation contract.
Use `work - --output internal/JOB/work-01` with a quoted text heredoc. Sol supplies
source IDs, native selections and literals; the helper owns JSON, hashes and
receipts. Batch independent decided records/matches. Inspect returned invoice IDs
before selecting bank items. Custom signatures use documented generic APIs.

Record scoped [evidence conditions](references/evidence-conditions.md) once.
Pinned `work --decisions PATH --decisions-sha256 SHA` and `--depends-on KEY`
check declared dependencies. Retain affected invoice inputs with `--draft` and a
precise exception; apply only actual dependencies. VAT registration, deduction,
counterparty status and filing frequency differ. Printed placeholders stay in
evidence. Validate relevant partner inputs before dependent posting/matching;
native VAT validation alone proves no eligibility. Choose account role and
persistent native reporting classifications during setup; details in native work.

Invoice `--due-date SOURCE_DATE` or `--payment-term NATIVE_ID` needs evidence;
otherwise `--due-unknown` is the default. Only `lu_verified_due_date` is verified;
payment dates prove no deadline. Unknown deadlines do not block posting/matching
or require a question for paid invoices. A suspected supplier overcharge alone
does not block evidenced posting/payment; retain the query separately.

Receipt `verified_expected_fields` passed native equality checks against the
request; `observed_fields` are returned values needing relevant source comparison.
Neither proves classification. Both are readbacks: reuse them until affected by
later mutations, inspect additional saved fields locally, and query only missing
or changed native state. Check reconciliation links/residuals, not just paid flags.

Proven zeroRPC rejection needs only correction into an unused path. A failed read
needs lookup correction/disposition; uncertain mutation needs receipt and native
state inspection before retry. Never replay a batch or change keys to bypass
uncertainty. `receipts --pending --save NEW_FILE` exposes unresolved calls; await
running calls and refresh this historical snapshot. Successful stale receipts
need no failure review. Use [RPC recovery](../odoo-accounting/references/rpc-execution.md#failure-is-not-rollback)
for an unfamiliar failure.

## Record decisions and finish once

Use `decide --record - --output NEW_DIR` for source judgments. Identity provenance
uses `note field_sources TEXT`, retained at `/decisions/notes/field_sources`.
Reuse returned archive paths/hashes, provenance pointers and exception references.
Pinned `--previous PATH --previous-sha256 SHA` carries decisions into later deltas
and completion. `review TEXT` records source limits; final review is separate.
Reuse supplied source/archive/result contracts and `$source`/`$source_excerpt`.
Add `document --fact` only for gaps in supplied source/receipt data.

Use `decide --prepare --output NEW_DIR`, with pinned `--previous` for your source
checkpoint. `completion.view` joins source decisions and submitted native work;
it cannot detect unsubmitted source transactions or establish accounting completeness.
Account for supported operations and precise blockers before handoff. Use returned
pointers, `command_shapes` and `compose_argv`; reprepare after changed inputs or
registered native work. Supply source/page, ownership and exception judgments once.
Helper owns audit/result envelopes, hashes and originals. Author a plain UTF8 reply.

Code generates/checks/delivers VAT and year-end drafts after the session. Routine completion needs no Sol report review or per-report readiness assessment. Retain accounting blockers. A valid handoff ends
composition; revalidate only changed inputs or a precise issue. Draft delivery and
external review/filing are separate states.

Use [completion](../odoo-accounting/references/completing-work.md) for outcome checks,
[artifact export](../odoo-accounting/references/artifact-export.md) for explicitly
requested export operations, and [archive detail](../luxembourg-accounting/references/evidence-archive.md)
for an uncovered archive rule.
