# Source identifier copying and read-back

The focused payroll audit established a transcription error, not an OCR error:
both embedded PDF text and OCR contained `TST001`; the agent projected `TS001`
into authority evidence. Odoo rejected the short company value, after which the
agent incorrectly requested an identifier already supplied by the client.

## Narrow repair

- `eisledger-odoo source-text` exposes numbered retained extraction lines and
  exact span references. A `$source` object anywhere in `call`/`batch` arguments
  copies those characters before RPC, including leading zeros and punctuation.
  It performs no accounting calculation or source-field inference.
- The wrapper snapshots extracted text before the model starts. Its final
  read-back compares actual Odoo authority identifier facts and linked payroll
  company identifiers with that in-memory snapshot. It does not trust the final
  reply, an agent-written audit, or a subsequently modified convenience catalog.
- Mismatches use the existing maximum-two correction passes and original job
  deadline. No additional normal pass, blind job retry or automatic ledger repair.
  Superseded evidence remains; only a recorded correction can supersede an old
  projection, and dependent company links must be updated too.
- Current-source attachment hashes and the projection's actual archive path/hash
  are rechecked. Diagnostics contain source metadata and Odoo record/field IDs,
  not identifier values, source text or credentials.
- The focused payroll evaluator now requires exact CCSS, SECUline and ACD values
  in the real company record, plus a successful independent wrapper read-back.

## Limits

The copy helper supports arbitrary textual identifiers, but automatic ledger
coverage is deliberately narrower: authority text facts whose keys end in
`id`, `identifier`, `matricule`, `reference` or `number`, reference-typed facts,
and linked payroll company identifier fields, for this job's extracted PDF/image
sources. Missing extraction/model coverage is reported, not claimed verified.
Historical-only sources, invoice references without this evidence relationship,
mail-body/CSV inputs and identifiers the agent never records still require normal
source-to-ledger review. The payroll acceptance oracle separately catches an
unapplied supplied identifier.

Exact occurrence in a source does not establish the correct field, issuer,
company, effective period or authenticity. OCR can be wrong. A discrepancy needs
original-image inspection; unresolved discrepancies cannot be automatically
certified by this check. Neither this tool nor its agent-writable catalog is a
new security sandbox. Tenant isolation and lack of external credentials remain
the authority boundary; unrestricted tenant Odoo operations remain available.

No Odoo schema change, extra Odoo instance, external mail, filing or payment is
needed. Deployment must retain production/test image parity and the current
production Sol / test Luna settings. One fresh focused payroll job is authorized;
old evidence and databases are retained, not reused or deleted.

## Validation and replay

Offline validation: **1,227 tests passed**, one existing Starlette/httpx
deprecation warning (74.90 seconds). Skill validation, compilation and scoped
diff checks passed. Tests include exact copying in nested RPC/batch inputs,
retained leading zeros, bad offsets, source/catalog tampering, cross-root symlinks,
wrong but well-formed identifiers, actual company read-back, recorded corrections,
wrapper callback integration and missing/incomplete acceptance read-back reports.

Paired deployment completed at **2026-09-16 13:37:43 UTC** using
`EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh` through the
idle-checked controller. Production stayed Sol; test stayed Luna/low. No Odoo
addon/schema rollout was needed. Source manifest and configuration-file hash
remained unchanged across deployment/replay.

The single focused replay **passed all 23 gates**, exit code 0. Accounting-job
wall time: **758.04 seconds (12m38s)**. The normal process/reconcile/verify passes
took 118.820 / 273.935 / 351.962 seconds; one attempt each, no correction pass.

| Check | Observed result |
| --- | --- |
| Source identifiers | Exact `TST001`, CCSS `2000000000001`, ACD `ACD-TST-001` in Odoo |
| Independent read-back | Three authority facts plus three company fields checked; zero discrepancies |
| Payroll | One January 2025 payslip, `done`, 38 lines; gross EUR 3500.00, periodic tax -63.80, net 3085.88; employer accident 24.50 and mutuality 2.45 match native golden case |
| Document | Exported payslip PDF matches Odoo SHA-256 `d9b991f6d266d303cedefb0e2018f3652f3c7540a6e3c45f452b6aa493c79e0d` |
| Delivery | One threaded reply, raw sources preserved, test vault session/download checks pass; duplicate Message-ID creates no extra job |
| Isolation | One job observed; no container-boundary violations, external mail, filing or payment; zero active jobs afterward |
| Protected state | All 101 pre-run database names remain; all 98 pre-existing accounting-ledger fingerprints unchanged; exactly one new test database |

Identifiers:

- Campaign: `focused-57b08f862d19151f6f7c0bc6`.
- Tenant: `tnt_aa8c720760ce37dc879e`.
- Database: `acct_tnt_aa8c720760ce37dc879e`.
- Job: `job_94675238ff8f4cec803d`.

Redacted campaign evidence:
`/srv/eisledger-test-library/accounting/runs/focused-57b08f862d19151f6f7c0bc6/report.json`.
Private deployment/protected-state evidence:
`/srv/eisledger-test-library/accounting/runs/identifier-replay-36665559aa91c4aa63b1/report.json`.
Source read-back evidence:
`/srv/eisledger-test/jobs/job_94675238ff8f4cec803d/source-identifier-check.json`.
Fresh test resources and earlier failed-run evidence are retained for diagnosis;
no resources were deleted and no existing tenant was reused. No commit made.

## Remaining quality observations

This was a successful regression, not a general model-reliability guarantee. The
run used the source helper in four commands and `$source` references in five
commands (three successful; two hit unrelated Odoo validation). No command used
the shortened `TS001`. The in-memory read-back independently confirmed the result.

There were still 74 commands, 11 nonzero exits and one shell-success output
containing a traceback. Recovered setup errors included missing authority-document
name, datetime formatting, a guessed tax-card mode, and recording tax-card evidence
before linking its employee. The agent corrected those inside the original job;
no operator repair or second job was needed. The first pass deferred ledger entry
to subsequent passes. Avoid claiming a speed gain over the previous failed run:
this run completed materially more work, including calculation and PDF generation.

The next focused improvement is evidence-ingest setup: establish required fields,
accepted values and record relationships before making a projection immutable.
Keep this separate from OCR accuracy or expanding the source checker into a second
accounting engine. Wider identifier coverage needs separate tests.

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python -u acceptance/focused_regressions.py \
  --execute --scenarios payroll_month --job-budget 1
```
