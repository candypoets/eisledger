# Full-year scenario packs

Seven fictional Luxembourg businesses, eight sequential client messages each, covering
2025 trading and closing evidence through March 2026. See
[`FULL_YEAR_SCENARIOS.md`](../FULL_YEAR_SCENARIOS.md) for the scenario design.

The implementation is separate from the existing trust campaigns. It never starts
through pytest or CI and never deploys an image. No real email, authority filing,
payment, handoff purchase or cleanup is performed.

## Ready pack

Frozen pack: `/srv/eisledger-test-library/accounting/full-year-20260915-complete`.
It contains 761 PDF/CSV documents and 56 staged client messages. No paid scenario
execution has been performed as part of preparation.

Use this path with `execute --scenarios payroll lending --job-budget 16` for the two
added priorities, or select either with `--job-budget 8`.
Payroll requests monthly payroll generation and individual payslips, employee changes,
year-end liabilities and corrected December bonuses. Lending supplies an unrelated
private lender's agreement, principal repayments, contractual interest, year-end
confirmation and a late maturity amendment.

## Build

Generate input specifications only, without network access or monetary calculations:

```sh
.venv/bin/python acceptance/full_year.py prepare --root /tmp/year-inputs
```

Build all actual PDF/CSV source packs with Odoo-calculated monetary fields:

```sh
EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/full_year.py prepare --author-odoo \
  --root /srv/eisledger-test-library/accounting/full-year-NEW
```

The model variable matches the **existing** test configuration for preflight; this
command does not change the model. Use `gpt-5.6-sol` if that is deployed instead.
Fixture authoring runs no paid agent jobs. It explicitly provisions one fresh
isolated simulation database per selected scenario through the existing test
orchestrator. Authoring checks simulation isolation and image parity and creates
one database at a time; it schedules no jobs or changes to other tenants. Unrelated
tenant jobs may continue. Paid execution retains the idle-deployment preflight.
Resource IDs are retained as soon as provisioning returns. A failed build never
reuses its authoring tenant or cleans up another run; use a fresh destination.

Odoo posts source invoices and creates synthetic bank-statement lines. It computes
taxes, totals, signed payments, partial-payment remainders and running balances.
The renderer formats those outputs. Authoring scratch accounts are never imported
into the accounting agent's ledger. The takeover sales/purchase journal is a
source export, intentionally supplied alongside originals to test duplicate handling.
It uses explicitly labelled fixture control accounts, requiring evidence-backed
mapping to the target ledger rather than assuming account IDs transfer across databases.

These are orchestration fixtures, not independently certified tax or payroll rules.
Domestic invoice VAT is explicitly authored as a synthetic 17% input. Foreign
invoices show tax charged by the issuer; target treatment still requires business
evidence. Payroll inputs include salary advances, not independently computed net
pay; final wages and statutory liabilities must be calculated by tenant Odoo.
Unsupported payroll or other localization must be reported, not calculated in Python.

## Contents

For each scenario:

- `documents/`: paginated invoices, credit notes, contracts, missing-evidence replies,
  closing confirmations, and monthly bank records for January 2025–March 2026.
- Consulting and takeover also contain CSV copies of bank statements. Other cases
  exercise PDF intake. March supplier invoices are image-only scans.
- `manifest.json`: staged attachment selection, hashes and authoring provenance.
- `private-expectations.json`: source amounts, relationships and semantic checks.

The suite root retains input specifications, Odoo source exports, resource inventory
and private authoring logs. Do not attach the entire suite or private expectations
to a tenant. The runner attaches only `documents/` files explicitly named by the
stage manifest. Future-stage evidence is withheld, and a Q1 invoice deliberately
reappears unchanged in stage 5 with a new Message-ID.

Verify frozen attachments:

```sh
.venv/bin/python acceptance/full_year.py verify \
  --root /srv/eisledger-test-library/accounting/full-year-NEW
```

For document wording/layout revisions only, `repack --source-root EXISTING --root NEW`
reuses frozen Odoo outputs without provisioning or calculation. It rejects any
changed invoice or cash input. Monetary-input revisions need fresh Odoo authoring.

## Run later

Start with consulting (eight jobs maximum):

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/full_year.py execute \
  --root /srv/eisledger-test-library/accounting/full-year-NEW \
  --scenarios consulting --job-budget 8
```

All seven (56 jobs maximum, seven concurrent journeys):

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/full_year.py execute \
  --root /srv/eisledger-test-library/accounting/full-year-20260915-complete \
  --job-budget 56 --concurrency 7
```

Selections: `consulting retail construction payroll takeover international lending`.
Execution uses fresh sender addresses and creates new tenants; authoring databases
are never reused as execution ledgers or cloned. Every job is bounded at 30 minutes.
The exact job allowance is required before preflight or intake. No automatic paid
retry or recovery is attempted after failure or an ambiguous HTTP result.

Execution records the exact envelope before sending, job IDs, attachment hashes,
idempotent-message replay results, private ledger snapshots after each stage,
and Vault download hashes/filing observations before and after late corrections.
Requests are sequential per tenant. On failure, inspect the saved run; completed
ledger work may already exist even when a job failed. No resources are deleted.
Execution performs one shared idle/parity/model preflight, provisions fresh empty
execution ledgers sequentially, then runs bounded scenario workers. A failed or
ambiguous submission stops only that tenant; unaffected journeys continue. No
submission retry is added. The aggregate report is updated atomically under a
lock, and container observation plus active-job checks are retained at completion.
Without `--concurrency`, execution remains sequential. The paid budget must still
equal eight jobs per selected scenario, irrespective of concurrency.

## Evaluation

Before paid intake, each fresh tenant is checked for read/create/write access to
invoices, bank statements/lines and preparation models, plus the installed eCDF
company field. A failed capability preflight consumes no agent jobs for that
tenant and retains the exact tenant/database IDs. ACL checks are necessary, not
sufficient proof of exporter success or record-rule behavior.

Every stage checks posted invoice identity (counterparty, currency, type, date and
exact source reference). Suspected duplicates stop that tenant for inspection;
this is detection, not a database uniqueness constraint or duplicate prevention.
Cancelled records do not count as posted duplicates. Preparation observations
retain blockers separately; an agent's blocker is never automatically accepted
as justified. Source review must distinguish unavailable facts from supplied but
unapplied inputs, unfinished work and observed capability errors.

The original payroll fixture deliberately omits employer accident/MDE inputs.
It remains a missing-input stress case, not a complete-evidence payslip success
fixture. Its artifact gates must not be described as proof of agent failure without
reviewing those omissions. Full generated-payslip success needs a separate fixture
with explicit supported synthetic employer inputs, not invented authority evidence.

Job success is not accounting acceptance. Missing annual/VAT review PDFs or filing
exports produces `generation_gate_failed`. Payroll additionally requires a non-cancelled payslip with calculated lines for
every expected employee/month; empty drafts do not pass this generation check.
Existing artifacts alone do not establish
correct amounts, periods or complete coverage. Even successful generation ends as
`completed_requires_semantic_review`, never a blanket pass.

Use private expectations and per-stage ledger snapshots to check source fidelity,
reconciliation, open items, cut-off, correction history, comparatives and unsupported
capabilities. Check the downloaded artifacts against their Odoo snapshot/version.
Grade repeated/already-answered questions separately. If the agent needs additional
facts, record that outcome; the runner does not invent an answer from hidden data.
See the common acceptance gates in the scenario specification.

The date in an email is an accounting date, not an injected clock. These runs do
not test automated due-date scheduling, real VIES results or authority acceptance.

Offline validation:

```sh
.venv/bin/pytest -q tests/test_full_year_scenarios.py
```

PDF checks require Poppler (`pdftotext`, `pdftoppm`). All ordinary tests use temporary
directories and neither connect to Odoo nor invoke Docker.
