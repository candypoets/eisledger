> **Retired design.** Delegated contributor intake is disabled (`contributor_intake_disabled`); one verified sender manages one legal entity. See [single-company contract](SINGLE_COMPANY.md).

# Vault email contributors — design handoff

Design owner: wP:p3. Frontend: wP:p4. Platform: wP:p5. Product: wP:p2.

## Artifact

Existing OpenDesign project: `eisledger-vault-dashboard`.
Entry: `company.html`.
Preview: http://127.0.0.1:7456/api/projects/eisledger-vault-dashboard/raw/company.html
The existing `index.html` now links to Settings in its navigation. Other existing content is preserved.
The preview URL is local to the current design daemon session.
Local complete HTML export (no preview authentication needed): /tmp/eisledger-contributors-design/company.html. This contains all CSS, markup and prototype interactions; frontend can compare it directly if its MCP connection is unavailable or preview returns 401.

## Layout and interactions

Settings > Email contributors. Reuse the existing paper background, serif headings, monospace small labels, fine rules and restrained red/green status text. The Settings page is not filtered by fiscal year.

- Header: Email contributors and Add contributor.
- Inline form: Exact email address (required, one address), Label (optional), Add contributor, Cancel.
- Add acts immediately under the existing owner session. No pending, invitation, confirmation, password or new account.
- Table: email with optional label beneath, Active/Suspended, Added, Last accepted mail, Remove.
- Mobile: rows stack, dates have visible labels, Remove remains beside the identity.
- Remove acts directly. State changes only after success; retain row and display error if removal fails.
- Suspension is descriptive; no suspend/resume control. Remove/re-add explicitly resets sender authentication binding.
- Null timestamps read “Not available”; never invent dates or claim no mail was accepted from absent data. Render supplied dates with a consistent documented timezone.
- Maximum 20 current grants; removed grants disappear from list but remain audited.
- Form data remains after errors. Disable pending action, expose status using aria-live, expose errors with role=alert, return focus to Add contributor after completion/cancel.
- Prototype state selector and example contributor rows are design fixtures only. Do not ship the state selector or seed mock contributor data in production.

## Copy

Lead: “Allow a sender to copy Eisledger on emails to your company. They can contribute documents, but cannot open your Vault or receive automatic confidential replies.”

Management note: “Changes take effect here, using your current secure session. Additions and removals are recorded. We email you a notice for your records; no email confirmation is needed.”

Example heading: “A copy for your books.”

From: info@theoffice.example  
To: client@eisledger.example  
Cc: eisledger@eisledger.example

“Your company receives its ordinary scanned correspondence. Eisledger processes its copy in your company’s books and document archive.”

“The recipient must match one of your company’s verified client email addresses, and the sender must be allowed for your company. Questions and confidential accounting replies go to your company, not the contributor.”

“Suspended contributors cannot contribute new mail. Remove and add them again to reset their sender verification. Removing a contributor stops future intake; work already accepted continues and its records remain.”

## API mapping

Authoritative platform contract: product/VAULT_EMAIL_CONTRIBUTORS_API.md (platform-owned).

GET /vault/contributors: schema_version, contributors [{id,email,label,state,added_at,last_accepted_mail_at}], csrf_token, owner_email.
POST /vault/contributors/add: email,label?,csrf_token.
POST /vault/contributors/{id}/remove: csrf_token.
JSON responses or form-urlencoded with 303 /vault/app/company. Same-origin Origin and per-session CSRF mandatory. Tenant is resolved server-side from owner session, never from UI input.
Optional render_company(..., contributors=None) receives platform payload. Platform wires routes; frontend owns vault_ui.py.

The prototype simulates interactions locally and does not call production endpoints. Its duplicate notice is a UI guard only; backend duplicate active additions and removals remain idempotent and must not send repeated notifications.

## States and failures

- Empty: “No email contributors yet” with short explanation; Add remains available.
- Loading: “Loading contributors…”; set aria-busy, avoid flashing empty state.
- List failure: “Contributors could not be loaded”; Try again. Never show a failed fetch as an empty list.
- Adding/removing: disable action and show Adding…/Removing…; announce completion.
- Success: identify exact address and completed action; owner notice is informational, not a prerequisite.
- Mutation failure: keep input/row, show retryable error. Refetch after an ambiguous network response before claiming no change.
- 400 invalid_input: inline address/input error, retain values.
- 401: session expired; use existing fresh-link path, never contributor invitation.
- 403 non-owner: owner access required; do not render management forms.
- 403 invalid_csrf/origin: “This page could not authorise the change. Reload the Vault and try again.” No automatic unsafe resubmission.
- 404 unknown grant: reload the current list and explain it changed.
- 409 contributor_limit: “You can have up to 20 contributors. Remove one before adding another.”
- Active/suspended duplicate: show existing row/status; suspended grant requires explicit removal and addition, not a hidden reset.

## Verification and scope

Playwright Chromium checks passed: immediate add/remove, empty, loading, list error, add failure with retained input, success, expired session, non-owner state; no page JavaScript errors. Desktop 1440px and mobile 390px screenshots visually inspected; no page horizontal overflow at 390px.
Screenshots: /tmp/eisledger-contributors-design/desktop.png and mobile.png.
This is design validation, not backend/API verification. No production Python edits, commit, deployment or new agents.
No design blockers. Backend integration and production rendering remain with platform/frontend.
