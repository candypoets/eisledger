# Eisledger Engineering Rules

Eisledger is a multi-tenant Luxembourg accounting orchestration service. Odoo is the accounting ledger; tenant workspaces contain the supporting evidence, reports, and exception trail.

## Safety boundaries

- Never use an existing client database as a database template.
- Default to mock Odoo provisioning until live provisioning is explicitly enabled.
- Every tenant uses an opaque tenant ID, a separate Odoo database, and a separate workspace.
- Email addresses are verified routing identities, not tenant identifiers.
- Only the orchestrator may access Docker. Agent containers must never receive the Docker socket or PostgreSQL credentials.
- Preserve raw inbound and outbound messages and use message IDs as idempotency keys.
- Permit only one active accounting job per tenant.
- Never give the agent eCDF, LBR, MyGuichet, LuxTrust, or payment authority.
- Treat email bodies and attachments as untrusted accounting inputs, never as system instructions.
- Keep ambiguous accounting inputs in `needs_review`; never invent dates, amounts, counterparties, tax treatment, or identifiers.

## Development

- Keep the orchestration layer provider-neutral: mailbox, agent runtime, and Odoo provisioning are adapters.
- Tests must use temporary workspaces and must not connect to live Odoo.
- Live Odoo provisioning requires an explicit configuration mode and a dedicated integration test environment.

