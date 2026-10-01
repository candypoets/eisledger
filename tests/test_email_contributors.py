from __future__ import annotations

from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

import pytest
from test_vault import configured_service, vault_token, verified_tenant
from test_vault_ui import browser_client, open_session

from eisledger.mail import MailParseError, parse_inbound
from eisledger.mail_auth import synthetic_authentication_evidence
from eisledger.service import EisledgerService

SENDER = "info@theoffice.example"
ORIGIN = "https://vault.example.com"


def owner(service, email):
    tenant = verified_tenant(service, email)
    subject = service.vault._subject(tenant["id"])
    service.vault.projections.publish(tenant, subject)
    service.vault._issue(subject, email)
    token, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, token)
    return tenant, client


@pytest.fixture
def setup(tmp_path):
    service = configured_service(tmp_path)
    first, a = owner(service, "client@eisledger.example")
    second, b = owner(service, "second@eisledger.example")
    return service, first, a, second, b


def add(client, email=SENDER, label="Coworking"):
    csrf = client.get("/vault/contributors").json()["csrf_token"]
    return client.post(
        "/vault/contributors/add",
        json={"email": email, "label": label, "csrf_token": csrf},
        headers={"Origin": ORIGIN},
    )


def raw(
    message_id="<contribution@theoffice.example>",
    to="client@eisledger.example",
    sender=SENDER,
    cc="books@example.com",
    text="Please account for the attached invoice.",
    **headers,
):
    mail = EmailMessage()
    mail["From"] = sender
    if to is not None:
        mail["To"] = to
    if cc is not None:
        mail["Cc"] = cc
    mail["Message-ID"] = message_id
    mail["Subject"] = "Invoice"
    for key, value in headers.items():
        mail[key.replace("_", "-")] = value
    mail.set_content(text)
    mail.add_attachment(
        b"invoice fixture", maintype="application", subtype="pdf", filename="bill.pdf"
    )
    return mail.as_bytes(policy=policy.default)


def receive(service, content):
    return service.receive_raw_mail(
        content, synthetic_authentication_evidence(parse_inbound(content).from_email)
    )


def test_contributor_add_is_disabled_and_company_page_hides_controls(setup):
    service, first, client, _, _ = setup
    response = add(client)
    assert response.status_code >= 400
    assert service.store.contributor(first["id"], SENDER) is None
    assert 'action="/vault/contributors/add"' not in client.get("/vault/app/company").text


@pytest.mark.parametrize("sender", [SENDER, "client@eisledger.example"])
def test_historical_grant_cannot_route_sender_to_another_company(setup, sender):
    service, first, _, second, _ = setup
    with service.store.connect() as db:
        db.execute(
            "INSERT INTO email_contributors(id,tenant_id,email,state,added_at) VALUES (?,?,?,'active',?)",
            ("old-grant", second["id"], sender, second["created_at"]),
        )
    content = raw(sender=sender, to=second["email"])
    assert receive(service, content) == (None, False)
    assert receive(service, content) == (None, False)
    assert service.store.message_by_external_id(parse_inbound(content).message_id) is None
    assert service.store.contributor(second["id"], sender)["state"] == "active"
    with service.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0


@pytest.mark.parametrize("cc", [None, "Owner Contact <owner.contact@client.example>"])
def test_owner_to_service_with_ordinary_cc_is_private_idempotent_intake(setup, monkeypatch, cc):
    service, first, _a, second, _b = setup
    monkeypatch.setattr(service.odoo, "provision", lambda *_: pytest.fail("must not provision"))
    content = raw("<owner-cc@example.com>", sender=first["email"],
                  to="books@example.com", cc=cc)
    job, created = receive(service, content)
    assert created and job["tenant_id"] == first["id"]
    message = service.store.get_message(job["message_id"])
    assert message["delegation"] is None
    assert message["cc"] == (["owner.contact@client.example"] if cc else [])
    assert service.workspaces.read_inbound(first["id"], message["raw_path"]) == content
    duplicate, created = receive(service, content)
    assert duplicate["id"] == job["id"] and not created
    with pytest.raises(ValueError, match="Message-ID"):
        receive(service, raw("<owner-cc@example.com>", sender=first["email"],
                             to="books@example.com", cc=second["email"]))
    service.process_job(job["id"])
    outbound = service.store.list_outbound(first["id"])[0]
    delivered = BytesParser(policy=policy.default).parsebytes(
        service.workspaces.read_outbound(first["id"], outbound["raw_path"]))
    assert str(delivered["To"]) == first["email"]
    assert delivered["Cc"] is None and delivered["Bcc"] is None
    assert service.store.tenant_for_routing_email("owner.contact@client.example") is None
    assert service.store.contributor(first["id"], "owner.contact@client.example") is None
    with service.store.connect() as db:
        assert not db.execute("SELECT 1 FROM vault_magic_links WHERE routing_email=?",
                              ("owner.contact@client.example",)).fetchone()


@pytest.mark.parametrize("failure", ["missing", "untrusted", "dmarc", "changed_profile"])
def test_owner_with_ordinary_cc_still_requires_pinned_authentication(setup, failure):
    service, first, _a, _second, _b = setup
    content = raw(sender=first["email"], to="books@example.com", cc="ordinary@example.net")
    evidence = synthetic_authentication_evidence(first["email"])
    if failure == "missing":
        evidence = None
    elif failure == "untrusted":
        evidence = replace(evidence, trusted=False)
    elif failure == "dmarc":
        evidence = replace(evidence, dmarc_result="fail")
    else:
        evidence = replace(evidence, dkim_identity="changed@eisledger.example")
    assert service.receive_raw_mail(content, evidence) == (None, False)
    assert service.store.message_by_external_id(parse_inbound(content).message_id) is None


def test_owner_cannot_target_other_company_even_with_same_inbox_alias(setup):
    service, first, _, second, _ = setup
    assert receive(service, raw(sender=first["email"], to=second["email"])) == (None, False)


def test_new_sending_alias_has_separate_tenant(tmp_path):
    from test_service import settings, mail
    service = EisledgerService(settings(tmp_path))
    first, _ = service.receive_mail(mail("<alias-one@example>", "owner+one@example.com"))
    second, _ = service.receive_mail(mail("<alias-two@example>", "owner+two@example.com"))
    assert first["tenant_id"] != second["tenant_id"]
    a = service.store.get_tenant(first["tenant_id"])
    b = service.store.get_tenant(second["tenant_id"])
    assert a["odoo_database"] != b["odoo_database"]
    assert a["workspace"] != b["workspace"]


@pytest.mark.parametrize(
    "recipient", ["broken", "a@example.com, broken", "x@example.com <y@example.com>"]
)
def test_malformed_recipient_headers_fail_before_intake(setup, recipient):
    service, _first, _a, _second, _b = setup
    with pytest.raises(MailParseError):
        receive(service, raw(to=recipient))
