# Annual accounts and LBR readiness

Keep three stages distinct:

1. close and support the accounting ledger;
2. prepare and validate the structured annual financial data and annual-account documents;
3. submit or publish through external eCDF/LBR channels.

The container can perform the first two stages. It may report the third only from external
proof supplied to the job.

## Scope assessment

Verify the entity's legal form, fiscal-year dates, applicable accounting framework, size
category, PCN obligations or exemptions, audit/review obligations, and required approval
and publication documents from current official sources. Do not assume every SARL has the
same presentation or report requirements.

## Preparation workflow

1. Complete the annual close and resolve or disclose material exceptions.
2. Map the final supported balances to the applicable PCN and annual-account presentation.
3. Prepare the applicable balance sheet, profit-and-loss account, account balances, and
   notes or annexes.
4. Prepare approval documents, management report, allocation of result, and other
   non-structured documents only when applicable to the company. Apply the
   [profit-allocation and dividend rules](profit-allocation-dividends.md): file those
   documents against the financial year being allocated. The shareholders agree the
   dividend; `lu.profit.allocation` computes the allocation and withholding and
   generates the decision for signature.
5. Reconcile every presented total to the final ledger and retain the mapping workpaper.
6. In Odoo, create a `lu.annual.accounts` record. Prefer the posted ledger when its
   fail-closed mapping and balance controls pass. If migration or neutralization entries
   prevent faithful reconstruction, use audited current/comparative PCN snapshot CSVs and
   retain their filenames and SHA-256 checksums.
7. Compute and locally validate the PCN, abbreviated balance sheet, and abbreviated
   profit-and-loss profile. Resolve every non-zero unmapped account and control-total
   difference before treating it as ready.
8. Generate the three review PDFs for expert/client review under
   `/workspace/reports/annual_accounts/<fiscal-year>/`. Include the fiscal year and artifact
   type in a descriptive filename and retain the checksum and actual filing-artifact state
   in the report/audit trail. They are not official interactive eCDF forms and PDF rendering
   alone does not establish schema or authority validation.
9. Validate structured data locally using the pinned current eCDF form or XML
   specification and record the schema/form version, checksum, validator output, and
   artifact checksum. This creates only `locally_schema_validated`.
10. Assemble an LBR-ready manifest distinguishing structured financial data,
   non-structured documents, signatures/approvals, exceptions, and external submission
   prerequisites.

## Structured evidence and export

For a takeover with current books in Odoo and a supplied complete prior-year trial
balance, use `source_mode=ledger_comparative` (17.0.3.0.4+). Set
`previous_snapshot_csv` to the base64-encoded UTF-8 CSV and retain
`previous_snapshot_filename`. Columns: `account_code,account_name,debit_balance_eur,credit_balance_eur`.
These are independently evidenced comparative balances, not a second opening entry
and not a claim of audit assurance. Odoo calculates the current column from posted
entries and the comparative column from that CSV; the immutable snapshot retains
its hash and fiscal dates. Preserve source evidence for both periods. Do not use
an empty CSV or infer a missing comparative balance from the current opening.

Call `inspect_preparation` on the annual record before generation. It returns
missing configuration and **all** non-zero unmapped source accounts together,
with names and affected columns. Resolve supported setup from retained evidence;
classify source accounts to official PCN leaves using `pcn_account_mapping_json`.
Do not trim account-code suffixes or change ledger account codes to silence errors.
This read-only diagnostic does not generate files or certify completeness.

`xml_source_evidence_json` is a JSON-encoded array, not an object wrapping a
`sources` array. Each item has `reference` (retained source path/reference) and
`sha256` (the actual 64-character hexadecimal digest):

```json
[{"reference":"inbox/.../source.pdf","sha256":"<actual SHA-256>"}]
```

Do not substitute `path` for `reference` or use the placeholder digest. A shape
error is input correction work, not unsupported annual-account preparation.
Generate the PDFs with `action_generate_pdfs`; use `eisledger-odoo export-pdf`
on its returned/read-back immutable version with `--statement pcn`, `balance`
and `pnl`, and `export-xml` for the same version. Then inspect and register the
workspace files; cached Odoo binaries alone are not client-facing artifacts.

## Expected workpapers

- final trial balance and PCN mapping;
- balance-sheet and profit-and-loss controls;
- fixed-asset and depreciation schedule;
- receivable, payable, bank, VAT, payroll/social, and tax reconciliations;
- closing-entry and exception register;
- annual-account draft with notes;
- approval/allocation documents when applicable;
- local schema-validation evidence;
- expert-review, authority-platform-validation, and external-submission evidence as
  separate items when supplied;
- LBR submission manifest.

Do not use a prior client's annual accounts as a template. Reusable wording must come from
a reviewed repository template; company amounts and disclosures must come from this
tenant's supported records.

## Standard-mapping XML preparation source release

The 2026-09-08 source release adds 2023–2026/model-1 XML for small entities using
the standard PCN2020 mapping and abbreviated balance/P&L. Confirm the installed
version before using the [Odoo versioned API](../../l10n_lu_ecdf_base/knowledge/luxembourg-localization.md).
Use its immutable version PDF with its XML; all come from one retained snapshot.
The XML includes the standard tableau-de-passage declaration and the snapshot
records the downloaded mapping's checksum. Custom mappings, IFRS/exemptions,
unallocated PCN parent balances and closed-result balances in audited CSVs remain
explicit input exceptions. Ledger mode carries native prior earnings/allocations
without posting entries and requires originating-period evidence for posted
earnings-account movements; identified P&L closing entries can be excluded from the
presentation using evidenced `closing_move_ids`. This is not an instruction to
exclude real appropriations or alter ledger records. Source account-to-PCN-leaf mappings require evidence.

The PCN requires current-year net debit/credit balances and evidenced average
staff and presentation choices. Comparative statement values must come from
independent prior-year evidence. Never silently substitute zero for missing
comparatives. A generic envelope XSD is not a current annual-accounts schema.
Retain preparation as `generated` with implemented public controls disclosed
until the current developer schema and remaining controls are actually checked.
Narrative notes, approvals and LBR attachments stay separate from structured XML.


From annual addon 17.0.3.0.0, all three statement PDFs and XML use one official
mapping snapshot. Comparative periods use Odoo's configured fiscal-year boundaries
or explicit prior dates for nonstandard years; do not subtract one year independently
from both endpoints. Nonstandard current periods require evidenced comparative
dates. This exporter requires an EUR company ledger and does not invent conversions.
