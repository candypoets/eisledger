---
name: accounting-workbench
description: Operate tenant accounting with source inspection, evidenced native batches and audited handoff. Code generates reports.
---

# Accounting workbench

Follow AGENTS.md: Sol establishes facts/treatment; Odoo calculates.

Reuse prepared context and editable decisions. Otherwise run
`eisledger-odoo intake --prepare --output internal/JOB/intake`.
It supplies request/clock, sources, prior questions, native state and contracts.
Use exact fields/source lines for gaps; `assigned_work` pins inputs.
Use `source_index` for actual text IDs, including CSV/plain text (`sN-text`).
Prior states/checks/artifacts are historical observations, not current readiness.
Inspect every relevant original page;
extraction is not visual review. Preserve identifiers, conflicting facts and actual
unreadable/unreviewed coverage. Assess changed request/relevance/configuration.

Empty-ledger intake: use returned compose_stdin.argv; mutations use native work.

Reuse source/archive/result contracts; keep `summary.odoo_context={}` for runtime
evidence. Unknown fiscal year/relevance uses `undated`. Preserve facts, conflicts,
questions, limits and owners; `$source`/`$source_excerpt` avoids retyping.

Use [native work](references/native-work.md) for mutations or changed context.
Reuse prepared paths/contracts. Inspect targeted native selections before choosing
parties/accounts/taxes; batches retain idempotency, readbacks and reconciliation links.
Choose taxes by installed reporting tags/ancestry and source treatment, not rate
or abbreviation alone. Check active and price_include explicitly. Copy the exact
printed unit/net/gross input appropriate to that native contract; never substitute
a total for unit price, infer a discount or repair a tax calculation yourself.
If a treatment condition remains unresolved, retain affected invoice inputs with
`--draft` and its precise exception; continue supported cash work. Source wording
and successful native calculation alone do not establish tax eligibility.
Before importing bank/card activity, establish its company attribution from source
or prior evidence once per account/statement. If unknown, retain the statement and
ask; leave movements unposted. A known company account with unclear transaction
purpose can use suspense. Personal payment may support an evidenced company
expense/reimbursement, not import of the personal account. A cardholder name alone
proves neither ownership. Creating bank lines can post entries; unreconciled is not draft.

Invoices: `--due-date SOURCE_DATE` or `--payment-term NATIVE_ID` needs source
evidence; otherwise `--due-unknown` (default). Only `lu_verified_due_date` is
verified; payment dates prove no deadline. Unknown deadlines do not block
posting/matching or require a question for paid invoices.

`workbench-help TOPIC --brief` lists actual section pointers without RPC; load the
needed `--field`, reuse supplied contracts. Sections differ by topic. Knowledge
and targeted fields supply unfamiliar treatment/configuration; full APIs remain
available. Transport failure is an internal gap.

Use `work - --output internal/JOB/work-01` with a quoted text heredoc.
Sol supplies source IDs, native selections and literals; the helper owns JSON,
hashes and receipts. Work help supplies invoice/record/child/match syntax. Batch independent decided records or matches; inspect returned
invoice IDs before selecting bank items. Custom signatures use documented generic APIs.
Read `records MODEL --fields FIELD ... --where FIELD OP TYPE:VALUE`; filters AND.
Types: text, texts (CSV strings for in/not in), number, int, bool, ids.
`--include-inactive` exposes archived native candidates.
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

Target candidates by source names or actual IDs:
`inspect --candidates purchase|sale --account-ids ID ... --save FILE`.
Selectors scope native work/output; ID flags accumulate. Repeat
`--candidate-section partners|history|accounts|taxes|bank` for needed sections.
Taxes retain reporting context. No history means no inferred account candidates.
Use `--accounting-date YYYY-MM-DD` for PCN; accounts include role/reconcile fields.
`inspect --bank-context --accounting-date YYYY-MM-DD --save FILE` supplies journal
accounts and Odoo balances alone. `inspect --capabilities deferred asset revenue`
combines metadata discovery; presence is not proof of calculation support.
Find copy handles: `inspect --source TEXT_ID --literal 'EXACT VALUE'`;
use `--copy FIELD HANDLE`. For delimiter failure, follow returned `recovery_argv`.
Add `--as-number FIELD` for exact numeric copies; no formulas or lossy conversion.

For unresolved treatment, use [evidence conditions](references/evidence-conditions.md):
record scoped conditions once; pinned `work --decisions PATH --decisions-sha256 SHA`
and `--depends-on KEY` prevent unsupported dependent postings while allowing drafts.
Printed placeholders stay in evidence, not established company fields. VAT
registration, deduction entitlement, customer status and filing frequency differ.
Validate relevant partner inputs through native setup before posting/matching;
VAT validation success alone proves no eligibility. Choose the account role before
the cash batch. Reuse successful receipt fields until affected by later mutations.

Use `decide --record - --output NEW_DIR` for source judgments.
Identity provenance uses `note field_sources TEXT`; returned decisions contain
`/decisions/notes/field_sources`. Reuse it; no result-summary field is required. `review TEXT` here records source limits only; final review is separate.
It returns archive paths/hashes and remaining source IDs. Reuse
pinned `--previous PATH --previous-sha256 SHA` for deltas and final composition;
source judgments survive; unresolved accounting outcomes stay explicit.
Reuse native/summary exception references; see native work for `--exception`.

For completion use `decide --prepare --output NEW_DIR`.
Add pinned `--previous PATH --previous-sha256 SHA` for your source checkpoint.
`completion.view` joins accounting/source decisions and unresolved native outcomes.
Code generates and delivers VAT/year-end reports after the session, without a model
review pass. Use returned pointers, `command_shapes` and `compose_argv` to finish. Reprepare after
changed inputs or registered native work. Supply actual source/page,
ownership and exception judgments once.
Retain accounting blockers. Helper owns audit/result envelopes,
native references/hashes and exact originals. Author a plain UTF8 reply file.
Reuse same-bundle judgments; assess new bundles. Add `document --fact` only for
gaps/discrepancies in the supplied source/receipt inventory.

A valid handoff ends composition; revalidate only changed inputs or a precise issue.
Use [completion](../odoo-accounting/references/completing-work.md),
[artifact export](../odoo-accounting/references/artifact-export.md),
[archive detail](../luxembourg-accounting/references/evidence-archive.md) or
[operator method](../../agent_context/workbench-operator.md) for a concrete gap.

Configure custom account `lu_vat_purchase_category`, `lu_annual_vat_fields` and
`lu_pcn_code` during setup. Odoo supplies standard PCN defaults; no report JSON.
