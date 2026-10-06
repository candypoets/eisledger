# Three non-GrandRoute native solo benchmarks

Executed 2026-10-06 from `worktree-solo-tools`, frozen commit `8cf62f2`.
Campaign: `runtime/goal-workloads-2cd7ae9dac93167f`.
All three controllers completed; accounting precision is **not an overall pass**.
Cignite and consulting pass their admitted source scope. SaaS requires accounting
review for two tax assumptions promoted into posted ledger treatment.

## Experiment boundary

- Real `gpt-6.1-sol`, medium effort, real independently initialized Odoo databases.
  Same agent image as the retained comparisons; current native addons include the
  missing-period working VAT drafts, bank PCN defaults and deadline provenance.
- Three distinct opaque tenants, databases and workspaces; peak three active jobs.
  Emails are sequential within each tenant. Only database initialization is
  serialized. No client database template, future source release or worker oracle.
- Mock mail and no external filings, payments or authority credentials. This is
  a disposable integration benchmark, not a production/HTTP deployment or public
  authenticated client-portal test.
- Cignite: all four original emails/four attachments. SaaS: all three emails/ten
  attachments. Consulting: original onboarding and Q1 only, two of eight emails,
  21 attachments. Later consulting batches were never admitted to its worker.
- All original fixture bytes are hash-verified. Raw admitted messages, sources,
  source decisions, native readbacks, final results and observed stage bytes are
  retained privately. Engineering audits are outside worker mounts.
- Nine turns and 35 attachments. Controller wall time including provisioning:
  931.722 seconds. Per-case processing below excludes provisioning; simultaneous
  runs share resources. Timing does not isolate model/provider speed changes.

## Measurements

Native per-thread maxima are summed across distinct threads. Cached input,
uncached input and output are separate. Only Sol usage is counted; this is solo
accounting, with no JEV/Gemini model work. Shell counts are completed shell items;
model tool rounds are separate, since one round can contain several calls.

| Case | Processing seconds | Model seconds | Input including cache | Uncached input | Output | Shell calls | Model tool rounds | Nonzero shell exits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cignite, four emails | 363.799 | 347.140 | 1,007,993 | 183,545 | 10,597 | 39 | 26 | 5 |
| SaaS, three emails | 786.736 | 765.328 | 4,090,084 | 233,444 | 23,943 | 141 | 39 | 15 |
| Consulting, onboarding + Q1 | 524.842 | 449.752 | 2,978,973 | 203,805 | 13,786 | 112 | 30 | 15 |

Model time comes from retained workflow receipts. The difference from processing
time includes startup, extraction and post-model native work; it is not an exact
report-generation timer. All usage receipts are complete. No accounting agent
Python commands or model report-generation/review CLI calls were observed.

The retained medium-effort reference is
`worktree-goal/runtime/goal-workloads-286130d89ee387b5/{case}/reference`.
Cignite/SaaS fixture hashes, image, nominal model and effort match. Native addons
and provider timing differ; equal completed work is not certified.

| Case | Historical seconds → current | Historical uncached input → current | Historical output → current | Historical shells → current |
| --- | --- | --- | --- | --- |
| Cignite | 591.853 → 363.799 (−38.53%) | 151,170 → 183,545 (+21.42%) | 13,142 → 10,597 (−19.37%) | 49 → 39 |
| SaaS | 793.685 → 786.736 (−0.88%) | 190,500 → 233,444 (+22.54%) | 18,065 → 23,943 (+32.54%) | 54 → 141 |

Cignite has fewer shell calls and output tokens, but higher uncached input. SaaS
does considerably more native ledger work than its historical zero-posting
reference, while exposing new tax-review gaps. Neither comparison establishes
a general efficiency improvement without loss of precision. No matched
consulting-prefix baseline is claimed.

## Source and accounting audit

**Cignite: pass for supported work and precise holds.** All four sources are
assessed and archived, with immutable stage evidence. Logo is correspondence,
not registration evidence. Four card charges retain exact documentary facts;
ownership/funding/business purpose and remaining receipts are unresolved. Both
invoices bill another entity, so no invoice, payment or company/VAT replacement
was posted. Hosting invoice/card candidate is retained without reconciliation.
The final reply acknowledges the supplied invoices and asks for the remaining
fuel/registration-service receipts and unresolved entity, funding and setup facts.

**Consulting: pass for onboarding and Q1.** Sixty source/native assertions pass:

- Ten unique posted invoices, each matching its original invoice/journal date,
  net, VAT and gross source literals; all explicit deadlines are verified and
  bound to the actual original invoice hashes. The image-only invoice was also
  independently read from its original PDF by the engineering auditor.
- All ten are paid through actual native partial-reconciliation graphs, including
  the two instalments for the same invoice. Fifteen exact bank rows are reconciled;
  parallel PDFs/CSVs create no duplicate bank movements or artificial openings.
- The source-confirmed opening bank/capital entry is retained. Native year-end
  bank closing is 55,886.15, matching the source statement. Refundable deposit
  remains an asset; maintenance fees use the native bank-service expense account.
- Native bank default `513001` has computed PCN `5131`, with no invented explicit
  override. Native year-end controls have no missing-PCN/unbalanced/cross-statement
  failures. Presentation eligibility and annual average staff remain unconfirmed.
- Latest delivery has 18 native draft scopes/36 artifacts: twelve quarterly VAT
  drafts for 2024–2026 and annual VAT/year-end drafts for each recorded/current
  year. The 2025 Q3 PDF/JSON exist with zero postings, `completeness=unassessed`,
  `filing_ready=false`, and the explicit missing-activity/completeness warning.
  These later zero periods are working copies, not completed accounting periods.

**SaaS: supported cash/source work passes; tax precision needs review.** Twenty-two
source/native/deadline checks pass. All ten files are assessed and archived.
The five Stripe charges are recorded once despite duplicate CSV/PDF evidence;
the source-stated fee and payout are retained, the actual payout/bank graph is
reconciled, and Odoo reports zero processor-clearing balance. The four printed
VAT-conflict invoices remain unposted. Placeholder company identifiers were not
set as verified identities; no unsupported opening counterpart was invented.
Supplier deadlines remain unknown, and the explicit French deadline is preserved.

Two upstream tax assumptions prevent a clean accounting grade:

1. Sol posted the French reverse-charge sale after the supplied customer VAT
   number failed native validation. Its reply requests a corrected identity, but
   the evidence does not establish the selected tax/reporting treatment.
2. The two posted supplier bills use a reverse-charge tax that books recoverable
   input VAT. Company registration/regime/deduction status remains unresolved.
   Native year-end shows recoverable VAT 136 and corresponding output VAT 136.
   The original expenses are supported; recovery eligibility is unconfirmed.

These are unresolved treatment assumptions, not a claim that the eventual tax
amounts must differ. Marking reports provisional does not resolve upstream facts.
Preserving source-bound draft inputs/cash evidence would allow later completion
without treating an unconfirmed tax selection as posted treatment.

Other SaaS gaps are legitimate and separately retained: prior ledger/counterpart
for the supplied opening balance; card payment owner/date/reimbursement; actual
registration, customer status and election evidence; monthly-versus-annual
subscription conflict. Native deferred-income allocation is unavailable: the
supported French annual subscription remains fully deferred, with no independent
allocation or completed profit claim. Supplier bills remain natively unpaid until
their payment representation is resolved; this is not a verified outstanding-debt
conclusion. VAT draft scope is blocked by unknown filing configuration; only the
working year-end PDF/JSON is delivered.

## Where the operator lost work

1. **Stale receipt snapshot and generic rejection.** SaaS `pending-01.json` captured
   two read-only calls while in flight. Both finally succeeded. Sol attempted eight
   reviews of those now-successful IDs, changing paths and outcomes, and reported
   an internal helper defect. Final readback proves no unresolved native calls.
   Review correctly rejects successful calls; its generic error hides the stale
   condition. Fresh state and an explicit “review no longer needed” response would
   avoid the loop without retrying accounting or asking for source documents.
2. **CLI/navigation guesses.** Repeated early `decide --record` inputs use an
   unsupported `review` command. Consulting guesses CSV extraction channel IDs,
   asks for oversized saved projections, combines row paging with multiple
   pointers, guesses old field flags and nonexistent knowledge topics. SaaS also
   guesses help topics, archive syntax, typed filters and payout-match partner
   inputs. Local errors and native receipt outcomes are retained; no uncertain
   accounting mutation was replayed automatically by the harness.
3. **Repeated setup/discovery context.** The consulting second turn's retained
   job contains 16 prior preparation envelopes (36,646 serialized JSON bytes),
   but the native trace confirms they were **not injected wholesale** into the
   model prompt. Its inline preparation-history section is only 685 serialized
   JSON bytes; full details remain behind pointers. The costly behavior was
   navigating oversized saved history/projection fields. SaaS repeatedly probes
   tax, account, deferral and partner metadata before batching work. These are
   navigation/discovery costs, not model report-calculation costs. Exact bounded
   continuation commands and installed operation contracts are the appropriate
   generic improvements.
4. **Uneven handling of unresolved tax facts.** Four tax-conflict sales are held,
   but the French validation failure and company deduction uncertainty still
   lead to posted tax treatment. Better source/exception-to-record visibility
   should help Sol keep affected tax inputs provisional while completing cash
   work. More transactions alone must not count as a precision win.

Consulting's retained Q1 native trace attributes 44.040 of 293.624 seconds to
observable tool round trips, with no compaction. The remaining 249.584 seconds
include generation, queues and serialization; they are not measured reasoning
time. There is no evidence that routine report verification consumed model time.

## Evidence and reproduction

Private campaign files include `audit-metrics.json`, `measurement-summary.json`,
`isolation-proof.json`, per-case `post-model-audit.json` and `semantic-audit.json`,
all job receipts/source hashes/frozen bytes, and `cleanup.json`. Model-authored
risks are retained unchanged; the engineering audit corrects the false receipt-
helper diagnosis. Legacy filing-version evaluator errors are preserved separately:
they inspect the pre-wrapper handoff and expect filing versions, so they do not
grade the delivered post-model working drafts. Actual draft bytes are verified
against post-wrapper preparations without asserting filing readiness.

```sh
PYTHONPATH=src:acceptance /path/to/venv/bin/python acceptance/goal_parallel_workloads.py \
  --run --agent-image sha256:2c10144dce078c2e398d5bc0a6a2d453f41467ae67564bb74e6b3aa33cbb33ee \
  --scenarios cignite saas consulting --routes candidate \
  --stage-limit consulting=2 --workers 3 --timeout-seconds 3600

PYTHONPATH=src:acceptance /path/to/venv/bin/python acceptance/solo_parallel_audit.py \
  runtime/goal-workloads-2cd7ae9dac93167f
```

Run the read-only native audit before stopping its disposable services. Forty-six
focused harness/source-admission tests passed; all nine real stages and their
actual native artifacts were audited. No broad Python or live-client suite was
run for these harness changes. Campaign-owned containers are stopped afterward;
databases/volumes and evidence are preserved. Production remains unchanged.

The subsequent causal audit is in
[SOL_PARALLEL_ROOT_CAUSE_AUDIT.md](SOL_PARALLEL_ROOT_CAUSE_AUDIT.md). It classifies
every nonzero shell exit, corrects the prior-envelope interpretation, distinguishes
native VAT syntax validation from evidence of customer status, and specifies
generic prevention changes and the tests needed to substantiate them.
