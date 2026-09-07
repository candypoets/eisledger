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
   documents against the financial year being allocated and never infer dividend or
   withholding amounts.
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
