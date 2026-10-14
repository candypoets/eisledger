# Synthetic eCDF preparation examples

Annual TVA examples below retain their original historical calculation snapshot.
Exact reproduction requires that recorded source. The annual exporter is restored
in 17.0.8.0.0 with authoritative supplied VAT amounts; new examples must use that
version and retain their own provenance. Do not overwrite these archived packages.


These are preparation examples, not submitted or authority-accepted returns.
No private company evidence is included. `private-reference-comparison.json`
retains only comparison counts, file hashes and limitations.

## Offline examples

Reproduce deterministic XML, snapshots and validation reports:

```sh
.venv/bin/python scripts/generate_ecdf_samples.py --output /tmp/ecdf-samples
```

The four filesets here use fixed synthetic facts and transport values.
They have no corresponding rendered PDF here.

## Real Odoo XML/PDF packages

`odoo/quarterly-tva/`, `odoo/annual-tva/` and `odoo/annual-accounts/` each contain
exact exports from one immutable `ecdf.filing.version`: XML, snapshot, validation
report, PDF and manifest with byte counts and SHA-256. Do not pair these PDFs with
the separate offline XML files. PDFs include renderer metadata; XML determinism
does not imply byte-identical PDF rerendering.

`odoo/reproduce_in_isolated_odoo.py` preserves the actual synthetic fixture used
through Odoo shell. It deliberately asserts the dedicated audit database name.
Run only in an explicitly configured dedicated test environment with these addons
installed and an internal HTTP report renderer. For a new temporary database,
change that assertion to its exact dedicated name; never target a client database.
The script writes synthetic company settings and records in that isolated database
and emits PDFs under its temporary output path. Export the matching version row's
XML/snapshot/report alongside each PDF and verify hashes.

The annual-account review table lists every calculated field, including zeros,
and is currently 58 pages. These are review evidence PDFs, not official forms.
Current developer XSD and complete conditional-rule validation are unavailable;
read each validation report and the implementation report before rollout.

Monthly TVA was added in [the monthly implementation report](../../history/MONTHLY_TVA_20260908.md).

`odoo/monthly/{2023,2024,2025,2026}/` contains four actual matching monthly
XML/PDF packages, separate from the offline monthly example. Each manifest is
verified by `scripts/verify_monthly_ecdf_samples.py`; `odoo/monthly/comparison.json`
records all XML/PDF field comparisons. The monthly reproduction fixture asserts
its own exact isolated database and creates synthetic posted/draft ledger records.

The [expanded annual packages](annual-expanded/README.md) supersede earlier annual
core examples for ledger classification, annexes, monthly reconciliation and public
v2 schema validation. Old exact exports remain historical evidence and are not rewritten.
