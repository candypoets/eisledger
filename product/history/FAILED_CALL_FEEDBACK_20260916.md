# Payroll setup, evidence discovery and failed-call feedback

Source implementation only. No deployment, paid replay, live Odoo writes, model
change or commit was performed for this change. Unrelated worktree changes remain.

## Behavior

- `ensure_period_cases` reports the exact contract, employee, `journal_id`, actual
  value and expected case/run journal. Preparation checks the native-selected
  contract before payslip calculation. No journal is silently assigned, no new
  parallel case is created, and supported employees remain independent.
- `eisledger-odoo evidence-contract MODEL` reads installed consumer requirements
  before evidence is sealed. Company payroll discovery and validation share one
  specification; tax-card discovery shares its accepted document-type constant.
  Unknown consumer contracts remain explicitly unknown. This does not validate
  actual facts, impose a global archive-type whitelist, or restrict ordinary RPCs.
- CLI invocations inside a job write private, fsynced command/RPC outcome receipts
  under `odoo-calls/`. Dispatch is journalled before the call. Argument values,
  returned values, credentials and exception text are not copied. Existing CLI
  stdout and explicit batch/application receipts retain their established contract.
- A failed command remains visible even if a subsequent shell command exits 0.
  `receipts` and `receipt-review` inspect/register dispositions without RPCs.
  Corrected dispositions require a later successful call receipt and a retained
  audit file/hash; unresolved/irrelevant probes require an audit explanation.
  Reviews remain agent-attributed, not independent accounting certification.
- Step 3 receives unreviewed failures. Failures introduced during verification
  enter the existing correction loop (maximum two corrections within the original
  deadline). No automatic RPC retry or fourth mandatory workflow phase was added.
  An honest unresolved disposition is permitted; the agent must carry its exact
  blocker into its result. This mechanism alone does not prove semantic correctness.

## Scope and limits

The journal covers Eisledger CLI calls, including parse failures, batch calls and
typed evidence applications. Direct Python/RPC scripts bypassing the CLI are not
instrumented. Receipts are cooperative job evidence, not a tamper-proof authority
boundary. A successful transport return is not proof of correct accounting or of
a relevant read-back: the audit and final semantic checks still matter.

No root or tenant AGENTS.md expansion. The Odoo skill routes to the concise RPC
reference; the payroll journal detail lives in installed payroll knowledge.

## Changed areas

- `src/eisledger/odoo_receipts.py` (new), `odoo_cli.py`, `codex_workflow.py`.
- Payroll addon: `models/payroll_setup.py`, `models/res_company.py`,
  `models/tax_card.py`, `knowledge/luxembourg-payroll.md`, manifest 17.0.4.2.4.
- Evidence addon: `models/authority_document.py`, manifest 17.0.1.0.2.
- `skills/odoo-accounting/SKILL.md`, `references/rpc-execution.md`.
- Host tests: new `test_odoo_receipts.py`, `test_payroll_setup_diagnostics.py`;
  extensions to `test_codex_workflow.py`, `test_odoo_evidence_cli.py`.
- Native regression additions in payroll `tests/test_payroll_case.py` and
  `tests/test_evidence_application.py`. This report.

## Validation / next controlled gate

Host tests use temporary state and stubbed Odoo; no live credentials or paid agent.
`.venv/bin/pytest tests`: **1,314 passed**, one existing Starlette/httpx deprecation
warning, 66.10 seconds. Skill validation, agent-context validation, scoped Python
compilation and `git diff --check` passed. A final native-only savepoint regression
also ensures failed contract inspection cannot expose a rolled-back case ID.
Coverage includes real shell masking, parse failures before authentication, uncertain
responses without retries, receipt privacy/concurrency, review scope and stale
evidence, per-contract diagnostics and the two-correction workflow bound.

Native ORM additions are **not run**. Next validate on a dedicated synthetic
database on the existing Odoo instance, with updated evidence/payroll code:

```text
/eisledger_lu_payroll:TestLuxembourgPayrollPreparationCase
/eisledger_lu_payroll:TestPayrollEvidenceApplication
```

Then use the coordinated paired deployment (`sh scripts/deploy.sh`, retaining the
configured test model) and one focused payroll Luna replay. Native success and
model behavior improvements are not claimed by host regression results.
