# Short model regression loop

Three independent, one-email cases replace the eight-email journeys **for debugging**:
one supported employee/month, one invoice/bank payment/Q1 TVA, and one dormant
year-end with management comparatives. This does not replace full-year acceptance,
test corrections over time, or prove universal accounting reliability.

An evaluator fix can be checked without another paid run:
`.venv/bin/python acceptance/focused_regressions.py --recheck /srv/eisledger-test-library/accounting/runs/focused-<run>`.
This requires a settled campaign, uses only retained evidence, and writes a new
hashed assessment without replacing the original report or contacting Odoo/Codex.

Run from the repository root after coordinated deployment and with an idle HTTP
test worker. Requires the existing test orchestrator, existing Odoo, allocator,
vault-test, valid dedicated test Codex login, Luna low, and production/test image
parity. Annual addon 17.0.3.0.4 supplies the comparative repair. No second server.

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/focused_regressions.py --execute --job-budget 3
```

To iterate on one case, add `--scenarios payroll_month --job-budget 1` (or
`vat_bank` / `takeover_year_end`). Without `--execute`, the script prints a plan
and does not inspect Docker, provision a database, send mail or invoke a model.
Ordinary pytest only exercises offline fixtures/gates and a mocked scheduler.

Each case gets a fresh opaque simulation tenant and empty database, never a client
template or authoring clone. Three cases run concurrently after one shared idle
preflight; only one job runs per tenant. Paid cost is at most three initial jobs
(each retains the normal three passes and bounded wrapper corrections/capacity
handling). Job wait defaults to 20 minutes; provisioning is additional. This is a
bound, not a speed promise. Do not shorten a deadline by killing an active job.

Fixtures are explicitly synthetic. Payroll employer-specific factors and tax-card
facts are supplied; the hidden oracle reuses the native statutory-workflow golden
case. TVA values are stated on source documents; calculations remain in Odoo.
Year-end includes a complete prior-year CSV and explicit presentation/headcount
facts. The agent receives source documents, never expected results.

Evidence: `/srv/eisledger-test-library/accounting/runs/focused-<run>/report.json`.
The redacted report records tenant/database/job IDs, gate outcomes, time per pass
and tool-error counts. Private sibling files retain exact envelopes, expected
results, job/ledger snapshots and vault checks. No bearer link, cookie or credential
is copied into the report. Gate success requires actual generated records/artifacts;
job success alone is insufficient. Language quality and PDF visual layout still
need human inspection, separate from these structural/numeric gates.

On intake uncertainty, stop that case without automatic resubmission. Other cases
continue. A terminal known Message-ID is replayed only to test idempotency. On a
timeout, report active resources and retain them; never delete underneath a job.
All databases/workspaces are retained for diagnosis. Cleanup is an explicit separate
exact-target operation, not a broad Docker/database cleanup. No external mail,
payment, filing, review purchase or human handoff is invoked. Existing container
observer checks mounts, tenant database binding, networks and absence of privileged
access/PostgreSQL credentials.

## Same-job model comparison

For the concurrent version, after the same coordinated rollout/native gates:

```sh
EISLEDGER_RUN_MODEL_COMPARISON=1 EISLEDGER_RUN_HTTP_ACCEPTANCE=1 \
  EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna EISLEDGER_EXPECT_CODEX_REASONING_EFFORT=low \
  .venv/bin/python -u acceptance/model_comparison.py --parallel --execute
```

This runs Luna low, Luna max and Sol low concurrently after one shared idle
preflight. Profiles are private operator files under the test control directory,
bound to exact tenant/database/Message-ID; mail and agent workspaces cannot select
them. There is no process-wide profile switching, extra orchestrator or changed
production profile. Three initial jobs only; no uncertain-request retry. Every
tenant receives the same body and PDF bytes, with private expectations withheld.
The bounded wait includes a three-minute runtime-finalization margin. Reports now
check all three effective-hours fields against source facts, and the actual exported
payslip for employer identity and printed hours. A simulation watermark is optional.
No automatic deletion; failed and completed synthetic resources remain for diagnosis.

The older sequential command remains available below.

After native validation and controlled installation of the current payroll/evidence
addons on the existing Odoo instance, compare exactly three fresh one-job tenants:
Luna low, Luna max, Sol low. No email/body setting can choose a model. Overrides
remain operator-only and require the mock-mail simulation deployment. Production
retains its normal Sol profile. Codex 0.147.0 accepts `model_reasoning_effort="max"`;
the model documentation lists that effort for Luna.

```sh
EISLEDGER_RUN_MODEL_COMPARISON=1 EISLEDGER_RUN_HTTP_ACCEPTANCE=1 \
  .venv/bin/python -u acceptance/model_comparison.py --execute
```

Without `--execute` this prints an offline plan. The manual controller holds the
focused-campaign lock, uses paired `scripts/deploy.sh` deployments, and runs profiles
sequentially, never changing configuration under an active job. It compares source,
application/agent image and body/attachment hashes across runs; only the profile
and fresh routing/tenant/job identifiers differ. Expected answers stay private.
Each case keeps the same three passes, bounded corrections and 30-minute workflow
limit. Allow roughly 15–60 minutes plus provisioning/deployment; three initial paid
jobs, never an automatic accounting replay. An uncertain active job stops switching.

The redacted aggregate is `runs/model-comparison-<id>/report.json`, alongside the
ordinary focused per-job reports. It includes profiles, time per pass, gates, tool
errors and reported token usage. Pre-run database inventory and ledger fingerprints
must remain intact; exactly three fresh databases are expected and retained.
On normal completion the test profile is restored to Luna low. A stopped controller
reports its phase/resources; inspect before restoring or retrying. One sample per
profile is a diagnostic comparison, not a statistically reliable model ranking.
