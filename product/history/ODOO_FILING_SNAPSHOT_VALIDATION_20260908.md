# Filing generator snapshot validation — 2026-09-08

## FINAL frozen snapshot 4 — passing ORM and actual PDF generation

### Matched immutable package exports

Exact same-row exports are now under
`/tmp/eisledger-orm-filing-cFFzbtMm/pdf-output/`:

| Directory | ecdf.filing.version ID | Manifest SHA-256 |
| --- | --- | --- |
| final-v4-quarterly-tva | 4 | 5b508b20f26f04bcb45d5d19620acfe64f7b2bc5269a677d709c42f42f663ebf |
| final-v4-annual-tva | 5 | 784880af2bd8cd056b03fca2595b9d5104c9632f7e7dc5b71bf22bcdd421d7b8 |
| final-v4-annual-accounts | 6 | 19558e585a4d25699787632a783d3333198977c1015511ad39aa9d01252dced9 |

Each directory contains `review.pdf`, `xml_content.xml`, `snapshot_json.json`,
`validation_report.json`, and `manifest.json` with exact-byte SHA-256/size values,
source model/ID, version ID, isolated database and synthetic-only label.
Read-only SQL exported the same three immutable rows from `_upgrade4`; no
regeneration/reformatting of XML or JSON. Stored PDF/XML/snapshot hashes were
verified, and PDFs matched the prior `pdf-output4` bytes exactly. Validation-report
hashes were computed on export (there is no stored validation-report digest).
Exporter: `export_packages.py`; refuses overwriting different existing evidence.
Do not pair these PDFs with `product/examples/ecdf` fixtures or earlier PDFs.

This section supersedes the intermediate failures below, which are retained as
audit history. Snapshot: `/tmp/eisledger-orm-filing-cFFzbtMm/latest4/odoo_addons`.
Normalized tar SHA-256 (sorted paths, mtime 0, numeric owner/group 0, excluding
`__pycache__` and `*.pyc`):
`509daa393e4df4896bcb8fe1fbae0e7582eca2136c7480da5fd4e28951e5e8dd`.

Fresh install and baseline-to-current upgrade **each passed 85 ORM tests with
zero failures/errors, exit 0**. Baseline installation also exited 0. Both prior
test defects are resolved. Intermediate snapshot 3 also passed both 85-test runs,
but is not the final artifact. Final runner: `run_latest4.py`; databases end in
`_fresh4` and `_upgrade4`.

Three real PDFs were generated again from snapshot 4, without mocks, using the
same isolated HTTP/synthetic-input procedure described below. Final copied PDFs
are under `/tmp/eisledger-orm-filing-cFFzbtMm/pdf-output4/`, not `pdf-output/`.
The temporary HTTP container `eisledger-filing-cffzbtmm-http4` was stopped after
generation. No production changes.

All paths below are relative to `/tmp/eisledger-orm-filing-cFFzbtMm/`:

| Artifact/log | SHA-256 |
| --- | --- |
| pdf-output4/quarterly-tva.pdf | 2e15efaf35b4922cb68ce5f17d53ce1ecfdb8cadf44ec1277b119bf216e594ae |
| pdf-output4/annual-tva.pdf | 00a11f51fa913e6de25bdcffba927529421016d03c8d8d93750623a617050ede |
| pdf-output4/annual-accounts.pdf | af283bd1b8f47acbd9212552e5943274d7c46e95256f64f09a8322cc180dedc0 |
| pdf4.log | 3f36997db7130caca908ae472164eee7ee37a580640b26269e76ab94dde3a6ef |
| fresh4.log | 0232cc92379b23cb6b30dbfd2356a34d9a2e234f809ecdaf93effc51120e2cab |
| upgrade4.log | 4fdcfbf7e6a9f891f3db12e91a499a0117ad6f73f74191e09f16a5642d935f58 |
| baseline4.log | bb2aeb81a461d322b433d8d435fd3e12fd5820d27997a6878a0b1b605a49b32b |

Passing this gate demonstrates tested installation, upgrade and preparation/PDF
paths, not official developer-schema validation or authority acceptance. Output
remains review PDF plus separately generated XML. No authority submission tested.

Platform validation only; no production deployment or addon edits.

## Frozen inputs and isolation

Audit directory: `/tmp/eisledger-orm-filing-cFFzbtMm`.
`current/odoo_addons` is the initial snapshot; `latest/odoo_addons` includes the
follow-up staff confirmation, explicit PCN mapping, CSV validation, unknown-tag
rejection and basic-layout changes. These directories are copies, mounted
read-only, not the changing working tree.

Latest source versions: base `17.0.2.0.0`, TVA `17.0.4.0.0`, annual accounts
`17.0.2.0.0`. Odoo image/runtime and isolated PostgreSQL/network are those in
`ODOO_OPERATIONAL_AUDIT_20260908.md`. Upgrade baseline is the HEAD snapshot
captured in `baseline/odoo_addons`, not a client database.

Runner: `run_latest.py`; commands were `python3 .../run_latest.py fresh` and
`python3 .../run_latest.py upgrade`. Tags include eCDF base, TVA, annual accounts,
authority evidence and Eisledger payroll. Tests use new databases
`eisledger_filing_20260908_cffzbtmm_fresh2` and
`eisledger_filing_20260908_cffzbtmm_upgrade`.

## ORM results — NOT a passing release gate

Initial fresh snapshot: **85 tests, 0 failures, 2 errors**.
Latest fresh snapshot: **85 tests, 0 failures, 2 errors**, exit 1.
Baseline-to-latest upgrade: **85 tests, 0 failures, 2 errors**, exit 1.
Baseline installation completed with exit 0.

Both latest paths report the same errors:

1. `TestTvaForm.test_sales_and_refund_tax_tag_signs`: duplicate
   `account_account_tag_name_uniq` when creating existing LU `+701` tax tag.
   Test setup should locate/reuse the installed tag instead of duplicating it.
2. `TestAnnualProfile.test_xml_package_uses_immutable_official_mapping_snapshot`:
   `_render_qweb_html(..., res_ids=[version])` raises unexpected-keyword TypeError
   on this Odoo runtime. Adapt the test call to the runtime method signature.

Addon ownership stays with the Odoo agent; platform did not patch either test.
Logs: `fresh.log`, `baseline.log`, `fresh2.log`, `upgrade2.log`.

## Real PDF rendering — successful

Started an isolated HTTP-capable Odoo container, no published host ports, database
filter limited to the upgrade test database, cron disabled, same read-only latest
addon snapshot. Ran `pdf_fixture.py` through a separate Odoo shell against that
test database. This created synthetic quarterly TVA, annual TVA and comparative
annual-account CSV inputs, invoked the actual preparation methods and then
`ecdf.filing.version.action_generate_pdf`. No ORM methods or rendering were mocked.
Used `wkhtmltopdf 0.12.6.1 (with patched qt)` and an internal HTTP report URL.

| Sample | PDF bytes | SHA-256 |
| --- | --- | --- |
| Quarterly TVA | 32096 | c59dfc7a00a5f9a60a5b2512482dc4067c5a3b61aa970171fd45015740555efe |
| Annual TVA | 38132 | 4e3d741ec7b6b7a1e174bb586b5d752552493a229b05d34a3a51473111e45b3e |
| Annual accounts | 198465 | d1024757dca819d4bf10522e202aba8896a9ff5031514844e0183f64267b37d2 |

Artifacts: `pdf-output/*.pdf`; generation log `pdf.log`. PDF magic and stored
checksums matched. `pdfinfo` and text extraction successfully read annual outputs;
extracted content includes snapshot/XML digests, preparation-only disclaimer,
form names and amounts. Annual accounts produces **58 pages** for the minimal
fixture: generation works, but reviewer usability/zero-row verbosity needs review.
This was not a full visual layout audit or authority acceptance check. The PDFs
are review outputs, not official interactive forms. XML evidence explicitly
states developer XSD unavailable and no authority acceptance.

Temporary HTTP container was stopped after rendering; database/container/log/PDF
fixtures are retained for inspection. No serving addon sync, client record access,
simulation change, deployment, mail or authority action was performed.
