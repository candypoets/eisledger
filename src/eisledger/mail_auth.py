from __future__ import annotations

import re
import shlex
from dataclasses import asdict
from email import policy
from email.parser import BytesParser
from typing import Any

from .models import AuthenticationEvidence
from .util import normalize_email


_AUTHSERV_ID = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,62})(?:\.[a-z0-9](?:[a-z0-9-]{0,62}))*$"
)
_METHOD_RESULT = re.compile(r"^([a-z][a-z0-9_-]*)=([a-z][a-z0-9_-]*)$", re.I)
_PROPERTY = re.compile(r"^([a-z][a-z0-9_-]*\.[a-z][a-z0-9_-]*)=(.+)$", re.I)
_DOMAIN = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$",
    re.I,
)


def synthetic_authentication_evidence(
    sender: str, authserv_id: str = "mock.receiver.invalid"
) -> AuthenticationEvidence:
    """Explicit evidence for mock/unit adapters; never used by real IMAP mode."""
    normalized = normalize_email(sender)
    domain = normalized.rsplit("@", 1)[1]
    return AuthenticationEvidence(
        source="synthetic",
        trusted=True,
        authserv_id=authserv_id,
        dmarc_result="pass",
        dmarc_from_domain=domain,
        dkim_result="pass",
        dkim_signing_domain=domain,
        dkim_identity=normalized,
        spf_result="pass",
        spf_domain=domain,
        spf_identity=normalized,
    )


def authentication_results_evidence(
    raw: bytes, trusted_authserv_ids: tuple[str, ...]
) -> AuthenticationEvidence:
    """Parse one receiver-trusted RFC 8601 Authentication-Results field.

    This function does not make a raw header trustworthy.  Its caller must have
    an operational guarantee that the configured receiving boundary removes
    forged fields claiming its authserv-id before adding its own result.
    """
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
    except Exception:
        return _untrusted("malformed_evidence")
    headers = message.get_all("Authentication-Results", [])
    if not headers:
        return _untrusted("missing_evidence")
    trusted = {value.lower() for value in trusted_authserv_ids}
    candidates: list[tuple[str, str]] = []
    for header in headers:
        if getattr(header, "defects", ()):
            return _untrusted("malformed_evidence")
        value = str(header)
        try:
            cleaned = _strip_comments(value)
        except ValueError:
            return _untrusted("malformed_evidence")
        first, _, _ = cleaned.partition(";")
        authserv_tokens = first.strip().split()
        if not authserv_tokens:
            return _untrusted("malformed_evidence")
        authserv_id = authserv_tokens[0].rstrip(".").lower()
        if authserv_id in trusted:
            if len(authserv_tokens) > 2 or (
                len(authserv_tokens) == 2 and not authserv_tokens[1].isdigit()
            ):
                return _untrusted("malformed_evidence", authserv_id)
            candidates.append((authserv_id, cleaned))
    if not candidates:
        return _untrusted("wrong_authserv_id")
    if len(candidates) != 1:
        return _untrusted("ambiguous_trusted_headers")
    authserv_id, value = candidates[0]
    if not _AUTHSERV_ID.fullmatch(authserv_id):
        return _untrusted("malformed_evidence")
    try:
        statements = _parse_statements(value)
    except ValueError:
        return _untrusted("malformed_evidence", authserv_id)

    dmarc = [item for item in statements if item[0] == "dmarc"]
    if len(dmarc) > 1:
        return _untrusted("malformed_evidence", authserv_id)
    dkim = [item for item in statements if item[0] == "dkim"]
    passing_dkim: list[tuple[str, str | None]] = []
    for _, result, properties in dkim:
        if result != "pass":
            continue
        signing_domain = _normalize_domain(properties.get("header.d"))
        identity = _normalize_identity(properties.get("header.i"), signing_domain)
        if signing_domain is None or (
            properties.get("header.i") is not None and identity is None
        ):
            return _untrusted("malformed_evidence", authserv_id)
        passing_dkim.append((signing_domain, identity))
    unique_passing = list(dict.fromkeys(passing_dkim))
    if len(unique_passing) > 1:
        return _untrusted("ambiguous_dkim_results", authserv_id)

    dmarc_result = dmarc[0][1] if dmarc else None
    dmarc_domain = (
        _normalize_domain(dmarc[0][2].get("header.from")) if dmarc else None
    )
    if dmarc and dmarc[0][2].get("header.from") and dmarc_domain is None:
        return _untrusted("malformed_evidence", authserv_id)

    dkim_result = "pass" if unique_passing else (dkim[0][1] if len(dkim) == 1 else None)
    dkim_domain, dkim_identity = unique_passing[0] if unique_passing else (None, None)
    spf = [item for item in statements if item[0] == "spf"]
    spf_result = spf[0][1] if len(spf) == 1 else None
    spf_domain = None
    spf_identity = None
    if len(spf) == 1:
        mailfrom = spf[0][2].get("smtp.mailfrom")
        if mailfrom:
            value = mailfrom.rsplit("@", 1)[-1]
            spf_domain = _normalize_domain(value)
            spf_identity = _normalize_mailbox_identity(mailfrom)
            if spf_domain is None or spf_identity is None:
                return _untrusted("malformed_evidence", authserv_id)
    return AuthenticationEvidence(
        source="receiver",
        trusted=True,
        authserv_id=authserv_id,
        dmarc_result=dmarc_result,
        dmarc_from_domain=dmarc_domain,
        dkim_result=dkim_result,
        dkim_signing_domain=dkim_domain,
        dkim_identity=dkim_identity,
        spf_result=spf_result,
        spf_domain=spf_domain,
        spf_identity=spf_identity,
    )


def authentication_decision(
    sender: str,
    evidence: AuthenticationEvidence | None,
    profile: dict[str, Any] | None = None,
    *,
    enrollment: bool = False,
) -> tuple[str, str]:
    """Return a stable decision/reason without consulting attacker MIME headers."""
    normalized = normalize_email(sender)
    sender_domain = normalized.rsplit("@", 1)[1]
    if evidence is None:
        return "rejected", "missing_evidence"
    if not evidence.trusted:
        return "rejected", evidence.reason or "untrusted_evidence"
    if (
        evidence.authserv_id is None
        or evidence.authserv_id != evidence.authserv_id.lower()
        or _AUTHSERV_ID.fullmatch(evidence.authserv_id) is None
        or evidence.dmarc_result not in {None, "pass", "fail", "none", "temperror", "permerror"}
        or evidence.dkim_result not in {None, "pass", "fail", "none", "neutral", "policy", "temperror", "permerror"}
        or evidence.spf_result not in {None, "pass", "fail", "none", "neutral", "softfail", "temperror", "permerror"}
        or (
            evidence.dmarc_from_domain is not None
            and _normalize_domain(evidence.dmarc_from_domain)
            != evidence.dmarc_from_domain
        )
        or (
            evidence.dkim_signing_domain is not None
            and _normalize_domain(evidence.dkim_signing_domain)
            != evidence.dkim_signing_domain
        )
        or (
            evidence.dkim_identity is not None
            and _normalize_identity(
                evidence.dkim_identity, evidence.dkim_signing_domain
            )
            != evidence.dkim_identity
        )
        or (
            evidence.spf_domain is not None
            and _normalize_domain(evidence.spf_domain) != evidence.spf_domain
        )
        or (
            evidence.spf_identity is not None
            and _normalize_mailbox_identity(evidence.spf_identity)
            != evidence.spf_identity
        )
    ):
        return "rejected", "malformed_evidence"
    if evidence.dmarc_result in {"fail", "temperror", "permerror"}:
        return "rejected", "dmarc_failed"
    if (
        evidence.dmarc_result == "pass"
        and evidence.dmarc_from_domain != sender_domain
    ):
        return "rejected", "dmarc_from_mismatch"
    aligned_dkim = (
        evidence.dkim_result == "pass"
        and _conservatively_aligned(evidence.dkim_signing_domain, sender_domain)
    )
    # SPF is a deliberate fallback for providers that authenticate their SMTP
    # submission path but do not publish working DKIM/DMARC records. Evidence
    # still has to come from the trusted receiver boundary, and a hard DMARC
    # failure never falls back to SPF.
    aligned_spf = (
        evidence.spf_result == "pass"
        and _conservatively_aligned(evidence.spf_domain, sender_domain)
        and evidence.spf_identity == normalized
    )
    if aligned_dkim:
        authentication_reason = "authenticated_aligned_dkim"
    elif aligned_spf:
        authentication_reason = "authenticated_aligned_spf"
    elif evidence.dkim_result == "pass":
        return "rejected", "dkim_misaligned"
    elif evidence.spf_result == "pass":
        return "rejected", "spf_misaligned"
    elif evidence.dmarc_result != "pass":
        return "rejected", (
            "missing_dmarc" if evidence.dmarc_result is None else "dmarc_failed"
        )
    else:
        return "rejected", (
            "missing_dkim" if evidence.dkim_result is None else "dkim_failed"
        )
    if enrollment:
        return "enrollment_pass", authentication_reason
    if profile is None:
        return "rejected", "profile_missing"
    if profile["status"] != "active":
        return "rejected", "profile_review_required"
    if (
        profile["normalized_from"] != normalized
        or profile["trusted_authserv_id"] != evidence.authserv_id
    ):
        return "rejected", "profile_changed"
    if aligned_dkim and profile["dkim_signing_domain"]:
        if (
            profile["dkim_signing_domain"] != evidence.dkim_signing_domain
            or profile["dkim_identity"] != evidence.dkim_identity
        ):
            return "rejected", "profile_changed"
    if aligned_spf and (
        profile["spf_domain"] != evidence.spf_domain
        or profile.get("spf_identity") != evidence.spf_identity
    ):
        return "rejected", "profile_changed"
    return "accepted", authentication_reason


def decision_values(
    message_id: str,
    sender: str,
    evidence: AuthenticationEvidence | None,
    decision: str,
    reason: str,
    *,
    tenant_id: str | None = None,
    raw_path: str | None = None,
    created_at: str,
) -> dict[str, Any]:
    fields = asdict(evidence) if evidence else {}
    bounded = lambda value, limit: value[:limit] if isinstance(value, str) else value
    return {
        "external_message_id": message_id,
        "normalized_from": normalize_email(sender),
        "tenant_id": tenant_id,
        "decision": bounded(decision, 80),
        "reason": bounded(reason, 120),
        "evidence_source": bounded(fields.get("source"), 80),
        "trusted_authserv_id": bounded(fields.get("authserv_id"), 253),
        "dmarc_result": bounded(fields.get("dmarc_result"), 40),
        "dmarc_from_domain": bounded(fields.get("dmarc_from_domain"), 253),
        "dkim_result": bounded(fields.get("dkim_result"), 40),
        "dkim_signing_domain": bounded(fields.get("dkim_signing_domain"), 253),
        "dkim_identity": bounded(fields.get("dkim_identity"), 320),
        "spf_result": bounded(fields.get("spf_result"), 40),
        "spf_domain": bounded(fields.get("spf_domain"), 253),
        "spf_identity": bounded(fields.get("spf_identity"), 320),
        "raw_path": raw_path,
        "created_at": created_at,
    }


def evidence_from_decision(row: dict[str, Any]) -> AuthenticationEvidence:
    return AuthenticationEvidence(
        source=row.get("evidence_source") or "stored",
        trusted=bool(row.get("trusted_authserv_id")),
        reason=row.get("reason"),
        authserv_id=row.get("trusted_authserv_id"),
        dmarc_result=row.get("dmarc_result"),
        dmarc_from_domain=row.get("dmarc_from_domain"),
        dkim_result=row.get("dkim_result"),
        dkim_signing_domain=row.get("dkim_signing_domain"),
        dkim_identity=row.get("dkim_identity"),
        spf_result=row.get("spf_result"),
        spf_domain=row.get("spf_domain"),
        spf_identity=row.get("spf_identity"),
    )


def _parse_statements(value: str) -> list[tuple[str, str, dict[str, str]]]:
    parts = _split_semicolons(_strip_comments(value))
    if len(parts) < 2:
        raise ValueError("no authentication statements")
    statements: list[tuple[str, str, dict[str, str]]] = []
    for part in parts[1:]:
        if not part.strip():
            continue
        lexer = shlex.shlex(part, posix=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
        if not tokens:
            continue
        match = _METHOD_RESULT.fullmatch(tokens[0])
        if match is None:
            raise ValueError("invalid method result")
        properties: dict[str, str] = {}
        for token in tokens[1:]:
            if token.lower().startswith("reason="):
                continue
            prop = _PROPERTY.fullmatch(token)
            if prop is None:
                raise ValueError("invalid result property")
            key = prop.group(1).lower()
            if key in properties:
                raise ValueError("duplicate result property")
            properties[key] = prop.group(2)
        statements.append((match.group(1).lower(), match.group(2).lower(), properties))
    return statements


def _split_semicolons(value: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    quoted = False
    escaped = False
    for char in value:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\" and quoted:
            current.append(char)
            escaped = True
        elif char == '"':
            quoted = not quoted
            current.append(char)
        elif char == ";" and not quoted:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    if quoted or escaped:
        raise ValueError("unterminated quoted string")
    parts.append("".join(current))
    return parts


def _strip_comments(value: str) -> str:
    output: list[str] = []
    depth = 0
    quoted = False
    escaped = False
    for char in value:
        if escaped:
            if depth == 0:
                output.append(char)
            escaped = False
            continue
        if char == "\\":
            if depth == 0:
                output.append(char)
            escaped = True
            continue
        if char == '"' and depth == 0:
            quoted = not quoted
            output.append(char)
        elif not quoted and char == "(":
            depth += 1
        elif not quoted and char == ")":
            if depth == 0:
                raise ValueError("unbalanced comment")
            depth -= 1
        elif depth == 0:
            output.append(char)
    if depth or quoted or escaped:
        raise ValueError("unterminated authentication result")
    return "".join(output)


def _normalize_domain(value: str | None) -> str | None:
    if value is None:
        return None
    candidate = value.strip().rstrip(".").lower()
    if not _DOMAIN.fullmatch(candidate):
        return None
    return candidate


def _normalize_identity(value: str | None, signing_domain: str | None) -> str | None:
    if value is None:
        return None
    candidate = value.strip().lower()
    if "@" not in candidate:
        return None
    local, domain = candidate.rsplit("@", 1)
    normalized_domain = _normalize_domain(domain)
    if normalized_domain is None or signing_domain is None:
        return None
    if normalized_domain != signing_domain and not normalized_domain.endswith(
        "." + signing_domain
    ):
        return None
    if any(char.isspace() for char in local):
        return None
    return f"{local}@{normalized_domain}"


def _normalize_mailbox_identity(value: str | None) -> str | None:
    if value is None:
        return None
    candidate = value.strip().lower()
    if candidate.count("@") != 1:
        return None
    local, domain = candidate.rsplit("@", 1)
    normalized_domain = _normalize_domain(domain)
    if not local or normalized_domain is None or any(char.isspace() for char in local):
        return None
    return f"{local}@{normalized_domain}"


def _conservatively_aligned(signing_domain: str | None, from_domain: str) -> bool:
    if signing_domain is None:
        return False
    return signing_domain == from_domain or signing_domain.endswith("." + from_domain)


def _untrusted(reason: str, authserv_id: str | None = None) -> AuthenticationEvidence:
    return AuthenticationEvidence(
        source="receiver",
        trusted=False,
        reason=reason,
        authserv_id=authserv_id,
    )
