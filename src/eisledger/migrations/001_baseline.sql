CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    legal_name TEXT,
    odoo_database TEXT NOT NULL UNIQUE,
    workspace TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    external_message_id TEXT NOT NULL UNIQUE,
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    attachments_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    message_id INTEGER NOT NULL REFERENCES messages(id),
    status TEXT NOT NULL,
    result_json TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS outbound_messages (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    job_id TEXT NOT NULL REFERENCES jobs(id),
    external_message_id TEXT NOT NULL UNIQUE,
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS onboarding_inbound_messages (
    external_message_id TEXT PRIMARY KEY,
    sender TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    kind TEXT NOT NULL,
    challenge_id TEXT,
    received_at TEXT NOT NULL,
    handled_at TEXT,
    released_at TEXT
);
CREATE TABLE IF NOT EXISTS verification_challenges (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    original_external_message_id TEXT NOT NULL UNIQUE
        REFERENCES onboarding_inbound_messages(external_message_id),
    status TEXT NOT NULL,
    resend_count INTEGER NOT NULL DEFAULT 0,
    max_resends INTEGER NOT NULL,
    current_outbound_id TEXT NOT NULL,
    verification_external_message_id TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_sent_at TEXT NOT NULL,
    verified_at TEXT
);
CREATE TABLE IF NOT EXISTS verification_outbound_messages (
    id TEXT PRIMARY KEY,
    challenge_id TEXT NOT NULL REFERENCES verification_challenges(id),
    recipient TEXT NOT NULL,
    external_message_id TEXT NOT NULL UNIQUE,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS routing_identities (
    email TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    verified_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sender_authentication_profiles (
    routing_email TEXT PRIMARY KEY REFERENCES routing_identities(email),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    normalized_from TEXT NOT NULL,
    trusted_authserv_id TEXT NOT NULL,
    dmarc_result TEXT NOT NULL,
    dkim_signing_domain TEXT NOT NULL,
    dkim_identity TEXT,
    spf_domain TEXT,
    spf_identity TEXT,
    enrolled_from_message_id TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    review_reason TEXT
);
CREATE TABLE IF NOT EXISTS inbound_authentication_decisions (
    external_message_id TEXT PRIMARY KEY,
    normalized_from TEXT NOT NULL,
    tenant_id TEXT REFERENCES tenants(id),
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence_source TEXT,
    trusted_authserv_id TEXT,
    dmarc_result TEXT,
    dmarc_from_domain TEXT,
    dkim_result TEXT,
    dkim_signing_domain TEXT,
    dkim_identity TEXT,
    spf_result TEXT,
    spf_domain TEXT,
    spf_identity TEXT,
    raw_path TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vault_subjects (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL UNIQUE REFERENCES tenants(id),
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_magic_links (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES vault_subjects(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    routing_email TEXT NOT NULL REFERENCES routing_identities(email),
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    outbound_id TEXT NOT NULL UNIQUE,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_access_grants (
    id TEXT PRIMARY KEY,
    link_id TEXT REFERENCES vault_magic_links(id),
    grant_hash TEXT NOT NULL UNIQUE,
    purpose TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_sessions (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES vault_subjects(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    routing_email TEXT NOT NULL REFERENCES routing_identities(email),
    link_id TEXT NOT NULL REFERENCES vault_magic_links(id),
    session_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_outbound_messages (
    id TEXT PRIMARY KEY,
    link_id TEXT NOT NULL REFERENCES vault_magic_links(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    recipient TEXT NOT NULL,
    external_message_id TEXT NOT NULL UNIQUE,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT,
    event_type TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inbound_mail_recoveries (
    external_message_id TEXT PRIMARY KEY REFERENCES messages(external_message_id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    raw_sha256 TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    original_decision_json TEXT NOT NULL,
    acceptance_json TEXT NOT NULL,
    authorization_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_tenant_status ON jobs(tenant_id, status);
CREATE UNIQUE INDEX IF NOT EXISTS verification_one_challenge_per_email
    ON verification_challenges(email);
CREATE INDEX IF NOT EXISTS verification_outbound_delivery
    ON verification_outbound_messages(delivery_status, created_at);
CREATE INDEX IF NOT EXISTS inbound_authentication_tenant
    ON inbound_authentication_decisions(tenant_id, created_at);
CREATE INDEX IF NOT EXISTS sender_authentication_status
    ON sender_authentication_profiles(status, updated_at);
CREATE INDEX IF NOT EXISTS vault_magic_link_route
    ON vault_magic_links(routing_email, issued_at);
CREATE INDEX IF NOT EXISTS vault_session_lookup
    ON vault_sessions(session_hash, status);
CREATE INDEX IF NOT EXISTS outbound_delivery_status
    ON outbound_messages(delivery_status, created_at);
CREATE INDEX IF NOT EXISTS vault_outbound_delivery
    ON vault_outbound_messages(delivery_status, created_at);

CREATE TABLE IF NOT EXISTS email_contributors (
 id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
 email TEXT NOT NULL, label TEXT, state TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, profile_json TEXT,
 added_at TEXT NOT NULL, revoked_at TEXT, last_accepted_mail_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS contributor_current_grant ON email_contributors(tenant_id,email) WHERE state!='revoked';
CREATE INDEX IF NOT EXISTS contributor_sender ON email_contributors(email,state);
CREATE TABLE IF NOT EXISTS mail_intake_fingerprints (
 external_message_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
 disposition TEXT NOT NULL DEFAULT 'seen'
);
CREATE TABLE IF NOT EXISTS inbound_mail_provenance (
 external_message_id TEXT PRIMARY KEY REFERENCES messages(external_message_id),
 to_json TEXT NOT NULL, cc_json TEXT NOT NULL, raw_sha256 TEXT NOT NULL,
 delegation_json TEXT
);

CREATE TABLE IF NOT EXISTS filing_preparation_versions (
 tenant_id TEXT NOT NULL REFERENCES tenants(id), case_id TEXT NOT NULL,
 version_id TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY(tenant_id,case_id,version_id)
);
CREATE TABLE IF NOT EXISTS filing_preparation_current (
 tenant_id TEXT NOT NULL REFERENCES tenants(id), case_id TEXT NOT NULL,
 version_id TEXT NOT NULL, job_id TEXT NOT NULL REFERENCES jobs(id),
 assessed_at TEXT NOT NULL, stale INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(tenant_id,case_id)
);
CREATE TABLE IF NOT EXISTS filing_handoff_requests (
 id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
 case_id TEXT NOT NULL, version_id TEXT NOT NULL, state TEXT NOT NULL,
 idempotency_hash TEXT NOT NULL, actor_email TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(tenant_id,case_id), UNIQUE(tenant_id,idempotency_hash)
);
