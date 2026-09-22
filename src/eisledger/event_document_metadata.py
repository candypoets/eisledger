"""Read current archive metadata from immutable finalized event publications."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3


def archive_classifications(workspace: Path, tenant_id: str) -> dict[str, dict]:
    database = workspace / 'internal/workflows/registry.sqlite'
    if not database.exists():
        return {}
    if any(part.is_symlink() for part in (database, database.parent, database.parent.parent)):
        raise ValueError('Unsafe event registry path')
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'metadata', 'domain_events'} <= tables:
            return {}  # Pre-event workspaces retain their canonical path metadata.
        identity = db.execute("SELECT value FROM metadata WHERE key='identity'").fetchone()
        if not identity or json.loads(identity[0]).get('tenantId') != tenant_id:
            raise ValueError('Archive event tenant identity mismatch')
        rows = db.execute("""SELECT e.content, p.content, p.id
            FROM domain_events e JOIN domain_events p ON p.id=e.parent_id
            WHERE e.kind='document.archived' AND e.bucket='finalized'
              AND p.kind='document.classified' ORDER BY e.rowid""")
        latest = {}
        for raw, parent_raw, classification_id in rows:
            archive, parent = json.loads(raw), json.loads(parent_raw)
            classification = parent.get('classification') or {}
            document_id, path = archive.get('documentId'), archive.get('path')
            category, sha256 = archive.get('category'), archive.get('sha256')
            if (not isinstance(document_id, str) or parent.get('documentId') != document_id
                    or not isinstance(path, str) or not path.startswith('archive/')
                    or '..' in Path(path).parts or not isinstance(category, str)
                    or not re.fullmatch(r'[a-z][a-z_]*', category)
                    or classification.get('category') != category
                    or not isinstance(sha256, str) or not re.fullmatch(r'[a-f0-9]{64}', sha256)
                    or classification.get('sourceHash') != sha256):
                continue
            latest[document_id] = {'path': path, 'sha256': sha256, 'category': category, 'classificationEventId': classification_id,
                'fiscalYear': classification.get('fiscalYear'), 'period': classification.get('period')}
        periods = db.execute("""SELECT e.content, p.content FROM domain_events e
            JOIN domain_events p ON p.id=e.parent_id
            WHERE e.kind='document.period_resolved' AND e.bucket='finalized'
              AND p.kind='document.period_required' AND p.bucket='finalized'
            ORDER BY e.rowid""")
        for raw, parent_raw in periods:
            resolved, parent = json.loads(raw), json.loads(parent_raw)
            document_id = resolved.get('documentId')
            current = latest.get(document_id)
            if (current is None or parent.get('documentId') != document_id
                    or resolved.get('sourceHash') != current['sha256']
                    or resolved.get('classificationEventId') != current['classificationEventId']
                    or resolved.get('applicability') != 'dated'):
                continue
            current['fiscalYear'] = resolved.get('fiscalYear')
            current['period'] = resolved.get('period')
        return {value['path']: value for value in latest.values()}
