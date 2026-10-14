# Base accounting alignment — isolated validation, 2026-09-08

Completed without deployment, client-ledger changes or authority submission.

## Results

- Final combined frozen source: fresh install **100 passed**, upgrade **100 passed**, zero failures/errors.
- Focused periodic ORM: **22 passed**; year-end ORM: **8 passed**. Focused host selection: **201 passed**.
- Upgrade preservation: all captured nonbinary stored inputs/relations, **53 immutable filing versions** (XML/snapshot/validation/PDF content and hashes), and **three newly generated legacy annual statement PDFs** unchanged. Existing periodic declarations retain accrual as the migration default.
- Real public-action exports: **five packages / eleven PDFs**, exact same-version XML/snapshot/validation files retained. Two periodic packages preserve native invoice VAT rounding; three year-end packages exercise multi-year unallocated earnings, evidenced prior allocation and evidenced closing.
- Independent artifact checker: **289 XML numeric/choice fields, 6,696 PDF rows**, zero mismatches, all manifest hashes/byte counts and original v2 XSD validation passed. Both current/comparative annual columns checked.
- Annual PDF cache reuse verified; explicit closing remains posted, does not erase history, and produces the same presentation as the pre-closing version. No exporter-created ledger entries.
- Temporary HTTP stopped and inspected: `exited`, `running=false`.

## Artifacts and reproduction

[Samples, exact driver, checker and source/image provenance](../examples/ecdf/base-alignment/README.md). [Machine-readable comparison](../examples/ecdf/base-alignment/comparison.json).

Local logs: `/tmp/eisledger-alignment-TV1w8aF5/fresh.log`, `upgrade.log`, `capture.log`, `check.log`, `packages.log`. Frozen source archive SHA-256: `5350adff79d5d228f86ae2829966f92714789ae0aae64f9444380b4e800662ad`. Dedicated image SHA-256: `8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7`.

## Boundaries and limitations

Preservation excludes unrelated pre-existing file-backed attachments already missing from the inherited synthetic filestore; these were identified during initial broad capture, not claimed restored. The clean preservation capture includes all 53 available immutable version payloads and the three fresh legacy PDFs.

The owner visually spot-checked the first unallocated balance page: readable period/comparative/hash header, fields 205/203 and earnings rows. This is not all-page visual certification. Automated checks cover all financial PDF rows, not every visual/layout property.

The separate sanitized private-reference comparison is in `ODOO_BASE_ALIGNMENT_REFERENCE_CHECK.json`: owner reports 58 numeric fields and choices matching, original untouched. Private originals are not part of these synthetic artifacts.

Native eligibility and supplied tax preservation are verified within supported adapter expressions and explicit regimes; this is not complete Enterprise reporting-engine equivalence. Current-year appropriations lacking pre-allocation evidence remain blocked, not relabeled as prior earnings. Local schema/content consistency is not authority acceptance. No production rollout performed.
