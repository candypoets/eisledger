# Workforce evidence audit and scenario — 21 September 2026

Annual average staff and a headcount on one date are distinct facts. The new
route records explicit source assertions; it does not derive an average from
payroll, contracts, salary totals or the absence of employees in the ledger.

## Documents and current coverage

| Source | Useful fact | Handling and limits |
| --- | --- | --- |
| Annual workforce summary, employer/accountant annual staff statement | Explicit annual average with financial-year boundaries | `workforce_information` classification → `workforce.evidence_received` → native evidence record → `workforce.evidence_recorded`; wakes annual report inputs. |
| Dated CCSS-style employee-count certificate | Employees on the stated effective date | Same route records `point_headcount`; cannot satisfy the annual-average prerequisite. |
| Annual-account notes, closing workpaper, company confirmation | An explicitly stated annual average and period | Workforce classification can use the new route. Existing company/supporting document routes also retain sources for vault input extraction; not every broad supporting document automatically gets a standalone workforce record. |
| Monthly payroll, payslips, employee lists | Period-specific employment/payroll inputs | Existing payroll routes. Annual aggregation is not implemented. |
| Employment contracts, amendments, start/end dates, working hours | Inputs needed for a workforce calculation | Existing employment/payroll evidence routes; no implemented Odoo annual-average adapter. |
| Salary-mass certificate | Remuneration total | Does not establish average staff. |
| Explicit statement of no employees for the whole financial year | Potentially a stated annual zero, subject to clear scope | Never infer zero merely because payroll evidence is absent. |

`eisledger.workforce.evidence` stores company, metric, dates, exact quoted number,
numeric value, original/extracted-text hashes, source reference and byte span,
plus the selection record. Records cannot be edited/deleted; corrections are new
evidence. Company isolation and unique evidence identity are enforced in Odoo.
The handler verifies native readback and can recover a committed create after a
lost response without duplicating the record.

The vault selects only annual-average records for the exact reporting period;
conflicting values require review. Supported staff inputs are retained even if
eligibility or filing metadata remains missing. Eligibility selection records a
source assertion for draft preparation, not an independent legal certification.

## Existing fixture audit

Embedded-text screening of all 722 PDFs in
`/srv/eisledger-test-library/accounting/full-year-20260915-complete` found zero
matches for the tested English/French/German average-staff phrases, with zero
PDF text extraction failures. This is not proof of semantic absence: alternate
wording and image-only evidence were not comprehensively reviewed. The pack has
contracts/monthly payroll/closing policies, but no identified explicit annual
staff-average fixture. Exact audit output: `/tmp/workforce-fixture-audit.json`.

## Added scenario

`experiments/jev/fixtures/workforce/scenario.json` and
`experiments/jev/workflows/workforce_scenario.py` provide three synthetic PDF
emails in one persistent account:

1. Request 2025 annual accounts, supply explicit dates/eligibility, omit staff.
2. Supply a dated headcount of 4; store it but keep annual staff pending.
3. Supply an explicit annual average of 2.5; store it, resume older report work,
   export review artifacts, and draft a reply.

The native scenario uses real PDF extraction, live Jev, production JS handlers,
a dedicated native Odoo database and live Codex correspondence. Source facts are
synthetic. No messages are delivered and no authority filing is performed.

## Findings fixed during validation

- Clear workforce documents were blocked by uncertain transaction-role selection;
  tenant scope remains required, transaction role is irrelevant to this route.
- An uncertain optional comparative-period NONE blocked a definite current year.
- Known staff inputs were lost when another report input was missing.
- New evidence created another editable native draft for the same reporting scope;
  draft identity now uses scope, while immutable versions preserve refresh history.
- Identical exported native versions could acquire duplicate artifact paths.
- Resumed reports now refresh fingerprints and record actual resolution evidence.
- The workforce question exposed archive/classification dating metadata beside
  literal source dates. The final question uses source text/provenance and asks
  explicitly for the printed range; the confidence threshold remains unchanged.

Earlier runs are retained, including failed assertions. In `workforce-scenario-final`,
the third email produced three review PDFs and a reply, but its workforce handler
rejected the explicit period at confidence 0.88. That run is **not** a scenario
pass. A transient import failure during a previous edit is also retained; it
occurred before the JS job started and was resumed after correction.

## Remaining limits

Deriving annual average staff from payroll/contracts still needs an Odoo-owned
calculation adapter and scenarios for starters, leavers, part-time staff and
missing periods. Multi-period or conflicting aggregate documents need review;
this handler records one unambiguous statistic per source. Numeric source parsing
currently accepts dot-decimal literals; comma/grouped numbers are withheld rather
than selecting a misleading partial integer. Synthetic summaries
and a CCSS-style certificate do not replace validation against representative
real-world forms. Review PDFs do not establish filing readiness or completeness
of the tenant ledger.

## Final validation results

Fresh owned run: `workforce-scenario-verified`, tenant
`tnt_9547f830b08cd4f67a1e`, environment
`/srv/eisledger-event-tests/workforce-20260921` (port 18091).
Evidence is under `runs/workforce-scenario-verified/email-scenario`.

| Email | Native workforce facts | Annual input blockers | Review artifacts | Reply |
| --- | --- | --- | --- | --- |
| annual_request | none | 1 | 0 | drafted |
| point_headcount | point count 4, 2025-12-31 | 2 | 0 | drafted |
| annual_average | prior point count + annual average 2.5, full 2025 | 0 | 3 PDFs | drafted |

`native-verification.json` verifies two native workforce rows, one annual-account
draft with confirmed average 2.5, no failed events, and two older report events
resolved in the third run. Their new outcome tags reference native workforce row
2 and the source hash; the older event run tags remain original.

Final correspondence correctly states the 2.5 average, older work resolved and
review reports prepared. It does not send mail. There remain independent
`filing_configuration_required` events and one `fiscal_period_resolution_required`
archive-dating event; these are not annual-average failures. Archived workforce
PDF paths remain undated even though native workforce periods are explicit.
Three filing-input events refer to successive evidence requests for the same
native draft; their consolidation is not implemented here.

Validation:

- Node 24.17.0: `node --test packages/tenant-workflows/*.test.mjs packages/workflow-runtime/test/*.test.mjs` — **162 passed**.
- After the final conservative comma-number guard: `node --test packages/tenant-workflows/workforce_events.test.mjs` — **7 passed**, including uncertain-period rejection and refusal to treat `2,5` as either 2 or 5.
- `uv run pytest tests/test_ecdf_generators.py tests/test_tenant_workflow.py tests/test_odoo_test_env.py` — **208 passed**.
- Three live synthetic emails above: all stage assertions passed. Native verification also passed via `--resume-from 3` (read-only checks, no email rerun).
- Python scenario compilation and `git diff --check` passed.

The native run preceded only the conservative comma-number filter; its source
uses `2.5`. That final filter was verified in the focused production-handler unit
suite, not another live scenario. A mistaken invocation with the shell-default
Node 22 failed on `node:sqlite`; the successful suites used explicit Node 24.

Reproduce in a fresh owned test manifest:

```sh
uv run python experiments/jev/workflows/workforce_scenario.py \
  --manifest /path/to/owned/run/tenant.json \
  --out /path/to/new/scenario-output \
  --ocr-root /path/to/prepared/local-ocr/root
```

Final kind path:
`email.received → document.received → document.classified/document.archived → workforce.evidence_received → workforce.evidence_recorded → accounting.settled → vault.report_inputs_requested → vault.report_computed → vault.report_export → vault.artifact_published → correspondence.requested → correspondence.drafted`.
Pending vault report inputs can resume in a later run on the immutable broad
`workforce.evidence_recorded` subscription. Filing preparation remains a separate
branch with its own prerequisites.
