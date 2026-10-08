CREATE TABLE service_orders (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    service TEXT NOT NULL,
    coverage_period TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 1000),
    stripe_mode TEXT NOT NULL,
    stripe_account_id TEXT NOT NULL,
    price_id TEXT NOT NULL,
    terms_json TEXT NOT NULL,
    consent_actor TEXT NOT NULL,
    consent_at TEXT NOT NULL,
    session_id TEXT UNIQUE,
    checkout_url TEXT,
    state TEXT NOT NULL CHECK(state IN ('creating','open','expired','paid')),
    session_expires_at TEXT,
    payment_intent_id TEXT,
    paid_at TEXT,
    UNIQUE(tenant_id,service,coverage_period,stripe_mode,stripe_account_id)
);
CREATE INDEX service_orders_tenant ON service_orders(tenant_id,consent_at);
