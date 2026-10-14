# Priority tooling rerun: lower context cost, incomplete SaaS cash work

The tooling fixes reduced candidate-context delivery and eliminated the observed
post-success completion loops. Consulting completed the checked accounting work
with fewer tokens. Cignite was broadly unchanged. SaaS was substantially cheaper
and faster, but omitted supported cash work; its reduction is not an equivalent-work
speedup. This campaign does not establish an aggregate efficiency win at unchanged
accounting completeness.

Measured implementation: `325e358`. Baseline: `2eae9b7`.
Current private evidence: `runtime/goal-workloads-6bccf7ee7ef6c165/`.
Baseline: `runtime/goal-workloads-446c7e1160076429/`.
See the preceding [deep audit](SOL_ACCOUNT_CONTEXT_DEEP_AUDIT.md) for the defects
that motivated these changes.

## Controls and validation

The same fixture hashes, agent image, `gpt-6.1-sol` medium profile, calendar date
and email prefixes were used: Cignite four, SaaS three, Consulting onboarding and
Q1. All nine jobs completed. The first email in each scenario passed its technical
source/archive/artifact checks before the full campaign ended.

Three fresh, isolated native Odoo databases ran concurrently with mock email.
The worker mounted the frozen implementation read-only. No client database was
cloned, no production deployment occurred, and no external mail, filing or payment
was sent. Mount checks covered all nine jobs: one tenant workspace each, no Docker
socket, and no evaluator/fixture mount. The observed peak was three active jobs.

All 177 current shell commands were matched to their native timestamps. Per-response
input/cache/output token sums reconcile with canonical route usage for both runs.
No context compactions occurred. Figures count Sol only. There is one trial per
scenario; model latency and caching vary, and summed scenario times are not parallel
campaign wall time.

## Measurements

| Scenario | Uncached input, before → after | Output, before → after | Shell calls | Processing seconds |
|---|---:|---:|---:|---:|
| Cignite | 141,666 → 148,612 (+4.9%) | 10,243 → 10,526 (+2.8%) | 33 → 35 | 366.272 → 385.990 |
| SaaS | 237,817 → 166,596 (−30.0%) | 26,682 → 14,632 (−45.2%) | 98 → 66 | 954.299 → 571.878 |
| Consulting | 202,293 → 180,639 (−10.7%) | 14,163 → 12,897 (−8.9%) | 78 → 76 | 507.030 → 516.333 |

Total input including cache fell 7,313,680 → 5,030,503 (−31.2%); uncached input
581,776 → 495,847 (−14.8%); output 51,088 → 38,055 (−25.5%). Model tool rounds
fell 86 → 72 and shells 209 → 177. These aggregate reductions include SaaS doing
less accounting work and must not be presented as equivalent-work savings.

Consulting's total input including cache fell 17.7%. Its largest Q1 request fell
144,097 → 133,648 tokens. Measured model-task time was 430.623 → 436.270 seconds,
while tool round trips grew 36.551 → 56.341. Thus lower token use did not deliver
lower observed wall time. SaaS's largest request fell 154,491 → 110,763, but its
missing cash work confounds the comparison. Cignite's small changes do not show
an improvement.

Native RPCs were Cignite 30 → 30, SaaS 109 → 52, Consulting 160 → 155. Failed
shells fell nine → six, while blocked native operations remained one: SaaS's
synthetic French VAT identifier failed validation with rollback.

## Accounting outcomes

### Consulting: selected source and accounting checks pass

All ten invoices are posted and paid, with exact source references, invoice dates,
supported due dates, net/tax/gross values and payment relationships. The fifteen
bank rows retain exact source dates, descriptions and amounts, without duplicates.
Eleven native partial-payment links retain the expected split/payment relationships.

The opening EUR50,000 and closing EUR55,886.15 remain on the source-linked bank
journal account `513001`; the deposit remains an asset. All eighteen report scopes
and thirty-six artifacts are delivered, including the explicitly incomplete zero
Q3 draft. These remain working drafts, not approved filings.

The initial fee check expected account `613330` and failed. Native readback instead
showed `613380`, “Other banking and similar services,” an expense account, for each
source EUR12.50 fee. This is a supported banking-expense classification variation,
not a missing fee or amount error. The initial audit is retained separately; after
reviewing that over-specific account expectation, all 65 selected checks pass.

Year-end PCN/control results remain consistent with the previous run. Existing
annual-VAT `unmapped_account` review warnings are present in both runs; this rerun
did not solve that configuration gap and does not establish filing completeness.

### SaaS: invoice holds are correct; cash work is incomplete

All seven invoices remain draft, with the source net amounts retained. Four printed
tax conflicts, supplier VAT uncertainty and unresolved customer taxable status remain
explicit. Supplier due dates and personal-card reimbursements were not invented;
placeholder company identifiers were not installed as established facts.

The French invoice stayed draft before native VAT validation failed. Unlike the
previous run, there was no posted French invoice/payment match to undo. Validation
still occurred after invoice preparation, but the unresolved condition had already
prevented posting.

The source EUR8,320 payout and EUR180 fee were recorded. However:

- None of the five evidenced customer collections was recorded in the ledger.
- The payout remains unreconciled in the bank journal's liability suspense account.
- Processor clearing was not completed or formally reconciled.

The source audit explicitly identifies five successful charges and confirms that
the CSV and activity report agree. The retained cash-treatment note says the bank
line remains unreconciled pending sales-invoice posting. The reply similarly ties
payment completion to the invoice drafts. That explains the agent's choice, but
does not establish a missing fact preventing the independently evidenced cash
records. Invoice treatment/matching and recording customer collections are distinct
steps. Unsupported opening funding remains a legitimate separate question.

Seventeen of the 25 reused SaaS checks pass; eight fail on the omitted collections,
payout reconciliation and clearing. This is not evidence of lost source documents:
the agent reviewed and archived them but did not complete the supported ledger work.
The prior run did complete these cash records, so its higher cost cannot all be
called waste.

The annual draft and its two artifacts remain delivered. Periodic/annual VAT drafts
remain blocked by unconfigured filing frequency, as before. This is separate from
the new cash omission; report arithmetic itself was not independently recreated.

### Cignite: correct holds preserved

All four selected checks pass. Ambiguous card movements and other-entity invoices
remain unposted; company identifiers are not fabricated. The annual draft and two
artifacts remain available with the same missing-configuration limits. There is no
meaningful efficiency gain in this scenario.

## Tool adoption and remaining friction

**Targeted native context worked.** Consulting used two direct bank-context calls;
SaaS used one. The bank response was about 1.4 KB. Consulting candidate calls fell
eight → four and output 75,636 → 32,126 bytes; SaaS six → four and output
49,328 → 27,407. Account-only calls now avoid unrelated native tax/report queries.
Both scenarios used string-list filters without handwritten JSON. The new combined
capability-discovery command was not used, so this run does not measure its benefit.

**Valid completion stopped cleanly.** None of the seven successful `decide`
compositions was followed by another shell command in that job. The other two
first-email jobs used intake completion. The previous SaaS five-command provenance
loop did not recur; the supported provenance note and returned pointer were used.
No prior-question pointer failure was observed.

**Documentation is still expensive.** Consulting's help/schema/knowledge output
increased from 31,312 to 70,107 bytes across fifteen → twenty calls. It read the full
native-work reference in both emails and used multiple knowledge lookups. SaaS's
corresponding output fell 103,672 → 60,948 bytes, but some discovery was no longer
needed because work was deferred. Receipt reuse also remains imperfect: both runs
reread invoice fields already present in successful work receipts.

**Syntax and copy recovery still cost work.** Consulting used unsupported `eq`
instead of `=` once. SaaS tried `--max-bytes`, an unavailable knowledge topic, and
the same absent source delimiter twice. The first delimiter failure returned a
working one-line inspection command, which Sol used; it then repeated the bad
selection before switching to literal handles. The failure-to-success window was
38.956 seconds, including other useful source selections—not a removable-waste
estimate. Seven literal-lookup commands were used in SaaS overall.

**A failed lookup caused another completion round.** SaaS's first composition was
rejected by the final receipt-review gate for its failed knowledge lookup. It read
pending receipts/help, recorded a not-applicable disposition, and recomposed.
Rejection-to-valid-composition took 24.441 seconds. This was before a valid handoff,
not a recurrence of the post-success loop.

The rejection exposed a new display defect: `valid:false` and no handoff were
returned alongside the newly added “Handoff validated” next-action text. Sol correctly
followed the rejection. A post-run correction, `2dded32`, replaces that text when
the final receipt gate rejects completion; 34 focused decision/CLI tests passed.
That correction was not part of the measured run.

## Interpretation and next step

Retain the concrete interface fixes. Consulting supports a modest token improvement
at the checked accounting precision, not a demonstrated runtime improvement.
Cignite is broadly unchanged. SaaS cannot support an equivalent-work efficiency
claim until the evidenced collections and processor reconciliation are completed.

The next narrow improvement should make the distinction between an invoice-posting
blocker and a cash-recording blocker clearer at completion. It should expose the
unfinished work and its exact dependency, without requiring another review of every
invoice or adding an accounting classifier. Documentation consumption and reuse of
verified receipt fields also remain measurable sources of overhead.

All six campaign-owned Odoo/PostgreSQL services were stopped after readback. All
18 owned containers are stopped, no OOM occurred, and disposable data/evidence were
preserved. Unrelated containers were untouched.
