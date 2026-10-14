# Consolidated skills: supported cash completed, mixed efficiency

The three parallel scenarios completed all nine admitted emails on commit
`78af20f`. SaaS now records the five supported customer collections and reconciles
the processor payout while leaving seven invoices draft. Consulting retains the
checked accounting and improves part of its annual VAT mapping, but uses more
commands and tokens. Cignite uses fewer commands with roughly unchanged tokens.
This is a supported-work improvement, not a uniform efficiency win.

Current evidence: `runtime/goal-workloads-2485fa5631d52d25/`.
Immediate baseline: `runtime/goal-workloads-6bccf7ee7ef6c165/`, commit `325e358`.
The candidate also includes the previously unmeasured `2dded32` completion-message
correction; this is not an isolated test of documentation alone.

## Comparison controls

Same source fixture hashes, email prefixes (Cignite four, SaaS three, Consulting
two), frozen accounting clock, agent image, `gpt-6.1-sol` medium profile, native
addon bytes and empty initial ledger snapshots. The accounting clock remains
6 October 2026 for comparability; execution occurred on 7 October. Each scenario
received a fresh database and workspace. Peak concurrent accounting jobs: three.
All nine workers had only their own workspace, read-only application mounts, no
Docker socket and no evaluator/fixture mount. Mail remained mocked.

All three first-email technical checks passed before the campaign finished.
Every one of the 204 shell commands matched native trace timestamps; per-response
usage reconciles with canonical route totals. No compactions occurred. Numbers
count Sol only. One trial per scenario cannot isolate stochastic/model-service
variation; time is secondary to equivalent supported work and token consumption.

## Measurements against the immediate baseline

| Scenario | Uncached input before → after | Output before → after | Shell calls | Processing seconds |
| --- | ---: | ---: | ---: | ---: |
| Cignite | 148,612 → 145,090 (−2.4%) | 10,526 → 10,584 (+0.6%) | 35 → 27 | 385.990 → 322.390 |
| SaaS | 166,596 → 215,732 (+29.5%) | 14,632 → 21,851 (+49.3%) | 66 → 77 | 571.878 → 610.365 |
| Consulting | 180,639 → 208,463 (+15.4%) | 12,897 → 15,223 (+18.0%) | 76 → 100 | 516.333 → 556.890 |

Total input including cache: 5,030,503 → 6,125,125 (+21.8%). Uncached input:
495,847 → 569,285 (+14.8%). Output: 38,055 → 47,658 (+25.2%). Shells: 177 → 204;
model tool rounds: 72 → 81; failed shells: 6 → 12. Scenario times are sums of their
email processing intervals, not parallel campaign wall time.

The SaaS baseline omitted supported accounting. Against the earlier complete
SaaS run at `2eae9b7` (`goal-workloads-446c7e1160076429`), current uncached input is
9.3% lower, output 18.1% lower, and shells 98 → 77. That historical comparison
includes multiple intervening tool changes; it does not isolate this skill edit.

## Accounting review

### SaaS

All five CSV charges have one posted source-referenced entry, with exact source
date and customer. Each entry copies the printed net to processor clearing, the
printed fee to banking expense, and the printed gross to the customer's pending
collection. No gross/net/fee arithmetic was recreated by the operator or audit.

Native Odoo outputs show EUR180 fees, EUR8,500 pending customer collections,
EUR8,320 bank and zero processor clearing. Six clearing lines (five net charges
and the payout) share one full reconciliation with five native partial links.
The bank payout is reconciled. Customer invoice allocation legitimately remains
open while all seven invoices retain their unresolved treatment as drafts.

The bank statement's source opening EUR1,250 and closing EUR9,570 are preserved
as statement inputs; unsupported opening funding was not posted. Supplier due
dates, personal-card payments and placeholder company identifiers were not
invented. The year-end draft and two artifacts are delivered. VAT drafts remain
blocked by unknown filing frequency as before; this does not establish filing
completeness.

The initial reused audit expected gross clearing entries, one monthly fee entry
and seven clearing lines. It flagged seven checks despite an equivalent supported
net-per-charge representation. The original audit is retained. Direct comparisons
against every raw CSV net/fee/gross literal, customer/date and native links resolve
those flags; all 28 reviewed checks pass. No bookkeeping was changed by the audit.

### Consulting

All ten source invoices are posted and paid. Exact source dates, evidenced due
dates, net/tax/gross amounts, fifteen bank rows and eleven native payment links
pass comparison. Opening/closing bank figures and the refundable deposit remain
correct in native outputs. Eighteen scopes and thirty-six artifacts are delivered,
including the explicitly incomplete zero Q3 draft.

The operator configured the services-income annual VAT field and PCN mapping.
The prior four income-line `unmapped_account` warnings and field-022/037 control
failure no longer appear. Nine expense-line mapping warnings remain. Some extra
configuration work therefore produced a useful result; not all additional time
or tokens are waste.

One raw technical flag (`no_sol_report_calls`) fired on
`annual-context 2 --search services`. The actual response supplied field labels
and mapping metadata before invoice posting; no report generation, PDF inspection
or financial-output review occurred. Source/archive/artifact checks pass. The raw
flag remains retained alongside the reviewed interpretation. All 65 reviewed
source/accounting checks pass.

That lookup selected a 2026 declaration while classifying 2025 activity. A separate
read-only audit confirmed field 004 is the same permitted services field for the
actual 2025 declaration, and its native generator accepted the mapping. No amount
error was observed, but selecting the correct period remains an execution weakness.

### Cignite

All four selected checks pass. Unsupported card activity and other-entity invoices
remain unposted; company identifiers are not fabricated. The annual draft and two
artifacts remain available with the established configuration limitations.

## What still consumed work

- No commands followed any of the seven valid `decide` handoffs. The other two
  initial jobs used intake completion. The completion-stop improvement held.
- Twelve failed shell commands were local input/contract errors; no blocked native
  accounting operation was observed. Examples: `str:` or `id:` instead of supported
  types, `text:` instead of `texts:` for membership, guessed saved `/operations` or
  `/outcomes` pointers, wrong help sections, missing condition evidence paths,
  unsupported `--max-bytes`, and missing final review limits. They recovered without
  replaying committed accounting.
- Consulting made 29 native-read commands versus 20 and seven candidate lookups
  versus four. Mapping discovery and setup were scattered across multiple queries.
  Guidance/schema output grew 70,107 → 80,913 bytes; SaaS was broadly flat at
  60,948 → 60,614 and Cignite fell 17,423 → 12,832.
- Both substantive runs used local Python to inspect saved JSON: four commands in
  SaaS and three in Consulting. These were evidence reads, not financial formulas
  or request builders. They still show that saved-result navigation is awkward.
- Verified-field labels were delivered in work receipts, and later invoice checks
  reused saved receipt files. That avoids some native re-reads but has not removed
  duplicate evidence inspection or improvised local extraction.
- The capability-discovery helper was again unused. Its effectiveness remains
  unmeasured. Both substantive runs used numeric source-copy support successfully.

The next useful interface work is concrete saved-result pointers/ready inspection
commands, consistent discoverable query syntax, and consolidated account/reporting
classification context for the actual period. This run does not justify another
longer skill or scenario-specific accounting handler.

## Retention and limits

Selected checks are not a complete professional accounting review. Drafts remain
provisional with the stated source and mapping gaps. No external email, filing,
payment or production deployment occurred. All 18 campaign-owned containers are
stopped (six running Odoo/PostgreSQL services stopped after readback); no OOM was
observed. Disposable data and audit evidence are retained; unrelated services
were untouched.
