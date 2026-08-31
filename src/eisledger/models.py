from __future__ import annotations

from pydantic import BaseModel, Field


class ClientCreate(BaseModel):
    email: str
    legal_name: str | None = None
    subject: str = "Accounting service enquiry"
    message: str = ""


class MockAttachment(BaseModel):
    filename: str
    content_base64: str
    content_type: str = "application/octet-stream"


class MockMail(BaseModel):
    message_id: str
    from_email: str = Field(alias="from")
    subject: str
    text: str = ""
    attachments: list[MockAttachment] = Field(default_factory=list)


class TenantView(BaseModel):
    id: str
    email: str
    legal_name: str | None
    odoo_database: str
    workspace: str
    status: str
    created_at: str


class JobView(BaseModel):
    id: str
    tenant_id: str
    message_id: int
    status: str
    result: dict | None = None
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None

