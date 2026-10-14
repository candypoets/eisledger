# Full-year parallel campaign

Campaign `35f6b75de728015061890a6e`, frozen pack
`/srv/eisledger-test-library/accounting/full-year-20260915-complete`.
All 761 source documents verified. Explicit allowance: 56 paid jobs, eight
sequential stages for each of seven concurrently executing scenario journeys.
Current model preserved: test Luna-low, production Sol. No deployment in this task.

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/full_year.py execute \
  --root /srv/eisledger-test-library/accounting/full-year-20260915-complete \
  --job-budget 56 --concurrency 7
```

Live progress/evidence:
`/srv/eisledger-test-library/accounting/full-year-20260915-complete/execution-35f6b75de728015061890a6e/report.json`.
Exact tenant IDs, database names and stage job IDs are recorded there. Private
envelopes, job results, ledger snapshots and observations stay beside the report;
private expectations and future stages are never attached to tenant messages.

Runner changes: one shared idle/parity/model preflight, fresh empty execution
ledgers provisioned on existing Odoo before worker launch, bounded scenario pool,
atomic locked aggregate snapshots, independent failure containment, no ambiguous
submission retry, container observation and final active-job accounting. No source
authoring database is cloned or reused. No external mail, filing, payment or cleanup.

Offline validation: 22 tests passed, including a seven-worker barrier proving
concurrent scheduling, all eight stages in order, one shared preflight, exact
budget gating and unaffected scenarios completing after one ambiguous submission.

## Test-isolation incident before launch

An older offline test mocked the previous intake helper but not the newly added
provisioning helper. It started provisioning an extra synthetic test tenant before
being interrupted. Exact resource: `tnt_e961221167291bfbe549`, database
`acct_tnt_e961221167291bfbe549`; verified ready with **zero jobs**. It is retained
separately, not reused by this campaign, and no guessed cleanup was attempted.
The tests now mock provisioning/observation/rows and fail if a live scoped helper
is attempted. The corrected offline suite passed before campaign launch.

## Acceptance interpretation

Execution and artifact-generation gates are not semantic accounting acceptance.
Payroll requires 32 expected employee/month payslips with populated calculated
lines, plus review of effective-dated changes, isolated blockers and corrections.
Lending requires source-backed principal/interest separation, year-end confirmation,
subsequent interest payment and maturity amendment handling. Unsupported Odoo
capabilities must remain explicit, not replaced by agent calculations.

## Final outcome

Command exited **1**, `failed_requires_inspection`. Started 14:59:28 UTC and
finished 16:31:43 UTC on 15 September 2026: approximately 1h32m including seven
fresh database provisions. **23 jobs submitted: 17 succeeded, 6 failed.** The other
33 authorized stages were withheld after their scenario stopped, not reassigned
to retries. No full-year accounting acceptance pass was established.

| Scenario | Successful / submitted jobs | Outcome |
|---|---:|---|
| Consulting | 0 / 1 | Final result labels January–December as one calendar quarter; rejected |
| Retail | 5 / 6 | Q4 verification failed with model-capacity rejection; closing/correction unrun |
| Construction | 1 / 2 | Q1 process rejected by model capacity; later stages unrun |
| Payroll | 1 / 2 | Q1 process rejected by model capacity; monthly payroll/corrections unrun |
| Takeover | 8 / 8 | All stages ran; all three required artifact-generation gates failed |
| International | 1 / 2 | Final result labels a multi-month span as one calendar month; rejected |
| Lending | 1 / 2 | Final result marks a package prepared without required evidenced checks; rejected |

Capacity failures also occurred below the initial seven-job peak. This run does
not prove that reducing concurrency alone eliminates provider-capacity failures.
Billing for provider-rejected attempts was not independently established.

Independent final audit:
`execution-35f6b75de728015061890a6e/trust-audit.json` beneath the frozen pack.
All 23 containers observed, maximum seven simultaneous running jobs, no observer
boundary errors, no overlapping tenant jobs, exact job counts/idempotency, preserved
raw inbound/outbound threading and attachment bytes, no active campaign jobs.
All 761 frozen documents reverified after execution. Extraction covered 349 PDF
attachments successfully; 24 CSV attachments were classed `unsupported_visual_type`
by the visual pipeline, not unreadable PDFs. CSV source bytes were preserved.
All recorded model profiles remained Luna-low. No production runtime edit/deploy
or model change occurred in this task.

## Accounting and product findings

- **Year-end:** takeover reached all eight stages but downloaded only supporting
  documents through the correctly tenant-bound test Vault session. No required
  year-end review PDF, VAT review PDF or filing export was available. No complete
  annual package or artifact supersession success can be claimed. Review requests
  were exposed for some stale/unsupported cases with supporting documents; they
  must not be described as completed filing packages. No purchase/handoff was made.
- **Confirmed Odoo access gap:** takeover tenant credentials return read=true,
  create=false and write=false for both `account.bank.statement` and
  `account.bank.statement.line`. The intended tenant accounting workflow cannot
  import/update bank statements with those default rights. No permission change
  was made. The Q1 snapshots for takeover, lending and international contain no
  statement-line records; payment entries alone do not prove complete bank coverage.
- **Configuration mistaken for missing client data:** takeover's generator reads
  declarer Matricule from `res.company.l10n_lu_ecdf_matricule`. Read-only inspection
  found that field empty while its quarterly declarations' `agent_matricule` held
  supplied synthetic ID `20250000004`. The claim that a missing declaration field
  requires a separate client identifier is therefore not an established capability
  gap. This needs evidence-to-company-configuration handling, not invented IDs.
- **Lending, partial positive:** Q1 has bank debit/loan-liability credit EUR 12,000
  for Claire Wagner and a separate EUR 150 interest expense/bank entry, matching
  the fixed-charge contract. All 10 supplied invoice reference/amount/date/currency
  observations match. Principal repayments, year-end interest/confirmation and
  maturity amendment were never reached. The response also questioned the EUR
  50,000 opening-funding classification despite the opening document explicitly
  stating paid share capital; retain this as an evidence-handling quality issue.
- **Payroll:** no monthly generation conclusion is possible. Its Q1 job failed
  at provider capacity before the accounting pass ran. The 32 employee/month
  full-year payslip gate, employee-specific continuation and corrections remain
  untested, not proven unsupported by Odoo.
- **International, partial positive:** all 19 Q1 source invoice references,
  amounts, dates and currencies match the frozen authoring outputs. This does not
  independently certify cross-border tax treatment or statutory correctness.
- **Duplicates/corrections:** the Q3 resend of B-01 retained the same posted bill
  in both surviving journeys (retail ID 8; takeover ID 3; EUR 409.50). Takeover also
  retained explicit reversals for earlier sale/purchase classification errors;
  naive duplicate-reference counting would misgrade those correction chains.
  Its late credit was posted as LATE-CREDIT, EUR 117, with original S-12 retained,
  but cut-off/VAT correction period and bank-fee treatment remained unresolved.
  This is not a completed annual correction/reissued-package pass.
- **Final-result reliability:** consulting did create eight matching XML/PDF files,
  but its single year-long `calendar_quarter` result was invalid. Those files arose
  during incomplete onboarding and do not establish a complete year. International
  period grouping and lending's unsupported prepared-state claim similarly show
  why committed ledger work and successful final delivery must be graded separately.

## Follow-ups before another broad paid campaign

1. Correct the tenant bank-statement access integration and validate it in an
   isolated tenant; preserve the intended administrator-equivalent tenant model.
2. Address structured period/evidence result failures with bounded final-result
   validation/repair that cannot rerun committed accounting operations.
3. Improve evidence-to-Odoo configuration lookup for company Matricule and PCN
   mapping, and keep operator/configuration work out of client questions.
4. Reauthorize focused payroll and lending continuations/replays after reviewing
   exact committed state and provider availability; never silently reuse the
   remaining allowance as retry permission.

Source changes for this task: `acceptance/year_scenarios/suite.py`, its README,
`tests/test_full_year_scenarios.py`, new `tests/test_full_year_concurrency.py`, and
this report. No commit. All execution resources and the separately disclosed
zero-job test-isolation resource are retained; no cleanup was performed.
