> **Retired design.** Delegated contributor intake is disabled (`contributor_intake_disabled`); one verified sender manages one legal entity. See [single-company contract](SINGLE_COMPANY.md).

# Vault Company — Email contributors, v1

Implemented backend/UI handoff. No deployment, live Odoo, real accounting-agent run,
new account, invitation or confirmation link is part of this change.

## Owner API

All operations use the existing HttpOnly Vault session cookie. The orchestrator
revalidates an active, unexpired session, active subject, matching tenant and verified
**primary owner** routing email. A session for another routing alias is not authority
to administer contributors. Neither a submitted tenant ID nor a contributor grant
can confer owner/Vault authority.

`GET /vault/contributors` returns:

```json
{
  "ok": true,
  "schema_version": 1,
  "owner_email": "client@eisledger.example",
  "origin": "https://vault.example.com",
  "csrf_token": "<session-bound token>",
  "changed": false,
  "contributors": [{
    "id": "ectr_<opaque id>",
    "email": "info@theoffice.example",
    "label": "Coworking reception",
    "state": "active",
    "added_at": "2026-09-07T09:00:00+00:00",
    "last_accepted_mail_at": null
  }]
}
```

List includes current `active` and `suspended` grants only. Revoked rows and their
audit history are retained, but omitted from current contributors. Null last-accepted
time means no accepted mail under the current grant generation, not a delivery failure.
No authentication secrets, other tenants, or contributor identities are exposed.

- `POST /vault/contributors/add`: `{email, label?, csrf_token}`.
- `POST /vault/contributors/{id}/remove`: `{csrf_token}`.
- JSON input receives JSON output. URL-encoded forms receive `303 /vault/app/company`
  on success. Duplicate current add/remove is idempotent (`ok:true, changed:false`)
  and creates no additional email/audit event. Other successful changes also return
  the current list for JSON callers.
- Exact normalized email only, no wildcard/domain grants/display-name inputs;
  optional label up to 100 characters, address up to 254 characters, maximum 20
  current grants per tenant. The owner and configured service address cannot be added.
- Duplicate add does not change label or reset suspension. Remove/re-add is explicit
  authorization of a new generation, clearing the previous authentication binding.
  Each re-add gets a new grant ID; retrying an old removal cannot revoke a replacement
  grant. Revoked generations remain durable rows, not overwritten by the re-add.
- Every mutation requires an exact `Origin` matching the orchestrator-configured
  `EISLEDGER_VAULT_BASE_URL` origin, optional `Sec-Fetch-Site` must be `same-origin`,
  and a per-session CSRF token. No token in the URL. JSON/form bodies are bounded
  to 4 KiB; unknown fields and repeated form fields are rejected.
- Responses are private/no-store. Gateway uses control operations
  `contributors_list`, `contributors_add`, `contributors_remove`; it gets no database
  or secret mounts. The control boundary checks owner and CSRF again, and scopes IDs
  to that owner's tenant. Control request limit remains 16 KiB; response bound 64 KiB
  accommodates the bounded Unicode-label list.

Errors use JSON `detail`: `401` absent/invalid session; `403 owner_required`,
`invalid_csrf`, `invalid_origin`; `400 invalid_input`; `404 not_found` for a grant
outside the tenant or unknown ID; `409 contributor_limit`; `413 invalid_input` for
oversized input. Unexpected control/storage errors fail closed.

For form-level control errors, the Company page keeps the HTTP error status and
receives `contributors.error` plus `contributors.form_values={email,label}` after a
fresh owner read. Never reuse submitted CSRF data. Origin/body-syntax errors use a
generic 4xx instead of reflecting untrusted form data. `render_company` accepts
`contributors=None`; missing owner context hides the administration surface.

## Intake and authentication

Example:

```text
From: info@theoffice.example
To: client@eisledger.example
Cc: eisledger@eisledger.example
```

The service must be explicitly visible in To/Cc and configured as the service
mail address. To/Cc are parsed and normalized strictly (malformed/duplicate address
headers rejected). Bcc, body, Reply-To and thread text never identify a target tenant.

Recipient/delegation intent is checked **before** sender routing/onboarding:

1. Visible recipients other than the service identify candidate verified routing
   identities. All matches must resolve to exactly one tenant. Multiple matching
   tenant recipients are ambiguous, even when the sender owns one of those tenants.
2. Copied/addressed third parties indicate potential delegated intent; an unresolved
   client is rejected rather than creating an Odoo database for the contributor.
   Unknown additional recipients confer no authority. They never receive replies.
3. The exact From address needs an active grant for that tenant. A shared contributor
   can have independent grants/authentication bindings for many tenants.
4. Existing trusted receiver authentication is required. The source must match real
   versus mock mode; aligned DKIM or the existing strict aligned-SPF fallback may
   authenticate. Raw Authentication-Results cannot replace adapter evidence.
5. First accepted mail pins the grant's normalized From, receiver authserv, DMARC
   result, signing/identity/SPF attributes and authentication method. A subsequent
   otherwise authenticated binding change suspends **only this tenant's grant**.
   It is audited and owner-notified; the message stays quarantined. Remove/re-add
   explicitly resets the binding, and a fresh Message-ID is required.
6. Invalid/spoofed evidence does not suspend unrelated grants or owner authentication.
   Contributor bindings never populate `routing_identities` or
   `sender_authentication_profiles`.

Ordinary direct owner mail and onboarding remain unchanged when there is no delegated
intent. A contributor who also owns a tenant can still write directly to the service
for their own tenant. A contributor without their own owner identity who omits the
client recipient is rejected, never auto-enrolled. Legacy mock/operator settings
without a configured service address cannot authorize delegated intake.

## Evidence, idempotency, revocation

Raw bytes/attachments are preserved unchanged. Messages additionally carry To/Cc,
raw SHA-256, trusted authentication decision, and delegation provenance (grant ID,
generation, contributor, tenant, matched recipients). The ordinary tenant job receives
this provenance. Replies and any Vault link go only to the owner; no reply-all and no
contributor Vault invitation or access.

Global Message-ID fingerprinting binds sender, recipients, thread IDs, subject,
body/MIME leaf content and attachments before onboarding or dispatch. Transport
headers and randomized MIME boundaries may differ on redelivery; changed accounting
content or recipient intent cannot rebind an ID. Original accepted evidence is not
overwritten. Rejected contribution IDs are not automatically released after grants
change; send a new message. Existing persisted accepted/staged messages are compared
against their preserved MIME before resuming, including pre-migration records.

Grant generation/state and authentication binding are rechecked in the same SQLite
transaction that accepts the message/job, pins the profile and updates last-accepted
time. The transaction serializes with removal:

- Already accepted **queued or running** work continues; removal is not cancellation
  and does not undo accounting/evidence. This is stated in UI and owner notices.
- Future intake after revocation cannot create a job. A racing intake that has not
  committed acceptance fails closed if the grant changed. No automatic replay.

Add/remove commits grant mutation, audit and durable informational owner outbox entry
together. The existing Vault outbox stores raw notices, retries delivery and recovers
pending/sending state; existing link IDs are merely foreign-key provenance, not a new
link or delivery/confirmation gate. Authentication suspension follows the same durable
owner-notification pattern. No notice is sent to the contributor. A legacy absent
verified owner/link may prevent a suspension notice; suspension/audit still apply.

## Files and verification

Backend: `contributors.py`, additive schema/store acceptance/provenance changes,
`models.py`, `mail.py`, `service.py`, `vault.py`, `vault_control.py`, and gateway
routes/Company hook. Frontend separately owns `vault_ui.py` and its UI tests.

Temporary-fixture/mock tests exercise shared senders/two tenants, contributor with
own tenant, exact recipient routing and ambiguity, hidden/malformed recipients,
spoofing and binding changes, duplicates/conflicts, revocation race/queued-work
semantics, owner-only control, cross-session CSRF/origin, notifications/delivery,
and reply/Vault privacy. No live Odoo or deployment is exercised.
