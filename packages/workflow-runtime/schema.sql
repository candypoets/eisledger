CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS definitions (
 name TEXT NOT NULL, version TEXT NOT NULL, manifest TEXT NOT NULL, PRIMARY KEY(name,version)
);
CREATE TABLE IF NOT EXISTS cases (
 id TEXT PRIMARY KEY, workflow TEXT NOT NULL, version TEXT NOT NULL, data TEXT NOT NULL,
 revision INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS executions (
 id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id), actor TEXT NOT NULL,
 mode TEXT NOT NULL, from_node TEXT, version TEXT NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL, parent_id TEXT REFERENCES executions(id)
);
CREATE TABLE IF NOT EXISTS nodes (
 case_id TEXT NOT NULL REFERENCES cases(id), id TEXT NOT NULL, branch TEXT NOT NULL,
 status TEXT NOT NULL, reason TEXT, latest_attempt TEXT, output TEXT,
 revision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(case_id,id)
);
CREATE INDEX IF NOT EXISTS nodes_query ON nodes(branch,status,reason);
CREATE TABLE IF NOT EXISTS attempts (
 id TEXT PRIMARY KEY, execution_id TEXT NOT NULL REFERENCES executions(id),
 case_id TEXT NOT NULL REFERENCES cases(id), node_id TEXT NOT NULL,
 dependencies TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
 sequence INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL REFERENCES cases(id),
 execution_id TEXT REFERENCES executions(id), attempt_id TEXT REFERENCES attempts(id),
 type TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_case ON events(case_id,sequence);
CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS extractions (
 id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
 source_hash TEXT NOT NULL, text_hash TEXT NOT NULL, text TEXT NOT NULL,
 provenance TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_evidence (
 case_id TEXT NOT NULL REFERENCES cases(id), document_id TEXT NOT NULL REFERENCES documents(id),
 role TEXT NOT NULL, extraction_id TEXT NOT NULL REFERENCES extractions(id),
 PRIMARY KEY(case_id,document_id,role)
);
CREATE TABLE IF NOT EXISTS case_links (
 source_case TEXT NOT NULL REFERENCES cases(id), target_case TEXT NOT NULL REFERENCES cases(id),
 relation TEXT NOT NULL, PRIMARY KEY(source_case,target_case,relation)
);
CREATE TABLE IF NOT EXISTS consumed_facts (
 consumer_case TEXT NOT NULL REFERENCES cases(id), consumer_node TEXT NOT NULL,
 producer_case TEXT NOT NULL REFERENCES cases(id), producer_node TEXT NOT NULL,
 producer_revision INTEGER NOT NULL, attempt_id TEXT NOT NULL REFERENCES attempts(id),
 PRIMARY KEY(consumer_case,consumer_node,producer_case,producer_node)
);
CREATE TABLE IF NOT EXISTS effects (
 id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id), logical_key TEXT NOT NULL,
 plan TEXT NOT NULL, plan_hash TEXT NOT NULL, status TEXT NOT NULL,
 value TEXT, records TEXT, created_at TEXT NOT NULL, owner_node TEXT NOT NULL,
 UNIQUE(case_id,logical_key)
);
CREATE INDEX IF NOT EXISTS effects_case ON effects(case_id,status);

-- Event-based execution (schema version 2). The domain event envelope is
-- {id, timestamp, content, kind, dependencies}; everything else on
-- domain_events is execution bookkeeping (bucket, attempts, reasons,
-- parent/root correlation, dossier link, revisions, claim marker).
CREATE TABLE IF NOT EXISTS domain_events (
 id TEXT PRIMARY KEY,
 kind TEXT NOT NULL,
 timestamp TEXT NOT NULL,
 content TEXT NOT NULL,
 dependencies TEXT NOT NULL,
 tags TEXT NOT NULL DEFAULT '{}',
 bucket TEXT NOT NULL,
 reason TEXT,
 result TEXT,
 detail TEXT,
 parent_id TEXT REFERENCES domain_events(id),
 root_id TEXT NOT NULL,
 case_id TEXT REFERENCES cases(id),
 revision INTEGER NOT NULL DEFAULT 0,
 wake_seq INTEGER NOT NULL DEFAULT 0,
 claim TEXT,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS domain_events_bucket ON domain_events(bucket,created_at,id);
CREATE INDEX IF NOT EXISTS domain_events_kind ON domain_events(kind,bucket);
CREATE INDEX IF NOT EXISTS domain_events_root ON domain_events(root_id);
-- This projection cannot acquire meaning independent of the immutable envelope.
CREATE VIEW IF NOT EXISTS event_dependencies AS
 SELECT domain_events.id AS event_id, dependency.value AS kind
 FROM domain_events, json_each(domain_events.dependencies) AS dependency;
CREATE TABLE IF NOT EXISTS event_attempts (
 id TEXT PRIMARY KEY,
 event_id TEXT NOT NULL REFERENCES domain_events(id),
 actor TEXT NOT NULL,
 outcome TEXT,
 reason TEXT,
 result TEXT,
 emitted TEXT NOT NULL DEFAULT '[]',
 detail TEXT,
 handler_version TEXT,
 started_at TEXT NOT NULL,
 finished_at TEXT
);
CREATE INDEX IF NOT EXISTS event_attempts_event ON event_attempts(event_id,started_at);
-- One row per newly recorded kind occurrence. Only inserts (never re-parks)
-- create signals, and parked subscribers wake in the same transaction.
CREATE TABLE IF NOT EXISTS event_signals (
 sequence INTEGER PRIMARY KEY AUTOINCREMENT,
 kind TEXT NOT NULL,
 event_id TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_signals_kind ON event_signals(kind);

-- Audit facts are immutable. Status tables above are query projections.
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
CREATE TRIGGER IF NOT EXISTS attempts_no_update BEFORE UPDATE ON attempts BEGIN SELECT RAISE(ABORT,'immutable attempt'); END;
CREATE TRIGGER IF NOT EXISTS attempts_no_delete BEFORE DELETE ON attempts BEGIN SELECT RAISE(ABORT,'immutable attempt'); END;
CREATE TRIGGER IF NOT EXISTS extractions_no_update BEFORE UPDATE ON extractions BEGIN SELECT RAISE(ABORT,'immutable extraction'); END;
CREATE TRIGGER IF NOT EXISTS extractions_no_delete BEFORE DELETE ON extractions BEGIN SELECT RAISE(ABORT,'immutable extraction'); END;
CREATE TRIGGER IF NOT EXISTS effects_plan_immutable BEFORE UPDATE OF plan,plan_hash,logical_key,case_id,owner_node ON effects BEGIN SELECT RAISE(ABORT,'immutable effect plan'); END;
CREATE TRIGGER IF NOT EXISTS effects_no_delete BEFORE DELETE ON effects BEGIN SELECT RAISE(ABORT,'immutable effect identity'); END;

-- Scheduling updates may never rewrite a published domain envelope.
DROP TRIGGER IF EXISTS domain_events_envelope_immutable;
CREATE TRIGGER domain_events_envelope_immutable
BEFORE UPDATE OF id,kind,timestamp,content,dependencies,tags ON domain_events
WHEN NEW.id IS NOT OLD.id OR NEW.kind IS NOT OLD.kind OR NEW.timestamp IS NOT OLD.timestamp
 OR NEW.content IS NOT OLD.content OR NEW.dependencies IS NOT OLD.dependencies OR NEW.tags IS NOT OLD.tags
BEGIN SELECT RAISE(ABORT,'immutable domain event envelope'); END;
CREATE TRIGGER IF NOT EXISTS domain_events_no_delete BEFORE DELETE ON domain_events
BEGIN SELECT RAISE(ABORT,'immutable domain event'); END;
