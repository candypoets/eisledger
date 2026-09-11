> Historical retirement evidence. Superseded by [annual exporter restoration](ANNUAL_TVA_RESTORATION.md); original validation observations remain preserved below.

# Native reporting availability and annual retirement checks

Read-only platform inspection, 8 September 2026. Execution waits for frozen retirement source. No installation, deployment, serving registry reload or client-ledger change authorized or performed.

## Native availability

- Serving `odoo-app`: image `sha256:dee58cfee7b0e452a99a8c2751092a7c023dde9ff1e3cfbb5e4ca0949bdae583`, Odoo Server 17.0-20260504.
- Checked standard `/usr/lib/python3/dist-packages/odoo/addons`, configured `/mnt/extra-addons`, and `/var/lib/odoo/addons/17.0`: neither `account_reports` nor `l10n_lu_reports` found. Standard `l10n_lu` exists.
- Manifest search under `/root/code` and `/root/odoo-docker` found no source checkout for either requested module. No licensed source access was demonstrated locally. Subscription entitlement and remote repository access remain unverified; no authentication, download or installation attempted.
- Read-only module catalog queries in `exampleco` and `acct_tnt_7981433caca954a7bb8d`: `l10n_lu` installed at 17.0.2.2; neither requested reporting module has a catalog row. This is a two-database check, not a claim of a fresh all-tenant census.

Native report generation cannot presently be validated in this environment. Retiring custom generation does not itself supply a native replacement, and must not turn unavailable native output into a success/zero result. Actual native annual coverage must be tested after legitimately available source is provided; module names alone do not establish supported output.

## Prepared isolated validation sequence — not executed

1. Preserve frozen retirement addon snapshot and hashes. Reuse the dedicated integration PostgreSQL/network and dependency-bearing validation image documented in `ODOO_ANNUAL_LEDGER_VALIDATION_20260908.md`; never use any client database as template. Create new uniquely named synthetic fresh and upgrade databases.
2. Fresh install frozen source with the relevant eCDF, annual accounts, evidence and payroll test tags. Verify registry initialization, intended retired-generator behavior, and retained monthly/quarterly functionality. Unavailable native reporting must yield an explicit actionable condition, not invoke retired generation.
3. Initialize upgrade baseline from `/tmp/eisledger-annual-v2-EISDor83/final/odoo_addons` (TVA 17.0.6.0.0/base 17.0.4.0.0). Seed synthetic annual record, explicit scope/choices/evidence and immutable XML/snapshot/validation/PDF through public actions in a temporary HTTP-capable instance. Commit baseline, retain IDs, all bytes/hashes and relationships; stop HTTP. This is a prior validated snapshot baseline, not committed HEAD, which predates the annual model.
4. Upgrade that synthetic database with frozen retirement source. Assert annual record and historical immutable versions remain accessible, all original bytes/hashes and source/company relationships unchanged, and no silent deletion or rebinding. Verify new retired-generator calls fail explicitly and cannot overwrite prior evidence. Confirm historical PDF download remains possible without regenerating it; absent compatibility support is a defect to report, not evidence to delete.
5. Run ordinary 2023 16% and 2024 17% invoice regressions plus retained monthly/quarterly public XML/PDF actions as applicable. Verify retirement has not removed shared schema/profile/dependency functionality needed by other generators. No shared dependency/provisioning edit until actual dependencies are established.
6. Export matched synthetic before/after evidence and logs. Stop temporary HTTP, confirm stopped state, report fresh/upgrade results and native-source limitation separately. No authority acceptance claim.

The baseline source, dedicated image and prior reproduction scripts are available. Test execution and any adaptation to the actual retired API wait for the frozen-source handoff; no retirement checks have been represented as passed.
