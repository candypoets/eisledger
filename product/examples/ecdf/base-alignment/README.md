# Synthetic base-accounting alignment samples

Not for filing. Five immutable packages: monthly and quarterly native-invoice TVA, plus three multi-year annual-accounts states (unallocated earnings, evidenced prior allocation, evidenced closing). Each annual package contains combined XML and three real review PDFs. All files within each package came from the same `ecdf.filing.version`.

Run the read-only checker from the repository root:

```sh
uv run python product/examples/ecdf/base-alignment/verify.py
```

Requires `pdftotext`. `comparison.json` records the result: 289 numeric/choice XML fields and 6,696 PDF rows; zero mismatches. Annual current/comparative columns are both checked. PCN fixed choices 2947/2948/2949 are checked separately from financial snapshot fields. Original v2 XSD validation is local validation, not authority acceptance.

`generate_odoo.py` is the exact synthetic public-action driver used in the dedicated integration database. It deliberately asserts that database name and refuses an existing output directory. Reproduction requires a separately authorized dedicated synthetic Odoo instance, the frozen addons, matching image/dependencies, HTTP report rendering, and a new output directory; never run it on a client database. It creates and posts synthetic accounting records. The read-only checker does not access Odoo.

## Provenance

- Frozen TVA version: 17.0.9.0.0; annual accounts: 17.0.3.0.0.
- Frozen archive: `/tmp/eisledger-alignment-TV1w8aF5/frozen-addons.tar.gz`.
- Archive SHA-256: `5350adff79d5d228f86ae2829966f92714789ae0aae64f9444380b4e800662ad`.
- Dedicated image: `sha256:8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7` (Odoo 17; xmlschema 4.2.0, elementpath 5.1.4).
- Fresh/upgrade logs: `/tmp/eisledger-alignment-TV1w8aF5/{fresh,upgrade}.log`, 100/100 each.
- Preservation log: same directory `check.log`, 53 versions and three legacy PDFs unchanged.
- Generation log: same directory `packages.log`, `ALIGNMENT_PACKAGES_PASSED`.
- Temporary HTTP `eisledger-alignment-tv1w8af5-http`: stopped; inspected `exited`, `running=false`.

Native rounding fixture: three invoice lines €33.33/€33.33/€33.34 produce Odoo VAT €17.01. Including the ordinary sale and credit note gives base €180 and output VAT €30.61 in both periods. Expected values come from posted Odoo invoice amounts, not adapter rate multiplication. Annual current P&L is €100; noncurrent receivable field 205 is €50 and current receivable 203 is zero. Closing selection requires explicit origin evidence; exporters do not post ledger entries.
