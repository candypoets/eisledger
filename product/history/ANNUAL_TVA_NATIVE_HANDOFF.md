> Historical retirement evidence. Superseded by [annual exporter restoration](ANNUAL_TVA_RESTORATION.md); original validation observations remain preserved below.

# Annual TVA: custom generator removed, native Odoo handoff

User decision: trust Odoo's accounting results and remove Eisledger's hardcoded
annual TVA generator. Source retirement version: `l10n_lu_ecdf` **17.0.7.0.0**.
No deployment, client-record changes, emails or filings performed.

## Removed

- `services/annual_tva.py`: custom standard/simplified annual serialization and calculations.
- `services/annual_ledger.py`: parallel annual ledger classification/calculation engine.
- `services/cash_tva.py`: custom cash settlement calculator.
- Tests and current CLI commands for those removed engines.

Annual TVA preparation now belongs to native Odoo Luxembourg reporting, including
its own supported dates, cash-basis accounting and account-tag configuration.
No independent revalidation of Odoo's accounting calculations is required. The
invoice integration fixture now takes Odoo invoice tax/untaxed amounts as expected
values and checks that our remaining periodic export preserves them.

## Evidence preserved

The `lu.annual.vat.declaration` model retains its fields solely for upgrade/data
compatibility. Existing inputs, links and immutable XML/PDF/calculation versions
remain readable. Its computation/preparation/cash entry points raise an explicit
retirement message. Its PDF action can only render an already existing frozen
version; it cannot generate a new declaration.

`native_reporting_status()` exposes required native-module state without claiming
configuration readiness or implementing an invented export API. Archived samples,
validation reports and private reference originals are preserved as historical
work. Their reproduction requires the recorded old source snapshot. Current sample
commands generate periodic TVA and annual-accounts examples only.

Annual accounts/PCN is a separate addon and is not removed by this annual TVA change.

## Native dependency

Required reporting stack: `account_reports` and `l10n_lu_reports`; base `l10n_lu`
alone is insufficient. Platform's current read-only inspection confirms both modules
are absent from serving addon paths and the two inspected tenant module catalogs.
No local source checkout was found; entitlement/source access remains unverified.
See [native availability evidence](ODOO_ANNUAL_RETIREMENT_VALIDATION_PLAN.md).
Native export API/actions must be inspected from the actual available version;
none are guessed from documentation or implemented as a substitute here.

A missing native module is a platform/module-availability task, not a request for
the client to certify Odoo calculations. Once authorized module code is available,
platform owns its installation and rollout. Tests then cover correct provider,
company/period selection, faithful export and evidence retention.

Active operator guidance:
[annual-tva-preparation.md](../../skills/odoo-accounting/references/annual-tva-preparation.md).

## Verification

- Focused host tests: **154 passed**.
- Current CLI sample generation: three packages (monthly, quarterly and annual accounts).
- Full host suite: **809 passed**, one existing Starlette/httpx deprecation warning.
- Isolated Odoo fresh installation: **90 passed**; upgrade rerun: **90 passed**.
  The initial upgrade exposed a synthetic company-name collision in the test fixture;
  platform fixed the fixture and reran both checks. The upgrade rerun used the
  already migrated synthetic database, with the initial migration retained in evidence.
- Four historical annual records preserved; seven artifact versions byte-identical.
  Existing PDF retrieval succeeded and retired calculation calls rejected explicitly.
- `git diff --check` passed. No production deployment or native annual export tested.

Detailed integration evidence and limitations:
[retirement validation](ODOO_ANNUAL_RETIREMENT_VALIDATION_20260908.md).
