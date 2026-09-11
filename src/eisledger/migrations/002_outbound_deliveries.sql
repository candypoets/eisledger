CREATE TABLE outbound_deliveries (
    id TEXT PRIMARY KEY,
    purpose TEXT NOT NULL CHECK (purpose IN ('accounting', 'verification', 'vault')),
    tenant_id TEXT REFERENCES tenants(id),
    job_id TEXT REFERENCES jobs(id),
    challenge_id TEXT REFERENCES verification_challenges(id),
    link_id TEXT REFERENCES vault_magic_links(id),
    external_message_id TEXT NOT NULL UNIQUE,
    recipient TEXT NOT NULL,
    subject TEXT,
    body TEXT,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL,
    CHECK (
        (purpose = 'accounting' AND tenant_id IS NOT NULL AND job_id IS NOT NULL
         AND challenge_id IS NULL AND link_id IS NULL AND subject IS NOT NULL AND body IS NOT NULL)
        OR (purpose = 'verification' AND challenge_id IS NOT NULL
            AND job_id IS NULL AND link_id IS NULL)
        OR (purpose = 'vault' AND tenant_id IS NOT NULL AND link_id IS NOT NULL
            AND job_id IS NULL AND challenge_id IS NULL)
    )
);
INSERT INTO outbound_deliveries
    (id,purpose,tenant_id,job_id,external_message_id,recipient,subject,body,raw_path,
     delivery_status,delivery_attempts,last_delivery_error,delivered_at,created_at)
SELECT id,'accounting',tenant_id,job_id,external_message_id,recipient,subject,body,raw_path,
       delivery_status,delivery_attempts,last_delivery_error,delivered_at,created_at
FROM outbound_messages;
INSERT INTO outbound_deliveries
    (id,purpose,challenge_id,external_message_id,recipient,raw_path,
     delivery_status,delivery_attempts,last_delivery_error,delivered_at,created_at)
SELECT id,'verification',challenge_id,external_message_id,recipient,raw_path,
       delivery_status,delivery_attempts,last_delivery_error,delivered_at,created_at
FROM verification_outbound_messages;
INSERT INTO outbound_deliveries
    (id,purpose,tenant_id,link_id,external_message_id,recipient,raw_path,
     delivery_status,delivery_attempts,last_delivery_error,delivered_at,created_at)
SELECT id,'vault',tenant_id,link_id,external_message_id,recipient,raw_path,
       delivery_status,delivery_attempts,last_delivery_error,delivered_at,created_at
FROM vault_outbound_messages;
DROP TABLE outbound_messages;
DROP TABLE verification_outbound_messages;
DROP TABLE vault_outbound_messages;
CREATE INDEX outbound_delivery_queue ON outbound_deliveries(delivery_status,created_at);
CREATE INDEX outbound_delivery_tenant ON outbound_deliveries(tenant_id,purpose,created_at);
