from __future__ import annotations

import json
import os
import socket
import socketserver
import stat
import threading
from pathlib import Path
from typing import Any

from .vault import VaultService

MAX_REQUEST_BYTES = 16 * 1024
MAX_RESPONSE_BYTES = 64 * 1024


class VaultControlServer:
    """Tiny local boundary: the public gateway never opens the control database."""

    def __init__(self, path: Path, vault: VaultService):
        self.path = path
        self.vault = vault
        self._server: socketserver.ThreadingUnixStreamServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            if not stat.S_ISSOCK(self.path.stat().st_mode):
                raise ValueError("Vault control path exists and is not a socket")
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            probe.settimeout(0.2)
            try:
                probe.connect(str(self.path))
            except OSError:
                pass
            else:
                raise RuntimeError("Vault control socket is already active")
            finally:
                probe.close()
            self.path.unlink()
        vault = self.vault

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                raw = self.rfile.readline(MAX_REQUEST_BYTES + 1)
                if len(raw) > MAX_REQUEST_BYTES or not raw.endswith(b"\n"):
                    self._send({"ok": False, "error": "invalid_request"})
                    return
                try:
                    request = json.loads(raw)
                    response = dispatch(vault, request)
                except Exception:
                    response = {"ok": False, "error": "request_failed"}
                self._send(response)

            def _send(self, response: dict[str, Any]) -> None:
                self.wfile.write(json.dumps(response, separators=(",", ":")).encode() + b"\n")

        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True

        self._server = Server(str(self.path), Handler)
        # Access is restricted by the private Compose volume mount. The gateway
        # runs with a distinct uid and needs no shared host group configuration.
        os.chmod(self.path, 0o666)
        self._thread = threading.Thread(
            target=self._server.serve_forever, name="vault-control", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        if self._thread:
            self._thread.join(timeout=5)
        if self.path.exists() and stat.S_ISSOCK(self.path.stat().st_mode):
            self.path.unlink()


def dispatch(vault: VaultService, request: dict[str, Any]) -> dict[str, Any]:
    operation = request.get("operation")
    if operation == "subscription_status":
        import hashlib
        from .contributors import owner_session
        from .subscription_usage import SubscriptionUsage
        session = str(request.get('session') or '')
        with vault.store.connect() as db:
            owner = owner_session(db, hashlib.sha256(session.encode()).hexdigest())
        if not owner:
            return {'ok': False, 'error': 'owner_required'}
        meter = SubscriptionUsage(vault.store, vault.workspaces,
                                  vault.settings.free_usage_budget_usd,
                                  vault.settings.agent_engine,
                                  vault.settings.subscription_enforcement)
        return {'ok': True, 'subscription': meter.status(owner['tenant_id'])}
    if operation in {"filing_handoff_context", "filing_handoff_start"}:
        from .filing_handoff import request_handoff
        return request_handoff(vault, str(request.get('session') or ''),
                               operation.removeprefix('filing_handoff_'), str(request.get('case_id') or ''),
                               **{key: request.get(key, '') for key in ('csrf_token', 'idempotency_token', 'expected_version')})
    if operation in {"contributors_list", "contributors_add", "contributors_remove"}:
        return vault.contributors.request(
            str(request.get("session") or ""), operation.removeprefix("contributors_"),
            **{key: request.get(key, "") for key in ("email", "label", "id", "csrf_token")},
        )
    if operation == "inspect":
        return {"ok": True, **vault.inspect_link(str(request.get("token") or ""))}
    if operation == "exchange":
        result = vault.exchange_grant(str(request.get("grant") or ""))
        return {"ok": result is not None, **(result or {})}
    if operation == "resend":
        vault.resend(str(request.get("grant") or "") or None)
        return {"ok": True}
    if operation == "session":
        result = vault.validate_session(str(request.get("session") or ""))
        return {"ok": result is not None, **(result or {})}
    if operation == "logout":
        vault.end_session(str(request.get("session") or ""))
        return {"ok": True}
    return {"ok": False, "error": "unknown_operation"}


class VaultControlClient:
    def __init__(self, path: Path, timeout: float = 3):
        self.path = path
        self.timeout = timeout

    def call(self, operation: str, **values: str) -> dict[str, Any]:
        request = json.dumps({"operation": operation, **values}, separators=(",", ":"))
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(self.timeout)
            client.connect(str(self.path))
            client.sendall(request.encode() + b"\n")
            raw = b""
            while not raw.endswith(b"\n") and len(raw) <= MAX_RESPONSE_BYTES:
                chunk = client.recv(4096)
                if not chunk:
                    break
                raw += chunk
        if len(raw) > MAX_RESPONSE_BYTES:
            raise RuntimeError("Vault control response is too large")
        response = json.loads(raw)
        if not isinstance(response, dict):
            raise RuntimeError("Invalid vault control response")
        return response
