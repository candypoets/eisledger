from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from pathlib import Path

from fastapi.testclient import TestClient

from eisledger.application import create_app
from eisledger.mail import MailWorker
from eisledger.service import EisledgerService
from eisledger.vault_control import VaultControlServer, dispatch
from eisledger.vault_gateway import VaultGatewaySettings, create_vault_app
from test_mail import FakeMailbox
from test_service import mail, settings


class LedgerSource:
    def read(self, tenant: dict) -> dict:
        return {
            "source": "fake",
            "accounts": [
                {"id": 7, "code": "401000", "name": "Suppliers", "account_type": "liability_payable"}
            ],
            "entries": [
                {
                    "date": "2026-08-31",
                    "move_name": "BILL/2026/0001",
                    "account_id": [7, "401000 Suppliers"],
                    "partner_id": [9, "Example supplier"],
                    "name": "Synthetic fixture",
                    "debit": 0,
                    "credit": 12.5,
                    "balance": -12.5,
                    "currency_id": [1, "EUR"],
                }
            ],
        }


class DirectControl:
    def __init__(self, service: EisledgerService):
        self.vault = service.vault

    def call(self, operation: str, **values: str) -> dict:
        return dispatch(self.vault, {"operation": operation, **values})


def configured_service(tmp_path: Path) -> EisledgerService:
    configured = replace(
        settings(tmp_path),
        mail_sender="books@example.com",
        vault_base_url="https://vault.example.com",
        vault_public_root=tmp_path / "vault-public",
        vault_control_socket=tmp_path / "vault-control" / "vault.sock",
    )
    service = EisledgerService(configured)
    service.vault.projections.source = LedgerSource()
    return service


def verified_tenant(service: EisledgerService, email: str) -> dict:
    tenant, _ = service.create_client(email)
    service.store.complete_verification("no-challenge", email, tenant["id"])
    return tenant


def complete_job(service: EisledgerService, email: str, message_id: str) -> dict:
    tenant = verified_tenant(service, email)
    job, created = service.receive_mail(mail(message_id, email))
    assert created is True
    assert service.process_job(job["id"])["status"] == "succeeded"
    return tenant


def vault_token(service: EisledgerService, index: int = -1) -> tuple[str, bytes]:
    outbound = service.store.list_vault_outbound()[index]
    raw = service.workspaces.read_control_mail(outbound["raw_path"])
    body = BytesParser(policy=policy.default).parsebytes(raw).get_body(("plain",)).get_content()
    match = re.search(r"https://vault\.example\.com/v/([A-Za-z0-9_-]+)", body)
    assert match
    return match.group(1), raw


def test_completed_job_builds_projection_and_durable_hash_only_link(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant = complete_job(service, "client@example.com", "<vault-first@example.com>")

    token, raw = vault_token(service)
    subject = service.store.get_vault_subject_by_tenant(tenant["id"])
    pointer = json.loads(
        (tmp_path / "vault-public" / "subjects" / subject["id"] / "current.json").read_text()
    )
    assert pointer["version"].startswith("vprj_")
    assert token.encode() in raw
    with service.store.connect() as connection:
        link = connection.execute("SELECT * FROM vault_magic_links").fetchone()
        assert link["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
        assert token not in json.dumps(dict(link))
    assert len(service.store.list_vault_outbound()) == 1
    version_root = pointer["version"]
    index = json.loads(
        (
            tmp_path
            / "vault-public"
            / "subjects"
            / subject["id"]
            / "versions"
            / version_root
            / "index.json"
        ).read_text()
    )
    assert index["sections"]["tva"] == "not_available"
    assert index["sections"]["year_end"] == "not_available"


def test_magic_link_exchange_read_only_views_and_tenant_boundary(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "a@example.com", "<vault-a@example.com>")
    token_a, _ = vault_token(service)
    complete_job(service, "b@example.com", "<vault-b@example.com>")
    token_b, _ = vault_token(service)

    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client_a:
        response = client_a.get(f"/v/{token_a}", follow_redirects=False)
        assert response.status_code == 303
        assert token_a not in response.headers["location"]
        assert client_a.post("/vault/session", follow_redirects=False).status_code == 303
        index = client_a.get("/vault/")
        assert index.status_code == 200
        assert index.json()["guidance"].endswith("email Eisledger.")
        ledger = client_a.get("/vault/grand-livre").json()
        handle_a = ledger["accounts"][0]["handle"]
        assert client_a.get(f"/vault/accounts/{handle_a}").status_code == 200
        download = client_a.get("/vault/downloads/grand-livre-csv")
        assert download.status_code == 200
        assert "attachment" in download.headers["content-disposition"]

    with TestClient(app, base_url="https://vault.example.com") as client_b:
        client_b.get(f"/v/{token_b}")
        client_b.post("/vault/session")
        assert client_b.get(f"/vault/accounts/{handle_a}").status_code == 404


def test_real_agent_documents_drive_tva_and_year_end_availability(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "documents@example.com")
    published = service.workspaces.workspace(tenant["id"]) / "reports" / "vault"
    (published / "tva").mkdir(parents=True)
    (published / "year-end").mkdir()
    (published / "other").mkdir()
    tva_bytes = b"period,vat_due\n2026-Q2,1250.00\n"
    annual_bytes = b"%PDF-1.4 synthetic annual accounts"
    note_bytes = b"Client-facing accounting note\n"
    (published / "tva" / "tva-2026-q2.csv").write_bytes(tva_bytes)
    (published / "year-end" / "annual-accounts-2025.pdf").write_bytes(annual_bytes)
    (published / "other" / "accounting-note.txt").write_bytes(note_bytes)
    (published / "other" / ".not-public.exe").write_bytes(b"unsupported")
    outside = service.workspaces.workspace(tenant["id"]) / "company" / "profile.json"
    (published / "tva" / "workspace-link.json").symlink_to(outside)

    job, _ = service.receive_mail(mail("<vault-documents@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{token}")
        client.post("/vault/session")
        index = client.get("/vault/").json()
        assert index["sections"]["documents"] == "available"
        assert index["sections"]["tva"] == "available"
        assert index["sections"]["year_end"] == "available"
        documents = client.get("/vault/documents").json()["documents"]
        assert len(documents) == 3
        assert {item["category"] for item in documents} == {"tva", "year_end", "other"}
        assert all("path" not in item for item in documents)
        tva = client.get("/vault/tva").json()
        year_end = client.get("/vault/year-end").json()
        assert tva["status"] == "available" and len(tva["documents"]) == 1
        assert year_end["status"] == "available" and len(year_end["documents"]) == 1
        tva_handle = tva["documents"][0]["handle"]
        response = client.get(f"/vault/downloads/{tva_handle}")
        assert response.content == tva_bytes
        assert "attachment" in response.headers["content-disposition"]

    other = complete_job(service, "other@example.com", "<vault-other-docs@example.com>")
    assert other["id"] != tenant["id"]
    other_token, _ = vault_token(service)
    with TestClient(app, base_url="https://vault.example.com") as other_client:
        other_client.get(f"/v/{other_token}")
        other_client.post("/vault/session")
        assert other_client.get(f"/vault/downloads/{tva_handle}").status_code == 404


def test_used_and_invalid_links_have_non_enumerating_resend(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "client@example.com", "<vault-resend@example.com>")
    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{token}")
        client.post("/vault/session")
        stale = client.get(f"/v/{token}", follow_redirects=False)
        assert stale.headers["location"] == "/vault/open?state=used"
        confirmation = client.post("/vault/access/resend")
        assert confirmation.status_code == 202
        assert "Check your email" in confirmation.text
        assert len(service.store.list_vault_outbound()) == 2
        client.get(f"/v/{token}")
        client.post("/vault/access/resend")
        assert len(service.store.list_vault_outbound()) == 2

    with TestClient(app, base_url="https://vault.example.com") as unknown:
        unknown.get("/v/not-a-real-token")
        response = unknown.post("/vault/access/resend")
        assert response.status_code == 202
        assert "Check your email" in response.text
        assert len(service.store.list_vault_outbound()) == 2


def test_expired_link_cannot_open_and_can_request_one_fresh_link(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "client@example.com", "<vault-expired@example.com>")
    token, _ = vault_token(service)
    with service.store.connect() as connection:
        connection.execute(
            "UPDATE vault_magic_links SET expires_at = '2000-01-01T00:00:00+00:00'"
        )
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        response = client.get(f"/v/{token}", follow_redirects=False)
        assert response.headers["location"] == "/vault/open?state=expired"
        assert client.post("/vault/session", follow_redirects=False).headers["location"] == (
            "/vault/open?state=used"
        )
        client.get(f"/v/{token}")
        assert client.post("/vault/access/resend").status_code == 202
        assert len(service.store.list_vault_outbound()) == 2


def test_vault_smtp_retry_reuses_exact_bytes_and_message_id(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "client@example.com", "<vault-delivery@example.com>")
    _, expected = vault_token(service)
    normal_reply = service.store.claim_outbound()
    assert normal_reply is not None
    service.store.mark_outbound_sent(normal_reply["id"])
    mailbox = FakeMailbox()
    mailbox.delivery_failures = 1
    worker = MailWorker(service, mailbox, 60)

    try:
        worker.cycle()
    except RuntimeError:
        pass
    else:
        raise AssertionError("Synthetic delivery failure should escape the cycle")
    assert mailbox.deliveries == [("client@example.com", expected)]
    worker.cycle()
    assert mailbox.deliveries[:2] == [
        ("client@example.com", expected),
        ("client@example.com", expected),
    ]
    first_id = BytesParser(policy=policy.default).parsebytes(expected)["Message-ID"]
    second_id = BytesParser(policy=policy.default).parsebytes(mailbox.deliveries[1][1])["Message-ID"]
    assert first_id == second_id
    assert service.store.list_vault_outbound()[0]["delivery_status"] == "sent"


def test_unix_control_server_lifecycle(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    server = VaultControlServer(service.settings.resolved_vault_control_socket, service.vault)
    server.start()
    try:
        assert service.settings.resolved_vault_control_socket.exists()
    finally:
        server.stop()
    assert not service.settings.resolved_vault_control_socket.exists()


def test_orchestrator_lifespan_starts_shared_control_socket(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    app = create_app(service.settings, service)
    with TestClient(app):
        assert service.settings.resolved_vault_control_socket.is_socket()
        health = app.state.vault_control
        assert health is not None
    assert not service.settings.resolved_vault_control_socket.exists()


def test_vault_configuration_requires_https_outside_local_tests(tmp_path: Path) -> None:
    configured = replace(settings(tmp_path), vault_base_url="http://vault.example.com")
    try:
        configured.validate_mail()
    except ValueError as exc:
        assert "HTTPS" in str(exc)
    else:
        raise AssertionError("A public plaintext vault origin must be rejected")
