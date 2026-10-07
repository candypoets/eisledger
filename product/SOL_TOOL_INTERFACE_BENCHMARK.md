# Native tool interface benchmark

The three parallel scenarios completed all nine emails on frozen candidate
`81dd284`, compared with `78af20f`. The new tools were used successfully, and
Consulting removed nine annual VAT mapping warnings. This is **not an overall
speed or precision win**: uncached input increased 5.7%, output increased 3.8%,
and SaaS omitted source-supported partner addresses and company/person types.
Financial checks and source-data completeness are reported separately.

Evidence: `runtime/goal-workloads-a141b87339aa11fa/`.
Baseline: `runtime/goal-workloads-2485fa5631d52d25/`.
The evaluated ledgers were not repaired after the runs.

**Implementation.** Saved responses expose a path-and-hash result handle.
`result HANDLE --model MODEL --fields FIELD ...` reads retained observations
locally; `--operation KEY` narrows selection. Native receipts retain operation
state, request hash and record provenance. Ordinary saved objects expose their
actual field pointers. The reader validates private paths and exact file hashes;
retained observations do not establish current ledger freshness.

`records MODEL --fields FIELD ... --eq FIELD VALUE` and `--in FIELD VALUE ...`
use Odoo field metadata for literal conversion. Text identifiers retain leading
zeros; relation IDs, dates, booleans and selections are validated before record
search. Existing advanced queries remain available. Simple-filter definitions
supply the parser and public help together. No financial calculations moved into
the CLI.

Account candidates now include effective-year reporting context: current mapped
field labels, native standard defaults, purchase categories and account mapping
review needs. `--accounting-date` with `--reporting-search` finds installed labels
without selecting a declaration. Metadata form selection is explicit and does
not establish filing eligibility. Unknown profiles remain unknown. Odoo retains
all accounting and report calculations; Sol still supplies source classifications.

**Comparison controls.** Same source hashes, admitted email prefixes (Cignite 4,
SaaS 3, Consulting 2), pinned agent image, `gpt-6.1-sol` medium, accounting clock
2026-10-06 and initial native snapshots. Execution occurred on 7 October. Each
scenario used a fresh isolated Odoo database and workspace; email was mocked.
Peak concurrency was three. All nine workers passed isolation checks; all three
first-email technical assertions passed immediately. Application and native addon
bytes intentionally differ for the implementation. One sample per scenario does
not isolate stochastic or model-service variation. Counts cover Sol only.

| Scenario | Uncached input before → after | Output before → after | Shells before → after | Processing seconds before → after |
| --- | ---: | ---: | ---: | ---: |
| Cignite | 145,090 → 129,559 (−10.7%) | 10,584 → 10,572 (−0.1%) | 27 → 27 | 322.390 → 350.957 |
| SaaS | 215,732 → 233,616 (+8.3%) | 21,851 → 23,293 (+6.6%) | 77 → 110 | 610.365 → 698.052 |
| Consulting | 208,463 → 238,407 (+14.4%) | 15,223 → 15,603 (+2.5%) | 100 → 121 | 556.890 → 580.774 |

Totals: uncached input 569,285→601,582; output 47,658→49,468; input including cache
6,125,125→8,041,198 (+31.3%); shells 204→258; model tool calls 81→91; failed
shells 12→16. Native trace usage reconciles with canonical totals and all shell
commands match trace timestamps. Processing times are per-scenario sums, not
parallel campaign duration; they are secondary evidence.

**Accounting and source completeness.** Cignite passes its four selected checks:
no unsupported card movements, no other-entity invoices posted, no invented
company identifiers, and retained source/artifact integrity.

Consulting passes 67 reviewed accounting checks plus 21 partner/company checks.
All ten invoices match source dates, evidenced due dates, and native net/VAT/gross
values, and are posted and paid. Fifteen bank movements and eleven payment links
match the source evidence. Native reports preserve opening 50,000, closing 55,886.15
and refundable deposit 1,500. Eighteen draft scopes and 36 artifacts include the
incomplete zero-activity Q3 draft. The four transacted counterparties retain
corporate type, country, VAT and addresses. Postcode `L-1234` became `1234` with
Luxembourg retained as country; this is a representation change.

Actual 2025 metadata supported services 004, office 332, software-support 188 and
bank-fee 328 classifications. The previous nine annual VAT mapping warnings are
absent. Sol did no report generation or generated-report review. This additional
supported setup work explains part of the increased workload. Initial audit
assumptions about a scanned invoice's embedded text and the deposit account's
native type were reviewed against the raw page and actual account; original
flags remain retained.

SaaS passes 41 financial checks but **fails overall source-data completeness**.
All five collections and fees match source amounts, dates and customers. Gross
collections, separate per-charge fees and payout transit are a valid alternative
to the prior net-per-charge representation. Eleven processor lines and two
transit lines fully reconcile. Native reports show bank 8,320, fees 180, unapplied
customer credits 8,500, and zero processor/transit balances. Seven invoices remain
justifiably draft; no unsupported opening funding or personal-card payment was
posted. Source net values and unresolved printed VAT discrepancies remain retained.

However, all seven partner billing addresses were omitted, and four clearly
corporate counterparties defaulted to individuals. The previous run supplied
those values. Raw PDF paths, hashes, page numbers and address literals support
these findings; they are not inferred from the previous run alone. Countries
match sources, and no unsupported VAT numbers or tax amounts were supplied.
These are agent omissions, not missing client evidence. They did not alter the
observed cash amounts but can affect later counterparties, documents and treatment.
The overall SaaS verdict remains fail. Consulting has no equivalent omission.

SaaS also made useful reporting setup: fees 328 and cloud/API drafts 188, and
corrected a nonleaf revenue PCN 703 to leaf 7033 after the dated context disclosed
the issue. The latter affected draft invoices only. Supplier native due-date
fields still contain Odoo defaults, but the evidence basis stays unknown with
no verified deadline or agent-authored source claim. VAT drafts remain blocked
by company regime/frequency evidence; the annual draft and two artifacts exist.

**Observed friction.** Successful simple queries: SaaS 11 and Consulting 17.
Each substantive run rejected one mixture with legacy filters. Other local query
errors used the legacy DSL incorrectly. No blocked native accounting operation
was observed. The remaining errors include unsupported `--max-bytes`, wrong help
topic, missing condition evidence, an incomplete source-copy span, placeholder
checksum, and the result reader restriction described below.

SaaS made 19 native reads versus 6 and 20 candidate lookups versus 3; Consulting
made 24 versus 29 and 13 versus 7 respectively. Documentation/schema output grew
60,614→74,205 bytes for SaaS and 80,913→81,549 for Consulting. Dated annual-label
searches numbered nine and six: English terms sometimes returned no matches in
French profiles, and saved metadata required additional local selections.
Some searches supported the new classifications; their navigation overhead was
still real. Broad account searches and a final live invoice-list read added cost.

Both substantive runs eliminated Python commands, but substituted eight SaaS and
seven Consulting `jq` reads. Consulting's `jq` reads returned 69,650 bytes. Removing
Python alone therefore does not demonstrate efficient evidence access. Total
shell output grew 241,591→318,590 bytes for SaaS and 246,103→361,122 for Consulting.
Neither run made commands after a valid completion handoff. All seven `decide`
handoffs across the campaign stopped correctly; the other two jobs used intake.

**Correction after the frozen benchmark.** The initial result reader required
one operation/readback when selecting a model. Consulting attempted the natural
batch selection, received a local rejection, and issued 11 separate result reads.
Those 11 reads were one parallel model tool call taking 3.344 seconds, not eleven
model round trips. Their outputs totaled 11,273 bytes; the preceding index view
was 11,254 bytes. They required no fresh Odoo state.

The follow-up reader accepts one model across a batch, preserving each operation's
state/hash and exact record pointer, repeated historical IDs, blocked-operation
coverage, bounded output and continuation. Replaying the actual saved benchmark
file returned all 11 exact observations in one local call and 4,838 bytes, with no
RPC. This is a deterministic interface check, **not a remeasured Sol performance
improvement**. A second local fix makes arbitrary saved objects with keys such as
`receipts` navigable without claiming they are validated native work receipts.
Neither correction changed the frozen campaign or its accounting outcomes.

Validation: 384 focused tests passed before the campaign. The broader 35-module
CLI regression selection passed 840 tests in 17.36 seconds. After the final bulk
reader correction, 47 focused result/receipt/help/guidance tests passed; the skill
validator and byte budget also pass. The actual receipt replay verifies exact
records and provenance. No new full Sol run was made after the follow-up correction.

The remaining general problem is source-to-record completeness: successful
operations prove submitted fields, not that Sol submitted every relevant fact.
The SaaS omission should drive an explicit comparison between established source
facts and the record fields actually supplied, using retained evidence and
readbacks. More scenario-specific wording would not establish that coverage.
Mixed query syntax, label discovery and verbose saved-context reads remain
measured interface work, rather than a basis for claiming this version is faster.

All 18 campaign-owned containers are stopped, including six running Odoo/PostgreSQL
services after audit readbacks. No OOM occurred. Evidence and disposable data are
retained; unrelated services and the shared checkout were untouched. No production
deployment, external email, filing or payment occurred.

### Next candidate: native forms and explicit source coverage

The routine `work` input accepts `--set FIELD VALUE`, `--expect FIELD VALUE` and
`--clear FIELD`, resolved from native metadata once per model per batch before
mutation. Existing typed inputs, source-copy selectors and native APIs remain
available. Simple read filters can compose with typed `--where` filters using AND.
`form MODEL` supplies selected native metadata and observed defaults/existing
values; the reusable counterparty form covers identity, address and tax identity.

Counterparty receipts now distinguish native equality from declared source
coverage. `--review GROUP STATE REASON` retains supported, partial, unknown,
conflicting or inapplicable information. Unassessed/partial groups keep supported
writes and become explicit owned completion outcomes. A later verified correction
supersedes only its groups, using native operation IDs rather than local receipt
registration order. Defaults are observations, never automatically source-backed
inputs. This cannot discover a printed fact that the operator never noticed.

The candidate also includes the previously unbenchmarked saved batch-result reader
from `7e4dcd5`. The forthcoming three-scenario comparison therefore measures both
changes together. Original fixture bytes, pinned model/image/accounting clock and
email scope remain fixed; source master data joins the financial verdict.
