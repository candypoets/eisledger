---
name: accounting-workbench
description: Operate tenant accounting with source inspection, evidenced native batches and audited handoff. Code generates reports.
---

# Accounting workbench

Follow AGENTS.md: Sol establishes facts/treatment; Odoo calculates.

Reuse prepared context and editable decisions. Otherwise run
`eisledger-odoo intake --prepare --output internal/JOB/intake`.
It supplies request/clock, source excerpts/hashes, prior questions, native state,
capabilities and public contract. Use exact fields/source lines for gaps. Retain
raw mail; inspect MIME/base64 for transport discrepancies. `assigned_work` pins inputs.
Use `source_index` for actual text IDs, including CSV/plain text (`sN-text`).
Prior states/checks/artifacts are historical observations, not current readiness.
Inspect every relevant original page;
extraction is not visual review. Preserve identifiers, conflicting facts and actual
unreadable/unreviewed coverage. Assess changed request/relevance/configuration.

Empty-ledger intake uses returned compose_stdin.argv or
`intake BUNDLE DECISIONS --output internal/JOB/result.json`; fill explicit judgments
and reuse its archive/audit/handoff. Existing work or supported mutations use native work.

Reuse returned source/archive/result contracts. Keep `summary.odoo_context={}`;
runtime attaches verified context from evidence. Unknown fiscal year or legal
relevance uses `undated`. Use `$source`/`$source_excerpt` for exact printed facts.
State the no-work reason once. Preserve material facts, conflicts,
question, coverage limit and owner; handles retain excerpts without retyping.

Existing work/drafts, unknown capability, changed evidence/configuration or
supported mutations use inspect/work/apply/status and [native work](references/native-work.md).
Reuse prepared native_work paths/source selections/contracts. Inspect candidates before choosing parties/accounts/taxes. Source-bound
batches require idempotency, native readbacks and reconciliation relationships.
Choose taxes by installed reporting tags/ancestry and source treatment, not rate
or abbreviation alone. Check active and price_include explicitly. Copy the exact
printed unit/net/gross input appropriate to that native contract; never substitute
a total for unit price, infer a discount or repair a tax calculation yourself.
If a treatment condition remains unresolved, retain affected invoice inputs with
`--draft` and its precise exception; continue supported cash work. Source wording
and successful native calculation alone do not establish tax eligibility.

Invoices: `--due-date SOURCE_DATE` or `--payment-term NATIVE_ID` needs source
evidence; otherwise `--due-unknown` (default). Only `lu_verified_due_date` is
verified; payment dates prove no deadline. Unknown deadlines do not block
posting/matching or require a question for paid invoices.

`workbench-help TOPIC --brief` lists actual section pointers without RPC; load the
needed `--field`, reuse supplied contracts. Sections differ by topic. Knowledge
and targeted fields supply unfamiliar treatment/configuration; full APIs remain
available. Transport failure is internal, not absent company or client evidence.
Authority projections use help `authority` and consumer `evidence-contract`.
Authority `record --create --archive CATEGORY/NATIVE_YEAR` preserves source bytes
and binds path/hash before RPC; Odoo generates source keys and fact digests.

Prefer `work - --output internal/JOB/work-01` with quoted text heredoc. Work help
documents invoice/line, generic record/child and bank-match syntax. Sol supplies
source IDs, native selections and source literals; helper owns JSON, hashes,
readback envelopes and retained commands/receipts. No Python writer or routine
JSON assembly. Batch independent decided records or matches; inspect returned
invoice IDs before selecting bank items. Custom signatures use documented generic APIs.
Read with `records MODEL --fields FIELD ... --where FIELD OP TYPE:VALUE`; repeat
filters as AND, e.g. `--where partner_id = int:17 --where reconciled = bool:false`.
Text, number and IDs use `text:VALUE`, `number:VALUE`, `ids:17,18`; IDs are observed,
not inferred. `--include-inactive` explicitly exposes archived native candidates.
For large fields use `--save FILE --field POINTER`, then inspect the saved hash.
Oversized saved selections return bounded previews and exact `inspect_argv`/
`next_argv`; follow those for missing detail. Saved state is historical.
Page saved arrays with `inspect --saved FILE --field POINTER --rows --columns
id ref --limit 20 --after 0`; full cells and omitted-column/cursor coverage stay explicit.

Proven zeroRPC rejection needs only the precise correction into an unused path.
Failed/uncertain RPCs require receipt review and native readback before retry.
Unknown posting inputs remain precise blockers. A supplier-charge query alone
does not block posting evidenced invoice amounts and matching an evidenced payment;
preserve the query separately without altering printed amounts.
`receipts --pending --save NEW_FILE` exposes unresolved calls. Await running calls
and refresh this historical snapshot. A successful stale receipt needs no review.

Target candidates to source partner/account names or selected actual IDs:
`inspect --candidates purchase|sale --partner-name NAME --tax-ids ID ... --limit 10
--save FILE`; omit unused selectors. Tax-only IDs return reporting context;
`--candidate-section taxes|accounts|partners|history` selects output; repeat as needed.
Direction alone returns chart prefixes. Read omitted fields locally:
`inspect --saved FILE --sha256 HASH --field POINTER`. Use
`inspect --source TEXT_ID --literal 'EXACT SOURCE VALUE'` issues handles for each actual
occurrence (TEXT_ID is s1-embedded/actual OCR channel, not document ordinal); choose
one via `work --copy FIELD HANDLE`. `--copy-line` preserves layout whitespace;
delimiter/column copies select exact values. Keep actual bank descriptions.

Retain reviewed document treatment with `decide --record - --output NEW_DIR`
as you work. `review TEXT` here records source limits only; final review is separate.
It returns archive paths/hashes and remaining source IDs. Reuse
pinned `--previous PATH --previous-sha256 SHA` for deltas and final composition;
source judgments survive; unresolved accounting outcomes stay explicit.
Record exceptions when established; native/summary references can reuse
their reason/owner without retyping. See native work for `--exception` syntax.

For completion use `decide --prepare --output NEW_DIR`.
Add pinned `--previous PATH --previous-sha256 SHA` for your source checkpoint.
`completion.view` joins accounting/source decisions and unresolved native outcomes.
Code generates and delivers VAT/year-end reports after the session, without a model
review pass. Use the view's exact pointers/continuation for
omitted detail, `command_shapes` and `compose_argv` to finish. Reprepare after
changed inputs or registered native work. Supply actual source/page,
ownership and exception judgments once.
Retain accounting blockers. Helper owns audit/result envelopes,
native references/hashes and exact originals. Author a plain UTF8 reply file.
Same-bundle deltas reuse judgments; new bundles need assessment. Inventory
joins selected source texts and verified receipt facts. Add `document --fact`
only for an uncovered field or discrepancy, not to repeat known identifiers.
Local corrections edit retained commands; they need no new accounting pass.

Separate client facts, review and internal gaps. Compose validates its handoff;
revalidate only a change or precise issue.
Use [completion](../odoo-accounting/references/completing-work.md),
[artifact export](../odoo-accounting/references/artifact-export.md),
[archive detail](../luxembourg-accounting/references/evidence-archive.md) or
[operator method](../../agent_context/workbench-operator.md) for a concrete gap.

Configure `account.account.lu_vat_purchase_category`, `lu_annual_vat_fields` and
`lu_pcn_code` for custom accounts during accounting setup. Odoo supplies standard
PCN defaults and retains tax purchase purpose. No annual-report JSON mappings.
