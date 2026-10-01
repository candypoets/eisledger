"""Single shared reference endpoint; never mounted on per-environment orchestrators."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException

from .ecdf_allocator import EcdfReferenceAllocator
from .ecdf_allocator_api import allocator_router


def create_app(database: Path | None = None) -> FastAPI:
    if database is None:
        configured = os.environ.get('EISLEDGER_ECDF_ALLOCATOR_DATABASE')
        if not configured:
            raise RuntimeError('EISLEDGER_ECDF_ALLOCATOR_DATABASE must name the shared allocator store')
        database = Path(configured)
    allocator = EcdfReferenceAllocator(database)
    app = FastAPI(title='Eisledger shared eCDF reference allocator', version='1.0.0')
    app.include_router(allocator_router(allocator))

    @app.get('/health')
    def health():
        try:
            with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as db:
                db.execute('SELECT 1 FROM ecdf_allocator_tenants LIMIT 1').fetchone()
        except sqlite3.Error:
            raise HTTPException(503, 'Allocator storage unavailable') from None
        return {'status': 'ok'}

    return app
