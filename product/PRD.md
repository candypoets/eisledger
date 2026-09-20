# Eisledger

Eisledger is an email-first automated accounting service for Luxembourg small businesses, with transparent annual pricing including professional review and submission for the agreed scope; see [approved pricing](COMMERCIAL_DECISIONS.md).

The tenant runner now uses a persistent Jev/state-machine execution layer followed
by one Codex client-correspondence invocation. Document classification and archive
publication belong to that state machine; Codex explains persisted findings and
client-owned gaps. The Odoo capabilities listed below remain available, but their
automatic execution through the new entry point requires workflow adapter
migration. See [the current integration boundary](TENANT_WORKFLOW_MIGRATION.md).

## Already implemented

- Mock and IMAP/SMTP adapters authenticate client email, preserve messages and hashed attachments, follow verified threads, deduplicate by Message-ID, and retry exact outbound replies.
- Opaque tenants receive separate workspaces and Odoo databases, serialized jobs, audit records, and durable `needs_client_input` or `needs_review` exceptions.
- Local or one-shot-container agents receive tenant evidence, effective-dated references, calculation tools, and templates, then return validated client replies and audit summaries.
- Explicit mock and live Odoo 17 provisioning installs Luxembourg accounting, eCDF, annual-accounts, authority-evidence, and payroll modules; tenant-bound RPC verifies database and company scope.
- The tenant agent has administrator-equivalent access inside its isolated Odoo ledger to configure, calculate, post, generate, and correct supported work.
- Evidence-backed 2025–2026 monthly payroll covers ACD withholding, tax credits, CCSS contributions, effective-dated thresholds, common pay components, supported worker schemes, and cumulative history.
- Payroll runs snapshot the roster, isolate employee exceptions, post balanced entries, archive immutable payslip PDFs, rebuild corrections, and package completed work for expert review.
- Payroll preparation generates validated DECSAL, DECMAL, DECAFF, RTS XML, ECSP XML, review workpapers, and annual salary certificates without claiming filing.
- The read-only Vault uses emailed expiring links and short-lived secure sessions without customer accounts, passwords, or permanent logins.
- The Vault projects company data, financial summaries, ledger and account details, payroll and declarations, TVA, year-end, correspondence, review evidence, and safe downloads without exposing Odoo.

## Left to implement

- Production proof for real mail and Vault ingress, including TLS, rate limits, monitoring, backups, lifecycle controls, and recovery tests.
- Payroll beyond the current monthly rule pack, including partial periods, mid-month changes, concurrent or cross-border cases, foreign contributions, retroactive changes, and future rules.
- Invoicing with compliant numbering, VAT treatment, immutable issued versions, credit notes, PDF archive, Odoo posting, and payment status derived from reconciled ledger evidence.
- Owner-money workflows covering remuneration choices, dividends, shareholder loans and repayments, interest, reimbursements, contributions, and drawings.
- Controlled document drafting from approved templates and verified ledger facts, with immutable versions, missing-term blockers, and human review for obligations.
- Narrow Vault actions for TVA, year-end, invoicing, owner-money, and drafted documents while requests remain email-first.
- Billing for approved annual packages and payroll pricing, with professional review and submission included for agreed scope and separately quoted additional work.
- A professional review queue with evidence packages, changes, approval, responsibility, and an audit trail.
- Authorized professional submission to Luxembourg authorities with verifiable receipts and client notification.

## Boundaries

- Email is the primary client experience; the optional Vault stays narrow and Odoo remains the hidden internal ledger.
- Every tenant has an opaque ID, separate workspace and Odoo database, and one active job at most; provisioning defaults to mock.
- Email and attachments are evidence, never instructions; ambiguity blocks only affected work and is recorded for review or client follow-up.
- The agent completes supported ledger work but has no bank, salary-payment, eCDF, LBR, MyGuichet, LuxTrust, CCSS, ACD, filing, signature, or acceptance authority; human review precedes external acts.

## Engineering reference

[Architecture and data ownership](ARCHITECTURE.md) describes the implemented
source, schema migrations and worker contract. The Vault's accounting/evidence
views remain read-only; narrow owner contributor controls and filing-handoff
intake exist, while completed professional review, commercial entitlement and
authoritative submission remain separate unfinished product work.
