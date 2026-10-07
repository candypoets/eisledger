-- Established correspondence locale from the last accepted reply.
ALTER TABLE tenants ADD COLUMN reply_language TEXT CHECK (reply_language IN ('en','fr','de','lb'));
-- Explicit operator retry lineage and recovery closure; failures are never replayed automatically.
ALTER TABLE jobs ADD COLUMN retry_of TEXT REFERENCES jobs(id);
ALTER TABLE jobs ADD COLUMN recovery_resolved_by TEXT REFERENCES jobs(id);
