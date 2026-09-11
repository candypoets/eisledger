# Monthly TVA isolated platform validation — 2026-09-08

## Final result

- Fresh install: **87 tests, zero failures/errors**, exit 0.
- Committed-baseline installation and quarterly fixture creation: exit 0.
- Baseline-to-frozen-source upgrade: **87 tests, zero failures/errors**, exit 0.
- Real monthly PDFs via public `lu.vat.declaration.action_generate_pdf`: successful
  for February 2023, 2024 (leap month), 2025 and 2026, no rendering mocks.
- Posted synthetic ledger → declaration computation → XML → immutable snapshot →
  real PDF exercised for each year. Matched packages exported and hashes verified.
- Temporary HTTP container `eisledger-monthly-km8vujws-http` stopped successfully.
- No serving sync, production upgrade/deployment, client records, simulation
  configuration, mail or authority actions touched. No addon source edits by platform.

## Inputs, environment and provenance

Audit root: `/tmp/eisledger-monthly-validation-km8VUJWs`.
Frozen read-only snapshot: `current/odoo_addons`.
Source versions: TVA `17.0.5.0.0`, eCDF base `17.0.3.0.0`.
Committed baseline: `f08060069b90f84417503c2aaf35e16832a7f873`, extracted to
`baseline/odoo_addons`, never cloned from a client database.
Normalized source tar SHA-256:
`259609d21b27130ca8145ee06121f9fde5cf107f49a9958da5144a0501ee689f`.
Hash recipe: tar sorted paths, mtime 0, numeric owner/group 0, exclude bytecode and
`__pycache__`. Subsequent documentation changes do not alter this captured input.

Odoo image ID:
`sha256:dee58cfee7b0e452a99a8c2751092a7c023dde9ff1e3cfbb5e4ca0949bdae583`.
Dedicated network `eisledger-payroll-test-20260904-a`, PostgreSQL container
`eisledger-payroll-pg-20260904-a`; new databases
`eisledger_monthly_km8vujws_fresh` and `eisledger_monthly_km8vujws_upgrade`.
HTTP fixture had no published ports, cron disabled and database filter restricted
to the isolated upgrade database. Actual wkhtmltopdf renderer used.

Runner `run.py` stages: fresh, baseline, seed, upgrade, http. Tags:
`/l10n_lu_ecdf_base,/l10n_lu_ecdf,/l10n_lu_ecdf_annual_accounts,/eisledger_authority_evidence,/eisledger_lu_payroll`.
`monthly_pdf.py` drives public action and exports same-row package;
`check_packages.py` performs independent text/XML/hash checks.

## Existing quarterly record preservation

`baseline_fixture.py` created record ID 1 (`BASELINE-QUARTER-PRESERVATION`) using
the committed old addon, before the new frequency field existed. After upgrade:

- Frequency defaults to `quarterly`.
- Dates remain `2024-01-01` through `2024-03-31`; period number remains 1.
- Existing XML remains `TVA_DECT`.
- XML SHA-256 before and after:
  `128b84b6e840d97de0818bf257e25806a85976e5cfcd8ddf6e20c7141b7e24c0`.

Evidence: `seed.log` BASELINE_QUARTER and `pdf.log` BASELINE_PRESERVED lines.

## Ledger-based monthly fixture and PDF assertions

For each year, synthetic posted tagged journal entries contain sales base 100 and
refund base -20. A posted entry of 1000 in March and a draft entry of 1000 in
February must be excluded. No manual declaration override is used. Correct field
751 is **80.00**; emitted field 752 and tax/control totals include **13.60**.
These are deliberately synthetic tagged-accounting fixtures, not a verification
of automatic invoice tax selection, statutory rate applicability or all treatments.

Each declaration calls actual XML generation then public `action_generate_pdf`,
which invokes local validation and real immutable-version PDF rendering. Record
and version PDF bytes/digests match. Exported exact XML/snapshot hashes match the
stored version. All exports come from the SAME version, not independent examples.

PDF text assertions passed for all four years:

- `TVA_DECM` and default `TVA <year> M2` title.
- Both complete snapshot/XML SHA-256 strings.
- Every displayed numeric row equals its snapshot value (161, 163, 165, 165 rows).
- Every emitted XML numeric field equals its snapshot/PDF row, including nonzero
  base/tax/total values. Additional zero-valued snapshot/PDF fields absent from
  the year-specific XML are explicitly permitted only when zero, not counted as
  emitted XML fields.
- XML declaration type, year and period 2 match the selected month.

## Copied exact packages and log hashes

Packages: `/tmp/eisledger-monthly-validation-km8VUJWs/packages/{2023,2024,2025,2026}/`.
Each contains `review.pdf`, `xml_content.xml`, `snapshot_json.json`,
`validation_report.json` and `manifest.json` with exact sizes/SHA-256 values,
synthetic flag, version/source IDs and ledger fixture move IDs.

| Year | ecdf.filing.version ID | Manifest SHA-256 |
| --- | --- | --- |
| 2023 | 8 | d14abde2d23020c8a7f750f2f34001561dddba1180a110d799e79dd4f9831585 |
| 2024 | 9 | 66524de253686ca610d11b69f4bd17470108c9fabdea96049edfe0bc31e37ef5 |
| 2025 | 10 | 65e96a322bbc09afbd3d2a2a26517bdcac8af0d77431c7b8126ca65b5c1454e7 |
| 2026 | 11 | 8c7f11295917d28d6153ed984869902e4f520f812236a2a222a9d4034b41c9bf |

| Log in audit root | SHA-256 |
| --- | --- |
| fresh.log | 2b4240e903e2472c257dc067709e5145965a167c54ae8cf5c9b811849ed2cc0a |
| upgrade.log | 1bb6463a0e9a97e75fe0e2e35b18ae812e7b161bcb72c54c607ca1ab64b11db0 |
| pdf.log | 4212d5463777d31d6a8093a4a7b6c62b72065f10d47760bd502255b897667291 |
| pdf-text-checks.log | 7cca5c88ab82e69639234568d6df9c27b99004a8b822d63334a1d796f048a931 |

Odoo agent owns copying packages unchanged into
`product/examples/ecdf/odoo/monthly/{2023..2026}` and independently verifying
those copies. Original audit evidence remains intact.

## Limits

Local validation covers implemented controls and legacy envelope, not official
authority-schema acceptance. No real submission tested. Annual TVA reconciliation
of monthly returns remains excluded. Passing fixtures establish tested behaviour,
not complete accounting/regulatory coverage or automatic review approval.
