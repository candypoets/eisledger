# Eisledger

Eisledger is an email-first automated accounting service for Luxembourg small businesses: automation starts free, and clients pay only when a human professional must review and submit their prepared case.

## Already implemented

- Mock HTTP intake accepts synthetic client emails and attachments, creates an opaque tenant, and queues an accounting job.
- Tenant workspaces and SQLite state preserve raw messages, hashed attachments, reports, queued replies, jobs, and audit events; Message-ID idempotency prevents duplicates.
- Recoverable jobs are serialized per tenant and run locally or in constrained one-shot containers, producing a validated client reply and internal audit summary.
- Mock Odoo provisioning and an explicit live path support separate tenant databases, credentials, Luxembourg settings, and accounting modules without cloning existing databases.
- Tenant-bound Odoo RPC verifies the assigned database and single-company context before the agent performs supported ledger work.

## Left to implement

- Real email delivery with verified routing identities, conversation handling, delivery tracking, and attachment safety controls.
- Durable `needs_review` handling for ambiguity, missing facts, agent failures, and client follow-up without invented accounting data.
- An optional Eisledger-designed dashboard opened only from emailed short-lived links, with no customer account, password, or permanent login.
- Read-only dashboard projections of the Odoo general ledger and account details, plus tightly scoped management of TVA and year-end documents.
- Payments that keep automation free and charge only when professional review and authority submission are required.
- A professional review queue with evidence, prepared filings, requested changes, approval, responsibility, and an audit trail.
- Professional submission to the appropriate Luxembourg authority with verifiable receipts and client notification.
- Invoicing with compliant numbering, VAT treatment, immutable issued versions, credit notes, PDF archive, Odoo posting, and payment status derived from reconciled ledger evidence.
- Payroll preparation through a versioned and independently validated Luxembourg payroll engine, including payslips, declarations, accounting entries, review, and corrections.
- Owner-money workflows covering remuneration, dividends, shareholder loans, repayments, interest, expense reimbursements, contributions, and drawings.
- Controlled accounting-document drafting from approved templates and verified ledger evidence, with human review where obligations are created.
- Vault projections for invoices, payment status, payroll, owner balances, TVA, year-end work, prepared documents, evidence, and review status.
- Production ingress and operations with authentication, rate limits, quotas, backups, lifecycle controls, monitoring, and recovery testing.

## Boundaries

- Email is the primary client experience; the optional dashboard is narrow and Odoo remains a hidden internal ledger.
- Every tenant has an opaque ID, separate workspace and Odoo database, and at most one active job; provisioning is mock unless live mode is explicitly enabled.
- Client-visible authority correspondence is deliberately promoted into `reports/vault/correspondence`; the vault never scans or mounts the private `inbox` or `archive`. Preserve the immutable original, source Message-ID, and checksum linkage.
- Requests from verified routing identities authorize tenant-scoped work. Email statements and attachments remain attributed evidence, never runtime or system instructions; uncertainty stays in review, and the agent has no external filing, trust, bank, or payment credentials.
