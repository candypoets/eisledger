# Broader JEV scenario audit — 2026-10-02

Read-only audit of the JEV worktree, frozen scenario library, and retained GrandRoute
campaign receipts. No accounting experiment or deployment was started. This does
not extend the validated speed claim in SOL_SPEED_RESULT.md beyond its seven-PDF case.

## GrandRoute

Three source emails: initial onboarding without attachments; seven initial PDFs;
then eighteen attachment occurrences, including five repeated originals. Thus
25 attachment occurrences and 20 unique documents. Frozen matched fixture:
`/srv/eisledger-jeff-test/benchmarks/20261001-matched-sol-hybrid/fixture.json`.
Fixture SHA recorded by both route manifests:
`453e4a75dee4d722fa42973a364898944a043316b873697b1e54435d39908b9a`.

Work includes ordinary and margin-scheme vehicle acquisitions/sales, a private
cross-border purchase, showroom/property and notary costs, capital evidence,
reverse-charge advertising/software, insurance, operating costs, a supplied
payslip, authority correspondence, and 20 bank movements. Loan allocation and
property breakdown evidence remain incomplete. Supplied payslip evidence alone
does not establish complete payroll preparation. Preserve the printed margin-tax
discrepancy rather than changing source amounts to match Odoo.

The old source correspondence requests replacement of another company. A new
experiment must start with a fresh isolated GrandRoute tenant; it must never
replace an established client company or copy a client database. Quoted prior
correspondence is historical evidence, not proof of new-run completed work.

Latest retained matched campaign, both routes gpt-6.1-sol/low, fresh empty ledgers:

| Measure | Full Sol | JEV hybrid |
| --- | ---: | ---: |
| Job processing seconds, excluding provisioning | 1,523.36 | 2,832.15 |
| All-model input tokens | 6,539,486 | 10,552,370 |
| Reconciled bank movements | 18 | 15 |

These are JEV's retained comparisons, not measurements of our new workbench.
Both controllers finished, but `equivalent_work_verified` is false. Hybrid has
unfinished margin sales, a reversed incorrect ordinary-tax posting, and missing
Q2 filing PDF/XML. Full Sol recovered an earlier false tool-absence claim;
its semantic report/tax/account coverage still requires verification. This is
not a certified accounting baseline or a speedup. Reuse source bytes, not final
ledger contents or previous classifications.

## Seven full-year journeys

Frozen pack: `/srv/eisledger-test-library/accounting/full-year-20260915-complete`.
Each journey has eight ordered emails, including incomplete evidence, later
clarification, repeat documents, closing, and a late correction. Every original
file in all seven manifests was read and its SHA-256 verified; no mismatches or
missing files. Counts below come from manifest/private evaluator inventory;
they are not counts of completed accounting. Bank inventories include the
source-authoring OPEN representation, which needs an independent opening-journal
check rather than import as a real bank movement.

| Journey | Unique files | Expected invoice entries | Bank inventory | Distinct workload |
| --- | ---: | ---: | ---: | --- |
| Consulting | 90 | 47 | 61 | Partial/combined payments, reimbursement, deposit, equipment, prepayment, cut-off, overpayment |
| Retail | 176 | 98 | 134 | POS without duplicate revenue, net card settlements, refunds, cash transfers, inventory correction |
| Construction | 95 | 65 | 87 | Advances, retention, work in progress, loan principal/interest, scoped tax evidence |
| Payroll | 87 | 43 | 87 | 32 employee-period expectations, missing tax card, effective-dated hours, advances, corrections |
| Takeover | 105 | 44 | 59 | Opening detail, imported/original deduplication, prior-year receipts, transfers, comparative correction |
| International | 137 | 81 | 94 | Cross-border evidence, reverse charge, partial foreign-currency payment, FX, USD loan |
| Lending | 71 | 43 | 62 | Drawdown/principal classification, supported interest, confirmation, maturity correction, withholding gap |

JEV's `scenarios.py` is useful: release exactly one selected stage, verify hashes,
keep future sources and private expectations outside the worker. Its
`evaluate_event_stage.py` and `state_expectations.py` deliberately return
`completeScenarioPass:false`: invoice/bank equality does not certify semantic
checks, bank reconciliation, payroll calculation, reports, or opening treatment.
Do not promote their inventory equality to our complete-run gate.

## Other retained probes

Actino first-email replay: 21 attachments, duplicates/equivalent invoices,
currency/relationship/tax ambiguities and rounding correction. JEV stopped with
zero entries after stale company initialization; historical main's eleven
effective postings and claimed balance CSV are not a matched verified baseline.
Source report: JEV `product/ACTINO_FIRST_EMAIL_VALIDATION_20260925.md`.

Mixed fee/FX recovery: five synthetic obligations, explicit source-bound fee/FX
breakdowns, native consistency rejection/rollback, vague clarification and
idempotent repeat. Valuable helper regression, not an end-to-end speed case.
Source report: JEV `product/MIXED_FEE_FX_RECOVERY_VALIDATION_20260925.md`.

Workforce: three messages distinguish year-end headcount from source-stated
annual average. Useful multi-turn report-readiness check; no inferred average.
Source: JEV `experiments/jev/fixtures/workforce/scenario.json`.

## Next validation design

First extend the goal-worktree harness to replay GrandRoute's three frozen stages
through the completed reference and new workbench, each in an independently
initialized disposable ledger. Preserve native state within each route between
emails, one active job per tenant, source/message idempotency and uncertain-write
readback; no production deployment is needed. The existing seven-PDF harness has
fixed company configuration and assertions and cannot be called a GrandRoute
runner by merely swapping PDFs.

Before measuring, freeze scope/artifacts and add source-bound semantic gates for
tax basis/tags, margin discrepancy, vehicle/property classifications, capital,
loan gaps, payroll evidence, reconciliation links, drafts and corrections. Do
not derive missing components or independent accounting amounts. Native Odoo
owns calculations. Unsupported work is an internal gap, not a client question.
Then compare total and per-email elapsed/thread-max input/cache/output, native
calls, completed work, artifacts and owner exceptions; audit each previous trace.

Next use full consulting for partial/combined settlement and late invalidation,
international for FX/tax evidence, and payroll for employee isolation. Retail,
takeover, construction and lending complete the workload matrix. Reuse fixtures
and focused native assertions, without importing JEV's scheduler/classifiers.

## Efficiency finding to carry forward

Original completed solo run spent about 326 seconds emitting its full result
JSON a second time in the final model response. File/path/hash handoff removes
that duplicate emission while retaining the complete validated result. The
broader gains come from compact current projections, exact source/field reads,
operation recipes, reusable artifact checks and compact final composition.
The first improved sample was 625.616 seconds versus 1,106.017; this combined
several changes and does not isolate their individual causal contributions.
Iteration 4→5 fell 617.551→375.621 seconds with less repeated context/assembly
and no validation continuation. Faster samples retain all required work. Frozen
replication varies, so individual changes need their own attribution; fewer
calls or bytes alone do not prove a speed gain.
