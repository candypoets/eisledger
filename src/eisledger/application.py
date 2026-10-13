from __future__ import annotations

import threading
import uuid
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException

from .config import Settings
from .mail import MailboxAdapter, MailWorker, build_mailbox
from .models import ClientCreate, MockMail
from .service import EisledgerService
from .review_control import ReviewControlServer
from .vault_control import VaultControlServer


def create_app(
    configured_settings: Settings,
    configured_service: EisledgerService,
    mailbox_adapter: MailboxAdapter | None = None,
) -> FastAPI:
    configured_settings.validate_mail()
    adapter = mailbox_adapter
    if adapter is None:
        adapter = build_mailbox(configured_settings)
    worker = (
        MailWorker(
            configured_service,
            adapter,
            configured_settings.mail_poll_interval_seconds,
        )
        if adapter is not None
        else None
    )
    configured_service.vault.delivery_notifier = worker.wake if worker else None
    configured_service.review.delivery_notifier = worker.wake if worker else None
    review_control = (
        ReviewControlServer(
            configured_settings.resolved_review_control_socket,
            configured_service.review,
        )
        if configured_settings.review_enabled
        else None
    )
    recovery_threads: list[threading.Thread] = []
    vault_control = (
        VaultControlServer(
            configured_settings.resolved_vault_control_socket,
            configured_service.vault,
        )
        if configured_settings.vault_enabled
        else None
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        configured_service.recover_onboarding()
        for job_id in configured_service.store.recoverable_jobs():
            thread = threading.Thread(
                target=configured_service.process_job,
                args=(job_id,),
                name=f"recovered-job-{job_id}",
                daemon=True,
            )
            recovery_threads.append(thread)
            thread.start()
        if worker:
            worker.start()
        if vault_control:
            vault_control.start()
        if review_control:
            review_control.start()
        application.state.mail_worker = worker
        application.state.vault_control = vault_control
        application.state.review_control = review_control
        try:
            yield
        finally:
            if review_control:
                review_control.stop()
            if vault_control:
                vault_control.stop()
            if worker:
                worker.stop()
            for thread in recovery_threads:
                thread.join(timeout=35)

    application = FastAPI(
        title="Eisledger Orchestrator", version="0.1.0", lifespan=lifespan
    )

    @application.get("/health")
    def health() -> dict:
        codex_authenticated = (configured_settings.codex_home / "auth.json").is_file()
        mail_health = (
            worker.health()
            if worker
            else {
                "running": False,
                "last_poll_at": None,
                "last_success_at": None,
                "last_error": None,
            }
        )
        pending_recoveries = len(configured_service.store.pending_recoveries())
        return {
            "status": "degraded" if mail_health["last_error"] or pending_recoveries else "ok",
            "recoveries": {"pending": pending_recoveries},
            "agent_runtime": configured_settings.agent_runtime,
            "agent_engine": configured_settings.agent_engine,
            "codex_profile": (
                "authenticated" if codex_authenticated else "login_required"
            ),
            "odoo_provisioner": configured_settings.odoo_provisioner,
            "mail": {
                "mode": configured_settings.mail_mode,
                "authentication": {
                    "mode": configured_settings.mail_authentication_mode,
                    "required": configured_settings.mail_mode == "imap_smtp",
                    "trusted_boundary_configured": bool(
                        configured_settings.trusted_authserv_ids
                        and configured_settings.auth_results_receiver_guarantee
                    ),
                    "trusted_authserv_count": len(
                        configured_settings.trusted_authserv_ids
                    ),
                },
                **mail_health,
            },
            "vault": {"enabled": configured_settings.vault_enabled},
            "review": {"enabled": configured_settings.review_enabled},
        }

    @application.post("/v1/clients", status_code=202)
    def create_client(payload: ClientCreate, background: BackgroundTasks) -> dict:
        try:
            tenant, created = configured_service.create_client(
                payload.email, payload.legal_name
            )
            message_id = f"<landing-{uuid.uuid4().hex}@eisledger.invalid>"
            job, _ = configured_service.receive_mail(
                MockMail.model_validate(
                    {
                        "message_id": message_id,
                        "from": tenant["email"],
                        "subject": payload.subject,
                        "text": payload.message,
                    }
                )
            )
            background.add_task(configured_service.process_job, job["id"])
            return {"tenant": tenant, "created": created, "job": job}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/v1/clients")
    def list_clients() -> list[dict]:
        return configured_service.store.list_tenants()

    @application.get("/v1/clients/{tenant_id}")
    def get_client(tenant_id: str) -> dict:
        tenant = configured_service.store.get_tenant(tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")
        return tenant

    @application.get("/v1/clients/{tenant_id}/outbox")
    def outbox(tenant_id: str) -> list[dict]:
        if not configured_service.store.get_tenant(tenant_id):
            raise HTTPException(status_code=404, detail="Tenant not found")
        return configured_service.store.list_outbound(tenant_id)

    @application.post("/v1/mock-mail/inbound", status_code=202)
    def mock_inbound(payload: MockMail, background: BackgroundTasks) -> dict:
        try:
            job, created = configured_service.receive_mail(payload)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if job and job["status"] == "queued":
            background.add_task(configured_service.process_job, job["id"])
        return {"created": created, "job": job}

    @application.get("/v1/recoveries")
    def recoveries() -> list[dict]:
        return configured_service.store.pending_recoveries()

    @application.post("/v1/jobs/{job_id}/retry", status_code=202)
    def retry_job(job_id: str, background: BackgroundTasks) -> dict:
        try:
            job = configured_service.retry_failed_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        background.add_task(configured_service.process_job, job["id"])
        return {"job": job}

    @application.get("/v1/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        job = configured_service.store.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    return application
