"""Private socket between the public review gateway and the orchestrator.

Mirrors the vault control boundary: the gateway never opens the control
database, tenant Odoo credentials or the mailbox.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import socket
import socketserver
import stat
import threading
from pathlib import Path
from typing import Any

from .review_service import ReviewError, ReviewService

MAX_REQUEST_BYTES = 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
SWEEP_SECONDS = 60
log = logging.getLogger(__name__)


def dispatch(review: ReviewService, request: dict[str, Any]) -> dict[str, Any]:
    operation = request.get("operation")
    value = lambda key: request.get(key)  # noqa: E731
    try:
        if operation == "register_client":
            return {"ok": True, "result": review.register_client(value("client_name"), value("redirect_uris"))}
        if operation == "authorize_context":
            return {"ok": True, "result": review.authorize_context(dict(value("params") or {}))}
        if operation == "login":
            return {"ok": True, "result": review.login(dict(value("params") or {}), value("email"),
                                                       value("password"), value("totp"))}
        if operation == "token":
            return {"ok": True, "result": review.token(dict(value("form") or {}))}
        if operation == "revoke":
            review.revoke(str(value("token") or ""))
            return {"ok": True, "result": {}}
        if operation == "whoami":
            return {"ok": True, "result": review.whoami(value("access_token"))}
        if operation == "tools_list":
            return {"ok": True, "result": review.tools_for(value("access_token"))}
        if operation == "tools_call":
            return {"ok": True, "result": review.call_tool(value("access_token"), value("name"), value("arguments"))}
        if operation == "download":
            result = review.download(value("token"))
            return {"ok": True, "result": {"filename": result["filename"], "content_type": result["content_type"],
                                           "data": base64.b64encode(result["data"]).decode()}}
        if operation == "attestation_context":
            return {"ok": True, "result": review.attestation_context(value("token"))}
        if operation == "attest":
            return {"ok": True, "result": review.attest(value("token"), value("password"), value("totp"))}
    except ReviewError as exc:
        return {"ok": False, "error": str(exc)[:500]}
    except Exception as exc:  # Never echo internal details over the boundary.
        log.exception("review control operation failed")
        return {"ok": False, "error": f"request_failed:{type(exc).__name__}"}
    return {"ok": False, "error": "unknown_operation"}


class ReviewControlServer:
    def __init__(self, path: Path, review: ReviewService):
        self.path = path
        self.review = review
        self._server: socketserver.ThreadingUnixStreamServer | None = None
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            if not stat.S_ISSOCK(self.path.stat().st_mode):
                raise ValueError("Review control path exists and is not a socket")
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            probe.settimeout(0.2)
            try:
                probe.connect(str(self.path))
            except OSError:
                pass
            else:
                raise RuntimeError("Review control socket is already active")
            finally:
                probe.close()
            self.path.unlink()
        review = self.review

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                raw = self.rfile.readline(MAX_REQUEST_BYTES + 1)
                if len(raw) > MAX_REQUEST_BYTES or not raw.endswith(b"\n"):
                    response = {"ok": False, "error": "invalid_request"}
                else:
                    try:
                        response = dispatch(review, json.loads(raw))
                    except ValueError:
                        response = {"ok": False, "error": "invalid_request"}
                encoded = json.dumps(response, separators=(",", ":"), default=str).encode()
                if len(encoded) > MAX_RESPONSE_BYTES:
                    encoded = b'{"ok":false,"error":"response_too_large"}'
                self.wfile.write(encoded + b"\n")

        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True

        self._server = Server(str(self.path), Handler)
        os.chmod(self.path, 0o666)  # Access is bounded by the private Compose volume.
        self.review.mail.recover()
        serve = threading.Thread(target=self._server.serve_forever, name="review-control", daemon=True)
        sweep = threading.Thread(target=self._sweep, name="review-sweep", daemon=True)
        self._threads = [serve, sweep]
        for thread in self._threads:
            thread.start()

    def _sweep(self) -> None:
        while not self._stop.is_set():
            try:
                self.review.sync_cases()
                self.review.sweep()
                self.review.notify()
            except Exception:
                log.exception("review sweep failed")
            self._stop.wait(SWEEP_SECONDS)

    def stop(self) -> None:
        self._stop.set()
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        for thread in self._threads:
            thread.join(timeout=5)
        if self.path.exists() and stat.S_ISSOCK(self.path.stat().st_mode):
            self.path.unlink()


class ReviewControlClient:
    def __init__(self, path: Path, timeout: float = 330):
        self.path = path
        self.timeout = timeout

    def call(self, operation: str, **values: Any) -> dict[str, Any]:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(self.timeout)
        try:
            connection.connect(str(self.path))
            connection.sendall(json.dumps({"operation": operation, **values}).encode() + b"\n")
            chunks, size = [], 0
            while True:
                chunk = connection.recv(1024 * 1024)
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if chunk.endswith(b"\n") or size > MAX_RESPONSE_BYTES:
                    break
        finally:
            connection.close()
        data = b"".join(chunks)
        if not data.endswith(b"\n"):
            return {"ok": False, "error": "control_unavailable"}
        return json.loads(data)
