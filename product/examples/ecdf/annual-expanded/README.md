# Expanded annual TVA synthetic packages

Annual TVA examples below retain their original historical calculation snapshot.
Exact reproduction requires that recorded source. The annual exporter is restored
in 17.0.8.0.0 with authoritative supplied VAT amounts; new examples must use that
version and retain their own provenance. Do not overwrite these archived packages.


Sixteen exact immutable-version exports: twelve monthly returns, the mapped annual
return with office expense/VAT annex classification, a standard annex, simplified
annual TVA_DECAS and an upgraded prior annual record. Each package contains its
matching XML, snapshot, validation report, real PDF and SHA-256/byte-count manifest.
No client evidence or authority acceptance is represented.

Use `annual-ledger-office-complete` for the final mapped annual example. Earlier
fixture-classification versions remain in the platform audit directory, not as
recommended examples here. Annual output/deduction/payable are EUR183.60/8.50/175.10;
annex net/VAT are EUR50/8.50. All twelve monthly reconciliations sum consistently.

Recheck without Odoo or network:

```sh
.venv/bin/python scripts/verify_annual_ecdf_samples.py --packages product/examples/ecdf/annual-expanded
```

Requires the pinned xmlschema engine and pdftotext. `comparison.json` records
1,068 emitted XML numeric fields and 3,419 displayed PDF snapshot rows, plus
schema, table, choice and hash checks. Archived PDF bytes include renderer metadata;
rerendering is not claimed byte-identical.

The `reproduce_*.py` files preserve the actual isolated fixture sequence: baseline
seed on the previous release, upgrade, annual package generation, then explicit
complete office classification. They assert the exact dedicated audit database and
create synthetic records. Never run them on a client database. A new dedicated
integration run must adapt the database assertions and use its own temporary output
paths, retaining the same fixture facts and execution sequence. The old-source
baseline must contain the annual model; committed HEAD at audit time did not.

See the [implementation report](../../../history/TVA_COMPLETION_20260908.md) and
[platform evidence](../../../history/ODOO_ANNUAL_LEDGER_VALIDATION_20260908.md) for isolation,
source snapshots, upgrade checks, dependency image and remaining completion tasks.
