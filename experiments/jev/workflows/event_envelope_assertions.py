"""Compare durable immutable envelopes, independently of reporting projections."""
import json
import sqlite3
from pathlib import Path


def verify_immutable_envelopes(workspace, previous):
    path = Path(workspace).resolve() / 'internal/workflows/registry.sqlite'
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        current = {}
        for row in db.execute('SELECT id,timestamp,kind,content,dependencies,tags FROM domain_events'):
            envelope = dict(row)
            for field in ('content', 'dependencies', 'tags'):
                envelope[field] = json.loads(envelope[field])
            current[envelope['id']] = envelope
    for event_id, envelope in previous.items():
        if current.get(event_id) != envelope:
            raise AssertionError(f'Persisted event envelope changed across emails: {event_id}')
    return current
