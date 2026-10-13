"""Public professional review gateway: OAuth 2.1 authorization server + remote MCP.

Holds no secrets and opens no database. Bearer tokens, logins and tool calls are
forwarded to the orchestrator's review control socket; the gateway only renders
the reviewer login and approval pages and speaks MCP (Streamable HTTP, JSON
responses) to the reviewer's own Claude client.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from .review_control import ReviewControlClient
from .review_tools import INSTRUCTIONS, SCOPES

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "eisledger-review", "title": "Eisledger professional review", "version": "1.0.0"}
MAX_BODY = 1024 * 1024
AUTHORIZE_FIELDS = ("client_id", "redirect_uri", "response_type", "state", "code_challenge",
                    "code_challenge_method", "scope", "resource")


@dataclass(frozen=True)
class ReviewGatewaySettings:
    base_url: str
    control_socket: Path

    @classmethod
    def from_env(cls) -> "ReviewGatewaySettings":
        return cls(base_url=os.environ.get("EISLEDGER_REVIEW_BASE_URL", "http://127.0.0.1:8080").rstrip("/"),
                   control_socket=Path(os.environ.get("EISLEDGER_REVIEW_CONTROL_SOCKET", "/review-control/review.sock")))


async def _form(request: Request) -> dict[str, str]:
    """application/x-www-form-urlencoded only; no multipart parser is installed or needed."""
    if not request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
        return {}
    body = await request.body()
    if len(body) > MAX_BODY:
        return {}
    return dict(parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=50))


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    markup = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style>
:root{{--bg:#f6f4ef;--fg:#1d1d1b;--muted:#5b5a55;--line:#d9d5cc;--accent:#1f4d3a;--card:#fff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#151513;--fg:#ecebe6;--muted:#a5a39b;--line:#34332f;--accent:#7fc3a2;--card:#1d1d1a}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}}
main{{max-width:30rem;margin:8vh auto;padding:0 16px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:24px}}
h1{{font-size:1.25rem;margin:0 0 .25rem}} p{{color:var(--muted);margin:.25rem 0 1rem}}
label{{display:block;font-size:.875rem;margin:.75rem 0 .25rem}}
input{{width:100%;box-sizing:border-box;padding:.6rem;border:1px solid var(--line);border-radius:8px;background:transparent;color:var(--fg);font:inherit}}
button{{margin-top:1.25rem;width:100%;padding:.7rem;border:0;border-radius:8px;background:var(--accent);color:var(--bg);font:inherit;font-weight:600;cursor:pointer}}
.error{{color:#b3261e}} dl{{display:grid;grid-template-columns:auto 1fr;gap:.25rem 1rem;font-size:.9rem;margin:0 0 1rem}}
dt{{color:var(--muted)}} dd{{margin:0;overflow-wrap:anywhere}} .warn{{border-left:3px solid #b3261e;padding-left:.75rem}}
</style></head><body><main><div class="card">{body}</div></main></body></html>"""
    return HTMLResponse(markup, status_code=status)


def create_review_app(settings: ReviewGatewaySettings | None = None, control: Any | None = None) -> FastAPI:
    settings = settings or ReviewGatewaySettings.from_env()
    control = control or ReviewControlClient(settings.control_socket)
    form_key = secrets.token_bytes(32)  # Process-local; only binds the HTML forms to their parameters.
    base = settings.base_url
    app = FastAPI(title="Eisledger Review", docs_url=None, redoc_url=None, openapi_url=None)

    def nonce(*values: str) -> str:
        return hmac.new(form_key, json.dumps(values).encode(), hashlib.sha256).hexdigest()

    @app.middleware("http")
    async def headers(request: Request, call_next):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_BODY:
            return JSONResponse({"error": "request_too_large"}, status_code=413)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Content-Security-Policy",
                                    "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        return response

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    # -- discovery ----------------------------------------------------------
    def resource_metadata() -> dict:
        return {"resource": f"{base}/mcp", "authorization_servers": [base], "scopes_supported": list(SCOPES),
                "bearer_methods_supported": ["header"], "resource_name": "Eisledger professional review"}

    app.get("/.well-known/oauth-protected-resource")(resource_metadata)
    app.get("/.well-known/oauth-protected-resource/mcp")(resource_metadata)

    @app.get("/.well-known/oauth-authorization-server")
    def authorization_metadata() -> dict:
        return {"issuer": base, "authorization_endpoint": f"{base}/authorize", "token_endpoint": f"{base}/token",
                "registration_endpoint": f"{base}/register", "revocation_endpoint": f"{base}/revoke",
                "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
                "scopes_supported": list(SCOPES)}

    # -- OAuth --------------------------------------------------------------
    @app.post("/register")
    async def register(request: Request) -> Response:
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse({"error": "invalid_client_metadata"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"error": "invalid_client_metadata"}, status_code=400)
        reply = control.call("register_client", client_name=body.get("client_name"),
                             redirect_uris=body.get("redirect_uris"))
        if not reply.get("ok"):
            return JSONResponse({"error": "invalid_redirect_uri", "error_description": reply.get("error")}, status_code=400)
        return JSONResponse(reply["result"], status_code=201)

    def login_form(params: dict, client_name: str, error: str | None = None, status: int = 200) -> HTMLResponse:
        hidden = "".join(f'<input type="hidden" name="{key}" value="{html.escape(str(params.get(key) or ""))}">'
                         for key in AUTHORIZE_FIELDS)
        message = f'<p class="error">{html.escape(error)}</p>' if error else ""
        return _page("Eisledger review sign-in", f"""<h1>Eisledger professional review</h1>
<p>{html.escape(client_name)} is requesting access to your assigned review cases.</p>{message}
<form method="post" action="/authorize">{hidden}
<input type="hidden" name="nonce" value="{nonce(*(str(params.get(k) or '') for k in AUTHORIZE_FIELDS))}">
<label for="email">Staff email</label><input id="email" name="email" type="email" autocomplete="username" required>
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required>
<label for="totp">Authenticator code</label><input id="totp" name="totp" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{{6,7}}" required>
<button type="submit">Sign in and allow</button></form>""", status)

    @app.get("/authorize")
    def authorize(request: Request) -> Response:
        params = {key: request.query_params.get(key) for key in AUTHORIZE_FIELDS}
        reply = control.call("authorize_context", params=params)
        if not reply.get("ok"):
            return _page("Request refused", f"<h1>Request refused</h1><p>{html.escape(reply.get('error', 'invalid_request'))}</p>", 400)
        return login_form(params, reply["result"]["client_name"])

    @app.post("/authorize")
    async def authorize_submit(request: Request) -> Response:
        form = await _form(request)
        params = {key: str(form.get(key) or "") or None for key in AUTHORIZE_FIELDS}
        if not hmac.compare_digest(str(form.get("nonce") or ""), nonce(*(str(params.get(k) or "") for k in AUTHORIZE_FIELDS))):
            return _page("Request refused", "<h1>Request refused</h1><p>The sign-in form expired. Start again from your client.</p>", 400)
        context = control.call("authorize_context", params=params)
        if not context.get("ok"):
            return _page("Request refused", f"<h1>Request refused</h1><p>{html.escape(context.get('error', 'invalid_request'))}</p>", 400)
        reply = control.call("login", params=params, email=form.get("email"), password=form.get("password"),
                             totp=form.get("totp"))
        if not reply.get("ok"):
            text = ("Too many attempts. Try again in 15 minutes." if reply.get("error") == "temporarily_locked"
                    else "Sign-in failed. Check your email, password and authenticator code.")
            return login_form(params, context["result"]["client_name"], text, 401)
        query = {"code": reply["result"]["code"], "iss": base}
        if params.get("state"):
            query["state"] = params["state"]
        separator = "&" if "?" in params["redirect_uri"] else "?"
        return RedirectResponse(params["redirect_uri"] + separator + urlencode(query), status_code=302)

    @app.post("/token")
    async def token(request: Request) -> Response:
        form = await _form(request)
        reply = control.call("token", form=form)
        if not reply.get("ok"):
            error = reply.get("error") if reply.get("error") in {"invalid_grant", "unsupported_grant_type"} else "invalid_request"
            return JSONResponse({"error": error}, status_code=400, headers={"Cache-Control": "no-store"})
        return JSONResponse(reply["result"], headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    @app.post("/revoke")
    async def revoke(request: Request) -> Response:
        form = await _form(request)
        control.call("revoke", token=str(form.get("token") or ""))
        return Response(status_code=200)

    # -- MCP ------------------------------------------------------------------
    def unauthorized(description: str = "Sign in to Eisledger review") -> Response:
        return JSONResponse({"error": "invalid_token", "error_description": description}, status_code=401, headers={
            "WWW-Authenticate": f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource", '
                                f'error="invalid_token", scope="{" ".join(SCOPES)}"'})

    def absolute(result: Any) -> Any:
        if isinstance(result, dict):
            for key, target in (("download_path", "download_url"), ("attestation_path", "attestation_url")):
                if isinstance(result.get(key), str) and result[key].startswith("/"):
                    result[target] = base + result.pop(key)
        return result

    def handle(message: Any, bearer: str) -> dict | None:
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        method, identifier = message["method"], message.get("id")
        if identifier is None:
            return None  # Notifications (initialized, cancelled, ...) need no reply.
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        ok = lambda result: {"jsonrpc": "2.0", "id": identifier, "result": result}  # noqa: E731
        if method == "initialize":
            requested = params.get("protocolVersion")
            return ok({"protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                       "capabilities": {"tools": {"listChanged": False}}, "serverInfo": SERVER_INFO,
                       "instructions": INSTRUCTIONS})
        if method == "ping":
            return ok({})
        if method == "tools/list":
            reply = control.call("tools_list", access_token=bearer)
            if not reply.get("ok"):
                return {"jsonrpc": "2.0", "id": identifier, "error": {"code": -32001, "message": reply.get("error")}}
            return ok({"tools": reply["result"]})
        if method == "tools/call":
            reply = control.call("tools_call", access_token=bearer, name=params.get("name"),
                                 arguments=params.get("arguments") or {})
            if not reply.get("ok"):
                return ok({"content": [{"type": "text", "text": f"Error: {reply.get('error')}"}], "isError": True})
            result = absolute(reply["result"])
            return ok({"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=1, default=str)}],
                       "structuredContent": result if isinstance(result, dict) else {"result": result},
                       "isError": False})
        return {"jsonrpc": "2.0", "id": identifier, "error": {"code": -32601, "message": "Method not found"}}

    @app.post("/mcp")
    async def mcp(request: Request) -> Response:
        header = request.headers.get("authorization", "")
        if not header.lower().startswith("bearer "):
            return unauthorized()
        bearer = header[7:].strip()
        who = control.call("whoami", access_token=bearer)
        if not who.get("ok"):
            return unauthorized("The access token is invalid or expired")
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
                                status_code=400)
        if isinstance(payload, list):
            replies = [reply for reply in (handle(item, bearer) for item in payload[:50]) if reply is not None]
            return JSONResponse(replies) if replies else Response(status_code=202)
        reply = handle(payload, bearer)
        if reply is None:
            return Response(status_code=202)
        version = request.headers.get("mcp-protocol-version")
        return JSONResponse(reply, headers={"MCP-Protocol-Version": version} if version in PROTOCOL_VERSIONS else None)

    @app.get("/mcp")
    def mcp_stream() -> Response:
        return Response(status_code=405, headers={"Allow": "POST"})

    @app.delete("/mcp")
    def mcp_end() -> Response:
        return Response(status_code=200)

    # -- downloads and approval -------------------------------------------
    @app.get("/download/{token}")
    def download(token: str) -> Response:
        reply = control.call("download", token=token)
        if not reply.get("ok"):
            return JSONResponse({"error": "not_found"}, status_code=404)
        result = reply["result"]
        name = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in result["filename"])[:150] or "download"
        return Response(base64.b64decode(result["data"]), media_type=result["content_type"],
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    def attestation_page(token: str, context: dict, error: str | None = None, status: int = 200) -> HTMLResponse:
        rows = [("Company", context["company"]), ("Service", context["service"]),
                ("Coverage", context["coverage_period"]), ("Package", f"{context.get('kind')} {context.get('date_from')} → {context.get('date_to')}"),
                ("Package ref", context["package_ref"]), ("Digest (SHA-256)", context["package_digest"]),
                ("Reviewer", f"{context['reviewer']} <{context['reviewer_email']}>"), ("Notes", context["notes"]),
                ("Link expires", context["expires_at"])]
        details = "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(str(v))}</dd>" for k, v in rows)
        warning = ('<p class="warn">This company is marked TEST / SIMULATION. The approval has no real-world effect.</p>'
                   if context.get("simulation") else "")
        message = f'<p class="error">{html.escape(error)}</p>' if error else ""
        return _page("Confirm review approval", f"""<h1>Confirm review approval</h1>
<p>You are approving exactly this prepared package. It does not file or pay anything.</p>{warning}<dl>{details}</dl>{message}
<form method="post"><input type="hidden" name="nonce" value="{nonce('attest', token)}">
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required>
<label for="totp">Authenticator code</label><input id="totp" name="totp" inputmode="numeric" autocomplete="one-time-code" required>
<button type="submit">Approve this package</button></form>""", status)

    @app.get("/attest/{token}")
    def attest_page(token: str) -> Response:
        reply = control.call("attestation_context", token=token)
        if not reply.get("ok"):
            return _page("Link unavailable", "<h1>Link unavailable</h1><p>This approval link is invalid, used or expired. Record the decision again from your client.</p>", 404)
        return attestation_page(token, reply["result"])

    @app.post("/attest/{token}")
    async def attest_submit(token: str, request: Request) -> Response:
        form = await _form(request)
        if not hmac.compare_digest(str(form.get("nonce") or ""), nonce("attest", token)):
            return _page("Request refused", "<h1>Request refused</h1><p>Reload the approval page and try again.</p>", 400)
        context = control.call("attestation_context", token=token)
        if not context.get("ok"):
            return _page("Link unavailable", "<h1>Link unavailable</h1><p>This approval link is invalid, used or expired.</p>", 404)
        reply = control.call("attest", token=token, password=form.get("password"), totp=form.get("totp"))
        if not reply.get("ok"):
            if reply.get("error") == "package_changed_since_decision":
                return _page("Package changed", "<h1>Package changed</h1><p>The package changed after the decision was recorded. Review it again and record a new decision.</p>", 409)
            return attestation_page(token, context["result"], "Confirmation failed. Check your password and authenticator code.", 401)
        undecided = reply["result"].get("undecided_packages") or []
        extra = f"<p>{len(undecided)} other package(s) in this case have no decision yet.</p>" if undecided else ""
        return _page("Approved", f"<h1>Approval recorded</h1><p>Decision {html.escape(reply['result']['decision_id'])} is recorded and attested. You can close this tab.</p>{extra}")

    return app


app = create_review_app()
