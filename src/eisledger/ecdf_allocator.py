"""Durable transport-reference reservations; contains no accounting payloads."""
from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class AllocationUnavailable(RuntimeError):
    pass


class AllocationConflict(ValueError):
    pass


class EcdfReferenceAllocator:
    def __init__(self, path: Path, *, clock=time.time, monotonic=time.monotonic,
                 sleep=time.sleep, max_wait=2.0):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock, self.monotonic, self.sleep, self.max_wait = clock, monotonic, sleep, max_wait
        with closing(self._connect()) as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS ecdf_allocator_tenants (
                    tenant_id TEXT PRIMARY KEY, token_sha256 TEXT NOT NULL UNIQUE);
                CREATE TABLE IF NOT EXISTS ecdf_reference_reservations (
                    tenant_id TEXT NOT NULL, request_key TEXT NOT NULL,
                    prefix TEXT NOT NULL, second INTEGER NOT NULL, sequence INTEGER NOT NULL,
                    reference TEXT NOT NULL UNIQUE,
                    PRIMARY KEY(tenant_id, request_key),
                    UNIQUE(prefix, second, sequence),
                    CHECK(sequence BETWEEN 1 AND 99));
                CREATE INDEX IF NOT EXISTS ecdf_prefix_highwater
                    ON ecdf_reference_reservations(prefix, second DESC, sequence DESC);
            ''')

    def _connect(self):
        return sqlite3.connect(self.path, timeout=0.1, isolation_level=None)

    def register_tenant(self, tenant_id: str, token: str):
        """Provisioner-only: install/rotate a tenant-scoped allocation credential."""
        if not re.fullmatch(r'tnt_[a-f0-9]{20}', tenant_id) or len(token) < 32:
            raise ValueError('Invalid tenant allocator credential')
        digest = hashlib.sha256(token.encode()).hexdigest()
        with closing(self._connect()) as db:
            db.execute('INSERT INTO ecdf_allocator_tenants VALUES (?,?) '
                       'ON CONFLICT(tenant_id) DO UPDATE SET token_sha256=excluded.token_sha256',
                       (tenant_id, digest))

    def authenticate(self, token: str):
        with closing(self._connect()) as db:
            row = db.execute('SELECT tenant_id FROM ecdf_allocator_tenants WHERE token_sha256=?',
                             (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        return row[0] if row else None

    def reserve(self, tenant_id: str, prefix: str, request_key: str):
        if not re.fullmatch(r'[A-Z0-9]{6}', prefix) or not re.fullmatch(r'[a-f0-9]{64}', request_key):
            raise ValueError('Expected a six-character prefix and SHA-256 request key')
        deadline = self.monotonic() + self.max_wait
        while True:
            try:
                with closing(self._connect()) as db:
                    db.execute('BEGIN IMMEDIATE')
                    if not db.execute('SELECT 1 FROM ecdf_allocator_tenants WHERE tenant_id=?', (tenant_id,)).fetchone():
                        raise ValueError('Unknown allocator tenant')
                    prior = db.execute('SELECT prefix,reference FROM ecdf_reference_reservations '
                                       'WHERE tenant_id=? AND request_key=?', (tenant_id, request_key)).fetchone()
                    if prior:
                        if prior[0] != prefix:
                            raise AllocationConflict('Request key already reserved for another prefix')
                        db.commit()
                        return prior[1]
                    now = int(self.clock())
                    latest = db.execute('SELECT second,sequence FROM ecdf_reference_reservations '
                                        'WHERE prefix=? ORDER BY second DESC,sequence DESC LIMIT 1', (prefix,)).fetchone()
                    sequence = latest[1] + 1 if latest and latest[0] == now else 1
                    # Never invent a future timestamp to absorb exhaustion/clock rollback.
                    if latest and (now < latest[0] or (now == latest[0] and sequence > 99)):
                        db.rollback()
                    else:
                        stamp = datetime.fromtimestamp(now, timezone.utc).strftime('%Y%m%dT%H%M%S')
                        reference = f'{prefix}X{stamp}{sequence:02d}'
                        db.execute('INSERT INTO ecdf_reference_reservations VALUES (?,?,?,?,?,?)',
                                   (tenant_id, request_key, prefix, now, sequence, reference))
                        db.commit()
                        return reference
            except sqlite3.OperationalError as exc:
                if 'locked' not in str(exc).lower():
                    raise AllocationUnavailable('Reference reservation storage unavailable') from exc
            remaining = deadline - self.monotonic()
            if remaining <= 0:
                raise AllocationUnavailable('Reference reservation wait exhausted; retry the same request key')
            self.sleep(min(0.05, remaining))
