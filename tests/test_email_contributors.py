from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

import pytest
from test_mail import FakeMailbox
from test_vault import configured_service, vault_token, verified_tenant
from test_vault_ui import browser_client, open_session

from eisledger.mail import MailParseError, MailWorker, parse_inbound
from eisledger.mail_auth import synthetic_authentication_evidence
from eisledger.service import EisledgerService
from eisledger.vault_control import dispatch
from eisledger.vault_gateway import SESSION_COOKIE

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


def remove(client, grant):
    csrf = client.get("/vault/contributors").json()["csrf_token"]
    return client.post(
        f"/vault/contributors/{grant['id']}/remove",
        json={"csrf_token": csrf},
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


def test_shared_sender_two_tenants_preserves_evidence_without_identity(setup):
    service, first, a, second, b = setup
    assert add(a).status_code == add(b).status_code == 200
    content = raw()
    job, created = receive(service, content)
    other, _ = receive(service, raw("<other@theoffice.example>", to=second["email"]))
    assert (
        created
        and job["tenant_id"] == first["id"]
        and other["tenant_id"] == second["id"]
    )
    message = service.store.get_message(job["message_id"])
    assert message["sender"] == SENDER
    assert message["to"] == [first["email"]] and message["cc"] == ["books@example.com"]
    assert message["delegation"]["target_tenant_id"] == first["id"]
    assert message["authentication"]["decision"] == "accepted"
    assert service.workspaces.read_inbound(first["id"], message["raw_path"]) == content
    assert (
        service.workspaces.workspace(first["id"])
        .joinpath(message["attachments"][0]["stored_path"])
        .read_bytes()
        == b"invoice fixture"
    )
    assert service.store.tenant_by_email(SENDER) is None
    assert service.store.sender_authentication_profile(SENDER) is None
    assert a.get("/vault/contributors").json()["contributors"][0][
        "last_accepted_mail_at"
    ]


def test_contributor_who_owns_tenant_routes_target_before_own_identity(setup):
    service, first, a, _second, _b = setup
    own, _own_client = owner(service, SENDER)
    add(a)
    delegated, _ = receive(service, raw())
    assert delegated["tenant_id"] == first["id"]
    direct, _ = receive(
        service, raw("<own@theoffice.example>", to="books@example.com", cc=None)
    )
    assert direct["tenant_id"] == own["id"]
    assert service.store.get_message(direct["message_id"])["delegation"] is None
    assert receive(
        service, raw("<ambiguous-own@theoffice.example>", to=f"{SENDER}, {first['email']}")
    ) == (None, False)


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


def test_owner_other_client_requires_grant_and_explicit_multiple_targets_reject(setup):
    service, first, _a, second, b = setup
    # Owning a company does not grant contribution rights to a different company.
    assert receive(service, raw("<owner-no-grant@example.com>", sender=first["email"],
                                to="books@example.com", cc=second["email"])) == (None, False)
    add(b, email=first["email"])
    job, created = receive(service, raw("<owner-granted@example.com>", sender=first["email"],
                                        to="books@example.com", cc=second["email"]))
    assert created and job["tenant_id"] == second["id"]
    assert service.store.get_message(job["message_id"])["delegation"] is not None
    assert receive(service, raw("<owner-many@example.com>", sender=first["email"],
                                to="books@example.com", cc=f"{first['email']}, {second['email']}")) == (None, False)


def test_owner_cc_fallback_requires_visible_service_and_does_not_release_rejection(setup):
    service, first, _a, _second, _b = setup
    assert receive(service, raw("<no-service@example.com>", sender=first["email"],
                                to="ordinary@example.net", cc=None)) == (None, False)
    content = raw("<previously-rejected@example.com>", sender=first["email"],
                  to="books@example.com", cc="ordinary@example.net")
    parsed = parse_inbound(content)
    from eisledger.contributors import fingerprint

    service.store.bind_mail_fingerprint(parsed.message_id, fingerprint(parsed))
    service._reject_contribution(parsed, synthetic_authentication_evidence(first["email"]),
                                 "contributor_verified_client_missing")
    assert receive(service, content) == (None, False)
    assert service.store.message_by_external_id(parsed.message_id) is None


@pytest.mark.parametrize(
    "to,cc,extra",
    [
        ("client@eisledger.example, second@eisledger.example", "books@example.com", {}),
        ("missing@eisledger.example", "books@example.com", {}),
        ("books@example.com", None, {}),
        (None, None, {"Bcc": "client@eisledger.example, books@example.com"}),
        ("books@example.com", None, {"Reply_To": "client@eisledger.example"}),
        ("client@eisledger.example", None, {}),
    ],
)
def test_missing_ambiguous_or_hidden_recipient_never_onboards(
    setup, monkeypatch, to, cc, extra
):
    service, _first, a, _second, _b = setup
    add(a)
    monkeypatch.setattr(
        service.odoo, "provision", lambda *_: pytest.fail("must not provision")
    )
    assert receive(service, raw(to=to, cc=cc, **extra)) == (None, False)
    assert service.store.tenant_by_email(SENDER) is None


def test_unknown_unauthorized_sender_with_target_cannot_auto_enroll(setup, monkeypatch):
    service, _first, a, _second, _b = setup
    monkeypatch.setattr(
        service.odoo, "provision", lambda *_: pytest.fail("must not provision")
    )
    assert receive(service, raw()) == (None, False)
    add(a)
    assert receive(service, raw()) == (None, False)  # rejected ID is never released
    assert receive(service, raw("<fresh@theoffice.example>"))[1] is True


def test_duplicate_and_conflicting_same_id_cannot_rebind_or_overwrite(setup):
    service, first, a, second, b = setup
    add(a)
    add(b)
    content = raw()
    original, _ = receive(service, content)
    duplicate, created = receive(service, content)
    assert duplicate["id"] == original["id"] and created is False
    # Different randomized MIME boundaries but identical logical content is a redelivery.
    duplicate, created = receive(service, raw())
    assert duplicate["id"] == original["id"] and created is False
    for changed in (
        raw(to=second["email"]),
        raw(text="different invoice"),
        raw(sender="intruder@theoffice.example"),
    ):
        with pytest.raises(ValueError, match="Message-ID"):
            receive(service, changed)
    message = service.store.get_message(original["message_id"])
    assert service.workspaces.read_inbound(first["id"], message["raw_path"]) == content


@pytest.mark.parametrize(
    "evidence",
    [
        None,
        replace(synthetic_authentication_evidence(SENDER), trusted=False),
        replace(synthetic_authentication_evidence(SENDER), dmarc_result="fail"),
        replace(synthetic_authentication_evidence(SENDER), source="receiver"),
        replace(
            synthetic_authentication_evidence(SENDER),
            dkim_signing_domain="spoof.invalid",
            spf_result="fail",
        ),
        replace(synthetic_authentication_evidence(SENDER), authserv_id="bad value"),
    ],
)
def test_receiver_authentication_cannot_be_replaced_by_headers(setup, evidence):
    service, first, a, _second, _b = setup
    add(a)
    content = raw(
        Authentication_Results="trusted.example; dkim=pass header.d=theoffice.example"
    )
    assert service.receive_raw_mail(content, evidence) == (None, False)
    assert service.store.contributor(first["id"], SENDER)["profile_json"] is None


def test_real_mode_accepts_only_receiver_evidence_without_live_connections(setup):
    service, first, a, _second, _b = setup
    add(a)
    service.settings = replace(service.settings, mail_mode="imap_smtp")
    evidence = replace(synthetic_authentication_evidence(SENDER), source="receiver")
    job, created = service.receive_raw_mail(raw(), evidence)
    assert created and job["tenant_id"] == first["id"]
    assert (
        service.store.get_message(job["message_id"])["authentication"][
            "evidence_source"
        ]
        == "receiver"
    )


def test_unverified_operator_client_is_not_a_delegated_routing_identity(setup):
    service, _first, a, _second, _b = setup
    add(a)
    service.create_client("unverified@example.com")
    assert receive(service, raw(to="unverified@example.com")) == (None, False)
    assert service.store.tenant_by_email(SENDER) is None


def test_bound_limit_and_unknown_form_fields_fail_without_changes(setup):
    service, first, a, _second, _b = setup
    with service.store.connect() as db:
        for i in range(20):
            db.execute(
                """INSERT INTO email_contributors(id,tenant_id,email,state,added_at)
                        VALUES (?,?,?,'active',?)""",
                (f"fixture{i}", first["id"], f"p{i}@example.com", first["created_at"]),
            )
    assert add(a).status_code == 409
    assert len(a.get("/vault/contributors").json()["contributors"]) == 20
    csrf = a.get("/vault/contributors").json()["csrf_token"]
    assert (
        a.post(
            "/vault/contributors/add",
            json={"email": SENDER, "csrf_token": csrf, "tenant_id": "other"},
            headers={"Origin": ORIGIN},
        ).status_code
        == 400
    )


def test_authentication_change_suspends_only_target_grant_and_readd_resets(setup):
    service, _first, a, second, b = setup
    add(a)
    add(b)
    receive(service, raw())
    receive(service, raw("<b@theoffice.example>", to=second["email"]))
    changed = replace(
        synthetic_authentication_evidence(SENDER), authserv_id="new.receiver.invalid"
    )
    assert service.receive_raw_mail(raw("<changed@theoffice.example>"), changed) == (
        None,
        False,
    )
    grant = a.get("/vault/contributors").json()["contributors"][0]
    assert grant["state"] == "suspended"
    assert b.get("/vault/contributors").json()["contributors"][0]["state"] == "active"
    assert add(a).json()["changed"] is False
    remove(a, grant)
    add(a)
    assert service.receive_raw_mail(raw("<new-profile@theoffice.example>"), changed)[1]


def test_revocation_blocks_intake_not_accepted_queue_and_replies_only_owner(setup):
    service, first, a, _second, _b = setup
    grant = add(a).json()["contributors"][0]
    content = raw()
    job, _ = receive(service, content)
    assert remove(a, grant).status_code == 200
    assert receive(service, raw("<after-revoke@theoffice.example>")) == (None, False)
    assert service.store.get_job(job["id"])["status"] == "queued"
    assert service.process_job(job["id"])["status"] == "succeeded"
    reply = service.store.list_outbound(first["id"])[0]
    parsed = BytesParser(policy=policy.default).parsebytes(
        service.workspaces.read_outbound(first["id"], reply["raw_path"])
    )
    assert (
        parsed["To"] == first["email"]
        and parsed["Cc"] is None
        and parsed["Bcc"] is None
    )
    with service.store.connect() as db:
        assert not db.execute(
            "SELECT 1 FROM vault_magic_links WHERE routing_email=?", (SENDER,)
        ).fetchone()
        assert not db.execute(
            "SELECT 1 FROM routing_identities WHERE email=?", (SENDER,)
        ).fetchone()
    payload = json.loads(
        (service.workspaces.job_directory(job["id"]) / "job.json").read_text()
    )
    assert payload["message"]["delegation"]["grant_id"] == grant["id"]


def test_revocation_race_is_checked_inside_accept_transaction(setup, monkeypatch):
    service, _first, a, _second, _b = setup
    grant = add(a).json()["contributors"][0]
    accept = service.store.accept_inbound

    def revoked_first(*args, **kwargs):
        remove(a, grant)
        return accept(*args, **kwargs)

    monkeypatch.setattr(service.store, "accept_inbound", revoked_first)
    assert receive(service, raw()) == (None, False)
    assert service.store.message_by_external_id("<contribution@theoffice.example>") is None


def test_stale_remove_retry_does_not_revoke_new_grant_generation(setup):
    service, first, a, _second, _b = setup
    old = add(a).json()["contributors"][0]
    remove(a, old)
    current = add(a).json()["contributors"][0]
    assert old["id"] != current["id"]
    assert remove(a, old).json()["changed"] is False
    assert service.store.contributor(first["id"], SENDER)["id"] == current["id"]
    assert receive(service, raw())[1]


def test_concurrent_redelivery_keeps_first_committed_raw_bytes(setup, monkeypatch):
    service, first, a, _second, _b = setup
    add(a)
    another = EisledgerService(service.settings, store=service.store)
    accept = service.store.accept_inbound
    barrier = threading.Barrier(2, timeout=10)

    def concurrent_accept(*args, **kwargs):
        barrier.wait()
        return accept(*args, **kwargs)

    monkeypatch.setattr(service.store, "accept_inbound", concurrent_accept)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(receive, instance, raw()) for instance in (service, another)
        ]
        results = [future.result(timeout=15) for future in futures]
    assert sum(created for _, created in results) == 1
    assert results[0][0]["id"] == results[1][0]["id"]
    message = service.store.get_message(results[0][0]["message_id"])
    preserved = service.workspaces.read_inbound(first["id"], message["raw_path"])
    assert hashlib.sha256(preserved).hexdigest() == message["raw_sha256"]


def test_notification_storage_failure_rolls_back_grant_and_audit(setup, monkeypatch):
    service, first, a, _second, _b = setup
    session = a.cookies.get(SESSION_COOKIE)
    csrf = a.get("/vault/contributors").json()["csrf_token"]

    def fail(*_args):
        raise OSError("synthetic disk failure")

    monkeypatch.setattr(service.workspaces, "write_vault_outbound", fail)
    with pytest.raises(OSError):
        dispatch(
            service.vault,
            {
                "operation": "contributors_add",
                "session": session,
                "email": SENDER,
                "csrf_token": csrf,
            },
        )
    assert service.store.contributor(first["id"], SENDER) is None
    with service.store.connect() as db:
        assert (
            db.execute(
                "SELECT COUNT(*) FROM audit_events WHERE event_type='contributor.add'"
            ).fetchone()[0]
            == 0
        )


def test_owner_mutation_csrf_origin_cross_tenant_and_durable_notifications(setup):
    service, first, a, _second, b = setup
    anon = browser_client(service)
    assert anon.get("/vault/contributors").status_code == 401
    csrf_a = a.get("/vault/contributors").json()["csrf_token"]
    csrf_b = b.get("/vault/contributors").json()["csrf_token"]
    for headers, csrf in [
        ({}, csrf_a),
        ({"Origin": "https://evil.invalid"}, csrf_a),
        ({"Origin": ORIGIN}, "bad"),
        ({"Origin": ORIGIN}, csrf_b),
    ]:
        assert (
            a.post(
                "/vault/contributors/add",
                json={"email": SENDER, "csrf_token": csrf},
                headers=headers,
            ).status_code
            == 403
        )
    baseline = len(service.store.list_vault_outbound())
    grant = add(a).json()["contributors"][0]
    assert add(a).json()["changed"] is False
    assert len(service.store.list_vault_outbound()) == baseline + 1
    assert remove(b, grant).status_code == 404
    notice = service.store.list_vault_outbound()[-1]
    assert (
        notice["recipient"] == first["email"] and notice["delivery_status"] == "pending"
    )
    body = service.workspaces.read_control_mail(notice["raw_path"])
    assert b"already effective" in body and b"https://" not in body
    assert remove(a, grant).status_code == 200
    assert remove(a, grant).json()["changed"] is False
    assert len(service.store.list_vault_outbound()) == baseline + 2
    mailbox = FakeMailbox([])
    worker = MailWorker(service, mailbox, poll_interval_seconds=60)
    worker._deliver_pending()
    assert all(
        item["delivery_status"] == "sent"
        for item in service.store.list_vault_outbound()
    )
    with service.store.connect() as db:
        events = db.execute(
            "SELECT event_type FROM audit_events WHERE event_type LIKE 'contributor.%'"
        ).fetchall()
    assert [e[0] for e in events] == ["contributor.add", "contributor.remove"]


def test_control_rechecks_owner_and_never_trusts_tenant_id(setup):
    service, first, a, second, _b = setup
    session = a.cookies.get(SESSION_COOKIE)
    csrf = a.get("/vault/contributors").json()["csrf_token"]
    result = dispatch(
        service.vault,
        {
            "operation": "contributors_add",
            "session": session,
            "tenant_id": second["id"],
            "email": SENDER,
            "csrf_token": csrf,
        },
    )
    assert result["ok"] and service.store.contributor(first["id"], SENDER)
    assert service.store.contributor(second["id"], SENDER) is None
    with service.store.connect() as db:
        db.execute(
            "UPDATE vault_sessions SET routing_email=? WHERE tenant_id=?",
            (second["email"], first["id"]),
        )
    assert a.get("/vault/contributors").status_code == 403
    assert (
        dispatch(
            service.vault,
            {
                "operation": "contributors_remove",
                "session": session,
                "id": result["contributors"][0]["id"],
                "csrf_token": csrf,
            },
        )["error"]
        == "owner_required"
    )


def test_html_form_success_and_validation_error_keep_owner_context(setup):
    _service, _first, a, _second, _b = setup
    csrf = a.get("/vault/contributors").json()["csrf_token"]
    invalid = a.post(
        "/vault/contributors/add",
        data={"email": "bad", "label": "Office", "csrf_token": csrf},
        headers={"Origin": ORIGIN},
    )
    assert invalid.status_code == 400 and "text/html" in invalid.headers["content-type"]
    response = a.post(
        "/vault/contributors/add",
        data={"email": SENDER, "csrf_token": csrf},
        headers={"Origin": ORIGIN},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/vault/app/company"
    assert "Email contributors" in a.get("/vault/app/company").text


@pytest.mark.parametrize(
    "recipient", ["broken", "a@example.com, broken", "x@example.com <y@example.com>"]
)
def test_malformed_recipient_headers_fail_before_intake(setup, recipient):
    service, _first, _a, _second, _b = setup
    with pytest.raises(MailParseError):
        receive(service, raw(to=recipient))
