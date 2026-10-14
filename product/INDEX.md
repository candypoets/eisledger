# Product documentation index

Living documents describe current behaviour and are kept up to date. Current
operating facts: accounting runs as a single solo Codex agent
(`EISLEDGER_ACCOUNTING_STRATEGY=solo`); one verified sender manages one legal
entity; delegated contributor intake is disabled.

| Document | Covers |
| --- | --- |
| [PRD.md](PRD.md) | Product scope: implemented capabilities, remaining work and boundaries |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Source layout, data ownership, schema migrations, Vault publication and worker contract |
| [COMMERCIAL_DECISIONS.md](COMMERCIAL_DECISIONS.md) | Approved pricing and commercial terms (single pricing source) |
| [SINGLE_COMPANY.md](SINGLE_COMPANY.md) | One sender, one company routing contract |
| [TEST_ORCHESTRATOR.md](TEST_ORCHESTRATOR.md) | HTTP behaviour-test environment, endpoints and environment boundaries |
| [RUNTIME_RETRY.md](RUNTIME_RETRY.md) | Bounded runtime recovery and retry |
| [SOLO_OPERATOR_TOOLS.md](SOLO_OPERATOR_TOOLS.md) | Solo accounting operator tool surface and audit findings |
| [COMPANY_RESEARCH.md](COMPANY_RESEARCH.md) | STATEC company research setup and API |
| [BANK_STATEMENT_ACCESS.md](BANK_STATEMENT_ACCESS.md) | Tenant bank-statement access |
| [ECDF_ALLOCATOR_PLATFORM.md](ECDF_ALLOCATOR_PLATFORM.md) | Shared eCDF allocator platform contract |
| [CONTROLLED_ODOO_UPGRADE.md](CONTROLLED_ODOO_UPGRADE.md) | Controlled Odoo upgrade rehearsal and result repair |
| [FILING_PREPARATION_IMPLEMENTATION.md](FILING_PREPARATION_IMPLEMENTATION.md) | Filing preparation package integration |
| [VAULT_FILING_HANDOFF_IMPLEMENTATION.md](VAULT_FILING_HANDOFF_IMPLEMENTATION.md) | Vault filing handoff intake |
| [VAULT_FINANCIAL_SUMMARY_API.md](VAULT_FINANCIAL_SUMMARY_API.md) | Financial-year summary API |
| [SUBSCRIPTION_USAGE_IMPLEMENTATION.md](SUBSCRIPTION_USAGE_IMPLEMENTATION.md) | Subscription usage metering |
| [PROFESSIONAL_CASE_API.md](PROFESSIONAL_CASE_API.md) | Proposed professional review case API (design, not implemented) |
| [VAULT_MANDATE_SUBMISSION_API.md](VAULT_MANDATE_SUBMISSION_API.md), [VAULT_MANDATE_SUBMISSION_DESIGN.md](VAULT_MANDATE_SUBMISSION_DESIGN.md) | Proposed mandate and review/submission contract (pricing section superseded) |
| [SALES_PITCH.md](SALES_PITCH.md) | Marketing copy (positioning superseded; see banner) |
| [VAULT_EMAIL_CONTRIBUTORS_API.md](VAULT_EMAIL_CONTRIBUTORS_API.md), [VAULT_EMAIL_CONTRIBUTORS_DESIGN.md](VAULT_EMAIL_CONTRIBUTORS_DESIGN.md) | Retired contributor design, kept for reference (intake disabled) |
| [examples/](examples/) | eCDF and filing example fixtures used by tests and knowledge |
| [templates/](templates/) | Document templates |

## History

[history/](history/) holds dated reports, benchmarks, replays, audits,
validations and one-off implementation or release records (including Luna-era
replays and the legacy three-pass design). Each is accurate for its stated date
only; where it conflicts with a living document above, the living document wins.
