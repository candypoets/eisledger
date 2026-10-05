CREATE TABLE tenant_usage_threads (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    thread_id TEXT NOT NULL,
    job_id TEXT NOT NULL REFERENCES jobs(id),
    input_tokens INTEGER NOT NULL CHECK(input_tokens >= 0),
    cached_input_tokens INTEGER NOT NULL CHECK(cached_input_tokens >= 0 AND cached_input_tokens <= input_tokens),
    output_tokens INTEGER NOT NULL CHECK(output_tokens >= 0),
    model TEXT,
    rate_version TEXT,
    input_nano_usd INTEGER,
    cached_nano_usd INTEGER,
    output_nano_usd INTEGER,
    PRIMARY KEY (tenant_id, thread_id)
);
CREATE TABLE job_usage_attempts (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    job_id TEXT NOT NULL REFERENCES jobs(id),
    state TEXT NOT NULL CHECK(state IN ('pending','complete','unknown')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX job_usage_attempts_tenant ON job_usage_attempts(tenant_id, state);
CREATE TABLE tenant_subscriptions (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id),
    provider TEXT NOT NULL,
    reference TEXT NOT NULL,
    valid_until TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE job_admission_blocks (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id),
    reason TEXT NOT NULL CHECK(reason IN ('subscription_required','usage_unknown')),
    updated_at TEXT NOT NULL
);
