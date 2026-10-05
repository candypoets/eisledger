# Native work and completed-artifact handoff

Read the relevant section for supported mutations, reconciliation, report/artifact preparation or full-scope result assembly. Sol supplies all judgments; helpers preserve the existing native boundary and durable evidence.

Settlement also ensures annual VAT drafts by posted calendar year. Annual VAT
uses `lu.annual.vat.declaration` with `year`, `filing_regime`, `source_mode`,
`preparation_state`, `version_id`, `field_values_json`, `ledger_snapshot_json`
and `exceptions_json`. Inspect those exact fields; this model has no
`inspect_preparation` method. Preserve native partial results and precise internal
mapping/configuration/capability gaps. Future periodic snapshots are draft
readiness limits. Native `action_prepare` performs computation; do not recompute
independently or request client documents for internal capability gaps.

For ordinary account/tax discovery prefer `inspect --candidates purchase
--partner-name 'SOURCE NAME' --tax-ids ACTUAL_ID --limit 10 --save internal/candidates.json`;
omit unused selectors. This requires no JSON writer. Advanced native selectors use
`inspect --query-file QUERY --save FILE`, e.g. explicit fiscal-position scope.
Select purchase/sale direction from source facts; use actual partner/account/tax IDs
when known, or a bounded partner/account name. Optional matching `move_type` selects
invoice/refund repartitions. This returns actual native fields, posted invoice votes,
signed tags and installed report ancestry together, reducing repeated catalog reads.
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
fiscal mappings. `--candidate-section taxes|accounts|partners|history` explicitly
selects output sections, repeat as needed. The full native observation stays in
the saved hash-bound file; omitted sections carry exact pointers. Retrieve needed
unchanged sections locally; refresh relevant native evidence after configuration
or ledger changes. Narrow output is not proof of complete native coverage.

Exact copying in `work` accepts `--copy-line FIELD TEXT_ID LINE` (full text,
layout whitespace preserved), `--copy-after FIELD TEXT_ID LINE 'EXACT PREFIX'`,
`--copy-between FIELD TEXT_ID LINE 'EXACT PREFIX' 'EXACT SUFFIX'`, and
`--copy-column FIELD TEXT_ID LINE 'EXACT SEPARATOR' ONE_BASED_COLUMN`.
The latter three select bounded field values; ambiguous/missing delimiters remain
errors. Do not substitute generic line-number labels for actual bank descriptions.
Source-copy failures identify the generated input field before any ledger call;
correct that selection, not the accounting treatment or other batch inputs.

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

For selected native records, use `records MODEL --fields FIELD ... --where FIELD
OP TYPE:VALUE`; repeated filters are AND. `workbench-help query --field /request`
gives explicit text/integer/number/boolean/ID literals, complex-domain fallback,
continuation and inactive-record context. For large native snapshots, select the
needed native field once with `--save FILE --field /records/0/EXACT_SUBFIELD`.
Full page/query/hash remain private; coverage/blockers stay visible. Inspect
other exact saved pointers locally, rather than print/rg a whole minified file or
repeat the RPC. Retained observations do not establish current native freshness.
For saved arrays, use `inspect --saved FILE --sha256 HASH --field /records --rows
--columns id ref state --limit 20 --after 0`. Select actual literal column names
and follow the returned `array_view.next_after` while `has_more`. This cursor is
an offset into the retained array, separate from the native ID cursor or native
`has_more`. Full cells are never clipped; omitted columns and stopped row pointers
remain explicit. A row too large to display needs narrower columns/exact fields.
Review selected tax active/price_include and signed reporting ancestry: matching
rates or names do not prove the reporting category. Preserve literal net/unit/gross
source distinctions; no discount inference, arithmetic or trial posting to decide.

- Apply source-bound batches with stable idempotency keys and `--save` receipts.
  For call recovery use `receipts --pending --save NEW_FILE`: full private
  history retained, bounded unresolved native calls displayed. Proven local
  zeroRPC failures are counted separately; unresolved reviews remain visible.
  Saved apply output gives exact native IDs and uncompared native outputs; source
  fields already verified by Odoo are not repeated. The full saved file is unchanged.
  For another exact value use `inspect --saved FILE --field POINTER`; optionally
  bind `--sha256` to its saved reference. This is local inspection, no new RPC.
  Prefer `work - --output internal/JOB/work-01` with concise text commands; helper
  generates JSON/transport/source hashes/readbacks, not classifications. Public
  `workbench-help work --field /request` documents invoice/line and generic
  record/child inputs, plus JEV bank-match batches. No Python or JSON writer.
  Verify identity before create. Use exact source selectors, not guessed offsets
  or identifiers; inspect help covers literal text and table-column selectors.
  Native field metadata is authoritative; never guess localization aliases.
  `records` blocks unavailable fields before querying: blocked/null means no query,
  never an empty ledger or accounting capability gap. Choose actual names explicitly.
  For a proven selected bank relationship use `match-bank`; verify actual native
  reconciliation links/residuals. Historical ranks are candidates, not decisions.
  For multiple already-decided relationships, bank help provides the same command's
  `matches` batch envelope and mandatory saved per-match checkpoints. This reduces
  model round trips while retaining each source's existing native guards/receipt.
  A later uncertain call stops dispatch; inspect exact keys/readbacks before resuming.
  Preserve ambiguous inputs unposted with a precise blocker; continue unaffected
  work. Failed classification needs no second classifier or trial permutations.
- When sources establish an overall reporting interval, use ordinary source-bound
  apply with native `ensure_report_coverage(coverage,sources)`, one kind per operation.
  Select exact evidenced start/end; native fiscal/filing configuration owns periods.
  `workbench-help reports --field /coverage_apply` gives the complete VAT template;
  `/coverage_limits` and `/coverage_readback` cover other kinds and precise limits.
  Native ensures editable drafts and persistent source bindings without calculations
  or versions. Settlement then retains every bound scope/artifact across jobs.
  Keep trading completeness, first-filing applicability and readiness as explicit
  source judgments; ensuring an empty draft never establishes a nil return.
- Run `settle --save internal/settlement.json` after ledger changes. Odoo ensures
  affected VAT/native fiscal-year drafts, reuses unchanged fingerprints/versions
  and generates all calculations/artifacts. Resolve supported native configuration
  from source evidence; `inspect --preparation MODEL --ids ...` provides singleton
  diagnostics. Settle again only after changed inputs. Compact state retains native
  validation evidence; repeat validation for actual failure/change/uncertainty.
  Annual developer-schema gaps stay precise internal gaps. No external authority.
- Use `artifact-check SETTLEMENT --output internal/inspection` for all delivered
  hashes/XML/PDF fields/page text/bounds and previews. Open supplied previews and
  flagged pages; investigate discrepancies and record actual coverage. Mechanical
  checks do not prove visual/expert review or submission acceptance. Keep all
  required artifacts/snapshots/validation records, zeros and review limitations.
  Prepared native-work metadata supplies exact artifact-check argv. Preserve its
  full `inspection.json`; `workbench-help audit --field /preview_review` gives
  the actual review acknowledgment shape and requires explicit viewed coverage.
- Finish with `settle --current --prepare NEW_DIR`. Add `--previous PATH
  --previous-sha256 SHA` for your current source checkpoint; it validates before
  native dispatch and carries the exact reference into `completion.compose_argv`.
  `completion.view` joins every report's native state/calculation flag, scope,
  blocker handles, draft snapshot metadata, hash-checked files and PDF parser/page
  results. It names recorded exceptions and counts remaining source/native/scope
  decisions. Read the returned `command_shapes` and use `compose_argv` directly.
  Supply document/source assessment and
  actual page coverage, each native scope/state/check, explicit owner-tagged
  exceptions, actual review limits, native blocker dispositions and plaintext
  reply file. The helper reuses source excerpts/readbacks/hashes, archives exact
  originals and assembles validated audit/result JSON. Sol writes each judgment
  once. Native blockers remain; omitted checks unknown, passed needs selected
  evidence. All affected scopes require assessment. No JSON/Python audit writer.
  Automatic local checks do not set those checks, filing readiness or review.
  Company/currency comparisons stay unassessed unless explicitly selected.
  Missing files/parser/export remain precise gaps beside unaffected reports.
  The report view is bounded to 12KiB/20 reports; `continuation_argv` pages exact
  saved rows locally. `view.evidence` and `exact_pointers` retrieve missing sources,
  recorded exceptions or global gaps with `inspect --saved PATH --sha256 SHA
  --field POINTER`. An oversized row needs exact fields or `--rows --columns`,
  not financial-cell clipping. Full pinned evidence retains every report/gap.
  After registered native work or changed intake/files, prepare a fresh bundle;
  final composition checks local hashes and receipt-index freshness without RPC.
  This does not monitor independent Odoo writes; refresh native evidence after
  such changes. Explicit `decide --prepare --settlement SAVED --receipts FILES
  --output NEW_DIR` remains available with the same source checkpoint flags.
  Pinned --previous/--previous-sha256 supports explicit same-bundle deltas.
  Novel external evidence/payroll-package/correction shapes use the existing full
  result API; its public help exposes precise contracts without code inspection.

For uncertain mutation, `status --key KEY` and native readback precede retry; never
change keys or replay blindly. `status --deliver` recovers existing exports without
recalculation. A missing receipt while execution may continue is not failure.
`workbench-help call-review` documents explicit failed/uncertain receipt disposition.
Zero-RPC syntax failures need no ledger review; actual native failures remain.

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
source checkpoint and requires current scope assessments, native blocker owners,
checks, review limits and reply. Changed intake/source/text/selected evidence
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
native N1,N2 --exception CONFIG
scope S1 --state needs_input --assessment-exception INPUT --blocker INPUT
```

Native/scope selections belong to final `decide BUNDLE`; early `decide --record`
stores exceptions and summaries only. `--assessment-exception` supplies the exact
reason, not a readiness decision: choose state/trigger/checks independently.
Client questions should select client-owned reasons; keep internal gaps separate.
The reply stays an authored UTF8 file. Unknown references fail locally; references
retain pinned lineage and do not silently clear blockers.

Completion preparation automatically checks provisional working copies locally.
For a specific gap/change or explicit identity check, use `artifact-check SETTLEMENT --working
--company 'EXACT NATIVE COMPANY LABEL' --currency EUR --output NEW_DIR`. It checks
file hashes against native draft metadata, snapshot kind/scope and row inventory,
selected company/currency and PDF parsing without rendering or RPC. Without those
identity selections, company/currency comparisons remain unassessed. Its full
inspection preserves every scope, native blocker and export gap; bounded output
has exact pointers. No PDF financial-cell/layout, source treatment, freshness or
visual review is established. Complete statutory packages keep the ordinary
`artifact-check` and actual visual-review workflow.
