# Native work contracts

Read the needed section for an unfamiliar helper contract. The workbench skill
owns execution, recovery and handoff. Sections cover deadlines, account/tax
selection, source copies, authority inputs, saved queries, batches, reporting
coverage, retained decisions and statement headers.

## Invoice deadlines

Invoice deadlines use `--due-date YYYY-MM-DD` only for a source-stated date, or
`--payment-term ID` for an evidenced term using an inspected installed native ID.
Omitting both (or `--due-unknown`) records an unknown contractual deadline.
The helper binds retained source paths/hashes. Odoo computes payment-term dates;
`lu_due_date_basis` and `lu_verified_due_date` distinguish the evidenced result
from `invoice_date_due`, which can contain Odoo's required technical fallback.
Changing the native date or term invalidates stale provenance. Payment dates do
not establish deadlines. Unknown deadlines do not block posting or matching,
and paid invoices need no client question solely to replace the fallback.

## Account and tax selection

Configure persistent native account reporting fields during classification. For
custom accounts these include supported `lu_vat_purchase_category`,
`lu_annual_vat_fields` and `lu_pcn_code`; Odoo supplies standard PCN defaults.
Use installed contracts and source treatment, not per-report JSON mappings.

For ordinary account/tax discovery prefer `inspect --candidates purchase
--partner-name 'SOURCE NAME' --tax-ids ACTUAL_ID --limit 10 --save internal/candidates.json`;
omit unused selectors. This requires no JSON writer. Advanced native selectors use
`inspect --query-file QUERY --save FILE`, e.g. explicit fiscal-position scope.
Select purchase/sale direction from source facts; use actual partner/account/tax IDs
when known, or a bounded partner/account name. Optional matching `move_type` selects
invoice/refund repartitions. Selectors choose the corresponding native sections: partner/history, accounts or
taxes with signed tags and report ancestry. Repeated ID flags accumulate distinct IDs.
With explicit actual `tax_ids`, select `mapping_selection:{scope:"selected_taxes"}`
for mappings touching either source/destination endpoint; optional `position_ids`
restricts them. Use `scope:"positions"` with actual position IDs, or `all_company`
for a broad configuration/year-end question. Default legacy mappings cover only
returned fiscal positions; an unseen parent page cannot establish empty mappings.
Keep all alternatives, removals and unknown/truncated links. Mapping observations
need fresh configuration evidence; unchanged ledger fingerprint is insufficient.
Name matches, history, rates and tax IDs never establish identity or treatment.
Use returned `fallback_query`/`fallback_queries` for missing/truncated metadata:
legal id-ordered pages retain the original domain and archived/shared records
with explicit `active_test:false,preserve_domain:true`. Ordinary exact inspection
keeps its defaults unless these read-only options are selected. Preserve internal
capability unknowns and source ambiguities separately. Read more only for a concrete
gap; ordinary inspect remains available. Exact candidate queries omit unrelated
source payloads; reuse the prepared current-source projection. When supplied,
`native_work` gives actual job-private commands and safe unfilled recipe inputs.
Use `workbench-help TOPIC --brief` for actual section pointers, then select the
needed `--field POINTER`. Sections differ by topic; `/request` is not universal
and the empty pointer, not `/`, selects a whole object. Ordinary full topic help
remains available. No classifier or automatic treatment runs.

For a specific tax question, pass actual tax IDs without unused partner/account
selectors; output retains taxes, signed repartitions, reporting ancestry and
fiscal mappings. `--candidate-section taxes|accounts|partners|history|bank` scopes
both native work and output; repeat as needed. Only fetched sections are retained.
`not_requested_sections` are absent observations, not empty native data. Display-
omitted fetched detail has saved pointers. Reuse unchanged evidence; refresh after
relevant mutations. Without account selection or posted history, no chart prefix
is returned as a candidate.

Use `inspect --bank-context --accounting-date YYYY-MM-DD --save NEW_FILE` for
journal/liquidity relationships and native balances alone. For a deployed capability
question, `inspect --capabilities deferred asset revenue --limit 10 --save NEW_FILE`
combines model/module searches and matching account.move fields. Metadata presence
is not proof of supported calculations; inspect the relevant native contract.

## Exact source copies

Find exact source-copy handles with
`inspect --source TEXT_ID --literal 'EXACT VALUE' --first LINE --limit COUNT`;
select the intended occurrence and use `--copy FIELD HANDLE`. A failed delimiter
copy returns `recovery_argv` for that one retained line with handles.

Exact copying in `work` accepts `--copy-line FIELD TEXT_ID LINE` (full text,
layout whitespace preserved), `--copy-after FIELD TEXT_ID LINE 'EXACT PREFIX'`,
`--copy-between FIELD TEXT_ID LINE 'EXACT PREFIX' 'EXACT SUFFIX'`, and
`--copy-column FIELD TEXT_ID LINE 'EXACT SEPARATOR' ONE_BASED_COLUMN`.
The latter three select bounded field values; ambiguous/missing delimiters remain
errors. Do not substitute generic line-number labels for actual bank descriptions.
Source-copy failures identify the generated input field before any ledger call;
correct that selection, not the accounting treatment or other batch inputs.

For numeric copies add `--as-number FIELD` to any copy selector, for example
`--copy-column amount s14-text 3 ',' 4 --as-number amount`. The helper preserves
the exact selector/source and converts a finite numeric literal into both input
and expected readback before RPC. No separate expectation for that field.
Plain copy remains text. No formulas, locale inference, whitespace stripping or
rounding; ambiguous/non-numeric/lossy values fail locally with a field pointer.
Correct that selection or supply an explicitly supported numeric input.

## Authority inputs

Authority evidence uses help topic `authority`: it advertises the shipped native
ingest inputs, typed fact fields, provenance and recovery. For text-only work use
an ordinary document `record --create --source ID --archive CATEGORY/NATIVE_YEAR`,
which binds the canonical path/hash and preserves original bytes before RPC, one `child --field fact_ids --model
eisledger.authority.fact` per explicit fact, and `--action action_record` only
after choosing to freeze that reviewed projection. Omit Odoo-generated source_key,
fact digests and value_present; child linkage needs no guessed document IDs.
The existing `ingest_document(payload)` is an atomic idempotent alternative for
generic calls. Read the actual consumer's `evidence-contract` before applying
facts: recording alone does not authenticate the source or apply its facts.

For annual reporting classification, account candidates return `reporting_context`
for `--accounting-date YYYY-MM-DD`. Select `--reporting-search LABEL` for paged
installed labels without creating or selecting a declaration. Metadata defaults to
`TVA_DECA`; `--reporting-form TVA_DECAS` explicitly selects the simplified form.
That selection does not establish eligibility. Current mappings, standard defaults,
and account-level review needs are distinct; source ambiguities remain exceptions.
Unsupported profiles stay unknown. These are setup inputs, not report review.

## Selected records and saved queries

Use `records MODEL --fields FIELD ... --eq FIELD VALUE` or `--in FIELD VALUE ...`.
Native metadata preserves text identifiers and validates relation IDs, booleans,
selection values and dates before searching. Filters AND; `--unset FIELD` means
absent, while text `false` remains text. `workbench-help query` covers advanced
`--where` and JSON domains, paging and inactive records.

Save pages with `--save NEW_FILE`. Every saved response supplies `result_handle`.
Use `result HANDLE --operation KEY --model MODEL --fields id ref amount_total`
for invoice, generic work or bank receipts. Omit --operation to read one model
across the saved batch; each observation keeps its operation state/hash and pointer.
Omit all selectors to discover keys/models.
A saved record page accepts `result HANDLE --fields id ref --ids 17 18` directly.
`--limit`/`--after` page saved rows; native coverage remains separate. Missing fields
or IDs fail locally. `--field POINTER` reads other saved objects; top-level pointers
are listed automatically. Follow bounded continuations for large nested values.
Handles pin bytes, not freshness; later mutations can require a fresh native read.

## Native batches and readbacks

Use `workbench-help work --field /request` for invoice/line and record/child
commands. The helper generates source-bound requests and native readbacks. For
saved apply receipts, `verified_expected_fields` lists native equality checks
against the request; `observed_fields` lists returned values needing relevant
source comparison. Values omitted from the compact view remain in the saved file.
Inspect additional fields with `result HANDLE --operation KEY --model MODEL --fields FIELD ...` locally.
Use the workbench skill's recovery contract for failures.

For a proven selected bank relationship use `match-bank`; verify actual native
reconciliation links/residuals. For multiple already-decided relationships, bank
help supplies the `matches` envelope and mandatory per-match checkpoints. A later
uncertain call stops dispatch; inspect exact keys/readbacks before resuming.
Historical ranks are candidates, not matching decisions. The same operation
boundaries and account ownership requirements apply as in the workbench skill.

## Source reporting coverage

When sources establish an overall reporting interval, use ordinary source-bound
apply with native `ensure_report_coverage(coverage,sources)`, one kind per operation.
Select exact evidenced start/end; native fiscal/filing configuration owns periods.
`workbench-help reports --field /coverage_apply` gives the complete VAT template;
`/coverage_limits` and `/coverage_readback` cover other kinds and precise limits.
Native ensures editable drafts and persistent source bindings without calculations
or versions. Settlement then retains every bound scope/artifact across jobs.
Keep trading completeness, first-filing applicability and readiness as explicit
source judgments; ensuring an empty draft never establishes a nil return.
## Handoff and recovery references

Use the workbench skill's `decide` handoff once; routine reporting runs in code
when the session ends. Explicit export recovery can use `status --deliver`
without recalculation. `workbench-help call-review` documents receipt dispositions.
When using the full result API, keep `summary.odoo_context={}` for runtime evidence.

## Retain document decisions during work

Use `eisledger-odoo decide --record - --output internal/JOB/source-01` with the
same `document ID --archive CATEGORY/NATIVE_YEAR --disposition TEXT --assessment
TEXT --pages 1,2|none` commands used at completion. Partial source inventories
are allowed here; the output names remaining sources and makes no readiness
claim. Add facts only for an uncovered source field. Record source exceptions,
notes and actions when established, without predicting native outcomes.
Use another pinned record checkpoint when a new exception becomes established
during native work. A source checkpoint can include the exact retained native
receipt as exception evidence; it still cannot carry scope/readiness judgments.

For subsequent changes, use `--previous PATH --previous-sha256 SHA` with a new
immutable output directory. Pass the source checkpoint to completion preparation
to see its recorded sources/exceptions and receive the pinned finish command.
Final `decide BUNDLE COMMANDS` also accepts that pinned
source checkpoint and requires accounting exception owners,
source review limits, status and reply. Changed intake/source/text/selected evidence
rejects reuse. Scope judgments from a prior settlement are never transferred by
a source checkpoint. Early archive paths and authority `work --archive` use the
same original basename and source ordinal; no filename/hash reconstruction.

Record an exception's owner, reason and sources once, then select its named
reference where that exact reason applies:

```text
exception INPUT --owner client --source 1 --message 'Provide the missing contract date'
exception CONFIG --owner internal_configuration --message 'Native report configuration needs completion'
missing --exception INPUT
risk --exception CONFIG
outcome O1 --exception CONFIG
```

Native/scope selections belong to final `decide BUNDLE`; early `decide --record`
stores exceptions and summaries only. `--assessment-exception` supplies the exact
reason, not a readiness decision: choose state/trigger/checks independently.
Client questions should select client-owned reasons; keep internal gaps separate.
The reply stays an authored UTF8 file. Unknown references fail locally; references
retain pinned lineage and do not silently clear blockers.

Explicit report operations can check provisional working copies locally; this is
not part of routine accounting completion. For a requested artifact check, use `artifact-check SETTLEMENT --working
--company 'EXACT NATIVE COMPANY LABEL' --currency EUR --output NEW_DIR`. It checks
file hashes against native draft metadata, snapshot kind/scope and row inventory,
selected company/currency and PDF parsing without rendering or RPC. Without those
identity selections, company/currency comparisons remain unassessed. Its full
inspection preserves every scope, native blocker and export gap; bounded output
has exact pointers. No PDF financial-cell/layout, source treatment, freshness or
visual review is established. Complete statutory packages use the ordinary
`artifact-check`; any professional report review belongs to the human workflow.

## Statement headers and HTML fields

Create a statement header and its journal-linked children together. For example,
using actual selected source/journal IDs and literal source amounts:

```
record STATEMENT_KEY --source SOURCE_ID --model account.bank.statement --create --text name 'EXACT_SOURCE_PERIOD_LABEL' --number balance_start SOURCE_OPENING --number balance_end_real SOURCE_CLOSING --read date
child --field line_ids --model account.bank.statement.line --id journal_id JOURNAL_ID --text date SOURCE_MOVEMENT_DATE --text payment_ref 'EXACT_SOURCE_DESCRIPTION' --number amount SOURCE_AMOUNT
```

Repeat children for all selected movements. `date` on the header is computed from
its lines; it is not the statement's printed period-end input. Keep that source
period in the evidence. Creating empty headers first can leave currency/date
context absent. Bank ownership and source-account alignment still apply.

HTML fields such as `account.move.narration` use Odoo's field normalization for
readback comparison. Receipts retain original expected text, actual stored HTML
and normalized comparison. Other text fields remain exact; differing descriptions
still fail and roll back the source operation.

## Native forms and source coverage

Prefer `--set FIELD VALUE` and `--expect FIELD VALUE`; Odoo metadata supplies types.
`--clear FIELD` explicitly unsets a value. Existing typed flags remain available.
Use `form res.partner` once for reusable identity/address/tax identity groups and
actual native defaults. Defaults are observations, never source evidence.
For each partner record, declare `--review identity supported "printed company"`,
`--review address supported "printed billing address"`, and a source-supported
tax_identity state. Legal form/address do not depend on VAT eligibility.
States: supported, partial, unknown, conflicting, not_applicable. Supply every
source-supported field; never invent missing fields to satisfy a group. Partial
or unknown groups retain supported writes and return owned completion outcomes.
For existing source-verified values use --expect without rewriting them.
A correction supersedes only its reviewed groups by native operation ID.

## Native completion prerequisites

`finish --output NEW_DIR` discovers saved receipts and queries installed native
prerequisite providers. Its response lists only actionable gaps, exact native
IDs/fields, effective year and suggested ownership, plus provider coverage.
Standard chart identity defaults are resolved inside Odoo; explicit account
overrides take precedence. General subcontracting and custom accounts may require
source-specific annual classification. Use actual year/form metadata for a gap;
no report creation or generated-report review is needed.

Fix an evidenced input with `work`, then prepare a fresh finish view. Otherwise
assign `native N --exception KEY` to a precise existing owned exception. Draft work
and unrelated records can proceed. Finish checks its native fingerprint before
handoff, including native writes outside registered work receipts. Unsupported
providers never certify the associated accounting capability.
