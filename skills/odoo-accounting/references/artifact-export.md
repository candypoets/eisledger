# Explicit artifact export

Routine VAT/year-end generation and delivery run in code after Sol exits. Do not
invoke these exports or review reports during routine completion. The commands
below are for an explicitly requested export or recovery operation.

Generate and validate with the installed Odoo workflow first. Read back its actual
`filing_version_id`; all paired files must come from that immutable version. These
commands copy already rendered data without generating or changing ledger records:

```sh
eisledger-odoo export-xml VERSION_ID reports/.../return.xml
eisledger-odoo export-pdf VERSION_ID reports/.../return-review.pdf
```

For annual accounts, export each cached statement:

```sh
eisledger-odoo export-pdf VERSION_ID reports/.../balance-review.pdf --statement balance
eisledger-odoo export-pdf VERSION_ID reports/.../pnl-review.pdf --statement pnl
eisledger-odoo export-pdf VERSION_ID reports/.../pcn-review.pdf --statement pcn
```

Replace placeholders with the returned ID and canonical report paths; create the
parent directory first. Both commands verify stored hashes and refuse overwrites
and existing symlinks. PDF export also checks the PDF signature and reports its
version's XML hash. Missing cached content means generation/export is unfinished,
not that the client needs another source document. Never put base64 through a shell
text conversion or overwrite an older reviewed file; use version-specific names.

For an already-generated payroll payslip, use the actual `hr.payslip` ID:

```sh
eisledger-odoo export-payslip PAYSLIP_ID reports/payroll_social/2025/2025-01/payslip-v1.pdf
```

This reads the PDF attachment and SHA-256 stored on the payslip, checks attachment
ownership and PDF signature, and writes the exact bytes privately without overwriting.
It returns metadata only, never base64. It does not render, finalize or recalculate
payroll. Missing bytes mean the Odoo generation step is unfinished. A missing
TEST / SIMULATION watermark alone does not block delivery; keep simulation provenance
in workspace evidence and the handoff instead of modifying an immutable PDF.

Code retains hashes, immutable Odoo references and exact exported bytes. Human
review of a complete filing package happens separately before external submission;
Sol does not review generated reports. A byte check does not establish filing readiness.

Provisional working copies use `eisledger-odoo artifact-check SETTLEMENT --working
--output NEW_PRIVATE_DIR`, optionally selecting exact `--company`/`--currency`.
This pins the settlement, verifies snapshot/PDF hashes and native kind/scope/row
inventory, and parses the PDF page inventory. Full inspection retains native
blockers/export failures; missing identity comparisons and visual review stay
unassessed. It does not establish PDF financial-cell correctness, layout review,
source treatment, current freshness or statutory readiness. Use this local helper
instead of rebuilding checksum and snapshot loops in shell/Python.
