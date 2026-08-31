from __future__ import annotations

import threading
import uuid
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, FastAPI, HTTPException

from .config import Settings
from .models import ClientCreate, MockMail
from .service import EisledgerService

settings = Settings.from_env()
service = EisledgerService(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    for job_id in service.store.recoverable_jobs():
        threading.Thread(target=service.process_job, args=(job_id,), daemon=True).start()
    yield


app = FastAPI(title="Eisledger Orchestrator", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    codex_authenticated = (settings.codex_home / "auth.json").is_file()
    return {
        "status": "ok",
        "agent_runtime": settings.agent_runtime,
        "agent_engine": settings.agent_engine,
        "codex_profile": "authenticated" if codex_authenticated else "login_required",
        "odoo_provisioner": settings.odoo_provisioner,
    }


@app.post("/v1/clients", status_code=202)
def create_client(payload: ClientCreate, background: BackgroundTasks) -> dict:
    try:
        tenant, created = service.create_client(payload.email, payload.legal_name)
        message_id = f"<landing-{uuid.uuid4().hex}@eisledger.invalid>"
        job, _ = service.receive_mail(
            MockMail.model_validate(
                {
                    "message_id": message_id,
                    "from": tenant["email"],
                    "subject": payload.subject,
                    "text": payload.message,
                }
            )
        )
        background.add_task(service.process_job, job["id"])
        return {"tenant": tenant, "created": created, "job": job}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/v1/clients")
def list_clients() -> list[dict]:
    return service.store.list_tenants()


@app.get("/v1/clients/{tenant_id}")
def get_client(tenant_id: str) -> dict:
    tenant = service.store.get_tenant(tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant


@app.get("/v1/clients/{tenant_id}/outbox")
def outbox(tenant_id: str) -> list[dict]:
    if not service.store.get_tenant(tenant_id):
        raise HTTPException(status_code=404, detail="Tenant not found")
    return service.store.list_outbound(tenant_id)


@app.post("/v1/mock-mail/inbound", status_code=202)
def mock_inbound(payload: MockMail, background: BackgroundTasks) -> dict:
    try:
        job, created = service.receive_mail(payload)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if created:
        background.add_task(service.process_job, job["id"])
    return {"created": created, "job": job}


@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = service.store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
