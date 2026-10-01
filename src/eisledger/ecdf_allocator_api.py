"""Authenticated reference-only API; no tenant list/read or accounting operations."""
import sqlite3
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .ecdf_allocator import AllocationConflict, AllocationUnavailable


class ReservationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    prefix: str = Field(pattern=r'^[A-Z0-9]{6}$')
    request_key: str = Field(pattern=r'^[a-f0-9]{64}$')


def allocator_router(allocator):
    router = APIRouter()

    @router.post('/internal/ecdf/references')
    def reserve(body: ReservationRequest, authorization: str = Header(default='')):
        if not authorization.startswith('Bearer ') or len(authorization) > 512:
            raise HTTPException(401, 'Allocator authentication required')
        try:
            tenant_id = allocator.authenticate(authorization[7:])
            if not tenant_id:
                raise HTTPException(401, 'Allocator authentication required')
            reference = allocator.reserve(tenant_id, body.prefix, body.request_key)
            return {'reference': reference, 'request_key': body.request_key}
        except AllocationConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except (AllocationUnavailable, sqlite3.Error):
            raise HTTPException(503, 'Reference allocation unavailable; retry the same request key') from None
    return router
