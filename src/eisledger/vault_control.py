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

# Stripe webhook bodies are forwarded raw for signature verification.
MAX_REQUEST_BYTES = 640 * 1024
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
    if operation in {"billing_status", "billing_checkout", "billing_portal", "billing_service"}:
        return billing_request(vault, operation.removeprefix("billing_"), str(request.get("session") or ""),
                               str(request.get("csrf_token") or ""), request.get("service_input"))
    if operation == "stripe_webhook":
        return stripe_webhook(vault, str(request.get("payload") or ""), str(request.get("signature") or ""))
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


def billing_csrf(session: str) -> str:
    import hashlib
    import hmac
    return hmac.new(session.encode(), b"vault-billing-v1", hashlib.sha256).hexdigest()


def _usage(vault):
    if vault.subscription_usage is not None:
        return vault.subscription_usage
    from .subscription_usage import SubscriptionUsage
    return SubscriptionUsage(vault.store, vault.workspaces, vault.settings.free_usage_budget_usd,
                             vault.settings.agent_engine, vault.settings.subscription_enforcement)


def billing_request(vault, action: str, session: str, csrf: str, service_input=None) -> dict[str, Any]:
    """Owner-only billing context and Stripe redirects. Never grants an entitlement."""
    import hashlib
    import hmac
    from urllib.parse import urlsplit
    from .contributors import owner_session
    from .stripe_billing import StripeBilling
    with vault.store.connect() as db:
        owner = owner_session(db, hashlib.sha256(session.encode()).hexdigest())
    if not owner:
        return {"ok": False, "error": "owner_required"}
    usage = _usage(vault)
    billing = StripeBilling(vault, usage)
    tenant_id = owner["tenant_id"]
    from .service_billing import ServiceBilling
    services = ServiceBilling(billing)
    if action == "status":
        public = urlsplit(vault.settings.vault_base_url or "")
        origin = f"{public.scheme}://{public.netloc}" if public.scheme in {"http", "https"} and public.netloc else None
        return {"ok": True, "subscription": usage.status(tenant_id), "billing": billing.status(tenant_id),
                "csrf_token": billing_csrf(session), "origin": origin, "services": services.context(tenant_id)}
    if not hmac.compare_digest(csrf.encode(), billing_csrf(session).encode()):
        return {"ok": False, "error": "invalid_csrf"}
    try:
        if action == 'service':
            if not isinstance(service_input, dict) or set(service_input) != {'service','period','quantity','terms'}:
                return {'ok': False, 'error': 'invalid_service_input'}
            url = services.start(tenant_id, owner['routing_email'], **service_input)
        else:
            url = billing.start_checkout(tenant_id) if action == "checkout" else billing.portal(tenant_id)
    except ValueError as exc:
        reason = str(exc) if str(exc) in {"billing_unavailable", "already_subscribed", "service_unavailable", "invalid_service_input", "service_already_paid", "service_quantity_conflict", "service_checkout_expired", "service_checkout_unknown"} else "billing_failed"
        return {"ok": False, "error": reason}
    return {"ok": True, "redirect": url}


def stripe_webhook(vault, payload: str, signature: str) -> dict[str, Any]:
    from .stripe_billing import StripeBilling
    try:
        result = StripeBilling(vault, _usage(vault)).handle_webhook(payload.encode(), signature)
    except (ValueError, KeyError, TypeError):
        return {"ok": False, "error": "webhook_rejected"}
    if result["resume"] and vault.job_scheduler is not None:
        vault.job_scheduler(result["resume"])
    return {"ok": True, "duplicate": result["duplicate"]}


class VaultControlClient:
    def __init__(self, path: Path, timeout: float = 3):
        self.path = path
        self.timeout = timeout

    # These wait on the Stripe API inside the control plane.
    SLOW_OPERATIONS = {"billing_checkout", "billing_portal", "billing_service", "stripe_webhook"}

    def call(self, operation: str, **values: str) -> dict[str, Any]:
        request = json.dumps({"operation": operation, **values}, separators=(",", ":"))
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(max(self.timeout, 45) if operation in self.SLOW_OPERATIONS else self.timeout)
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
