"""Active failures exclude import errors superseded by verified repaired intake."""
import json


def active_failed_ids(db):
    rows = db.execute('SELECT id, kind, bucket, case_id, parent_id, content FROM domain_events ORDER BY rowid').fetchall()
    repaired = {}
    classifications = {}
    for event_id, kind, bucket, case_id, parent_id, content in rows:
        if kind == 'email.evidence_import':
            repaired[case_id] = (event_id, bucket, json.loads(content))
        if kind == 'document.classified' and bucket == 'finalized':
            classification = json.loads(content).get('classification') or {}
            classifications[case_id] = (event_id, classification.get('reason'))
    return {event_id for event_id, kind, bucket, case_id, parent_id, content in rows
            if bucket == 'failed' and not (
                kind == 'email.evidence_import' and case_id is not None
                and repaired[case_id][0] != event_id
                and repaired[case_id][1] == 'finalized'
                and repaired[case_id][2].get('error', 'unknown') is None)
            and not (kind == 'document.review_required' and case_id in classifications
                     and classifications[case_id][0] != parent_id
                     and classifications[case_id][1] is None)
            and not (kind == 'document.classified' and case_id in classifications
                     and classifications[case_id][0] != event_id
                     and classifications[case_id][1] is None)}
