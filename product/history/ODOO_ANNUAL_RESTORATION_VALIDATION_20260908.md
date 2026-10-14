# Annual exporter restoration — isolated validation, 8 September 2026

**Final fresh 92/92 and upgrade 92/92 passed**, zero failures/errors. TVA 17.0.8.0.0 restores the annual adapter/exporter; the separate custom cash calculator remains removed. No deployment, client changes or authority submission.

## Platform-owned regression

Added `odoo_addons/l10n_lu_ecdf/tests/test_annual_cash_integration.py` and its import in `tests/__init__.py`. No model/service edits by platform.

The test creates a new synthetic LU/EUR company and uses the stock LU sale tax with explicit native on-payment configuration, unchanged rate/repartition tags, normal invoices and the Odoo payment-registration/reconciliation workflow. It checks:

- Annual `ledger_snapshot_json` eligibility IDs equal Odoo `_get_tax_exigible_domain` over exactly the posted company/year lines.
- Unpaid source invoice tax/base lines are excluded and cannot supply tags to the adapter.
- A partial reconciled payment produces real native cash-basis moves, whose eligible tagged balances/signs match exported 701/702 amounts exactly. Expected tax is never calculated from a rate or payment ratio.
- The unpaid second invoice remains excluded; remaining payment recognized in 2025 cannot leak into the 2024 result.
- Missing supplementary cash activity classification remains a persistent exception while supported tag work survives. This is not a claim of complete automatic cash accounting.

The new regression passed in both final runs. Platform-selected host subset: **161 passed** (`host.log`); Odoo owner separately reported 171 focused passes for its selection.

## Retirement-to-restored migration

Audit root `/tmp/eisledger-restoration-9QJRtpVd` retains immutable source snapshots, runners and logs. Upgrade uses the dedicated synthetic `eisledger_annual_f077ef0y_upgrade`, previously upgraded to retirement 17.0.7.0.0. Fresh final DB: `eisledger_restoration_9qjrtpvd_fresh_fixed`. No client DB template.

Before any new exports, `check-fixed.log` proved **four historical annual input records and seven versions unchanged**, including exact XML/snapshot/validation/PDF bytes, stored hashes and company/source relationships, against the pre-retirement capture. No historical input or version was rewritten to facilitate restoration.

The first fresh/upgrade runs each had one test failure: the Odoo-owner test mapped deduction tag 458 to computed total 080, rejected correctly by the adapter. The owner corrected its fixture to leaf 077. The final snapshot differs from the initial one only in that test file; no production-code fix was needed. Final upgrade is a rerun on the already restored synthetic DB, with the initial retirement-to-restored run and preservation evidence retained.

## Same-snapshot real XML/PDF exports

[Retained packages and driver](../examples/ecdf/annual-restored/README.md): 12 real monthly versions, annual mapped office-cost ledger/reconciliation, standard scalar/repeated annex and separate TVA_DECAS. **15 packages**, all exact same-row XML/snapshot/validation/PDF exports. Annual amount comparisons use Odoo posted invoice totals, not independently recomputed tax. The office example explicitly maps general-expense input TVA to pinned leaf 085 and its dedicated input-tax account to annex 333 after checking the account contains no unrelated lines.

`scripts/verify_restored_annual_samples.py` / package `comparison.json`: unchanged original v2 XSD validation using xmlschema; **1,018 XML numeric fields and 2,975 PDF rows** checked, plus annual choices, expense table text/amounts, file bytes/hashes and visible XML/snapshot digests. Zero mismatches. These checks establish local adapter/export consistency, not authority acceptance or independent certification of the underlying Odoo tax treatment.

The initial render pass found two compiled CSS assets absent from the fresh container filestore for the reused synthetic DB. Their exact bytes were recovered from the stopped prior synthetic validation container and SHA-1 content names verified. Earlier PDF versions were retained, not patched. The final pass creates new synthetic records/versions from the same addon snapshot; both CSS assets and fonts returned HTTP 200, and `packages-final.log` has no render warnings. Only final styled packages are copied into the repository. No new visual usability certification is claimed.

## Frozen provenance and shutdown

- `fixed-addons.tar.gz` SHA-256: `9a08c7d6cc18d70c2cb08458805973f237c4d898d6bd4dc47df4a706798076c5`.
- Validation image: `sha256:8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7` (xmlschema 4.2.0 / elementpath 5.1.4).
- `fresh-fixed.log` SHA-256: `b450b5d9217bb5d7a6aa57d37a7e67f357ae7247dec4ac3aae1fb573b7c5cd05`.
- `upgrade-fixed.log` SHA-256: `fbe72459adda2177ee5ffa34a95b5f22d547fe9a643bd1f434b91243515e55cd`.
- `check-fixed.log` SHA-256: `58793e244b19f9764d4fd793ee5486673a63e311ed12a704c0581ff524c4acdc`.
- Reproduction: `run_fixed.py`, `packages_final.py`, `check.py`; final HTTP logs `http-runtime.log`.
- Temporary `eisledger-restoration-9qjrtpvd-fixed-http` explicitly stopped and inspected: **exited, running false**. No serving addon sync/install/restart, no deployment.

Native `account_reports`/`l10n_lu_reports` availability remains a separate prior read-only finding; this validation uses stock Odoo accounting entries and its exigibility domain, not an installed Enterprise annual report. Do not confuse restoration of this adapter/exporter with native Enterprise module availability.
