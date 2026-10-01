"""Public STATEC evidence index. No tenant state or accounting calculations."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import unicodedata
import zipfile
import zlib
from contextlib import closing
from datetime import datetime, timezone

from lxml import etree

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
 id INTEGER PRIMARY KEY, archive TEXT NOT NULL, archive_sha256 TEXT NOT NULL,
 member TEXT NOT NULL, metadata TEXT NOT NULL, imported_at TEXT NOT NULL,
 UNIQUE(archive_sha256, member));
CREATE TABLE IF NOT EXISTS filings (
 id TEXT PRIMARY KEY, rcs TEXT NOT NULL, legal_name TEXT,
 period_start TEXT NOT NULL, period_end TEXT NOT NULL, deposited_at TEXT NOT NULL,
 form_type TEXT NOT NULL, document_id TEXT NOT NULL, payload TEXT NOT NULL, raw_xml BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS filings_company ON filings(rcs, period_end DESC, deposited_at DESC, id);
CREATE TABLE IF NOT EXISTS occurrences (
 filing_id TEXT NOT NULL REFERENCES filings(id), source_id INTEGER NOT NULL REFERENCES sources(id),
 published_at TEXT NOT NULL, PRIMARY KEY(filing_id, source_id, published_at));
CREATE TABLE IF NOT EXISTS names (rcs TEXT NOT NULL, name TEXT NOT NULL, normalized TEXT NOT NULL,
 UNIQUE(rcs, name));
CREATE INDEX IF NOT EXISTS names_rcs ON names(rcs);
CREATE INDEX IF NOT EXISTS names_normalized ON names(normalized);
CREATE VIRTUAL TABLE IF NOT EXISTS names_fts USING fts5(normalized, content='names', content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS names_insert AFTER INSERT ON names BEGIN
 INSERT INTO names_fts(rowid, normalized) VALUES (new.rowid, new.normalized); END;
"""


def normalize_name(value: str) -> str:
    value = unicodedata.normalize('NFKD', value).casefold()
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in value if not unicodedata.combining(c))))


def normalize_rcs(value: str) -> str:
    value = re.sub(r'\s+', '', value).upper()
    if not re.fullmatch(r'[A-Z]\d{1,12}', value):
        raise ValueError('RCS number must contain a letter followed by digits, e.g. B83197')
    return value


def _text(element, name: str):
    child = element.find(name)
    if child is None or child.get('{http://www.w3.org/2001/XMLSchema-instance}nil') in ('true', '1'):
        return None
    return child.text.strip() if child.text is not None else ''


def _fields(element):
    return [{**dict(field.attrib), 'label': _text(field, 'Label'),
             'value': _text(field, 'Data'), 'previous_value': _text(field, 'PreviousData'),
             'reference': _text(field, 'Reference'), 'children': _fields(field)}
            for field in element.findall('Field')]


def import_archive(archive: Path, database: Path) -> dict:
    """Build a complete snapshot alongside the live DB, then atomically publish it.

    One operator imports at a time (flock); readers retain the previous snapshot.
    Imports of the same archive are idempotent. Changed documents are preserved.
    """
    import fcntl
    database.parent.mkdir(parents=True, exist_ok=True)
    with database.with_suffix('.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with archive.open('rb') as stream:
            archive_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
        fd, temporary = tempfile.mkstemp(prefix=database.name + '.', suffix='.tmp', dir=database.parent)
        os.close(fd)
        staging = Path(temporary)
        try:
            if database.exists():
                shutil.copyfile(database, staging)
            with closing(sqlite3.connect(staging)) as db:
                db.executescript(SCHEMA)
                db.execute('PRAGMA foreign_keys=ON')
                with zipfile.ZipFile(archive) as bundle:
                    for member in bundle.namelist():
                        if not member.lower().endswith('.xml'):
                            continue
                        if db.execute('SELECT 1 FROM sources WHERE archive_sha256=? AND member=?',
                                      (archive_hash, member)).fetchone():
                            continue
                        metadata = {}
                        published = ''
                        source_id = db.execute(
                            'INSERT INTO sources(archive,archive_sha256,member,metadata,imported_at) VALUES(?,?,?,?,?)',
                            (archive.name, archive_hash, member, '{}', datetime.now(timezone.utc).isoformat())).lastrowid
                        count = 0
                        with bundle.open(member) as stream:
                            parser = etree.iterparse(stream, events=('start', 'end'), resolve_entities=False,
                                                     load_dtd=False, no_network=True)
                            for event, element in parser:
                                if event == 'start':
                                    if element.tag == 'Declarations':
                                        published = element.get('STATECPublicationDate', '')
                                    continue
                                if element.tag == 'Metadata':
                                    metadata = {child.tag: child.text for child in element}
                                elif element.tag == 'Declarer':
                                    if element.getroottree().docinfo.doctype:
                                        raise ValueError('DTD declarations are not supported')
                                    rcs = normalize_rcs(_text(element, 'RcsNumber') or '')
                                    name = _text(element, 'LegalUnitName')
                                    name = name or None
                                    db.execute('INSERT OR IGNORE INTO names VALUES(?,?,?)', (rcs, name or '', normalize_name(name or '')))
                                    for declaration in element.findall('Declaration'):
                                        payload = {'rcs_number': rcs, 'legal_name': name,
                                                   'attributes': dict(declaration.attrib),
                                                   'issues': ['missing_legal_name'] if name is None else [],
                                                   **{key: _text(declaration, tag) for key, tag in (
                                                       ('period_start', 'StartDate'), ('period_end', 'EndDate'),
                                                       ('year_reference', 'YearRef'), ('deposited_at', 'RCSDepositDate'),
                                                       ('document_id', 'ID_Doc'), ('currency', 'Currency'))},
                                                   'fields': _fields(declaration.find('FormData')) if declaration.find('FormData') is not None else []}
                                        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
                                        filing_id = hashlib.sha256(encoded.encode()).hexdigest()
                                        for required in ('period_start', 'period_end', 'deposited_at', 'document_id'):
                                            if not payload[required]:
                                                raise ValueError(f'Missing {required} in {member}, {rcs}')
                                        db.execute('INSERT OR IGNORE INTO filings VALUES(?,?,?,?,?,?,?,?,?,?)',
                                                   (filing_id, rcs, name, payload['period_start'], payload['period_end'],
                                                    payload['deposited_at'], declaration.get('type', ''),
                                                    payload['document_id'], encoded,
                                                    zlib.compress(etree.tostring(declaration, encoding='utf-8'))))
                                        db.execute('INSERT OR IGNORE INTO occurrences VALUES(?,?,?)', (filing_id, source_id, published))
                                        count += 1
                                    element.clear()
                                    while element.getprevious() is not None:
                                        del element.getparent()[0]
                                elif element.tag == 'Declarations':
                                    element.clear()
                                    while element.getprevious() is not None:
                                        del element.getparent()[0]
                            if parser.root is None or parser.root.tag != 'STATECCDBDeclarations':
                                raise ValueError(f'Unexpected XML root in {member}')
                        db.execute('UPDATE sources SET metadata=? WHERE id=?', (json.dumps(metadata), source_id))
                        db.commit()
                        print(json.dumps({'member': member, 'declarations': count}), flush=True)
                db.execute('ANALYZE')
                db.commit()
                counts = {key: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
                          for key, table in [('filings', 'filings'), ('source_files', 'sources')]}
                counts['companies'] = db.execute('SELECT count(DISTINCT rcs) FROM names').fetchone()[0]
            staging.chmod(0o644)
            with staging.open('rb') as stream:
                os.fsync(stream.fileno())
            os.replace(staging, database)
            return counts
        finally:
            staging.unlink(missing_ok=True)


class CompanyResearch:
    def __init__(self, database: Path):
        self.database = database

    def connect(self):
        if not self.database.is_file():
            raise FileNotFoundError('STATEC index has not been imported')
        db = sqlite3.connect(self.database.resolve().as_uri() + '?mode=ro', uri=True)
        db.row_factory = sqlite3.Row
        return db

    def search(self, name: str | None, rcs: str | None, limit: int, offset: int):
        with closing(self.connect()) as db:
            if rcs:
                rows = db.execute('SELECT DISTINCT rcs FROM names WHERE rcs=? LIMIT ? OFFSET ?',
                                  (normalize_rcs(rcs), limit + 1, offset)).fetchall()
            else:
                normalized = normalize_name(name or '')
                if not normalized:
                    raise ValueError('Supply a company name or RCS number')
                query = ' AND '.join('"' + word + '"*' for word in normalized.split())
                rows = db.execute('''SELECT n.rcs FROM names_fts JOIN names n ON n.rowid=names_fts.rowid
                    WHERE names_fts MATCH ? GROUP BY n.rcs
                    ORDER BY min(CASE WHEN n.normalized=? THEN 0 ELSE 1 END), n.rcs LIMIT ? OFFSET ?''',
                                  (query, normalized, limit + 1, offset)).fetchall()
            results = []
            for row in rows[:limit]:
                latest = db.execute('SELECT legal_name,period_end FROM filings WHERE rcs=? ORDER BY legal_name IS NULL,deposited_at DESC,id LIMIT 1', (row['rcs'],)).fetchone()
                results.append({'rcs_number': row['rcs'], 'legal_name': latest['legal_name'],
                                'published_names': [r[0] for r in db.execute("SELECT name FROM names WHERE rcs=? AND name<>'' ORDER BY name", (row['rcs'],))],
                                'profile_url': f"/v1/company-research/companies/{row['rcs']}"})
            return {'results': results, 'next_offset': offset + limit if len(rows) > limit else None,
                    'matching': 'Exact RCS or accent-insensitive name token prefixes. Candidates require identity verification.'}

    def _filing(self, db, row, fields=False):
        payload = json.loads(row['payload'])
        if not fields:
            payload.pop('fields')
        payload['filing_id'] = row['id']
        payload['sources'] = [dict(source) for source in db.execute('''SELECT s.archive,s.archive_sha256,s.member,
            s.metadata,s.imported_at,o.published_at FROM occurrences o JOIN sources s ON s.id=o.source_id
            WHERE o.filing_id=? ORDER BY o.published_at,s.member''', (row['id'],))]
        for source in payload['sources']:
            source['metadata'] = json.loads(source['metadata'])
        payload['detail_url'] = f"/v1/company-research/filings/{row['id']}"
        payload['xml_url'] = payload['detail_url'] + '/xml'
        return payload

    def filings(self, rcs: str, limit: int, offset: int):
        rcs = normalize_rcs(rcs)
        with closing(self.connect()) as db:
            if not db.execute('SELECT 1 FROM names WHERE rcs=?', (rcs,)).fetchone():
                raise KeyError(rcs)
            rows = db.execute('SELECT * FROM filings WHERE rcs=? ORDER BY period_end DESC,deposited_at DESC,id LIMIT ? OFFSET ?',
                              (rcs, limit + 1, offset)).fetchall()
            return {'rcs_number': rcs, 'filings': [self._filing(db, row) for row in rows[:limit]],
                    'next_offset': offset + limit if len(rows) > limit else None}

    def profile(self, rcs: str):
        rcs = normalize_rcs(rcs)
        with closing(self.connect()) as db:
            latest = db.execute('SELECT * FROM filings WHERE rcs=? ORDER BY period_end DESC,deposited_at DESC,id LIMIT 1', (rcs,)).fetchone()
            if latest is None:
                raise KeyError(rcs)
            identity = db.execute('SELECT legal_name,id,deposited_at FROM filings WHERE rcs=? ORDER BY legal_name IS NULL,deposited_at DESC,id LIMIT 1', (rcs,)).fetchone()
            # Retain all versions; never silently choose between corrections/conflicts.
            rows = db.execute('SELECT * FROM filings WHERE rcs=? AND period_end=? ORDER BY deposited_at DESC,id LIMIT 11',
                              (rcs, latest['period_end'])).fetchall()
            return {'rcs_number': rcs, 'legal_name': identity['legal_name'],
                    'identity_filing_id': identity['id'],
                    'identity_deposited_at': identity['deposited_at'],
                    'published_names': [r[0] for r in db.execute("SELECT name FROM names WHERE rcs=? AND name<>'' ORDER BY name", (rcs,))],
                    'periods': [dict(r) for r in db.execute('SELECT DISTINCT period_start,period_end FROM filings WHERE rcs=? ORDER BY period_end DESC,period_start', (rcs,))],
                    'latest_period_filings': [self._filing(db, row, fields=True) for row in rows[:10]],
                    'latest_period_filings_truncated': len(rows) > 10,
                    'filings_url': f'/v1/company-research/companies/{rcs}/filings',
                    'limitations': ['Historical published accounts, not current company verification.',
                                    'Multiple filings may be amendments or different forms; compare source documents.',
                                    'Missing values are unknown; numeric strings and published zeros are preserved.',
                                    'No VAT number mapping. No accounting calculations or inferred facts.']}

    def filing(self, filing_id: str, raw=False):
        with closing(self.connect()) as db:
            row = db.execute('SELECT * FROM filings WHERE id=?', (filing_id,)).fetchone()
            if row is None:
                raise KeyError(filing_id)
            return zlib.decompress(row['raw_xml']) if raw else self._filing(db, row, fields=True)

    def status(self):
        with closing(self.connect()) as db:
            sources = [dict(row) for row in db.execute('SELECT archive,archive_sha256,member,metadata,imported_at FROM sources ORDER BY member')]
            for source in sources:
                source['metadata'] = json.loads(source['metadata'])
            return {'status': 'ok' if sources else 'empty', 'sources': sources}


def main():
    parser = argparse.ArgumentParser(description='Import public STATEC quarterly XML ZIPs into a company reference index')
    parser.add_argument('archive', type=Path)
    parser.add_argument('--database', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(import_archive(args.archive, args.database)))


if __name__ == '__main__':
    main()
