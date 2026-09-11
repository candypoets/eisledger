# Permissive filing handoff intake — 2026-09-09

Implemented locally. No deployment, client runs, email, payment, signature, accountant
assignment or authority action. This supersedes the preparation-readiness gate in
earlier proposal documents; professional/mandate/provider lifecycles remain separate.

## Eligibility

`GET /vault/filings` no longer returns `prepared_for_human_review`.
`review_request_available` means the owner can **start** a human-handling flow:
identified scope and exact period, at least one intact orchestrator-frozen document,
and no existing handoff. `not_applicable` cases are excluded. `needs_input`,
`preparing`, `unsupported` and stale assessments can qualify. AI checks and missing
documents remain advisory. Period end triggers preparation but does not gate a
client's explicit handoff request. A file existing is not proof of accounting quality.

`handoff_unavailable_reasons`: `period_unknown`, `scope_unavailable`,
`package_unavailable`, `handoff_already_started`. `allowed_actions` adds
`start_handoff`. Existing preparation states and blockers remain available.

The manifest projection is an as-of hint, not command authorization. Its handoff
state updates on publication; use the live context endpoint below to refresh it.

## Owner API

- `GET /vault/filings/{case_id}/handoff`: live owner-only context, current
  `expected_version`, `csrf_token`, server-issued `idempotency_token`, origin,
  availability/reasons, and existing handoff if any. Private/no-store.
- `POST /vault/filings/{case_id}/handoff`: exactly those three fields
  (`expected_version`, `csrf_token`, `idempotency_token`), JSON or URL-encoded.
  Same-origin and CSRF required. Native forms can use hidden fields; no JS/header
  dependency. No tenant/actor/state/price inputs accepted.
- Success: 201 for new intake, 200 for exact retry. Returns immutable binding to
  case/package, request ID/time, `state: pending_requirements`, and `replayed`.
- Errors: 401 unauthenticated; 403 owner/CSRF/origin; 404 foreign/unknown case;
  400 invalid input/token; 409 changed version, existing request or unavailable
  package; 413 oversized request. Errors do not create requests.

Keep the same token and expected version after an ambiguous timeout. Server-issued
tokens are stable within an owner session/case/version. Successful retry resolves
before the latest-version check; it returns the original request even after source
publication changes. A fresh session can retrieve the existing request but cannot
create a duplicate. Concurrent requests serialize and deduplicate transactionally.

The control service rechecks the owner session, tenant, version and frozen bytes
inside an immediate transaction. Gateway receives no DB/filesystem credentials.
Creation and `filing.handoff_started` audit are atomic, with verified owner identity,
package binding and simulation context. New agent assessments never silently rebind
an existing request. Frozen files and source findings remain in the preparation
version. Changed workspace evidence does not erase or deny access to the old draft.

## Explicit remaining boundaries

Intake is **not completed human handoff**: `review_state: not_requested`,
`submission_state: not_tracked`, `completion_available: false`.
Requirements are mandate `not_verified`, service entitlement `not_verified`, payment
`not_evaluated`. No price, zero fee, paid status or signature is inferred. A covered
service must not incur a second review fee when commercial integration is connected.
Simulation intake is retained as such and never enables real submission.

Completion needs verified mandate scope and commercial entitlement/payment adapters;
professional assignment/access, cancellation/resumption and receipt reporting are
not implemented by this slice. The single-request constraint intentionally prevents
creating replacement requests without that audited lifecycle. No frontend checkout
or professional UI is introduced; frontend can consume the API for preparation.

## Verification

Full host suite: 871 passed. After the final additive live-context change (exposing
pending requirements and `package_changed_since_start` on GET), the focused
preparation/handoff suite passed 36 tests. Existing Starlette/httpx deprecation
warning only; `git diff --check` clean. Tests use temporary workspaces/mock Odoo.
Coverage includes incomplete drafts, precise period/scope requirements, frozen
artifact corruption, tenant isolation, owner-session revocation, origin/CSRF,
strict bounded native forms, version conflicts, retry after publication changes,
concurrent duplicate intake and atomic audit creation.
