from __future__ import annotations

import contextlib
import hashlib
import imaplib
import json
import os
import re
import smtplib
import socket
import sqlite3
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from time import monotonic
from typing import Callable, Iterator, TypeVar

import docker
import httpx
import pytest


RUN_CONTAINER_ACCEPTANCE = os.getenv("EISLEDGER_RUN_CONTAINER_ACCEPTANCE") == "1"


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = Path(__file__).with_name("compose.yaml")
GREENMAIL_IMAGE = (
    "greenmail/standalone:2.1.13@"
    "sha256:3df66b7edd01c8a301343ca5e3601d8674760d4708655573560c24745e624fb2"
)
GREENMAIL_DIGEST = "sha256:3df66b7edd01c8a301343ca5e3601d8674760d4708655573560c24745e624fb2"
BOOKS_EMAIL = "books@example.test"
BOOKS_PASSWORD = "acceptance-books"
CLIENT_EMAIL = "client@example.test"
CLIENT_PASSWORD = "acceptance-client"
VAULT_URL = re.compile(r"https://127\.0\.0\.1:\d+/v/([A-Za-z0-9_-]+)")
T = TypeVar("T")


def eventually(
    probe: Callable[[], T | None],
    *,
    description: str,
    timeout: float = 60,
) -> T:
    deadline = monotonic() + timeout
    wake = threading.Event()
    last_error: Exception | None = None
    while monotonic() < deadline:
        try:
            value = probe()
        except (OSError, sqlite3.Error, httpx.HTTPError) as exc:
            last_error = exc
        else:
            if value is not None:
                return value
        wake.wait(min(0.1, max(0.0, deadline - monotonic())))
    suffix = f" ({type(last_error).__name__})" if last_error else ""
    raise AssertionError(f"Timed out waiting for {description}{suffix}")


def require_secret(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def available_ports(count: int) -> list[int]:
    reservations: list[socket.socket] = []
    try:
        for _ in range(count):
            reservation = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            reservation.bind(("127.0.0.1", 0))
            reservations.append(reservation)
        return [int(item.getsockname()[1]) for item in reservations]
    finally:
        for reservation in reservations:
            reservation.close()


def raw_mail(
    message_id: str,
    *,
    subject: str,
    text: str,
    in_reply_to: str | None = None,
    attachment: bool = True,
) -> bytes:
    message = EmailMessage()
    message["From"] = f"Acceptance Client <{CLIENT_EMAIL}>"
    message["To"] = BOOKS_EMAIL
    message["Message-ID"] = message_id
    message["Subject"] = subject
    # GreenMail is an isolated transport fixture, not an authentication engine.
    # This field is the explicit synthetic receiver verdict consumed by the real
    # IMAP adapter in Level 2; forged-boundary behavior is covered in unit tests.
    message["Authentication-Results"] = (
        "acceptance.receiver.example; "
        "dkim=pass header.d=example.test header.i=acceptance-client@example.test; "
        "spf=pass smtp.mailfrom=acceptance-client@example.test; "
        "dmarc=pass header.from=example.test"
    )
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
    message.set_content(text)
    if attachment:
        message.add_attachment(
            b"synthetic container acceptance invoice",
            maintype="application",
            subtype="pdf",
            filename="invoice.pdf",
        )
    return message.as_bytes(policy=policy.default)


def parsed(raw: bytes):
    return BytesParser(policy=policy.default).parsebytes(raw)


def plaintext(raw: bytes) -> str:
    body = parsed(raw).get_body(preferencelist=("plain",))
    assert body is not None
    return body.get_content()


@dataclass(frozen=True)
class MailRecord:
    uid: str
    raw: bytes
    seen: bool


class TestMailbox:
    __test__ = False

    def __init__(self, host: str, smtp_port: int, imap_port: int) -> None:
        self.host = host
        self.smtp_port = smtp_port
        self.imap_port = imap_port

    def ready(self) -> bool | None:
        try:
            with smtplib.SMTP(self.host, self.smtp_port, timeout=1) as client:
                return client.noop()[0] == 250
        except OSError:
            return None

    def send(self, raw: bytes, recipient: str = BOOKS_EMAIL) -> None:
        with smtplib.SMTP(self.host, self.smtp_port, timeout=5) as client:
            client.login(CLIENT_EMAIL, CLIENT_PASSWORD)
            client.sendmail(CLIENT_EMAIL, [recipient], raw)

    def records(self, email: str, password: str) -> list[MailRecord]:
        client = imaplib.IMAP4(self.host, self.imap_port, timeout=5)
        try:
            client.login(email, password)
            status, _ = client.select("INBOX")
            if status != "OK":
                raise RuntimeError("Could not select the acceptance mailbox")
            status, data = client.uid("SEARCH", None, "ALL")
            if status != "OK":
                raise RuntimeError("Could not search the acceptance mailbox")
            records: list[MailRecord] = []
            for uid_bytes in (data[0] or b"").split():
                status, response = client.uid("FETCH", uid_bytes, "(FLAGS BODY.PEEK[])")
                if status != "OK":
                    raise RuntimeError("Could not fetch acceptance mail")
                item = next(
                    (
                        value
                        for value in response
                        if isinstance(value, tuple) and isinstance(value[1], bytes)
                    ),
                    None,
                )
                if item is None:
                    raise RuntimeError("Acceptance IMAP response contained no message")
                records.append(
                    MailRecord(
                        uid=uid_bytes.decode("ascii"),
                        raw=item[1],
                        seen=b"\\Seen" in item[0],
                    )
                )
            return records
        finally:
            try:
                client.logout()
            except Exception:
                client.shutdown()

    def take_one_unseen(self, email: str, password: str) -> bytes | None:
        unseen = [item for item in self.records(email, password) if not item.seen]
        if not unseen:
            return None
        if len(unseen) != 1:
            raise AssertionError("Expected exactly one new acceptance email")
        client = imaplib.IMAP4(self.host, self.imap_port, timeout=5)
        try:
            client.login(email, password)
            client.select("INBOX")
            status, _ = client.uid("STORE", unseen[0].uid, "+FLAGS.SILENT", r"(\Seen)")
            if status != "OK":
                raise RuntimeError("Could not acknowledge acceptance mail")
        finally:
            try:
                client.logout()
            except Exception:
                client.shutdown()
        return unseen[0].raw


class AgentContainerObserver:
    def __init__(self, data_root: Path) -> None:
        self.data_root = data_root.resolve()
        self.snapshots: list[dict] = []
        self.errors: list[str] = []
        self._changed = threading.Event()
        self._ready = threading.Event()
        self._docker = docker.from_env()
        self._client = self._docker.api
        self._stream = None
        self._thread = threading.Thread(
            target=self._watch,
            name="acceptance-agent-container-observer",
            daemon=True,
        )

    def start(self) -> None:
        self._thread.start()
        if not self._ready.wait(5):
            raise AssertionError("Docker event observer did not start")

    def _watch(self) -> None:
        try:
            self._stream = self._client.events(
                decode=True,
                filters={
                    "type": "container",
                    "event": "create",
                    "label": "com.eisledger.role=agent-job",
                },
            )
            self._ready.set()
            for event in self._stream:
                container_id = str(event.get("id") or "")
                try:
                    attrs = self._client.inspect_container(container_id)
                    mounts = attrs.get("Mounts", [])
                    sources = [
                        Path(item["Source"]).resolve()
                        for item in mounts
                        if item.get("Type") == "bind" and item.get("Source")
                    ]
                    if not any(
                        source == self.data_root or self.data_root in source.parents
                        for source in sources
                    ):
                        continue
                    self.snapshots.append(
                        {
                            "id": container_id,
                            "image": attrs["Config"]["Image"],
                            "environment": attrs["Config"].get("Env") or [],
                            "host_config": attrs["HostConfig"],
                            "mounts": mounts,
                        }
                    )
                except Exception as exc:
                    self.errors.append(type(exc).__name__)
                finally:
                    self._changed.set()
        except Exception as exc:
            self.errors.append(type(exc).__name__)
            self._ready.set()
            self._changed.set()

    def wait_for_count(self, count: int) -> list[dict] | None:
        def probe() -> list[dict] | None:
            if len(self.snapshots) >= count:
                return list(self.snapshots)
            if self.errors:
                raise AssertionError("Could not inspect an agent job container")
            return None

        return eventually(
            probe,
            description=f"{count} Docker agent job container observations",
        )

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
        self._docker.close()
        self._thread.join(timeout=2)


class AcceptanceStack:
    def __init__(self, tmp_path: Path) -> None:
        run_id = uuid.uuid4().hex[:12]
        self.project = f"eisledger_accept_{run_id}"
        self.data_root = (tmp_path / "data").resolve()
        self.data_root.mkdir()
        self.tls_root = (tmp_path / "tls").resolve()
        self.tls_root.mkdir()
        # The vault bind mount must exist before Compose starts; tenant workspaces
        # are still created exclusively by the orchestrator below this directory.
        (self.data_root / "tenants").mkdir()
        smtp_port, imap_port, orchestrator_port, vault_port = available_ports(4)
        self.smtp_port = smtp_port
        self.imap_port = imap_port
        self.orchestrator_url = f"http://127.0.0.1:{orchestrator_port}"
        self.vault_url = f"https://127.0.0.1:{vault_port}"
        self.images = {
            "orchestrator": f"eisledger-orchestrator-acceptance:{run_id}",
            "agent": f"eisledger-agent-acceptance:{run_id}",
            "vault": f"eisledger-vault-acceptance:{run_id}",
        }
        inherited_environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(
                ("EISLEDGER_", "CODEX_", "POSTGRES_", "PGPASSWORD")
            )
        }
        self.environment = {
            **inherited_environment,
            "COMPOSE_DISABLE_ENV_FILE": "1",
            "ACCEPTANCE_DATA_ROOT": str(self.data_root),
            "ACCEPTANCE_TLS_DIR": str(self.tls_root),
            "ACCEPTANCE_SMTP_PORT": str(smtp_port),
            "ACCEPTANCE_IMAP_PORT": str(imap_port),
            "ACCEPTANCE_ORCHESTRATOR_PORT": str(orchestrator_port),
            "ACCEPTANCE_VAULT_PORT": str(vault_port),
            "ACCEPTANCE_ORCHESTRATOR_IMAGE": self.images["orchestrator"],
            "ACCEPTANCE_AGENT_IMAGE": self.images["agent"],
            "ACCEPTANCE_VAULT_IMAGE": self.images["vault"],
        }

    @property
    def database_path(self) -> Path:
        return self.data_root / "control" / "eisledger.sqlite3"

    def compose(self, *arguments: str, check: bool = True) -> subprocess.CompletedProcess:
        command = [
            "docker",
            "compose",
            "--env-file",
            os.devnull,
            "--file",
            str(COMPOSE_FILE),
            "--project-name",
            self.project,
            *arguments,
        ]
        result = subprocess.run(
            command,
            cwd=REPOSITORY_ROOT,
            env=self.environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        if check and result.returncode != 0:
            output = result.stdout.replace(BOOKS_PASSWORD, "[synthetic-password]").replace(
                CLIENT_PASSWORD, "[synthetic-password]"
            )
            raise AssertionError(
                f"Acceptance Compose command failed: {' '.join(arguments)}\n{output[-12000:]}"
            )
        return result

    def validate_config(self) -> None:
        rendered = json.loads(
            self.compose("--profile", "build-only", "config", "--format", "json").stdout
        )
        services = rendered["services"]
        assert set(services) == {"agent-image", "mail", "orchestrator", "vault"}
        assert services["mail"]["image"] == GREENMAIL_IMAGE
        assert services["orchestrator"]["environment"]["EISLEDGER_ODOO_PROVISIONER"] == (
            "mock"
        )
        assert services["orchestrator"]["environment"]["EISLEDGER_AGENT_ENGINE"] == (
            "deterministic"
        )
        assert services["orchestrator"]["environment"]["EISLEDGER_AGENT_NETWORK"] == (
            "none"
        )
        assert services["orchestrator"]["environment"][
            "EISLEDGER_MAIL_AUTHENTICATION_MODE"
        ] == "authentication_results"
        assert services["orchestrator"]["environment"][
            "EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS"
        ] == "acceptance.receiver.example"
        assert services["orchestrator"]["environment"][
            "EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE"
        ] == "receiver_strips_forged"
        assert services["orchestrator"]["environment"]["EISLEDGER_AGENT_EGRESS_NETWORK"] == (
            ""
        )
        assert set(rendered["networks"]) == {"acceptance"}
        assert rendered["networks"]["acceptance"].get("internal", False) is False
        assert rendered["networks"]["acceptance"].get("external") is not True
        assert all(set(service.get("networks", {})) <= {"acceptance"} for service in services.values())
        serialized = json.dumps(rendered, sort_keys=True)
        assert "/srv/eisledger" not in serialized
        assert "traefik" not in serialized.lower()
        assert "postgres" not in serialized.lower()
        socket_users = []
        for name, service in services.items():
            for volume in service.get("volumes", []):
                if volume.get("source") == "/var/run/docker.sock":
                    socket_users.append(name)
        assert socket_users == ["orchestrator"]

    def start(self) -> None:
        certificate = subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-keyout",
                str(self.tls_root / "key.pem"),
                "-out",
                str(self.tls_root / "cert.pem"),
                "-days",
                "1",
                "-subj",
                "/CN=127.0.0.1",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        if certificate.returncode != 0:
            raise AssertionError(
                "Could not create the ephemeral acceptance TLS certificate: "
                + certificate.stderr[-2000:]
            )
        (self.tls_root / "key.pem").chmod(0o644)
        self.validate_config()
        pull = subprocess.run(
            ["docker", "pull", GREENMAIL_IMAGE],
            cwd=REPOSITORY_ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        if pull.returncode != 0:
            raise AssertionError(f"Could not pull pinned GreenMail image\n{pull.stdout[-6000:]}")
        inspect = subprocess.run(
            ["docker", "image", "inspect", GREENMAIL_IMAGE],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        assert inspect.returncode == 0
        assert GREENMAIL_DIGEST in inspect.stdout
        self.compose("build", "agent-image", "orchestrator", "vault")
        self.compose("up", "--detach", "--no-build", "mail", "orchestrator", "vault")

        mailbox = TestMailbox("127.0.0.1", self.smtp_port, self.imap_port)
        eventually(mailbox.ready, description="the GreenMail SMTP service", timeout=30)

        def orchestrator_ready() -> bool | None:
            response = httpx.get(f"{self.orchestrator_url}/health", timeout=1)
            if response.status_code != 200:
                return None
            health = response.json()
            mail = health.get("mail", {})
            if (
                health.get("agent_runtime") == "docker"
                and health.get("agent_engine") == "deterministic"
                and health.get("odoo_provisioner") == "mock"
                and mail.get("mode") == "imap_smtp"
                and mail.get("running") is True
                and mail.get("last_success_at")
            ):
                return True
            return None

        eventually(orchestrator_ready, description="the orchestrator mail worker", timeout=30)

        def vault_ready() -> bool | None:
            response = httpx.get(f"{self.vault_url}/health", timeout=1, verify=False)
            return True if response.status_code == 200 else None

        eventually(vault_ready, description="the vault gateway", timeout=30)
        self.assert_running_isolation()

    def assert_running_isolation(self) -> None:
        client = docker.from_env()
        try:
            containers = [
                item
                for item in client.containers.list(all=True)
                if item.labels.get("com.docker.compose.project") == self.project
            ]
            assert {item.labels.get("com.docker.compose.service") for item in containers} == {
                "mail",
                "orchestrator",
                "vault",
            }
            network_names: set[str] = set()
            socket_services: list[str] = []
            for container in containers:
                attrs = container.attrs
                network_names.update(attrs["NetworkSettings"]["Networks"])
                mounts = attrs.get("Mounts", [])
                if any(item.get("Source") == "/var/run/docker.sock" for item in mounts):
                    socket_services.append(
                        str(container.labels.get("com.docker.compose.service"))
                    )
                environment = attrs["Config"].get("Env") or []
                assert not any(item.startswith(("POSTGRES_", "PGPASSWORD=")) for item in environment)
            assert socket_services == ["orchestrator"]
            assert network_names == {f"{self.project}_acceptance"}
            network = client.networks.get(f"{self.project}_acceptance")
            assert network.attrs["Internal"] is False
            assert network.attrs["Labels"]["com.docker.compose.project"] == self.project
        finally:
            client.close()

    def rows(self, query: str, parameters: tuple = ()) -> list[dict]:
        connection = sqlite3.connect(self.database_path, timeout=1)
        connection.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in connection.execute(query, parameters).fetchall()]
        finally:
            connection.close()

    def dump_diagnostics(self) -> None:
        for arguments in (("ps", "--all"), ("logs", "--no-color", "--tail", "300")):
            result = self.compose(*arguments, check=False)
            output = result.stdout.replace(BOOKS_PASSWORD, "[synthetic-password]").replace(
                CLIENT_PASSWORD, "[synthetic-password]"
            )
            sys.stderr.write(
                f"\n[container acceptance: docker compose {' '.join(arguments)}]\n"
                f"{output[-20000:]}\n"
            )

    def cleanup(self) -> None:
        self.compose(
            "down",
            "--volumes",
            "--remove-orphans",
            "--timeout",
            "10",
            check=False,
        )
        for image in self.images.values():
            subprocess.run(
                ["docker", "image", "rm", image],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )


@contextlib.contextmanager
def running_stack(tmp_path: Path) -> Iterator[AcceptanceStack]:
    stack = AcceptanceStack(tmp_path)
    try:
        stack.start()
        yield stack
    except BaseException:
        stack.dump_diagnostics()
        raise
    finally:
        stack.cleanup()


def assert_agent_boundary(snapshot: dict, stack: AcceptanceStack) -> None:
    assert snapshot["image"] == stack.images["agent"]
    host_config = snapshot["host_config"]
    assert host_config["NetworkMode"] == "none"
    assert host_config["ReadonlyRootfs"] is True
    assert host_config["CapDrop"] == ["ALL"]
    assert "no-new-privileges:true" in host_config["SecurityOpt"]

    mounts = {item["Destination"]: item for item in snapshot["mounts"]}
    assert set(mounts) == {"/run/job", "/workspace"}
    assert mounts["/run/job"]["RW"] is True
    assert mounts["/workspace"]["RW"] is True
    for mount in mounts.values():
        source = Path(mount["Source"]).resolve()
        assert stack.data_root in source.parents
    assert "/var/run/docker.sock" not in {item["Source"] for item in mounts.values()}
    assert "/run/secrets/odoo.json" not in mounts

    environment = snapshot["environment"]
    assert "EISLEDGER_AGENT_ENGINE=deterministic" in environment
    assert "EISLEDGER_WORKSPACE=/workspace" in environment
    forbidden = ("CODEX_HOME=", "EISLEDGER_ODOO_SECRET=", "POSTGRES_", "PGPASSWORD=")
    assert not any(item.startswith(forbidden) for item in environment)


@pytest.mark.skipif(
    not RUN_CONTAINER_ACCEPTANCE,
    reason="set EISLEDGER_RUN_CONTAINER_ACCEPTANCE=1 to run container acceptance",
)
def test_container_customer_journey(tmp_path: Path) -> None:
    with running_stack(tmp_path) as stack:
        mailbox = TestMailbox("127.0.0.1", stack.smtp_port, stack.imap_port)
        observer = AgentContainerObserver(stack.data_root)
        observer.start()
        first_message_id = "<container-first@example.test>"
        first_raw = raw_mail(
            first_message_id,
            subject="Container supplier invoice",
            text="Please review the attached supplier invoice.\n",
        )

        try:
            # Unknown customer: SMTP -> IMAP adapter -> durable onboarding -> SMTP.
            mailbox.send(first_raw)
            verification_raw = eventually(
                lambda: mailbox.take_one_unseen(CLIENT_EMAIL, CLIENT_PASSWORD),
                description="the verification email",
                timeout=30,
            )
            verification = parsed(verification_raw)
            verification_message_id = str(verification["Message-ID"])
            assert str(verification["In-Reply-To"]) == first_message_id
            assert "Reply to this email to confirm your address" in plaintext(
                verification_raw
            )

            assert stack.rows("SELECT COUNT(*) AS count FROM tenants")[0]["count"] == 0
            assert stack.rows("SELECT COUNT(*) AS count FROM jobs")[0]["count"] == 0
            onboarding = stack.rows(
                "SELECT * FROM onboarding_inbound_messages WHERE external_message_id = ?",
                (first_message_id,),
            )
            assert len(onboarding) == 1
            assert onboarding[0]["kind"] == "original"
            preserved_onboarding = stack.data_root / onboarding[0]["raw_path"]
            onboarding_mail = parsed(preserved_onboarding.read_bytes())
            assert str(onboarding_mail["Message-ID"]) == first_message_id
            attachment = next(onboarding_mail.iter_attachments())
            assert attachment.get_payload(decode=True) == b"synthetic container acceptance invoice"

            # Proper same-address thread reply releases the original exactly once.
            verification_reply_id = "<container-verification@example.test>"
            mailbox.send(
                raw_mail(
                    verification_reply_id,
                    subject="Re: Confirm your email for Eisledger",
                    text="Confirmed.\n",
                    in_reply_to=verification_message_id,
                    attachment=False,
                )
            )

            def first_job_succeeded() -> dict | None:
                rows = stack.rows(
                    """SELECT jobs.*, messages.external_message_id
                       FROM jobs JOIN messages ON messages.id = jobs.message_id
                       WHERE messages.external_message_id = ?""",
                    (first_message_id,),
                )
                if not rows or rows[0]["status"] not in {"succeeded", "failed"}:
                    return None
                if rows[0]["status"] == "failed":
                    raise AssertionError("The first container agent job failed")
                return rows[0]

            first_job = eventually(
                first_job_succeeded,
                description="the first Docker agent job",
            )
            snapshots = observer.wait_for_count(1)
            assert_agent_boundary(snapshots[0], stack)

            tenants = stack.rows("SELECT * FROM tenants")
            assert len(tenants) == 1
            tenant = tenants[0]
            assert re.fullmatch(r"tnt_[a-f0-9]{20}", tenant["id"])
            assert first_job["tenant_id"] == tenant["id"]
            assert stack.rows("SELECT COUNT(*) AS count FROM jobs")[0]["count"] == 1
            assert stack.rows("SELECT COUNT(*) AS count FROM messages")[0]["count"] == 1
            assert stack.rows(
                "SELECT COUNT(*) AS count FROM audit_events "
                "WHERE event_type = 'verification.completed'"
            )[0]["count"] == 1
            released = stack.rows(
                "SELECT * FROM onboarding_inbound_messages WHERE external_message_id = ?",
                (first_message_id,),
            )[0]
            assert released["released_at"] is not None

            workspace = stack.data_root / tenant["workspace"]
            tenant_directories = [
                item for item in (stack.data_root / "tenants").iterdir() if item.is_dir()
            ]
            assert tenant_directories == [workspace.parent]
            marker_path = workspace / "odoo" / "provisioning.json"
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
            assert marker["mode"] == "mock"
            assert marker["database"] == tenant["odoo_database"]

            # One ordinary threaded reply carries the initial vault footer.
            agent_raw = eventually(
                lambda: mailbox.take_one_unseen(CLIENT_EMAIL, CLIENT_PASSWORD),
                description="the first agent reply",
                timeout=30,
            )
            agent_reply = parsed(agent_raw)
            agent_body = plaintext(agent_raw)
            assert str(agent_reply["In-Reply-To"]) == first_message_id
            assert agent_body.count("View your read-only Eisledger vault:") == 1
            assert "\n---\nView your read-only Eisledger vault:\n" in agent_body
            match = VAULT_URL.search(agent_body)
            if match is None:
                raise AssertionError("The first agent reply had no vault magic link")
            token = match.group(1)
            token_bytes = token.encode("ascii")

            client_records = mailbox.records(CLIENT_EMAIL, CLIENT_PASSWORD)
            assert len(client_records) == 2
            outbounds = stack.rows("SELECT * FROM outbound_deliveries WHERE purpose = 'accounting'")
            assert len(outbounds) == 1
            assert outbounds[0]["job_id"] == first_job["id"]
            assert outbounds[0]["delivery_status"] == "sent"
            assert stack.rows("SELECT COUNT(*) AS count FROM outbound_deliveries WHERE purpose = 'vault'")[0][
                "count"
            ] == 0

            raw_job = stack.rows("SELECT result_json FROM jobs WHERE id = ?", (first_job["id"],))[0]
            require_secret(
                token not in raw_job["result_json"],
                "A vault token leaked into jobs.result_json",
            )
            require_secret(
                token not in outbounds[0]["body"],
                "A vault token leaked into outbound_messages.body",
            )
            links = stack.rows("SELECT * FROM vault_magic_links")
            assert len(links) == 1
            link = links[0]
            require_secret(
                link["token_hash"] == hashlib.sha256(token_bytes).hexdigest(),
                "The vault link was not stored as the expected hash",
            )
            require_secret(
                all(token not in str(value) for value in link.values()),
                "A plaintext vault token leaked into vault_magic_links",
            )
            token_locations = [
                path.resolve()
                for path in stack.data_root.rglob("*")
                if path.is_file() and token_bytes in path.read_bytes()
            ]
            assert token_locations == [(workspace / outbounds[0]["raw_path"]).resolve()]
            assert token_locations[0].suffix == ".eml"

            # Redeem the emitted URL through the actual vault container.
            with httpx.Client(
                follow_redirects=False, timeout=5, verify=False
            ) as vault_client:
                inspected = vault_client.get(match.group(0))
                assert inspected.status_code == 303
                assert inspected.headers["location"] == "/vault/open?state=active"
                exchanged = vault_client.post(f"{stack.vault_url}/vault/session")
                assert exchanged.status_code == 303
                assert exchanged.headers["location"] == "/vault/app"
                session = vault_client.cookies.get("__Host-eisledger_vault")
                require_secret(session is not None, "Vault did not establish a client session")
                tenant_view = vault_client.get(f"{stack.vault_url}/vault/")
                assert tenant_view.status_code == 200
                view = tenant_view.json()
                assert view["sections"]["grand_livre"] == "available"

            sessions = stack.rows("SELECT * FROM vault_sessions")
            assert len(sessions) == 1
            assert sessions[0]["tenant_id"] == tenant["id"]
            assert sessions[0]["routing_email"] == CLIENT_EMAIL
            require_secret(
                sessions[0]["session_hash"]
                == hashlib.sha256((session or "").encode()).hexdigest(),
                "The vault session was not stored as the expected hash",
            )
            assert stack.rows("SELECT status FROM vault_magic_links")[0]["status"] == "used"

            # A later known-client message reuses the tenant, workspace, and database.
            later_message_id = "<container-follow-up@example.test>"
            later_raw = raw_mail(
                later_message_id,
                subject="Second container supplier invoice",
                text="Please review this later invoice too.\n",
            )
            mailbox.send(later_raw)

            def second_job_succeeded() -> dict | None:
                rows = stack.rows(
                    """SELECT jobs.*, messages.external_message_id
                       FROM jobs JOIN messages ON messages.id = jobs.message_id
                       WHERE messages.external_message_id = ?""",
                    (later_message_id,),
                )
                if not rows or rows[0]["status"] not in {"succeeded", "failed"}:
                    return None
                if rows[0]["status"] == "failed":
                    raise AssertionError("The second container agent job failed")
                return rows[0]

            second_job = eventually(
                second_job_succeeded,
                description="the second Docker agent job",
            )
            snapshots = observer.wait_for_count(2)
            assert_agent_boundary(snapshots[1], stack)
            second_raw = eventually(
                lambda: mailbox.take_one_unseen(CLIENT_EMAIL, CLIENT_PASSWORD),
                description="the second agent reply",
                timeout=30,
            )
            second_reply = parsed(second_raw)
            assert str(second_reply["In-Reply-To"]) == later_message_id
            assert second_job["tenant_id"] == tenant["id"]

            tenants_after_second = stack.rows("SELECT * FROM tenants")
            assert len(tenants_after_second) == 1
            assert tenants_after_second[0]["odoo_database"] == tenant["odoo_database"]
            assert tenants_after_second[0]["workspace"] == tenant["workspace"]
            assert stack.rows("SELECT COUNT(*) AS count FROM jobs")[0]["count"] == 2
            assert stack.rows("SELECT COUNT(*) AS count FROM outbound_deliveries WHERE purpose = 'accounting'")[0]["count"] == 2
            assert stack.rows("SELECT COUNT(*) AS count FROM verification_challenges")[0][
                "count"
            ] == 1
            assert stack.rows("SELECT COUNT(*) AS count FROM vault_magic_links")[0]["count"] == 1
            assert stack.rows("SELECT COUNT(*) AS count FROM outbound_deliveries WHERE purpose = 'vault'")[0][
                "count"
            ] == 0
            assert len(mailbox.records(CLIENT_EMAIL, CLIENT_PASSWORD)) == 3

            # A duplicate SMTP delivery is consumed but cannot create more work.
            mailbox.send(later_raw)

            def duplicate_consumed() -> bool | None:
                matching = [
                    item
                    for item in mailbox.records(BOOKS_EMAIL, BOOKS_PASSWORD)
                    if str(parsed(item.raw)["Message-ID"]) == later_message_id
                ]
                if len(matching) < 2 or not all(item.seen for item in matching):
                    return None
                return True

            eventually(
                duplicate_consumed,
                description="the duplicate Message-ID to be acknowledged",
                timeout=30,
            )
            assert stack.rows("SELECT COUNT(*) AS count FROM messages")[0]["count"] == 2
            assert stack.rows("SELECT COUNT(*) AS count FROM jobs")[0]["count"] == 2
            assert stack.rows("SELECT COUNT(*) AS count FROM outbound_deliveries WHERE purpose = 'accounting'")[0]["count"] == 2
            assert stack.rows("SELECT COUNT(*) AS count FROM verification_challenges")[0][
                "count"
            ] == 1
            assert len(mailbox.records(CLIENT_EMAIL, CLIENT_PASSWORD)) == 3
            assert len(observer.snapshots) == 2
        finally:
            observer.close()
