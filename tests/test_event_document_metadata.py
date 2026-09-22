import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from eisledger.vault import VaultProjectionBuilder


def fixture(tmp_path):
    workspace = tmp_path / 'tenants/t1/workspace'
    relative = 'archive/needs_review/undated/source.pdf'
    source = workspace / relative
    source.parent.mkdir(parents=True)
    source.write_bytes(b'%PDF-1.4\n% immutable synthetic source\n')
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    database = workspace / 'internal/workflows/registry.sqlite'
    database.parent.mkdir(parents=True)
    db = sqlite3.connect(database)
    db.executescript('CREATE TABLE metadata(key TEXT, value TEXT); CREATE TABLE domain_events(id TEXT PRIMARY KEY, kind TEXT, bucket TEXT, parent_id TEXT, content TEXT);')
    db.execute('INSERT INTO metadata VALUES (?,?)', ('identity', json.dumps({'tenantId': 't1', 'ledgerId': 'test', 'companyId': 1})))
    def publish(key, category, bucket='finalized', year=None):
        classification = {'sourceHash': sha, 'category': category, 'fiscalYear': year}
        parent = {'documentId': 'source', 'classification': classification}
        archive = {'documentId': 'source', 'path': relative, 'sha256': sha, 'category': category}
        db.execute('INSERT INTO domain_events VALUES (?,?,?,?,?)', (key, 'document.classified', 'finalized', None, json.dumps(parent)))
        db.execute('INSERT INTO domain_events VALUES (?,?,?,?,?)', (key+'-archive', 'document.archived', bucket, key, json.dumps(archive)))
        db.commit()
    builder = object.__new__(VaultProjectionBuilder)
    builder.settings = SimpleNamespace(data_root=tmp_path)
    return builder, db, source, publish


def test_current_event_classification_updates_vault_without_copy_or_envelope_edit(tmp_path):
    builder, db, source, publish = fixture(tmp_path)
    try:
        publish('old', 'needs_review')
        before, _ = builder._documents({'id': 't1'})
        old = db.execute('SELECT content FROM domain_events ORDER BY rowid').fetchall()
        original = source.read_bytes()
        publish('new', 'purchase_invoices', year='2025')
        documents, downloads = builder._documents({'id': 't1'})
        assert len(documents) == 1
        assert documents[0]['handle'] == before[0]['handle']
        assert documents[0]['category'] == 'purchase_invoices'
        assert documents[0]['year'] == 2025
        assert downloads[documents[0]['handle']]['path'] == 'archive/needs_review/undated/source.pdf'
        assert source.read_bytes() == original
        assert db.execute('SELECT content FROM domain_events ORDER BY rowid LIMIT 2').fetchall() == old
        publish('not-published', 'sales_invoices', bucket='failed', year='2026')
        assert builder._documents({'id': 't1'})[0][0]['category'] == 'purchase_invoices'
    finally:
        db.close()


def test_vault_checks_event_tenant_and_immutable_archive_bytes(tmp_path):
    builder, db, source, publish = fixture(tmp_path)
    try:
        publish('old', 'needs_review')
        source.write_bytes(b'%PDF-1.4\n% changed bytes\n')
        with pytest.raises(ValueError, match='checksum'):
            builder._documents({'id': 't1'})
        db.execute('UPDATE metadata SET value=?', (json.dumps({'tenantId': 'other'}),))
        db.commit()
        with pytest.raises(ValueError, match='tenant identity'):
            builder._documents({'id': 't1'})
    finally:
        db.close()


def test_finalized_period_outcome_updates_facets_without_moving_original(tmp_path):
    builder, db, source, publish = fixture(tmp_path)
    try:
        publish('classification', 'purchase_invoices')
        before, _ = builder._documents({'id': 't1'})
        original = source.read_bytes()
        parent = {'documentId': 'source'}
        outcome = {'documentId': 'source', 'sourceHash': hashlib.sha256(original).hexdigest(),
                   'classificationEventId': 'classification', 'applicability': 'dated',
                   'fiscalYear': '2025', 'period': '2025-03'}
        db.execute('INSERT INTO domain_events VALUES (?,?,?,?,?)', ('period', 'document.period_required', 'finalized', None, json.dumps(parent)))
        db.execute('INSERT INTO domain_events VALUES (?,?,?,?,?)', ('dated', 'document.period_resolved', 'finalized', 'period', json.dumps(outcome)))
        db.commit()
        documents, downloads = builder._documents({'id': 't1'})
        assert documents[0]['year'] == 2025
        assert documents[0]['handle'] == before[0]['handle']
        assert downloads[documents[0]['handle']]['path'] == 'archive/needs_review/undated/source.pdf'
        assert source.read_bytes() == original
        # A new classification/extraction must not inherit stale period evidence.
        publish('new-classification', 'sales_invoices')
        assert builder._documents({'id': 't1'})[0][0].get('year') is None
    finally:
        db.close()
