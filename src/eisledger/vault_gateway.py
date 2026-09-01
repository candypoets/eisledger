from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from .vault_control import VaultControlClient

OPAQUE_ID = re.compile(r"^[a-z]+_[a-f0-9]{20}$")
HANDLE = re.compile(r"^[a-z]+_[a-f0-9]{24}$")
SESSION_COOKIE = "__Host-eisledger_vault"
GRANT_COOKIE = "__Host-eisledger_vault_grant"


class ControlClient(Protocol):
    def call(self, operation: str, **values: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class VaultGatewaySettings:
    projection_root: Path
    control_socket: Path

    @classmethod
    def from_env(cls) -> "VaultGatewaySettings":
        return cls(
            projection_root=Path(
                os.getenv("EISLEDGER_VAULT_PUBLIC_ROOT", "/srv/eisledger/vault-public")
            ),
            control_socket=Path(
                os.getenv("EISLEDGER_VAULT_CONTROL_SOCKET", "/run/eisledger/vault.sock")
            ),
        )


def create_vault_app(
    settings: VaultGatewaySettings | None = None,
    control: ControlClient | None = None,
) -> FastAPI:
    settings = settings or VaultGatewaySettings.from_env()
    control = control or VaultControlClient(settings.control_socket)
    application = FastAPI(title="Eisledger Vault", docs_url=None, redoc_url=None)

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @application.get("/health")
    def health() -> Response:
        try:
            control.call("session", session="")
            control_ready = True
        except Exception:
            control_ready = False
        projection_ready = settings.projection_root.is_dir()
        ready = control_ready and projection_ready
        return JSONResponse(
            {
                "status": "ok" if ready else "degraded",
                "control": "ready" if control_ready else "unavailable",
                "projections": "ready" if projection_ready else "unavailable",
            },
            status_code=200 if ready else 503,
        )

    @application.get("/", response_class=HTMLResponse)
    def home() -> str:
        return """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content=\"width=device-width,initial-scale=1\"><title>Eisledger vault</title>
<style>body{font:18px system-ui;max-width:42rem;margin:12vh auto;padding:1.5rem;color:#17211b}
p{line-height:1.55}</style><main><h1>Eisledger vault</h1>
<p>Your vault is a read-only view of your accounting information. Use the private link
sent by Eisledger, or email Eisledger to request access or any accounting action.</p></main></html>"""

    @application.get("/v/{token}")
    def inspect(token: str) -> Response:
        result = control.call("inspect", token=token)
        state = str(result.get("state") or "invalid")
        if state not in {"active", "expired", "used", "revoked", "superseded"}:
            state = "invalid"
        response = RedirectResponse(f"/vault/open?state={state}", status_code=303)
        grant = result.get("grant")
        if grant:
            _set_cookie(
                response,
                GRANT_COOKIE,
                str(grant),
                max_age=int(result.get("grant_max_age") or 300),
            )
        return response

    @application.get("/vault/open", response_class=HTMLResponse)
    def open_page(state: str = "invalid") -> str:
        if state == "active":
            return _page(
                "Open your Eisledger vault",
                "This is a read-only view of your accounting information.",
                "/vault/session",
                "Open vault",
            )
        return _page(
            "This link is no longer available",
            "Request a fresh link. If this address is eligible, Eisledger will email it immediately.",
            "/vault/access/resend",
            "Send a fresh link",
        )

    @application.post("/vault/session")
    def establish_session(
        grant: str | None = Cookie(default=None, alias=GRANT_COOKIE),
    ) -> Response:
        result = control.call("exchange", grant=grant or "")
        if not result.get("ok") or not result.get("session"):
            return RedirectResponse("/vault/open?state=used", status_code=303)
        response = RedirectResponse("/vault/", status_code=303)
        _set_cookie(
            response,
            SESSION_COOKIE,
            str(result["session"]),
            max_age=int(result.get("session_max_age") or 8 * 3600),
        )
        response.delete_cookie(GRANT_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    @application.post("/vault/access/resend", response_class=HTMLResponse)
    def resend(grant: str | None = Cookie(default=None, alias=GRANT_COOKIE)) -> Response:
        control.call("resend", grant=grant or "")
        response = HTMLResponse(
            _confirmation_page(),
            status_code=202,
        )
        response.delete_cookie(GRANT_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    def authorized(session: str | None) -> dict[str, Any]:
        if not session:
            raise HTTPException(status_code=401, detail="A current magic-link session is required")
        result = control.call("session", session=session)
        if not result.get("ok") or not OPAQUE_ID.fullmatch(str(result.get("subject_id") or "")):
            raise HTTPException(status_code=401, detail="A current magic-link session is required")
        return result

    @application.get("/vault/")
    def index(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_file(root, _view(manifest, "index"))

    @application.get("/vault/grand-livre")
    def grand_livre(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_file(root, _view(manifest, "grand_livre"))

    @application.get("/vault/documents")
    def documents(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_file(root, _view(manifest, "documents"))

    @application.get("/vault/tva")
    def tva(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_file(root, _view(manifest, "tva"))

    @application.get("/vault/year-end")
    def year_end(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_file(root, _view(manifest, "year_end"))

    @application.get("/vault/accounts/{handle}")
    def account(
        handle: str,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        if not HANDLE.fullmatch(handle):
            raise HTTPException(status_code=404)
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        relative = manifest.get("accounts", {}).get(handle)
        if not relative:
            raise HTTPException(status_code=404)
        return _json_file(root, relative)

    @application.get("/vault/downloads/{handle}")
    def download(
        handle: str,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        subject = authorized(session)["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        item = manifest.get("downloads", {}).get(handle)
        if not item:
            raise HTTPException(status_code=404)
        path = _safe_file(root, item["path"])
        digest = _file_hash(path)
        if item.get("sha256") and item["sha256"] != digest:
            raise HTTPException(status_code=503, detail="Vault view is not ready")
        response = FileResponse(
            path,
            media_type=item["content_type"],
            filename=item["filename"],
        )
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["ETag"] = f'"{digest}"'
        return response

    @application.post("/vault/logout")
    def logout(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        if session:
            control.call("logout", session=session)
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    return application


def _projection(public_root: Path, subject: str) -> tuple[Path, dict[str, Any]]:
    subject_root = public_root / "subjects" / subject
    pointer = _load_json(_safe_file(subject_root, "current.json"))
    version = str(pointer.get("version") or "")
    if not OPAQUE_ID.fullmatch(version):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    root = subject_root / "versions" / version
    manifest_path = _safe_file(root, "manifest.json")
    manifest_bytes = manifest_path.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != pointer.get("manifest_sha256"):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    manifest = json.loads(manifest_bytes)
    if manifest.get("subject") != subject or manifest.get("projection") != version:
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    return root, manifest


def _safe_file(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or relative.startswith(("/", ".")):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    resolved_root = root.resolve()
    path = (root / relative).resolve()
    if resolved_root not in path.parents or not path.is_file():
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    return path


def _view(manifest: dict[str, Any], name: str) -> str:
    views = manifest.get("views")
    relative = views.get(name) if isinstance(views, dict) else None
    if not isinstance(relative, str):
        raise HTTPException(status_code=503, detail="Vault view requires a fresh projection")
    return relative


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Vault view is not ready") from exc
    if not isinstance(value, dict):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    return value


def _json_file(root: Path, relative: str) -> Response:
    path = _safe_file(root, relative)
    response = FileResponse(path, media_type="application/json")
    response.headers["Cache-Control"] = "private, no-cache"
    response.headers["ETag"] = f'"{_file_hash(path)}"'
    return response


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _page(title: str, explanation: str, action: str, label: str) -> str:
    return f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content=\"width=device-width,initial-scale=1\"><title>{title}</title>
<style>body{{font:18px system-ui;max-width:42rem;margin:12vh auto;padding:1.5rem;color:#17211b}}
button{{font:inherit;padding:.7rem 1rem}}p{{line-height:1.55}}</style>
<main><h1>{title}</h1><p>{explanation}</p><form method=post action=\"{action}\">
<button type=submit>{label}</button></form></main></html>"""


def _confirmation_page() -> str:
    return _page(
        "Check your email",
        "If this link belongs to a verified Eisledger address, a fresh link is on its way.",
        "/vault/access/resend",
        "Send again",
    )


app = create_vault_app()
