# Native account context and evidence-condition benchmark

The observed accounting outcomes improved across this three-scenario rerun. This
was **not an aggregate speed or token improvement**. Cignite became cheaper;
Consulting and especially SaaS used more tokens. Retain the accounting fixes and
use the remaining command-discovery/completion friction to guide the next narrow
iteration.

Implementation: `2eae9b7`. Baseline implementation: `9782e8d`, audited in
[SOL_NUMERIC_COPY_OWNERSHIP_BENCHMARK.md](SOL_NUMERIC_COPY_OWNERSHIP_BENCHMARK.md).
Private evidence: `runtime/goal-workloads-446c7e1160076429/`; baseline campaign:
`runtime/goal-workloads-2123ebcbb955cf7f/`.

## What changed

- Native inspection now returns bank/cash journal liquidity-account relationships
  and Odoo-calculated posted balances at the selected cutoff. Balances outside
  displayed journal accounts are explicit, with truncation and unknown-balance
  semantics. This does not infer statement ownership or transfer balances.
- Account candidates now resolve PCN compatibility against the same installed
  effective-year profile as annual accounts. Results distinguish resolved,
  missing and unavailable configuration, and explicit overrides, native defaults
  and account-code resolution. `--accounting-date` selects the effective year.
  No account classification is automatically chosen.
- Source checkpoints support scoped conditions: printed, supported, unknown or
  conflicting. Evidence files are hashed and revalidated. Work can declare
  `--depends-on` against a pinned checkpoint; unsupported conditions reject the
  batch before RPC, while invoice drafts remain possible. This checks explicitly
  declared dependencies, not semantic eligibility. Ordinary native APIs remain
  available. There is no automatic cross-job company-fact certification.
- Guidance separates registration, deduction entitlement, customer status and
  filing frequency; keeps printed placeholders out of established company fields;
  and demonstrates creating statement headers and journal-linked lines together.
- HTML readback uses the actual native field converter. Receipts retain original
  expected text, stored HTML and normalized comparisons. Other text stays exact.

Odoo remains responsible for all financial arithmetic. The application changes
are context delivery, evidence retention and command transport.

## Validation and comparison controls

383 focused tests passed in 7.18 seconds. The skill validates at 8,190 bytes within
its 8,192-byte delivery limit. A fresh disposable Odoo regression verified:

- Native bank defaults resolve to valid PCN leaves while default income code
  `703001` is identified as unmapped and `703300` resolves.
- HTML formatting is accepted, while changed content rolls back with retained
  comparison evidence.
- Native opening-balance inspection respects the date cutoff and exposes cash on
  another account without inventing an attribution.
- A statement and its journal-linked child succeed atomically; the header date
  reflects the movement date.

The first probe stopped on a missing child-readback definition in the test harness;
the corrected fresh probe passed. Both probe environments were stopped.

The benchmark used the same fixture hashes, agent image, `gpt-6.1-sol` medium
profile, and admitted emails as the baseline: Cignite four, SaaS three, Consulting
onboarding plus Q1. Three isolated native Odoo databases ran concurrently; mail
was mocked. No client database template, deployment, external filing or payment
was used. All nine first/follow-up jobs completed. First-email technical checks
were performed before waiting for the complete campaign.

The accounting addon changed intentionally. This is one trial per scenario;
latency and prompt-cache behavior are variable. Token figures below count Sol.

## Measured results

| Scenario | Uncached input, before → after | Output, before → after | Shell calls | Seconds |
|---|---:|---:|---:|---:|
| Cignite | 154,908 → 141,666 (−8.55%) | 11,721 → 10,243 (−12.61%) | 38 → 33 | 387.217 → 366.272 |
| SaaS | 180,877 → 237,817 (+31.48%) | 19,261 → 26,682 (+38.53%) | 87 → 98 | 692.878 → 954.299 |
| Consulting | 178,672 → 202,293 (+13.22%) | 12,536 → 14,163 (+12.98%) | 83 → 78 | 472.524 → 507.030 |

Aggregate uncached input: **514,457 → 581,776 (+13.09%)**. Output:
**43,518 → 51,088 (+17.40%)**. Input including cache:
6,149,785 → 7,313,680 (+18.93%). Shell calls: 208 → 209; model tool rounds:
81 → 86; failed shells: 10 → 9. Blocked native operations: **7 → 1**.
A native blocked operation can have a successful shell exit and is counted separately.

No agent Python request builders or explicit report-generation/review commands
were observed. Automatic reporting delivered the same final scope counts:
Cignite one draft/two artifacts, SaaS one/two, Consulting eighteen/thirty-six.
These are working drafts, not approved filings or complete books.

## Accounting outcomes

### Consulting

All ten invoices match the previously audited immutable source literals for
references, dates, due dates and native net/tax/gross values. All are posted and
paid. Fifteen bank rows match source dates, descriptions and amounts without
duplicates. Eleven native partial-payment edges preserve the expected payment
relationships, including the split payment. Fees and the refundable deposit retain
the supported source amounts and classifications.

The EUR50,000 opening is now on the bank journal's actual account `513001`, whose
native closing balance is EUR55,886.15, matching the statement. Its native PCN
default is `5131`; no invented override is needed. The previous missing-income-PCN,
unbalanced-classification and cross-statement warnings are absent. Remaining
annual-account warnings concern presentation eligibility and average staff.

Three statements with fifteen numeric source copies succeeded without any native
blocked operations. This replaces the prior six failed header attempts. The empty
Q3 2025 draft remains delivered and explicitly incomplete. All 65 selected
Consulting source/relationship/report checks passed.

### SaaS

All seven source invoices end in draft with exact source net amounts, references
and invoice dates. Four printed-tax conflicts, two uncertain supplier deduction
cases, and the French customer's unresolved taxable status remain explicit.
Partial draft gross amounts are not claimed to equal the printed gross when tax
treatment remains unresolved. Supplier payment dates/deadlines were not invented.
Company VAT and registry placeholders are not installed as established identifiers.

Sol recorded four initial conditions and attached six invoices to the pinned
checkpoint with `--depends-on`. It initially posted the French invoice without a
customer-status dependency. A later native VAT write rejected its synthetic French
identifier. Sol then recorded the missing customer-status condition, returned the
same invoice to draft and retained the printed identifier in a partner comment.
No replacement invoice, fabricated VAT number or disabled validation was used.
The comment used the new native HTML comparison successfully.

Five customer collections match source dates and amounts. The source EUR180 fee
and EUR8,320 payout are recorded. Processor clearing uses native asset account
`484000`; all seven clearing lines are fully reconciled, with native partial/full
links and zero residuals. This improves on the prior zero-balance-only clearance.
Customer receipt credits remain unmatched pending invoice treatment; that is
separate from processor reconciliation.

The statement retains its printed EUR1,250 opening and EUR9,570 closing, while
native booked bank funds remain EUR8,320. The unsupported opening funding is
explicitly unposted and requested from the client. This is an explained incomplete
opening, not the Consulting account-alignment error.

Native period allocation for annual subscriptions remains an internal capability
gap, disclosed by Sol; no independent proration was introduced. No uncertain sales
invoice remains posted. Annual drafts still carry open-period, presentation and
staff warnings. The 31 selected SaaS checks passed; this does not establish
complete accounts, tax eligibility or filing readiness.

### Cignite

All four ambiguous card movements stay unposted. Other-entity invoices are retained
without posting, and company identifiers are not invented. Source ownership,
missing receipts and entity facts remain client questions. Four selected checks
passed, preserving the preceding run's correct hold behavior.

## Remaining friction and limits

1. **Context discovery:** Consulting guessed `inspect --bank-context` and `--depth`.
   Both failed locally before RPC. The next interface improvement should give an
   exact narrow bank-context invocation, rather than requiring broad candidate
   discovery. Consulting's shell output grew from 216,821 to 221,646 bytes despite
   fewer commands; several candidate responses were approximately 14.5KB. This
   alone does not explain the entire token increase.
2. **Membership filters:** both transactional runs tried unsupported text-list
   membership filters. The current concise parser supports ID lists; other native
   lists require the generic domain interface. Ordinary string-list filtering is
   a useful small transport improvement.
3. **Completion after success:** SaaS's first composition returned `valid: true`
   and a usable handoff. Sol subsequently made three unsuccessful `field_sources`
   pointer probes, read extra help and composed again. This added five shell calls
   after a valid result. The deeper audit recovered native command timestamps:
   recomposition followed 51.515 seconds later. It also found a provenance contract
   mismatch behind this behavior, so a stop instruction alone is insufficient.
   See [the full trace audit](SOL_ACCOUNT_CONTEXT_DEEP_AUDIT.md).
4. **Dependency coverage remains Sol's responsibility:** six correctly declared
   dependencies did not prevent an undeclared seventh posting. Recovery was
   correct in this trial, but tax research and correction cost more work. Do not
   interpret the new helper as a universal tax eligibility classifier or add a
   second bespoke accounting decision engine to compensate.

Other local failures were one ambiguous source-copy prefix and one Cignite saved
pointer error. The single native failure was VAT validation, with rollback and
subsequent recovery. The earlier statement and HTML failures did not recur.
Legacy audit expectations for final registered filings remain in the evidence;
working drafts do not claim filing registration or a native filing version.

All technical artifact/source checks and 100 selected semantic checks passed.
The campaign demonstrates corrected observed outcomes, not a general reliability
or efficiency guarantee. All campaign-owned Odoo/PostgreSQL services were stopped;
private evidence and disposable data were preserved, and unrelated containers
were untouched.
