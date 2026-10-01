"""Read-only public reference API, deliberately separate from tenant orchestration."""
import os
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response

from .company_research import CompanyResearch


def create_app(database: Path) -> FastAPI:
    app = FastAPI(title='Eisledger public company research', version='1.0.0')
    research = CompanyResearch(database)

    @app.exception_handler(FileNotFoundError)
    async def unavailable(request: Request, exc: FileNotFoundError):
        return JSONResponse(status_code=503, content={'detail': 'STATEC index unavailable; continue unaffected work.'})

    @app.exception_handler(KeyError)
    async def missing(request: Request, exc: KeyError):
        return JSONResponse(status_code=404, content={'detail': 'No published record found in this dataset.'})

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse(status_code=422, content={'detail': str(exc)})

    @app.get('/health')
    @app.get('/v1/company-research/status')
    def status():
        return research.status()

    @app.get('/v1/company-research/search')
    def search(name: str | None = Query(None, max_length=200),
               rcs: str | None = Query(None, max_length=30),
               limit: int = Query(10, ge=1, le=50), offset: int = Query(0, ge=0, le=10000)):
        if bool(name) == bool(rcs):
            raise ValueError('Supply exactly one of name or rcs')
        return research.search(name, rcs, limit, offset)

    @app.get('/v1/company-research/companies/{rcs}')
    def profile(rcs: str):
        return research.profile(rcs)

    @app.get('/v1/company-research/companies/{rcs}/filings')
    def filings(rcs: str, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=10000)):
        return research.filings(rcs, limit, offset)

    @app.get('/v1/company-research/filings/{filing_id}')
    def filing(filing_id: str):
        return research.filing(filing_id)

    @app.get('/v1/company-research/filings/{filing_id}/xml')
    def xml(filing_id: str):
        return Response(research.filing(filing_id, raw=True), media_type='application/xml')

    return app


app = create_app(Path(os.getenv('EISLEDGER_COMPANY_RESEARCH_DATABASE', '/reference/statec.sqlite3')))
