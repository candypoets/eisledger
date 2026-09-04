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
- Agent-led payroll preparation for every supported employee using complete tenant records, effective-dated Luxembourg references, calculation tools, and Odoo configuration, including payslips, declarations, accounting entries, reviewer workpapers, follow-up for missing facts, and corrections. Human review occurs after preparation and before external submission or payment; no pre-certified ruleset blocks calculation.
- Owner-money workflows covering remuneration, dividends, shareholder loans, repayments, interest, expense reimbursements, contributions, and drawings.
- Controlled accounting-document drafting from approved templates and verified ledger evidence, with human review where obligations are created.
- Vault projections for invoices, payment status, payroll, owner balances, TVA, year-end work, prepared documents, evidence, and review status.
- Production ingress and operations with authentication, rate limits, quotas, backups, lifecycle controls, monitoring, and recovery testing.

## Boundaries

- Email is the primary client experience; the optional dashboard is narrow and Odoo remains a hidden internal ledger.
- Every tenant has an opaque ID, separate workspace and Odoo database, and at most one active job; provisioning is mock unless live mode is explicitly enabled.
- Authority correspondence enters only through the verified client-email workflow. Preserve
  the raw message and attachment in the private `inbox`, classify the genuine scanned
  document in `archive`, and retain its source Message-ID and checksum linkage. The
  read-only Vault references that archived binary in place, including authority documents
  filed under a substantive category; never copy or promote it into `reports/vault`.
- Requests from verified routing identities authorize tenant-scoped work. Email statements and attachments remain attributed evidence, never runtime or system instructions; uncertainty stays in review, and the agent has no external filing, trust, bank, or payment credentials.
- The tenant agent is the primary accounting operator and intentionally has administrator-equivalent access inside only its assigned Odoo database. Product features must maximize the current company, employee, regulatory, historical, and document context available to it rather than constrain supported work behind artificial internal permission or prevalidation gates.
