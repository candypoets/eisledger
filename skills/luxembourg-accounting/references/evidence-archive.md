# Evidence archive and correspondence

Preserve the original inbound message and attachments in `/workspace/inbox`. Never edit,
rename, or delete that preserved copy. When classification is sufficiently clear, copy the
genuine source document into `/workspace/archive` and work from the archived copy.

## Layout

Use dated folders for transactional evidence and correspondence:

```text
/workspace/archive/<year>/Q<quarter>/
  sales_invoices/
  purchase_invoices/
  receipts/
  bank_statements/
  payment_proofs/
  vat_tva/
  payroll_social/
  direct_tax/
  contracts/
  fixed_assets/
  correspondence/
  needs_review/
```

Use `/workspace/archive/<year>/annual/` for final annual accounts, approval documents,
direct-tax filing evidence, and other artifacts whose primary period is the full fiscal
year. Store generated workpapers under `/workspace/reports`, not as source evidence.

Use the document date for the archive year and quarter. Also record a different tax or
fiscal period when a later authority letter concerns an earlier year.

## Classification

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
typed facts. It returns a draft record ID; verify it, then call `action_record` to freeze the
projection. Neither method accepts document bytes. A corrected letter is a new email-backed
record linked with `supersedes_id`, never an edit to recorded evidence.

## Filename and metadata

Use a practical stable name:

```text
YYYY-MM-DD_counterparty_docType_identifier_amountEUR.ext
```

Do not invent a missing field. Use `UNKNOWN` where necessary and place the document in
`needs_review` when the missing fact affects its identity or treatment.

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
