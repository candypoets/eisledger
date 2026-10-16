from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from pathlib import Path

from fastapi.testclient import TestClient

from eisledger.application import create_app
from eisledger import vault_gateway
from eisledger.mail import MailWorker
from eisledger.mail_auth import decision_values, synthetic_authentication_evidence
from eisledger.service import EisledgerService
from eisledger.vault import OdooLedgerProjectionSource
from eisledger.vault_control import VaultControlServer, dispatch
from eisledger.vault_gateway import VaultGatewaySettings, create_vault_app
from test_mail import FakeMailbox
from test_service import mail, settings


class LedgerSource:
    def __init__(self, authority_documents: list[dict] | None = None):
        self.authority_documents = authority_documents or []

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
            "authority_documents": self.authority_documents,
        }


class DirectControl:
    def __init__(self, service: EisledgerService):
        self.vault = service.vault

    def call(self, operation: str, **values: str) -> dict:
        return dispatch(self.vault, {"operation": operation, **values})


def test_odoo_projection_reads_recorded_authority_document_references(
    tmp_path: Path, monkeypatch
) -> None:
    calls: list[tuple[str, str, list, dict | None]] = []
    authority_reference = {
        "authority": "ccss",
        "document_type": "contribution_notice",
        "archive_path": "archive/payroll_social/2026/2026-09/notice.pdf",
        "source_sha256": "d" * 64,
        "state": "recorded",
    }

    class FakeCredentials:
        @classmethod
        def from_file(cls, path, *, expected_tenant_id, expected_database):
            assert expected_tenant_id == "tenant_projection"
            assert expected_database == "tenant_projection_db"
            return object()

    class FakeOdooClient:
        def __init__(self, credentials, timeout=15):
            assert credentials is not None

        def execute_kw(self, model, method, args, kwargs=None):
            calls.append((model, method, args, kwargs))
            if method == "search_count":
                return 1
            if model == "eisledger.authority.document":
                return [authority_reference]
            return []

    monkeypatch.setattr("eisledger.vault.OdooCredentials", FakeCredentials)
    monkeypatch.setattr("eisledger.vault.OdooClient", FakeOdooClient)
    projection = OdooLedgerProjectionSource(settings(tmp_path)).read(
        {"id": "tenant_projection", "odoo_database": "tenant_projection_db"}
    )

    assert projection["authority_documents"] == [authority_reference]
    assert (
        "eisledger.authority.document",
        "search_read",
        [[["state", "=", "recorded"]]],
        {
            "fields": [
                "authority",
                "document_type",
                "archive_path",
                "source_sha256",
                "state",
            ],
            "order": "id",
            "limit": 10000,
        },
    ) in calls


def configured_service(tmp_path: Path) -> EisledgerService:
    configured = replace(
        settings(tmp_path),
        mail_sender="books@example.com",
        vault_base_url="https://vault.example.com",
        vault_public_root=tmp_path / "vault-public",
        vault_control_socket=tmp_path / "vault-control" / "vault.sock",
        vault_reader_gid=10002,
    )
    service = EisledgerService(configured)
    service.vault.projections.source = LedgerSource()
    return service


def verified_tenant(service: EisledgerService, email: str) -> dict:
    tenant, _ = service.create_client(email)
    authentication = synthetic_authentication_evidence(email)
    service.store.establish_synthetic_sender_profile(
        email,
        tenant["id"],
        decision_values(
            f"<vault-profile-{tenant['id']}@example.com>",
            email,
            authentication,
            "accepted",
            "synthetic_profile",
            tenant_id=tenant["id"],
            created_at=tenant["created_at"],
        ),
    )
    return tenant


def complete_job(service: EisledgerService, email: str, message_id: str) -> dict:
    tenant = verified_tenant(service, email)
    job, created = service.receive_mail(mail(message_id, email))
    assert created is True
    assert service.process_job(job["id"])["status"] == "succeeded"
    return tenant


def vault_token(service: EisledgerService, index: int = -1) -> tuple[str, bytes]:
    with service.store.connect() as connection:
        links = connection.execute(
            "SELECT * FROM vault_magic_links ORDER BY issued_at"
        ).fetchall()
    link = dict(links[index])
    outbound = service.store.get_outbound(link["outbound_id"])
    if outbound is not None:
        raw = service.workspaces.read_outbound(
            outbound["tenant_id"], outbound["raw_path"]
        )
    else:
        vault_outbound = next(
            item
            for item in service.store.list_vault_outbound()
            if item["id"] == link["outbound_id"]
        )
        raw = service.workspaces.read_control_mail(vault_outbound["raw_path"])
    body = BytesParser(policy=policy.default).parsebytes(raw).get_body(("plain",)).get_content()
    match = re.search(r"https://vault\.example\.com/v/([A-Za-z0-9_-]+)", body)
    assert match
    return match.group(1), raw


def test_completed_job_builds_projection_and_durable_hash_only_link(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    tenant = complete_job(service, "client@example.com", "<vault-first@example.com>")

    token, raw = vault_token(service)
    subject = service.store.get_vault_subject_by_tenant(tenant["id"])
    current_root = (
        tmp_path / "vault-public" / "subjects" / subject["id"] / "current"
    )
    manifest = json.loads((current_root / "manifest.json").read_text())
    assert manifest["mode"] == "workspace"
    assert manifest["publication"].startswith("vpub_")
    assert not (current_root.parent / "current.json").exists()
    assert not (current_root.parent / "versions").exists()
    assert token.encode() in raw
    with service.store.connect() as connection:
        link = connection.execute("SELECT * FROM vault_magic_links").fetchone()
        assert link["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in json.dumps(dict(link))
    outbound = service.store.list_outbound(tenant["id"])
    assert len(outbound) == 1
    assert link["outbound_id"] == outbound[0]["id"]
    assert token not in outbound[0]["body"]
    latest_job = service.store.latest_job_for_tenant(tenant["id"])
    assert token not in json.dumps(latest_job["result"])
    assert service.store.list_vault_outbound() == []
    parsed = BytesParser(policy=policy.default).parsebytes(raw)
    assert parsed["In-Reply-To"] == "<vault-first@example.com>"
    assert "View your read-only Eisledger vault:" in parsed.get_body(("plain",)).get_content()
    index = json.loads(
        (current_root / manifest["views"]["index"]["path"]).read_text()
    )
    assert index["sections"]["tva"] == "not_available"
    assert index["sections"]["year_end"] == "not_available"
    assert index["sections"]["correspondence"] == "not_available"


def test_completed_job_falls_back_to_needs_review_for_unarchived_source(
    tmp_path: Path,
) -> None:
    service = configured_service(tmp_path)
    inner_runtime = service.runtime

    class ExtractedDocumentRuntime:
        def run(self, job_path, host_job_dir, host_workspace, host_odoo_secret=None):
            result = inner_runtime.run(
                job_path, host_job_dir, host_workspace, host_odoo_secret
            )
            attachment = json.loads(job_path.read_text())["message"]["attachments"][0]
            (job_path.parent / "document-extraction.json").write_text(
                json.dumps(
                    {
                        "version": 3,
                        "attachments": [
                            {
                                "source_path": attachment["stored_path"],
                                "sha256": attachment["sha256"],
                                "status": "available",
                                "detected_content_type": "application/pdf",
                                "page_count": 1,
                                "warnings": [],
                            }
                        ],
                    }
                )
            )
            return result

    service.runtime = ExtractedDocumentRuntime()
    tenant = verified_tenant(service, "source-evidence@example.com")
    source = b"%PDF-1.4\n% synthetic source evidence\n"
    inbound = mail("<source-evidence@example.com>", tenant["email"])
    inbound.attachments[0].content_base64 = base64.b64encode(source).decode()

    job, created = service.receive_mail(inbound)
    assert created is True
    assert service.process_job(job["id"])["status"] == "succeeded"

    workspace = service.workspaces.workspace(tenant["id"])
    inbox_sources = list((workspace / "inbox").rglob("*.pdf"))
    review_sources = list((workspace / "archive" / "UNKNOWN" / "needs_review").rglob("*.pdf"))
    assert len(inbox_sources) == 1
    assert len(review_sources) == 1
    assert inbox_sources[0].read_bytes() == source
    assert review_sources[0].read_bytes() == source
    assert stat.S_IMODE(review_sources[0].stat().st_mode) == 0o640
    assert review_sources[0].stat().st_gid == service.settings.vault_reader_gid
    assert stat.S_IMODE(review_sources[0].parent.stat().st_mode) == 0o2750
    assert review_sources[0].parent.stat().st_gid == service.settings.vault_reader_gid

    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{token}")
        client.post("/vault/session")
        documents = client.get("/vault/documents").json()["documents"]
        assert len(documents) == 1
        assert documents[0]["category"] == "needs_review"
        downloaded = client.get(f"/vault/downloads/{documents[0]['handle']}")
        assert downloaded.status_code == 200
        assert downloaded.content == source


def test_gateway_traverses_non_listable_workspace_directories(
    tmp_path: Path, monkeypatch
) -> None:
    tenant_id = "tnt_0123456789abcdefabcd"
    workspace = tmp_path / tenant_id / "workspace"
    source = workspace / "archive" / "UNKNOWN" / "needs_review" / "source.pdf"
    source.parent.mkdir(parents=True)
    content = b"%PDF-1.4\n% execute-only traversal fixture\n"
    source.write_bytes(content)

    actual_open = os.open

    def enforce_execute_only_directory_open(path, flags, *args, **kwargs):
        if flags & os.O_DIRECTORY and not flags & os.O_PATH:
            raise PermissionError("directory read access is intentionally unavailable")
        return actual_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(vault_gateway.os, "open", enforce_execute_only_directory_open)
    downloaded, digest = vault_gateway._read_workspace_file(
        tmp_path, tenant_id, "archive/UNKNOWN/needs_review/source.pdf"
    )
    assert downloaded == content
    assert digest == hashlib.sha256(content).hexdigest()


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
    workspace = service.workspaces.workspace(tenant["id"])
    profile_path = workspace / "company" / "profile.json"
    profile = json.loads(profile_path.read_text())
    profile.update(
        {
            "legal_name": "Documents SARL",
            "rcs_number": "B123456",
            "vat_number": "LU12345678",
            "registered_address": "1, rue Example, Luxembourg",
            "fiscal_year_end": "12-31",
            "vat_filing_frequency": "quarterly",
        }
    )
    profile_path.write_text(json.dumps(profile))
    published = workspace / "reports"
    (published / "tva").mkdir(parents=True)
    (published / "year-end").mkdir()
    (published / "client").mkdir()
    tva_bytes = b"period,vat_due\n2026-Q2,1250.00\n"
    annual_bytes = b"%PDF-1.4 synthetic annual accounts"
    note_bytes = b"Client-facing accounting note\n"
    (published / "tva" / "tva-2026-q2.csv").write_bytes(tva_bytes)
    (published / "year-end" / "annual-accounts-2025.pdf").write_bytes(annual_bytes)
    (published / "client" / "accounting-note.txt").write_bytes(note_bytes)
    (published / "vault").mkdir()
    (published / "vault" / "manifest.json").write_text(
        json.dumps({"schema_version": 1, "documents": []})
    )
    (published / "client" / ".not-public.exe").write_bytes(b"unsupported")
    outside = workspace / "company" / "profile.json"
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
        assert index["company"] == "Documents SARL"
        company = client.get("/vault/company").json()["company"]
        assert company["rcs_number"] == "B123456"
        assert company["vat_number"] == "LU12345678"
        assert "tenant_id" not in company
        assert "primary_email" not in company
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


def test_scanned_jpeg_and_png_correspondence_is_signature_checked_and_downloadable(
    tmp_path: Path,
) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "scans@example.com")
    correspondence = (
        service.workspaces.workspace(tenant["id"])
        / "archive"
        / "2026"
        / "Q3"
        / "correspondence"
    )
    correspondence.mkdir(parents=True)
    images = {
        "letter-front.jpg": b"\xff\xd8\xff\xe0synthetic jpeg scan\xff\xd9",
        "letter-back.jpeg": b"\xff\xd8\xff\xe1synthetic jpeg scan\xff\xd9",
        "notice.png": b"\x89PNG\r\n\x1a\nsynthetic png scan",
    }
    for filename, content in images.items():
        (correspondence / filename).write_bytes(content)
    (correspondence / "renamed-not-an-image.png").write_bytes(b"untrusted text")

    job, _ = service.receive_mail(mail("<vault-scans@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )

    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{token}")
        client.post("/vault/session")
        documents = client.get("/vault/correspondence").json()["documents"]
        assert {item["filename"] for item in documents} == set(images)
        assert {item["content_type"] for item in documents} == {
            "image/jpeg",
            "image/png",
        }
        for item in documents:
            response = client.get(f"/vault/downloads/{item['handle']}")
            assert response.status_code == 200
            assert response.content == images[item["filename"]]
            assert response.headers["content-disposition"].startswith("attachment;")
            assert response.headers["x-content-type-options"] == "nosniff"


def test_recorded_authority_projection_surfaces_substantive_archive_file_as_correspondence(
    tmp_path: Path,
) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "authority-scan@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    archived = (
        workspace
        / "archive"
        / "payroll_social"
        / "2026"
        / "2026-09"
        / "ccss-contribution-notice.pdf"
    )
    archived.parent.mkdir(parents=True)
    content = b"%PDF-1.4 recorded CCSS authority correspondence"
    archived.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    service.vault.projections.source = LedgerSource(
        [
            {
                "authority": "ccss",
                "document_type": "contribution_notice",
                "archive_path": archived.relative_to(workspace).as_posix(),
                "source_sha256": digest,
                "state": "recorded",
            }
        ]
    )

    job, created = service.receive_mail(
        mail("<vault-authority-scan@example.com>", tenant["email"])
    )
    assert created is True
    assert service.process_job(job["id"])["status"] == "succeeded"

    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{token}")
        client.post("/vault/session")
        documents = client.get("/vault/documents").json()["documents"]
        correspondence = client.get("/vault/correspondence").json()["documents"]
        assert len(documents) == 1
        assert len(correspondence) == 1
        assert correspondence[0]["handle"] == documents[0]["handle"]
        assert correspondence[0]["category"] == "payroll_social"
        assert correspondence[0]["authority_correspondence"] is True
        assert correspondence[0]["authority"] == "ccss"
        response = client.get(f"/vault/downloads/{correspondence[0]['handle']}")
        assert response.content == content

    assert archived.read_bytes() == content
    assert not (workspace / "reports" / "vault").exists()
    assert [path for path in workspace.rglob("ccss-contribution-notice.pdf")] == [
        archived
    ]


def test_authority_projection_digest_must_match_archive_before_correspondence_visibility(
    tmp_path: Path,
) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "authority-mismatch@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    archived = workspace / "archive" / "direct_tax" / "2026" / "acd-notice.pdf"
    archived.parent.mkdir(parents=True)
    archived.write_bytes(b"%PDF-1.4 current archive bytes")
    service.vault.projections.source = LedgerSource(
        [
            {
                "authority": "acd",
                "document_type": "assessment",
                "archive_path": archived.relative_to(workspace).as_posix(),
                "source_sha256": hashlib.sha256(b"older bytes").hexdigest(),
                "state": "recorded",
            }
        ]
    )

    job, created = service.receive_mail(
        mail("<vault-authority-mismatch@example.com>", tenant["email"])
    )
    assert created is True
    assert service.process_job(job["id"])["status"] == "succeeded"

    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{token}")
        client.post("/vault/session")
        assert client.get("/vault/documents").json()["documents"][0]["category"] == (
            "direct_tax"
        )
        correspondence = client.get("/vault/correspondence").json()
        assert correspondence["status"] == "not_available"
        assert correspondence["documents"] == []


def test_each_agent_run_refreshes_one_current_export_without_recopying_unchanged_documents(
    tmp_path: Path,
) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "current-export@example.com")
    published = service.workspaces.workspace(tenant["id"]) / "reports"
    (published / "tva").mkdir(parents=True)
    source = published / "tva" / "tva-2026-q3.pdf"
    source.write_bytes(b"%PDF-1.4 stable client artifact")

    first, _ = service.receive_mail(mail("<vault-current-1@example.com>", tenant["email"]))
    assert service.process_job(first["id"])["status"] == "succeeded"
    token, _ = vault_token(service)
    subject = service.store.get_vault_subject_by_tenant(tenant["id"])
    subject_root = tmp_path / "vault-public" / "subjects" / subject["id"]
    current = subject_root / "current"
    first_manifest = json.loads((current / "manifest.json").read_text())
    first_documents = json.loads(
        (current / first_manifest["views"]["documents"]["path"]).read_text()
    )["documents"]
    assert len(first_documents) == 1
    handle = first_documents[0]["handle"]
    reference = first_manifest["downloads"][handle]
    assert reference["source"] == "workspace"
    assert reference["path"] == "reports/tva/tva-2026-q3.pdf"
    assert not (current / "documents").exists()
    first_inode = source.stat().st_ino

    second, _ = service.receive_mail(mail("<vault-current-2@example.com>", tenant["email"]))
    assert service.process_job(second["id"])["status"] == "succeeded"
    refreshed_token, _ = vault_token(service)
    assert refreshed_token != token
    second_manifest = json.loads((current / "manifest.json").read_text())
    second_documents = json.loads(
        (current / second_manifest["views"]["documents"]["path"]).read_text()
    )["documents"]

    assert second_manifest["publication"] != first_manifest["publication"]
    assert second_documents[0]["handle"] == handle
    assert source.stat().st_ino == first_inode
    assert not (subject_root / "versions").exists()
    assert not (subject_root / "current.json").exists()

    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )
    with TestClient(app, base_url="https://vault.example.com") as client:
        client.get(f"/v/{refreshed_token}")
        client.post("/vault/session")
        assert client.get(f"/vault/downloads/{handle}").content == source.read_bytes()
        source.write_bytes(b"%PDF-1.4 changed after indexing")
        assert client.get(f"/vault/downloads/{handle}").status_code == 503

        third, _ = service.receive_mail(
            mail("<vault-current-3@example.com>", tenant["email"])
        )
        assert service.process_job(third["id"])["status"] == "succeeded"
        refreshed = client.get("/vault/documents").json()["documents"]
        assert len(refreshed) == 1
        assert refreshed[0]["handle"] != handle
        assert client.get(f"/vault/downloads/{refreshed[0]['handle']}").content == (
            source.read_bytes()
        )


def test_published_correspondence_is_tenant_bound_and_private_evidence_never_leaks(
    tmp_path: Path,
) -> None:
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "correspondence@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    published = workspace / "archive" / "2026" / "Q3" / "correspondence"
    published.mkdir(parents=True)
    published_bytes = b"%PDF-1.4 client-visible ACD assessment"
    (published / "acd-assessment-2025.pdf").write_bytes(published_bytes)

    needs_review = workspace / "archive" / "2026" / "Q3" / "needs_review"
    private = workspace / "reports" / "status" / "private"
    internal_job = workspace / "reports" / "job_0123456789abcdefabcd"
    inbox = workspace / "inbox" / "mail-0001"
    needs_review.mkdir(parents=True)
    private.mkdir(parents=True)
    internal_job.mkdir(parents=True)
    inbox.mkdir(parents=True)
    review_bytes = b"%PDF-1.4 unresolved but client-visible evidence"
    private_bytes = b"%PDF-1.4 private internal status attachment"
    inbox_bytes = b"private raw inbound message"
    internal_job_bytes = b'{"kind":"intake_exception","internal":true}'
    (needs_review / "unresolved-document.pdf").write_bytes(review_bytes)
    (private / "internal-status.pdf").write_bytes(private_bytes)
    (internal_job / "intake-exception.json").write_bytes(internal_job_bytes)
    (inbox / "raw.eml.txt").write_bytes(inbox_bytes)

    job, _ = service.receive_mail(mail("<vault-correspondence@example.com>", tenant["email"]))
    assert service.process_job(job["id"])["status"] == "succeeded"
    assert stat.S_IMODE((workspace / "inbox").stat().st_mode) == 0o700
    assert stat.S_IMODE(needs_review.stat().st_mode) == 0o2750
    assert stat.S_IMODE(private.stat().st_mode) == 0o700
    assert stat.S_IMODE(published.stat().st_mode) == 0o2750
    token, _ = vault_token(service)
    app = create_vault_app(
        VaultGatewaySettings(tmp_path / "vault-public", tmp_path / "unused.sock"),
        DirectControl(service),
    )

    with TestClient(app, base_url="https://vault.example.com") as client:
        assert client.get("/vault/correspondence").status_code == 401
        client.get(f"/v/{token}")
        client.post("/vault/session")
        assert client.get("/vault/").json()["sections"]["correspondence"] == "available"
        assert client.get("/vault/").json()["sections"]["needs_review"] == "available"
        correspondence = client.get("/vault/correspondence").json()
        assert correspondence["status"] == "available"
        assert len(correspondence["documents"]) == 1
        item = correspondence["documents"][0]
        assert item["category"] == "correspondence"
        assert item["filename"] == "acd-assessment-2025.pdf"

        documents = client.get("/vault/documents").json()["documents"]
        assert len(documents) == 2
        needs = client.get("/vault/needs-review").json()
        assert needs["status"] == "available"
        assert len(needs["documents"]) == 1
        assert needs["documents"][0]["category"] == "needs_review"
        projected_metadata = json.dumps(documents).encode()
        assert b"unresolved-document" in projected_metadata
        assert b"internal-status" not in projected_metadata
        assert b"intake-exception" not in projected_metadata
        assert b"raw.eml" not in projected_metadata

        response = client.get(f"/vault/downloads/{item['handle']}")
        assert response.status_code == 200
        assert response.content == published_bytes
        assert review_bytes not in response.content
        assert private_bytes not in response.content
        assert inbox_bytes not in response.content

        subject = service.store.get_vault_subject_by_tenant(tenant["id"])
        manifest_path = (
            tmp_path
            / "vault-public"
            / "subjects"
            / subject["id"]
            / "current"
            / "manifest.json"
        )
        manifest = json.loads(manifest_path.read_text())
        forbidden_handle = "doc_" + "a" * 24
        manifest["downloads"][forbidden_handle] = {
            "source": "workspace",
            "path": "inbox/mail-0001/raw.eml.txt",
            "filename": "raw.eml.txt",
            "content_type": "text/plain",
        }
        manifest_path.write_text(json.dumps(manifest))
        assert client.get(f"/vault/downloads/{forbidden_handle}").status_code == 503

        forbidden_job_handle = "doc_" + "b" * 24
        manifest["downloads"][forbidden_job_handle] = {
            "source": "workspace",
            "path": "reports/job_0123456789abcdefabcd/intake-exception.json",
            "filename": "intake-exception.json",
            "content_type": "application/json",
        }
        manifest_path.write_text(json.dumps(manifest))
        assert client.get(f"/vault/downloads/{forbidden_job_handle}").status_code == 503

    other = complete_job(service, "other-correspondence@example.com", "<vault-other-correspondence@example.com>")
    assert other["id"] != tenant["id"]
    other_token, _ = vault_token(service)
    with TestClient(app, base_url="https://vault.example.com") as other_client:
        other_client.get(f"/v/{other_token}")
        other_client.post("/vault/session")
        assert (
            other_client.get("/vault/correspondence").json()["status"]
            == "not_available"
        )
        assert other_client.get(f"/vault/downloads/{item['handle']}").status_code == 404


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
        assert len(service.store.list_vault_outbound()) == 1
        fresh_token, raw = vault_token(service)
        message = BytesParser(policy=policy.default).parsebytes(raw)
        assert message.get_content_type() == "multipart/alternative"
        plain = message.get_body(("plain",)).get_content()
        styled = message.get_body(("html",)).get_content()
        assert f"https://vault.example.com/v/{fresh_token}" in plain
        assert f'href="https://vault.example.com/v/{fresh_token}"' in styled
        assert "Open your Ledger" in styled
        assert "Keep it private" in styled
        assert "Ledger" in message["Subject"]
        client.get(f"/v/{token}")
        client.post("/vault/access/resend")
        assert len(service.store.list_vault_outbound()) == 1

    with TestClient(app, base_url="https://vault.example.com") as unknown:
        unknown.get("/v/not-a-real-token")
        response = unknown.post("/vault/access/resend")
        assert response.status_code == 202
        assert "Check your email" in response.text
        assert len(service.store.list_vault_outbound()) == 1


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
        assert len(service.store.list_vault_outbound()) == 1


def test_agent_reply_with_vault_footer_retries_as_one_exact_message(tmp_path: Path) -> None:
    service = configured_service(tmp_path)
    complete_job(service, "client@example.com", "<vault-delivery@example.com>")
    _, expected = vault_token(service)
    assert service.store.list_vault_outbound() == []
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
    outbound = service.store.list_outbound(
        service.store.tenant_by_email("client@example.com")["id"]
    )[0]
    assert outbound["delivery_status"] == "sent"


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
