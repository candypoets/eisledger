"""Active failures exclude import errors superseded by verified repaired intake."""
import json


def active_failed_ids(db):
    rows = db.execute('SELECT id, kind, bucket, case_id, content FROM domain_events ORDER BY rowid').fetchall()
    repaired = {}
    for event_id, kind, bucket, case_id, content in rows:
        if kind == 'email.evidence_import':
            repaired[case_id] = (event_id, bucket, json.loads(content))
    return {event_id for event_id, kind, bucket, case_id, content in rows
            if bucket == 'failed' and not (
                kind == 'email.evidence_import' and case_id is not None
                and repaired[case_id][0] != event_id
                and repaired[case_id][1] == 'finalized'
                and repaired[case_id][2].get('error', 'unknown') is None)}
