> Historical retirement evidence. Superseded by [annual exporter restoration](ANNUAL_TVA_RESTORATION.md); original validation observations remain preserved below.

# Annual TVA generator retirement validation — 8 September 2026

TVA 17.0.7.0.0. Local isolated validation only: no deployment, native-addon installation, client-ledger changes or authority submission. Native availability evidence: [read-only report](ODOO_ANNUAL_RETIREMENT_VALIDATION_PLAN.md).

## Source and environment

Audit root `/tmp/eisledger-retirement-kiCecGJ3` retains runners, frozen sources, logs and before-upgrade evidence. Dedicated integration network/PostgreSQL only. Fresh databases `eisledger_retirement_kicecgj3_fresh` and `eisledger_retirement_kicecgj3_fresh_fixed`; upgrade database `eisledger_annual_f077ef0y_upgrade` contains only the prior synthetic annual validation data. No client template was used.

Baseline source `/tmp/eisledger-annual-v2-EISDor83/final/odoo_addons` (previous validated local snapshot, not committed HEAD). Validation image `sha256:8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7`.

Original frozen retirement archive `frozen-addons.tar.gz` SHA-256 `e002ca2b6fbb80830e9e7addab9b305a7d6336de1a7575d55a9bcbee740bc9fd`.

## Checks and evidence

- `capture-retry.log` / `before.json`: four annual records and seven historical annual versions captured before upgrade. Inputs include choices, mappings, evidence, states and version relationships. Version evidence includes exact XML, snapshot, validation report and PDF bytes, hashes and company/source relationships. `before.json` SHA-256 `b4de8c025bace556b274cafb5fcd7f2f2acca760a47ce52e84a94e5e29ebfe8a`. Initial capture hit an audit-file permission error; the retry succeeded without changing ledger data.
- `fresh.log`: original frozen source **90 tests passed**.
- `upgrade.log`: initial upgrade ran 90 tests with one error: a retained synthetic 2024 company collided with the ordinary-invoice fixture's fixed company name. This was not an annual migration failure.
- `check.log`: post-upgrade **all four annual inputs preserved and seven versions byte-identical**. Existing annual PDF reused unchanged; compute, prepare and cash RPC rejected with the retired-generator and missing-native-module message. No new version created by these checks; transaction rolled back.
- `native_reporting_status()` returned `native_modules_missing`, listing both `account_reports` and `l10n_lu_reports`. This is catalog status, not proof of native report coverage or authority acceptance.
- `host.log`: platform-selected host subset **144 passed**. The Odoo owner separately reported 154 focused passes; counts describe different selections.

## Evidenced fixture-only fix and reruns

Changed `odoo_addons/l10n_lu_ecdf/tests/invoice_rate_fixture.py` to append a random unique suffix to synthetic company names. This permits regression tests alongside retained synthetic packages without renaming historical companies or changing their evidence. No generator/model/provisioning/dependency changes made by platform.

`fixed/odoo_addons` contains the frozen source plus that test-only fix; `fixed-addons.tar.gz` SHA-256 `cb59c92d8884c2822855d137f63879128e19846866da8408dcca6971a5c6eb2a`. **Final fresh 90/90 and upgrade 90/90 passed, zero failures/errors**; logs `fresh-fixed.log`, `upgrade-fixed.log`, runner `run_fixed.py`. The upgrade rerun is against the already migrated synthetic DB; the initial migration and its original test error remain recorded above. `check-fixed.log` repeats successful preservation of all four records/seven versions and explicit retired-call rejection. All runs exited; no HTTP started.

Final upgrade log SHA-256: `60038835a9dbc2263a777c0c554cda2f9589bdb846eddf99a7d109e7d7179f1a`. Final preservation log SHA-256: `ebc5a98219e574a7dddf2ec3334d7047026741eaf4fd8d989c2e30284c769376`.

The invoice regressions now derive expected amounts from Odoo invoice totals and check export preservation. They are **not independent verification of native annual or VAT reporting**.

No HTTP server was started for retirement checks: retrieval used already-generated immutable PDFs. The prior annual validation HTTP container remains inspected `exited`, running false. Retained PDF re-rendering when no PDF exists was not exercised in this retirement run. Native annual generation remains unavailable in the inspected environment; no fallback or successful replacement is claimed.
