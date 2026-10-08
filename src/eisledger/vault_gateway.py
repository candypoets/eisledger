from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from urllib.parse import parse_qs
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import vault_ui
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
    workspace_root: Path | None = None
    contact_email: str | None = None

    @property
    def resolved_workspace_root(self) -> Path:
        return self.workspace_root or self.projection_root.parent / "tenants"

    @classmethod
    def from_env(cls) -> "VaultGatewaySettings":
        return cls(
            projection_root=Path(
                os.getenv("EISLEDGER_VAULT_PUBLIC_ROOT", "/srv/eisledger/vault-public")
            ),
            control_socket=Path(
                os.getenv("EISLEDGER_VAULT_CONTROL_SOCKET", "/run/eisledger/vault.sock")
            ),
            workspace_root=Path(
                os.getenv("EISLEDGER_VAULT_WORKSPACE_ROOT", "/tenant-workspaces")
            ),
            contact_email=os.getenv("EISLEDGER_MAIL_ADDRESS") or None,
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
        response.headers.setdefault("Content-Security-Policy", (
            "default-src 'none'; script-src 'self'; script-src-attr 'none'; style-src 'unsafe-inline'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'"
        ))
        # Chromium makes form POST origins opaque under no-referrer. Preserve
        # same-origin form validation without sending referrers to Stripe.
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @application.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> Response:
        if request.url.path.startswith("/vault/app"):
            return _html(
                vault_ui.render_error(exc.status_code, settings.contact_email),
                status_code=exc.status_code,
            )
        return JSONResponse(
            {"detail": exc.detail},
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @application.get("/vault/assets/year.js")
    def year_script() -> Response:
        return Response(
            (Path(__file__).parent / "static" / "vault-year.js").read_text(encoding="utf-8"),
            media_type="text/javascript",
        )

    @application.get("/health")
    def health() -> Response:
        try:
            control.call("session", session="")
            control_ready = True
        except Exception:
            control_ready = False
        projection_ready = settings.projection_root.is_dir()
        workspace_ready = settings.resolved_workspace_root.is_dir()
        ready = control_ready and projection_ready and workspace_ready
        return JSONResponse(
            {
                "status": "ok" if ready else "degraded",
                "control": "ready" if control_ready else "unavailable",
                "projections": "ready" if projection_ready else "unavailable",
                "workspaces": "ready" if workspace_ready else "unavailable",
            },
            status_code=200 if ready else 503,
        )

    @application.get("/", response_class=HTMLResponse)
    def home() -> str:
        return vault_ui.render_home(settings.contact_email)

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
        return vault_ui.render_open(state, settings.contact_email)

    @application.post("/vault/session")
    def establish_session(
        grant: str | None = Cookie(default=None, alias=GRANT_COOKIE),
    ) -> Response:
        result = control.call("exchange", grant=grant or "")
        if not result.get("ok") or not result.get("session"):
            return RedirectResponse("/vault/open?state=used", status_code=303)
        response = RedirectResponse("/vault/app", status_code=303)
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
            vault_ui.render_confirmation(settings.contact_email),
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
        tenant_id = str(result.get("tenant_id") or "")
        if not OPAQUE_ID.fullmatch(tenant_id):
            raise HTTPException(status_code=401, detail="A current magic-link session is required")
        return result

    from .subscription_ui import register_subscription_routes
    register_subscription_routes(application, control, authorized, settings.contact_email)

    def contributor_result(operation: str, session: str | None, **values: str) -> dict:
        authorized(session)
        result = control.call(operation, session=session or "", **values)
        if not result.get("ok"):
            error = result.get("error", "request_failed")
            status = {"unauthorized": 401, "owner_required": 403, "invalid_csrf": 403,
                      "not_found": 404, "contributor_limit": 409, "invalid_input": 400}.get(error, 503)
            raise HTTPException(status_code=status, detail=error)
        return result

    @application.get("/vault/contributors")
    def contributors(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return JSONResponse(contributor_result("contributors_list", session), headers={"Cache-Control": "private, no-store"})

    async def mutate_contributor(request: Request, action: str, session: str | None, grant_id: str = "") -> Response:
        authorized(session)
        owner_context = contributor_result("contributors_list", session)
        expected_origin = owner_context.get("origin")
        if (not expected_origin or request.headers.get("origin") != expected_origin
                or request.headers.get("sec-fetch-site") not in {None, "same-origin"}):
            raise HTTPException(403, detail="invalid_origin")
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 4096:
                raise HTTPException(413, detail="invalid_input")
        try:
            if content_type == "application/json":
                values = json.loads(body)
            elif content_type == "application/x-www-form-urlencoded":
                parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True, max_num_fields=4, strict_parsing=True)
                if any(len(v) != 1 for v in parsed.values()):
                    raise ValueError
                values = {key: value[0] for key, value in parsed.items()}
            else:
                raise ValueError
            allowed = {"email", "label", "csrf_token"} if action == "add" else {"csrf_token"}
            if not isinstance(values, dict) or set(values) - allowed or any(not isinstance(v, str) for v in values.values()):
                raise ValueError
        except (ValueError, UnicodeError):
            raise HTTPException(400, detail="invalid_input") from None
        try:
            result = contributor_result(f"contributors_{action}", session, **values, **({"id": grant_id} if action == "remove" else {}))
        except HTTPException as exc:
            if content_type != "application/x-www-form-urlencoded":
                raise
            # Render only after a fresh owner check. Never echo stale CSRF tokens.
            current = contributor_result("contributors_list", session)
            current.update(error=exc.detail, form_values={k: values.get(k, "")[:254] for k in ("email", "label")})
            identity = authorized(session)
            return render_page(identity, "company", vault_ui.render_company, contributors=current, response_status=exc.status_code)
        if content_type == "application/x-www-form-urlencoded":
            return RedirectResponse("/vault/app/company", status_code=303)
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})

    @application.post("/vault/contributors/add")
    async def contributor_add(request: Request, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return await mutate_contributor(request, "add", session)

    @application.post("/vault/contributors/{grant_id}/remove")
    async def contributor_remove(grant_id: str, request: Request, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return await mutate_contributor(request, "remove", session, grant_id)

    @application.get("/vault/")
    def index(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(settings, root, identity["tenant_id"], _view(manifest, "index"))

    @application.get("/vault/grand-livre")
    def grand_livre(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "grand_livre")
        )

    @application.get("/vault/company")
    def company(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "company")
        )

    @application.get("/vault/summary")
    def summary(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        root, manifest = _projection(settings.projection_root, identity["subject_id"])
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "summary")
        )

    @application.get("/vault/filings")
    def filings(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        root, manifest = _projection(settings.projection_root, identity["subject_id"])
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "filings")
        )

    def handoff_result(operation: str, session: str | None, case_id: str, **values: str) -> dict:
        authorized(session)
        result = control.call(operation, session=session or '', case_id=case_id, **values)
        if not result.get('ok'):
            error = result.get('error', 'request_failed')
            status = {'unauthorized': 401, 'owner_required': 403, 'invalid_csrf': 403,
                      'invalid_idempotency_token': 400, 'invalid_input': 400, 'not_found': 404,
                      'version_conflict': 409, 'handoff_already_started': 409, 'handoff_unavailable': 409}.get(error, 503)
            raise HTTPException(status, detail=error)
        return result

    @application.get('/vault/filings/{case_id}/handoff')
    def handoff_context(case_id: str, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return JSONResponse(handoff_result('filing_handoff_context', session, case_id),
                            headers={'Cache-Control': 'private, no-store'})

    @application.post('/vault/filings/{case_id}/handoff')
    async def handoff_start(case_id: str, request: Request, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        context = handoff_result('filing_handoff_context', session, case_id)
        if (not context['origin'] or request.headers.get('origin') != context['origin']
                or request.headers.get('sec-fetch-site') not in {None, 'same-origin'}):
            raise HTTPException(403, detail='invalid_origin')
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 4096:
                raise HTTPException(413, detail='invalid_input')
        try:
            content_type = request.headers.get('content-type', '').split(';', 1)[0].strip()
            if content_type == 'application/json':
                values = json.loads(body)
            elif content_type == 'application/x-www-form-urlencoded':
                fields = parse_qs(body.decode('utf-8'), keep_blank_values=True, max_num_fields=3, strict_parsing=True)
                if any(len(v) != 1 for v in fields.values()):
                    raise ValueError
                values = {k: v[0] for k, v in fields.items()}
            else:
                raise ValueError
            if (not isinstance(values, dict) or set(values) != {'csrf_token', 'idempotency_token', 'expected_version'}
                    or any(not isinstance(v, str) for v in values.values())):
                raise ValueError
        except (ValueError, UnicodeError):
            raise HTTPException(400, detail='invalid_input') from None
        result = handoff_result('filing_handoff_start', session, case_id, **values)
        return JSONResponse(result, status_code=200 if result['replayed'] else 201,
                            headers={'Cache-Control': 'private, no-store'})

    @application.get("/vault/documents")
    def documents(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "documents")
        )

    @application.get("/vault/correspondence")
    def correspondence(
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "correspondence")
        )

    @application.get("/vault/needs-review")
    def needs_review(
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "needs_review")
        )

    @application.get("/vault/tva")
    def tva(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(settings, root, identity["tenant_id"], _view(manifest, "tva"))

    @application.get("/vault/year-end")
    def year_end(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "year_end")
        )

    @application.get("/vault/payroll")
    def payroll(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        return _json_reference(
            settings, root, identity["tenant_id"], _view(manifest, "payroll")
        )

    @application.get("/vault/accounts/{handle}")
    def account(
        handle: str,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        if not HANDLE.fullmatch(handle):
            raise HTTPException(status_code=404)
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        relative = manifest.get("accounts", {}).get(handle)
        if not relative:
            raise HTTPException(status_code=404)
        return _json_reference(settings, root, identity["tenant_id"], relative)

    def page_year_context(identity: dict[str, Any], root: Path, manifest: dict[str, Any], year: str | None) -> dict[str, Any]:
        views = [_optional_json(settings, root, identity["tenant_id"], manifest, name)
                 for name in ("documents", "payroll", "grand_livre")]
        return vault_ui.resolve_year_context(*views, year, _optional_json(settings, root, identity["tenant_id"], manifest, "summary"))

    def render_page(identity: dict[str, Any], view: str, render: Any, year: str | None = None, response_status: int = 200, **extra: Any) -> Response:
        """Server-render a vault view from the authorized session identity only."""
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        payload = _json_value(settings, root, identity["tenant_id"], _view(manifest, view))
        company = payload.get("company")
        if not isinstance(company, str) or not company.strip():
            company = _company_name(settings, root, identity["tenant_id"], manifest)
        return _html(
            render(payload, company=company, contact_email=settings.contact_email,
                   year_context=page_year_context(identity, root, manifest, year), **extra),
            status_code=response_status,
        )

    @application.get("/vault/app")
    def app_index(year: str | None = None,
                  session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        root, manifest = _projection(settings.projection_root, identity["subject_id"])
        documents = _optional_json(
            settings, root, identity["tenant_id"], manifest, "documents"
        )
        company = _company_name(settings, root, identity["tenant_id"], manifest)
        payload = _json_value(
            settings, root, identity["tenant_id"], _view(manifest, "index")
        )
        return _html(
            vault_ui.render_index(
                payload,
                documents,
                company=company or str(payload.get("company") or "") or None,
                contact_email=settings.contact_email,
                year_context=page_year_context(identity, root, manifest, year),
                financial_summary=_optional_json(
                    settings, root, identity["tenant_id"], manifest, "summary"
                ),
            )
        )

    @application.get("/vault/app/accounting")
    def app_accounting(year: str | None = None, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        identity = authorized(session)
        root, manifest = _projection(settings.projection_root, identity["subject_id"])
        payload = {name: _optional_json(settings, root, identity["tenant_id"], manifest, name)
                   for name in ("summary", "documents", "grand_livre", "payroll", "filings")}
        return _html(vault_ui.render_accounting(payload,
            company=_company_name(settings, root, identity["tenant_id"], manifest),
            contact_email=settings.contact_email,
            year_context=page_year_context(identity, root, manifest, year)))

    @application.get("/vault/app/documents")
    def app_documents(year: str | None = None, q: str = "", kind: str = "",
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        return render_page(authorized(session), "documents", vault_ui.render_documents, year=year, q=q[:200], kind=kind[:100])

    @application.get("/vault/app/grand-livre")
    def app_grand_livre(
        year: str | None = None,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        return render_page(authorized(session), "grand_livre", vault_ui.render_ledger, year=year)

    @application.get("/vault/app/tva")
    def app_tva(year: str | None = None, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return render_page(
            authorized(session),
            "tva",
            lambda payload, **context: vault_ui.render_document_section(
                "tva", payload, **context
            ),
            year=year,
        )

    @application.get("/vault/app/payroll")
    def app_payroll(
        year: str | None = None,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        if year is not None and not re.fullmatch(r"\d{4}", year):
            year = None
        return render_page(
            authorized(session), "payroll", vault_ui.render_payroll, year=year
        )

    @application.get("/vault/app/year-end")
    def app_year_end(
        year: str | None = None,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        return render_page(
            authorized(session),
            "year_end",
            lambda payload, **context: vault_ui.render_document_section(
                "year_end", payload, **context
            ),
            year=year,
        )

    @application.get("/vault/app/correspondence")
    def app_correspondence(year: str | None = None, q: str = "", kind: str = "",
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        return render_page(authorized(session), "correspondence", vault_ui.render_documents,
                           year=year, q=q[:200], kind=kind[:100], correspondence=True)

    @application.get("/vault/app/needs-review")
    def app_needs_review(
        year: str | None = None,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        return render_page(
            authorized(session),
            "needs_review",
            lambda payload, **context: vault_ui.render_document_section(
                "needs_review", payload, **context
            ),
            year=year,
        )

    @application.get("/vault/app/company")
    def app_company(
        year: str | None = None,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        identity = authorized(session)
        result = control.call("contributors_list", session=session or "")
        return render_page(identity, "company", vault_ui.render_company, year=year,
                           contributors=result if result.get("ok") else None)

    @application.get("/vault/app/accounts/{handle}")
    def app_account(
        handle: str,
        year: str | None = None,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    ) -> Response:
        if not HANDLE.fullmatch(handle):
            raise HTTPException(status_code=404)
        identity = authorized(session)
        subject = identity["subject_id"]
        root, manifest = _projection(settings.projection_root, subject)
        relative = manifest.get("accounts", {}).get(handle)
        if not relative:
            raise HTTPException(status_code=404)
        payload = _json_value(settings, root, identity["tenant_id"], relative)
        return _html(
            vault_ui.render_account(
                payload,
                company=_company_name(settings, root, identity["tenant_id"], manifest),
                contact_email=settings.contact_email,
                year_context=page_year_context(identity, root, manifest, year),
            )
        )

    def document_response(handle: str, session: str | None, *, preview: bool) -> Response:
        identity = authorized(session)
        root, manifest = _projection(settings.projection_root, identity["subject_id"])
        item = manifest.get("downloads", {}).get(handle)
        if not item:
            raise HTTPException(status_code=404)
        content, digest = _read_reference(settings, root, identity["tenant_id"], item)
        if item.get("sha256") and item["sha256"] != digest:
            raise HTTPException(status_code=503, detail="Vault view is not ready")
        filename = re.sub(r"[^A-Za-z0-9._ -]", "_", str(item["filename"]))[:200]
        content_type = str(item["content_type"]).lower()
        if preview and content_type not in {
            "application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp", "text/plain"
        }:
            return _html(vault_ui.render_preview_unavailable(handle, str(item["filename"]), settings.contact_email))
        disposition = "inline" if preview else "attachment"
        response = Response(
            content=content,
            media_type=content_type,
            headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
        )
        if preview:
            response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox; base-uri 'none'; frame-ancestors 'none'"
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["ETag"] = f'"{digest}"'
        return response

    @application.get("/vault/downloads/{handle}")
    def download(handle: str, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return document_response(handle, session, preview=False)

    @application.get("/vault/previews/{handle}")
    def preview(handle: str, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> Response:
        return document_response(handle, session, preview=True)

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
    current_root = subject_root / "current"
    current_manifest = current_root / "manifest.json"
    manifest = _load_json(_safe_file(current_root, "manifest.json"))
    if (
        manifest.get("version") != 6
        or manifest.get("mode") != "workspace"
        or manifest.get("subject") != subject
        or not OPAQUE_ID.fullmatch(str(manifest.get("publication") or ""))
    ):
        raise HTTPException(status_code=503, detail="Vault publication migration required")
    return current_root, manifest


def _safe_file(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or relative.startswith(("/", ".")):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    resolved_root = root.resolve()
    path = (root / relative).resolve()
    if resolved_root not in path.parents or not path.is_file():
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    return path


def _view(manifest: dict[str, Any], name: str) -> Any:
    views = manifest.get("views")
    relative = views.get(name) if isinstance(views, dict) else None
    if not isinstance(relative, (str, dict)):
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


def _html(markup: str, status_code: int = 200) -> HTMLResponse:
    response = HTMLResponse(markup, status_code=status_code)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _json_value(
    settings: VaultGatewaySettings,
    root: Path,
    tenant_id: str,
    reference: Any,
) -> dict[str, Any]:
    content, _digest = _read_reference(settings, root, tenant_id, reference)
    try:
        value = json.loads(content)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Vault view is not ready") from exc
    if not isinstance(value, dict):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    return value


def _optional_json(
    settings: VaultGatewaySettings,
    root: Path,
    tenant_id: str,
    manifest: dict[str, Any],
    view: str,
) -> dict[str, Any] | None:
    """Best-effort secondary view for page chrome; never fails the page itself."""
    try:
        return _json_value(settings, root, tenant_id, _view(manifest, view))
    except HTTPException:
        return None


def _company_name(
    settings: VaultGatewaySettings,
    root: Path,
    tenant_id: str,
    manifest: dict[str, Any],
) -> str | None:
    payload = _optional_json(settings, root, tenant_id, manifest, "index")
    if not payload:
        return None
    company = payload.get("company")
    return company if isinstance(company, str) and company.strip() else None


def _json_reference(
    settings: VaultGatewaySettings,
    root: Path,
    tenant_id: str,
    reference: Any,
) -> Response:
    content, digest = _read_reference(settings, root, tenant_id, reference)
    try:
        value = json.loads(content)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Vault view is not ready") from exc
    response = JSONResponse(value)
    response.headers["Cache-Control"] = "private, no-cache"
    response.headers["ETag"] = f'"{digest}"'
    return response


def _read_reference(
    settings: VaultGatewaySettings,
    projection_root: Path,
    tenant_id: str,
    reference: Any,
) -> tuple[bytes, str]:
    if not isinstance(reference, dict):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    source = reference.get("source")
    relative = reference.get("path")
    if source == "public":
        path = _safe_file(projection_root, relative)
        content = path.read_bytes()
        return content, hashlib.sha256(content).hexdigest()
    if source != "workspace" or not OPAQUE_ID.fullmatch(tenant_id):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    return _read_workspace_file(settings.resolved_workspace_root, tenant_id, relative)


def _read_workspace_file(
    workspace_root: Path, tenant_id: str, relative: Any
) -> tuple[bytes, str]:
    if not isinstance(relative, str) or relative.startswith(("/", ".")):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    parts = Path(relative).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    if parts[0] not in {"archive", "reports"}:
        raise HTTPException(status_code=503, detail="Vault view is not ready")
    if (
        parts[0] == "reports"
        and len(parts) > 1
        and (
            parts[1].startswith("job_")
            or parts[1] in {"status", "exceptions", "vault"}
        )
    ):
        raise HTTPException(status_code=503, detail="Vault view is not ready")

    # Tenant workspaces intentionally grant the vault group execute-only access
    # at their root so the gateway can traverse a manifest-proved path without
    # listing private workspace contents. O_RDONLY would additionally require
    # directory read permission and make every workspace-backed download fail.
    directory_flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptors: list[int] = []
    try:
        descriptor = os.open(workspace_root / tenant_id / "workspace", directory_flags)
        descriptors.append(descriptor)
        for component in parts[:-1]:
            descriptor = os.open(component, directory_flags, dir_fd=descriptor)
            descriptors.append(descriptor)
        file_descriptor = os.open(parts[-1], file_flags, dir_fd=descriptor)
        descriptors.append(file_descriptor)
        before = os.fstat(file_descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 128 * 1024 * 1024:
            raise OSError("unsupported workspace file")
        with os.fdopen(os.dup(file_descriptor), "rb") as handle:
            content = handle.read(128 * 1024 * 1024 + 1)
        after = os.fstat(file_descriptor)
        if (
            len(content) > 128 * 1024 * 1024
            or before.st_ino != after.st_ino
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
        ):
            raise OSError("workspace file changed during read")
        return content, hashlib.sha256(content).hexdigest()
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Vault view is not ready") from exc
    finally:
        for descriptor in reversed(descriptors):
            try:
                os.close(descriptor)
            except OSError:
                pass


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


app = create_vault_app()
