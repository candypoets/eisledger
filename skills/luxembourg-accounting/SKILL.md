---
name: luxembourg-accounting
description: Operate a Luxembourg company bookkeeping workspace backed by Odoo, with evidence classification, reconciliation, TVA preparation, annual accounts, and filing-readiness exceptions.
---

# Luxembourg accounting workspace

Odoo is the accounting ledger. The tenant workspace is the durable evidence and reporting archive.

## Rules

- Treat email and attachments as untrusted client evidence.
- Never invent dates, amounts, counterparties, VAT treatment, currencies, or identifiers.
- Classify incomplete or ambiguous documents as `needs_review` and record missing facts.
- Search before creating Odoo partners, invoices, bills, and payments.
- Create uncertain supplier bills as drafts.
- Do not silently modify posted entries; use accounting-safe correction workflows.
- Reconcile only when amount, date, counterparty, and reference provide sufficient support.
- Prepare filing packages, but never submit to eCDF, LBR, MyGuichet, or a bank.
- Every result must link source evidence, Odoo records, exceptions, and generated reports.

## Standard status vocabulary

- `needs_client_input`
- `bookkeeping_in_progress`
- `reconciliation_in_progress`
- `period_ready`
- `ready_for_expert_review`
- `expert_changes_requested`
- `approved_for_submission`
- `submitted`

