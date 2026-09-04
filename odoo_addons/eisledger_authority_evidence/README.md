# Eisledger Authority Evidence

This Odoo 17 add-on stores immutable, company-scoped projections of government
and authority correspondence already retained by the tenant mailbox/archive.
Odoo does not become a second upload store: every projection points to a
tenant-workspace-relative archive path and records the archive's SHA-256.

Recording a projection freezes its source metadata and typed extracted facts and
binds them to the digest reported by the archive workflow.
A later notice or corrected classification is a new document linked through
`supersedes_id`. Preservation and classification do **not** authenticate the
purported issuing authority.
Recorded consumers resolve the effective-dated correction chain and use only
the latest recorded version covering their period. A draft correction does not
displace recorded evidence, while an applicable recorded correction prevents
its ancestor (including an obsolete document type) from satisfying payroll.

## RPC ingestion

Call `eisledger.authority.document.ingest_document(payload)`. It returns the
integer document ID. Required payload keys are:

- `name`
- `authority`: `acd`, `ccss`, `cns`, `aaa`, `adem`, `cnap`, `cae`, `itm`, or
  `other`
- `document_type`: an extensible lowercase slug
- `accounting_domain` (use `payroll_social` for payroll evidence)
- `source_message_id`
- `archive_path`: normalized tenant-workspace-relative POSIX path beginning with
  `archive/`
- `source_sha256`: lowercase SHA-256 produced by the archive workflow
- `source_filename`
- `source_mimetype`
- `received_at`: the preserved inbound email's receipt timestamp

`company_id` defaults to the caller's active company. Optional `employee_ids`
and `facts` lists can establish employee links and effective-dated typed facts
atomically. An exact retry for the same company, Message-ID, and archive path
returns the existing ID, including after the projection has been recorded.
Reuse of that source identity with any different source metadata, employee set,
or nested fact is rejected.
