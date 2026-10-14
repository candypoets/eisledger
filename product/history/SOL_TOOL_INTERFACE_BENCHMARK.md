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

### Native forms/source coverage benchmark — 2026-10-07

Frozen candidate `2b5162a`, campaign `runtime/goal-workloads-d890ad361fbf4695`,
compared with `81dd284` / `goal-workloads-a141b87339aa11fa`. Same pinned
`gpt-6.1-sol` medium profile, agent image, accounting clock, fixture hashes and
complete initial native snapshots. Fresh isolated databases; three concurrent
workers; Cignite four emails, SaaS three, Consulting onboarding plus Q1. All nine
stages and all three first-email technical assertions passed. Native per-response
usage and command counts reconcile exactly. No benchmark ledger was repaired.

| Scenario | Uncached input, previous → current | Output tokens, previous → current | Shells | Model tool calls |
|---|---:|---:|---:|---:|
| Cignite | 129,559 → 147,613 (+13.93%) | 10,572 → 10,860 (+2.72%) | 27 → 24 | 23 → 21 |
| SaaS | 233,616 → 200,177 (−14.31%) | 23,293 → 20,365 (−12.57%) | 110 → 74 | 33 → 33 |
| Consulting | 238,407 → 200,009 (−16.11%) | 15,603 → 13,656 (−12.48%) | 121 → 65 | 35 → 28 |

Aggregate uncached input fell 8.94%, output 9.27%, and input including cache
16.97%; shell commands fell 258 → 163 (36.82%). Model tool calls fell 91 → 82.
Shell counts are not model round trips or CLI invocations: Consulting invoked the
Odoo CLI 79 times versus 108, partly bundling commands. Processing times were
Cignite 350.957 → 371.471s, SaaS 698.052 → 690.195s, Consulting 580.774 → 480.396s.
These timings are secondary to tokens and scope; this is one sample per scenario.

**Correctness is mixed; overall equivalent-work success is false.**

- Cignite passed all four semantic/source checks. Unsupported card activity and
  other-entity invoices remained unposted; no company identifiers were invented.
- SaaS passed 41 current financial checks and 49 original-source partner checks. All seven printed
  addresses and four corporate classifications were captured upfront, fixing the
  prior run's seven address omissions/four person defaults. Seven creations
  declared 21 source groups: 14 identity/address groups and three consumer tax
  groups were accounted for; four uncertain tax identities remained explicit.
  Five source-backed net/fee/customer-credit entries and the bank payout replace
  the previous gross/fee/transit representation; native reconciliation and source
  literal comparisons cover the same supported cash. Seven invoices remain
  justified tax-held drafts. Three attempted printed VAT identifiers failed native
  validation and rolled back; exact identifiers remained in comments/evidence.
  Completion retained and owned those three failed operations plus four tax-source
  gaps. There was no master-data correction after completion feedback.
  Unlike the previous run, it did not configure advance custom VAT mappings while
  the filing regime remains unknown. No current VAT artifact was eligible in
  either run, but the future setup work differs; this also limits equal-work
  attribution of token savings. Representation-specific transit checks are
  replaced by direct-bank/full-reconciliation checks, with the invariant mapping
  retained in the scenario audit.
- Consulting retained all 67 prior semantic checks: 66 passed, and the annual VAT
  mapping completeness check failed. Its 65 core financial/source/reconciliation
  checks and 21 partner/company checks passed: ten exact invoices, fifteen bank
  movements, eleven reconciliation links, and correct native bank/deposit values.
  All 18 draft scopes/36 artifacts, including incomplete Q3, were delivered. But
  four accounts had no annual VAT mapping: service income 703300, office expense
  612100, software/support 613200, and bank fees 613380. The annual draft has **14
  warnings versus zero**: thirteen unmapped lines plus the field 022/037 equality
  control. Metadata was available; Sol did not configure it. This is incomplete
  accounting setup, not a missing client fact or a report-review task for Sol.

Both accounting agents used the new native form and literal input syntax. The
saved cross-batch result reader succeeded: SaaS retrieved seven invoice readbacks
in one call; Consulting's three result calls succeeded. All twelve Consulting
partner groups were accounted for upfront. No agent invoked routine report
review/generation commands or issued commands after a valid final handoff.

Remaining friction is broader than completion: six failed SaaS shell commands
(local quoting, unsupported flag/help shape, source-copy recovery and helper
signature mismatches); four Consulting failures (unsupported output-size flag,
help pointer, unknown knowledge topic and the resulting first handoff rejection).
Consulting used two Python JSON inspections; no Python request builder or
independent accounting calculation was observed. The invalid knowledge RPC
required receipt review and recomposition. Both runs still used broad saved
context/candidate dumps. The source form improved completeness; it did not remove
these discovery and recovery costs.

The next structural gap is to expose missing reporting classifications on used
accounts before handoff, with precise native configuration ownership. This should
use native metadata/completion checks, leaving calculations and generated report
review with code. A faster run that omits this setup must not count as a clean
performance win. Candidate validation before launch: 857 focused/broader regression
tests passed, then the added form CLI test passed in a 54-test module; skill valid.

Evidence: `audit-verdict.json`, `audit-metrics.json`,
`aggregate-usage-comparison.json`, `usage-reconciliation.json`,
`initial-comparison-controls.json`, `isolation-proof.json`, `priority-audit.json`,
and each scenario's `semantic-audit.json` / source/master-data audit under the
campaign directory. Full observations, failed commands and immutable receipts are
retained for review.

Cleanup verified all 18 campaign-owned containers stopped (six running native
services), zero OOM events, zero remaining owned workers/services. Evidence and
databases retained; unrelated services untouched.

### Native prerequisites and routine finish — implementation, 2026-10-07

`finish --output NEW_DIR` prepares a completion view from existing receipts,
retained source judgments and a read-only Odoo prerequisite observation. The
returned composition command binds that observation by hash and rechecks native
freshness before handoff. A changed ledger returns `needs_refresh`; uncertain
operations still require their existing receipt review. `decide` remains an alias
for existing integrations, and generic native operations remain available.

Installed addons extend one native prerequisite interface. VAT shares annual
ledger extraction and classification with its generator; year-end shares its PCN
validator and uses native balance aggregation; payroll exposes retained native
preparation outcomes without recalculating them. Gaps carry affected native IDs,
period, configuration field and ownership. Sol resolves supported inputs or owns
the precise exception. This does not certify source completeness, fiscal
eligibility, filing readiness or capabilities without a provider. Asset coverage
is explicitly unsupported when no provider is installed. Generated reports stay
in the automatic code-owned delivery phase; no Sol report review is added.

Standard annual mappings are effective defaults on three exact, unchanged Odoo
chart identities: service sales (004), IT services (188), and other bank expenses
(328). They require the original account name/type/code, LU company, and a leaf
present in the effective 2023–2026 form profile. Explicit configuration wins;
renamed/custom accounts and opt-outs remain untouched. General subcontracting
6121 is deliberately not assigned an office-expense default. The chart identifies
its broader purpose, so source-specific use still needs a supported classification.
Sources: [Odoo 17 Luxembourg chart](https://raw.githubusercontent.com/odoo/odoo/17.0/addons/l10n_lu/data/template/account.account-lu.csv)
and the repository's pinned annual field lists, including the
[official 2025 form changes](https://ecdf.b2g.etat.lu/ecdf/formdocs/communications/20240902-eCDF_modifications_formulaires_2025-FR.pdf).

Regression coverage exercises actual native provider method bodies with an offline
ORM and the real annual/PCN validators, effective-year defaults and overrides,
missing mappings, payroll ownership, changed native inputs, evidence tampering,
and completion RPC journaling. Tests do not connect to live Odoo. The benchmark
must additionally exercise real addon installation and all nine workload stages.

### Native prerequisite benchmark — 2026-10-07

Frozen candidate `dd01746`, campaign `runtime/goal-workloads-2335eab5803ebb9b`,
compared with `2b5162a` / `goal-workloads-d890ad361fbf4695`. Same image, model,
reasoning effort, clock, fixtures and email scopes; matching initial native
snapshots with fresh tenant/database identities. All nine emails completed in
three parallel workers, all first-email assertions passed, and native usage
reconciles exactly. Candidate validation: **1,314 regression tests passed** and
the accounting-workbench skill validated. No benchmark ledger was repaired.

| Scenario | Uncached input, previous → current | Output tokens, previous → current | Shells | Model tool calls |
|---|---:|---:|---:|---:|
| Cignite | 147,613 → 124,166 (−15.88%) | 10,860 → 11,219 (+3.31%) | 24 → 31 | 21 → 25 |
| SaaS | 200,177 → 209,901 (+4.86%) | 20,365 → 20,871 (+2.48%) | 74 → 82 | 33 → 27 |
| Consulting | 200,009 → 199,723 (−0.14%) | 13,656 → 14,439 (+5.73%) | 65 → 97 | 28 → 24 |

Aggregate uncached input fell 2.56% (547,799 → 533,790); output rose 3.67%
(44,881 → 46,529). Input including cache fell 15.27%; cache behavior and different
work make this unsuitable as an isolated tool improvement claim. Shells rose
163 → 210, while model tool calls fell 82 → 76. Processing seconds rose in each
scenario: Cignite 371.471 → 423.532, SaaS 690.195 → 699.162, Consulting 480.396 →
538.940. This is a completeness improvement with mixed efficiency, not a speed win.

**Supported accounting checks pass; the previous reporting regression is fixed.**

- Cignite: all four semantic/source checks pass. Card ownership/business-purpose
  gaps and invoices addressed to PromoVie remain scoped client questions;
  unsupported transactions are unposted and no company identifier is invented.
- SaaS: all 41 preserved financial checks and 49 source master-data checks pass.
  All supported processor collections, fees and bank payout are recorded and
  reconciled; seven invoice drafts retain their tax blockers. Three rejected
  source VAT identifiers remain in comments/evidence. All seven addresses and
  legal forms were entered upfront. Completion exposes the missing VAT filing
  regime plus the existing failed-operation/source-coverage exceptions, all
  explicitly owned. A different standard bank-charge account, 613330, receives
  supported explicit field 328; IT 613200 receives native effective default 188.
  Five initial evaluator flags are retained in `semantic-audit-initial.json`:
  four were case-sensitive matching of “Incomplete draft” despite retained
  source amounts, and one assumed there must be no mapping writes. The explicit
  review verifies the actual source discrepancies and supported mapping; no
  accounting requirement was removed.
- Consulting: all 67 preserved checks and 21 master-data checks pass. Ten paid
  invoices, fifteen bank movements, eleven reconciliation links, native balances,
  and all 18 scopes/36 artifacts remain supported. Annual 2025 VAT warnings fall
  **14 → 0**. Native effective defaults provide services 004 and IT 188; Sol
  configures office support 332 and bank charges 328 before completion. This run
  avoids the prior general-subcontracting account. “Office support services”
  still does not uniquely establish an expense subcategory: the selected
  professional-services account/office-reporting field is plausible, with that
  judgment limit documented separately from the passing mechanical checks.

The real addons installed and the native prerequisite/freshness calls succeeded:
eight observations and seven final validations cost **4.962 seconds of RPC time
combined**. Every routine completion included native checks even when the agent
used the compatible `decide --prepare` spelling; all seven final compositions
used `finish`. SaaS exercised ownership of an actual native missing-regime gap.
Consulting configured mappings before its first check, so this live run does not
prove missing-mapping recovery; offline tests exercise that branch. No Sol report
generation/review or commands after a valid handoff occurred. No agent Python
commands were observed.

The remaining waste is measurable: Cignite had one local missing-page-argument
error; SaaS six local errors; Consulting eight. Repeated `--where` quoting/type
guesses, unsupported limit/depth/help flags, and account/mapping discovery dominate
the avoidable loops. Consulting made 29 native-read shell commands, 12 candidate
queries and 22 documentation/schema/knowledge commands; actual CLI invocations
rose 79 → 90 and native RPCs 159 → 183. SaaS had 18 documentation/schema/knowledge
commands returning about 78 KB. Native form help's `/request` alias worked and
saved result reads succeeded. These observations support simplifying query and
metadata discovery next; they do not justify weakening accounting checks.

The failing baseline omitted reporting setup, so equal-work causal performance
is not established. These three fixtures also do not validate every accounting
treatment, payroll case or asset workflow. Missing-provider limits remain explicit.

Evidence: campaign `audit-verdict.json`, `audit-contract-verification.json`,
`audit-metrics.json`, `aggregate-usage-comparison.json`, `usage-reconciliation.json`,
`prerequisite-audit.json`, `priority-audit.json`, `initial-comparison-controls.json`,
`isolation-proof.json`, and scenario semantic/master-data/evaluation/source-
classification audits. Cleanup verified all 18 owned containers stopped, including
six native services, zero OOM, zero owned workers/services remaining. Databases,
source evidence and traces retained; unrelated services untouched.
