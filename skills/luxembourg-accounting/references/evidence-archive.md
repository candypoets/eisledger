# Evidence archive and correspondence

Preserve the original inbound message and attachments in `/workspace/inbox`. Never edit,
rename, or delete that preserved copy. When classification is sufficiently clear, copy the
genuine source document into `/workspace/archive` and work from the archived copy.

## Layout

Use category-first, fiscal-year folders for transactional evidence and correspondence:

```text
/workspace/archive/
  sales_invoices/<fiscal-year>/
  purchase_invoices/<fiscal-year>/
  receipts/<fiscal-year>/
  bank_statements/<fiscal-year>/
  payment_proofs/<fiscal-year>/
  vat_tva/<fiscal-year>/
  payroll_social/<fiscal-year>/<period>/
  direct_tax/<fiscal-year>/
  contracts/<fiscal-year>/
  fixed_assets/<fiscal-year>/
  annual_accounts/<fiscal-year>/
  correspondence/<fiscal-year>/
  needs_review/<fiscal-year>/
```

Use the exact fiscal-year identifier established from the company's fiscal-year definition
and the document or accounting period. The path is the authoritative year facet consumed by
the vault. Quarter, month, tax period, and other useful subdivisions may appear below the
fiscal-year directory, but never between the category and fiscal year.

If the fiscal year is genuinely unknown, file the document under
`/workspace/archive/<category>/undated/`. Do not guess from a filename, a receipt sequence,
an email date, or an unrelated period. Record what is missing and route it through
`needs_review` or `needs_client_input`; the vault surfaces this path as **Needs dating**.
Also record a different tax or fiscal period when a later authority letter concerns an
earlier year.

Store generated workpapers under `/workspace/reports/<category>/<fiscal-year>/`, not as
source evidence. Use `/workspace/reports/<category>/undated/` under the same unknown-year
rule.

Payroll requires a period subdivision: use
`/workspace/archive/payroll_social/<fiscal-year>/<period>/` for source documents and
`/workspace/reports/payroll_social/<fiscal-year>/<period>/` for generated documents. Use
`YYYY-MM` for monthly payslips and CCSS monthly declarations and `annual` for the CCSS
annual statement; generated annual salary certificates/ECSP also use `annual`.
If the fiscal year is unknown, keep the required period below
`payroll_social/undated/`; if the period is also unknown, use `undated` for that segment and
record both missing facts.

AGM minutes approving a result allocation, dividend vouchers, and dividend-withholding
declarations belong under
`/workspace/archive/annual_accounts/<allocated-fiscal-year>/profit_allocation/`. Their year
facet is the financial year whose result is allocated, even when the meeting or document
date falls in the following calendar year. Retain that actual date in document metadata;
do not use it to replace the allocation year. Generated counterparts belong under the
matching `reports` path. Read `eisledger-odoo knowledge profit-allocation` for the
localization-owned evidence policy and implementation limits.

## Classification

For a scan containing several letters, check document boundaries and each letter's printed
page numbering. Successful extraction establishes that supplied pages were prepared for review;
it does not establish that every enclosed letter is complete or has been reviewed. Record a
missing page, annex, or referenced enclosure against the affected document, even when the
extraction manifest has no warning. Ask for it only when it blocks an in-scope conclusion;
an incomplete personal document does not block unrelated company bookkeeping. Keep the
original bundle and the page-to-document/source-checksum linkage for separated copies.

- `sales_invoices`: invoices and credit notes issued by the company.
- `purchase_invoices`: supplier invoices and credit notes addressed to the company.
- `receipts`: small-expense evidence that is not a complete supplier invoice.
- `bank_statements`: statements containing balances or transaction lists.
- `payment_proofs`: transfer confirmations, direct-debit notices, and card slips that prove
  payment but not the underlying expense.
- `vat_tva`: AED notices, TVA account extracts, TVA returns, recapitulative statements,
  eCDF acknowledgements, and supporting VAT correspondence.
- `payroll_social`: CCSS statements, contribution notices, payroll reports, salary evidence,
  employee affiliation documents, and related correspondence.
- `direct_tax`: ACD assessments, advances, account extracts, corporate-income-tax,
  municipal-business-tax, net-wealth-tax documents, objections, and responses.
- `contracts`: signed agreements, leases, mandates, and material terms.
- `fixed_assets`: acquisition, disposal, financing, and depreciation evidence for assets.
- `annual_accounts`: annual statements, approval evidence, AGM minutes, allocations of
  result, dividend vouchers, dividend-withholding declarations, and related year-end
  documents.
- `correspondence`: genuine letters that support the company file but do not fit a more
  substantive category.
- `needs_review`: unreadable, incomplete, conflicting, suspected duplicate, or
  unclassifiable evidence.

Classify authority correspondence by substance first. A scanned CCSS letter belongs in
`payroll_social`; an AED enforcement notice belongs in `vat_tva`; an ACD assessment belongs
in `direct_tax`. Use `correspondence` only for general administrative communication.

Authority correspondence is supplied through the ordinary verified client email, never a
separate upload channel. Preserve the raw message and attachment in `inbox`, archive the
genuine scanned document under the substantive category above, then register its internal
authority-evidence projection with the exact inbound Message-ID, archive-relative path and
SHA-256. Record extracted effective-dated facts and the affected company or employees so
later payroll and accounting work can find the correspondence without asking the client to
send it again. The workspace copy remains the evidence; the Odoo projection is its
classification, fact and audit linkage.

Create that projection through
`eisledger.authority.document.ingest_document(payload)`. The idempotent payload identifies
the authority, extensible document type, accounting domain, filename/MIME type, Message-ID,
normalized path beginning with `archive/`, lowercase SHA-256, affected employee IDs and
typed facts. It returns a draft record ID. Complete and verify its relationships and
intended use before freezing it; follow the Odoo skill's record-operations reference
and the installed module's atomic record-and-apply workflow when immediately applying
the evidence. `action_record` alone records standalone evidence without checking a
downstream consumer. The projection stores metadata and typed facts, not source bytes.
A corrected letter is a new email-backed
record linked with `supersedes_id`, never an edit to recorded evidence.

## Filename and metadata

The archive and report trees are published in the client vault. Keep agent-generated
classification metadata, checksum indexes, extraction/OCR text, and processing logs in
`/workspace/internal/evidence/` (or the existing private job audit), not beside source
documents in `archive` or as standalone client reports. Link that private metadata to
the genuine source path and checksum. A `.metadata.json` sidecar is not a received
accounting document. This does not exclude genuine client-supplied JSON/XML evidence or
useful accounting workpapers from their normal locations.

Use a practical stable name:

```text
YYYY-MM-DD_counterparty_docType_identifier_amountEUR.ext
```

Do not invent a missing field. Use `UNKNOWN` where necessary. A genuinely unknown fiscal
year always uses the `undated` directory even when another date happens to appear in the
filename. Place the document in `needs_review` when the missing fact affects its identity
or treatment.

For each material document, retain or record:

- original inbox path and archive path;
- document date and relevant fiscal/tax period;
- sender, counterparty, or authority;
- document type, reference, case or account number;
- amount, currency, and tax amounts when applicable;
- response or payment deadline when stated;
- related Odoo record and bank movement when applicable;
- classification confidence, unresolved facts, and required next action.

Keep received letters and copies of sent responses in a chronological, systematic record.
Do not treat an email wrapper as the accounting document when the signed or scanned
attachment is the genuine source.
