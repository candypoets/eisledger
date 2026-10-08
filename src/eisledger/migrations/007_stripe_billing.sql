CREATE TABLE billing_customers (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id),
    customer_id TEXT NOT NULL UNIQUE,
    subscription_id TEXT UNIQUE,
    subscription_status TEXT,
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
    current_period_end TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE billing_checkouts (
    session_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    url TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('open','complete','expired')),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX billing_checkouts_tenant ON billing_checkouts(tenant_id, state);
CREATE TABLE stripe_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    tenant_id TEXT,
    processed_at TEXT NOT NULL
);
