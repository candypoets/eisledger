# Professional case API — proposed v1

Status: design only, 7 September 2026. No routes, credentials, database changes,
accounting jobs, payments or authority actions are enabled by this document.

Update 13 October 2026: the reviewer surface was built as a remote MCP server
first, see [`REVIEW_MCP.md`](REVIEW_MCP.md). It differs from this design in three
decided points: reviewers are Eisledger staff only, they edit the tenant ledger
directly inside an edit session (not only through correction requests), and client
email is sent from the official Eisledger mailbox under the reviewer's name.

## Purpose and ownership

The human accountant works through an agent consuming this API. No separate
accountant frontend is required. A later skill/MCP adapter teaches and exposes the
workflow; neither is the authorization boundary. The client Review tab consumes a
sanitized projection of the same durable cases.

This extends [mandate/submission](VAULT_MANDATE_SUBMISSION_API.md), retaining its
independent state/version model and [approved prices](COMMERCIAL_DECISIONS.md).
Review/submission of covered services has no second fee. Computer-use submission,
authority credentials, live signature/payment adapters and unrestricted control-DB
access are outside scope.

The orchestrator owns case commands, evidence, audit and transactional state. An
authenticated professional gateway forwards validated commands to a private control
service; it receives no database, Odoo, Docker or provider secrets. Do not expose the
existing internal administration API or reuse owner Vault cookies for professionals.
Bulk file transfer needs a bounded streaming evidence boundary, not base64 through
the current 16 KiB Vault control message. REST is the canonical contract; a future
MCP adapter calls the same operations without additional privileges.

## Identity and access

- Named professional identities belong to the verified Eisledger firm. Provisioning
  and case assignment are operator-controlled, never self-service via an email or
  a tenant contributor grant. A substitute firm requires separately approved scope.
- Target delegated authentication: OAuth authorization-code + PKCE for interactive
  clients, short-lived audience-bound access tokens, revocable rotating refresh
  tokens and MFA through the selected identity provider. Provider remains undecided;
  live activation must not fall back to a shared administrator API key.
- The server binds `professional_id`, firm, session and delegated client identity
  from verified credentials, never request-body actor claims. Recheck active
  identity, assignment and permissions on every command and evidence download.
- Permissions: `cases:read`, `cases:work`, `review:attest`, `submission:report`;
  operator-only `cases:assign`. Permissions intersect case assignments. Attestation
  requires the additional human ceremony below, not a broad agent bearer token.
- Professional API accepts bearer auth only, not ambient browser cookies. Enforce
  TLS, deny cross-origin browser access by default, validate issuer/audience/expiry,
  and redact credentials from logs. Any later cookie UI needs separate CSRF/origin
  protections; owner native-form rules remain unchanged.
- No global workspace mount or arbitrary path reads. Downloads resolve case-scoped
  immutable evidence handles. Revocation prevents future access, not recall of
  copies already downloaded. Use an isolated local directory/session per case to
  reduce accidental cross-client context and attachment reuse.

## Case and evidence model

One case represents one company, explicit filing/action kind, exact period and
original or corrective filing purpose. A service group can collect related cases
without collapsing their approvals or receipts: eCDF annual data and LBR deposit,
for example, are separate steps. Payslip delivery is not authority submission.

Initial kind registry (capability availability is explicit, not promised by names):
`tva_periodic`, `tva_annual`, `tva_recapitulative`, `annual_accounts_ecdf`,
`annual_accounts_lbr`, `company_tax` (requires exact tax/form code), `payroll_decsal`,
`payroll_decaff`, `payroll_decmal`, `payroll_rts`, `payroll_ecsp`, `payslip_delivery`.
Each registry definition has a version, required evidence/checks and destination.

Cases originate from accepted engagement/obligation records or explicitly scoped
preparation requests, not automatically from every archived PDF. Creation dedupes
company + kind/form + exact period + filing purpose/correction parent. Deadline is
nullable with provenance; never infer a current obligation from a historical reminder.
No live Odoo query on list/detail reads. Preparation workers publish verified package
references and readiness findings to the case service.

Required durable records:

| Record | Contents |
| --- | --- |
| Case | Opaque ID, tenant/company, kind/form, period dates and basis, registry version, purpose, dependency IDs, assignment, revision, source provenance |
| Package version | Ordered files with MIME/size/hash, source revisions, package digest, checks and limitations, predecessor; immutable |
| Attention item | Stable ID, scope (case/package/employee/artifact), severity, blocking actions, source evidence, explanation, requested fact, owner, resolution evidence and history |
| Review decision | Professional identity, exact package digest, explicit human attestation, decision/reasons, mandate/consent bindings, timestamp; immutable |
| Submission attempt | Stable attempt ID, exact package, destination, known submission time, actor report, receipt/evidence, verification history; immutable events |
| Correspondence | Case binding, exact raw message hash/handle, Message-ID, verified connector/account provenance, sender/recipients, direction and delivery evidence |
| Command/audit event | Actor and delegated client, canonical command hash, revision, outcome, evidence references, timestamps and visibility |

Dates are ISO 8601 (timestamps UTC); IDs opaque; money finite Decimal strings with
explicit currency, nullable when unknown. Period dates are inclusive and exact;
company financial year and calendar payroll/TVA periods must not be interchanged.
Preserve source facts and history when findings are superseded.

## Read API

Base path `/professional/v1`. Every response is private/no-store and includes
`schema_version: 1`, `request_id`, `generated_at`. Case detail includes an ETag.

| Method/path | Purpose |
| --- | --- |
| `GET /me` | Identity, firm, permissions; no secrets |
| `GET /cases` | Assigned queue; filters `kind`, `date_from`, `date_to`, `attention`, `review_state`, `submission_state`, `cursor`, `limit` (default 25, max 100) |
| `GET /cases/{id}` | Case, independent states, blockers, allowed actions, revision and scoped related cases |
| `GET /cases/{id}/attention-items` | Paginated findings and resolution evidence |
| `GET /cases/{id}/packages/{version}` | Immutable manifest, checks, differences from predecessor, source handles |
| `GET /cases/{id}/evidence/{handle}` | Authorized streamed bytes; attachment disposition, safe filename, hash, no public URL |
| `GET /cases/{id}/events` | Cursor-based history, including recorded correspondence |
| `GET /commands/{id}` | Authorized accepted/running/succeeded/failed/unknown result after timeout |

Date filters mean period overlap, not archive year. Queue ordering is explicit and
stable (documented deadline/priority, then ID); unknown deadlines are marked unknown.
Pagination cursors bind filters and a snapshot watermark, preventing silent skips
during updates. Access is always rechecked even for an older cursor.

Illustrative case fragment (fixture, not a real customer):

```json
{
  "schema_version": 1,
  "id": "case_fixture",
  "revision": 8,
  "kind": "tva_periodic",
  "period": {"date_from": "2026-04-01", "date_to": "2026-06-30", "basis": "calendar_quarter"},
  "preparation": {"state": "needs_input", "package_version": "pkg_fixture_v2"},
  "attention_items": [{
    "id": "issue_fixture", "severity": "blocker",
    "code": "source_document_missing", "scope": {"case_id": "case_fixture"},
    "message": "A supporting invoice is missing.",
    "blocks": ["approve_package", "ready_for_submission"],
    "resolution": "Provide the original invoice or supported alternative evidence."
  }],
  "mandate": {"state": "missing", "coverage": "unknown", "version_id": null},
  "commercial": {"pricing_basis": "included_entitlement", "entitlement_version": "ent_fixture", "additional_service_fee": "0.00", "currency": "EUR"},
  "payment": {"state": "unknown"},
  "review": {"state": "not_requested", "decision_id": null},
  "submission": {"state": "not_started", "latest_attempt_id": null},
  "allowed_actions": ["read_package", "record_correspondence", "request_correction"],
  "unavailable_actions": [{"action": "approve_package", "reason_codes": ["source_document_missing"]}]
}
```

`allowed_actions` is guidance, not client-supplied authority. Commands recompute all
gates. Unknown values are never zero/paid/complete. A package may exist while
preparation remains incomplete. Attention-first presentation does not remove access
to the whole authorized package or claim the agent detected every accounting issue.

## Command API

All POST commands require `Idempotency-Key`; changes to existing aggregates also
require `If-Match` for the current revision. No arbitrary PATCH-state or SQL endpoint.

| Method/path | Input and effect |
| --- | --- |
| `POST /cases` | Operator/scoped intake: company handle, registry kind/form, period, purpose and source evidence; no implicit agent run |
| `POST /cases/{id}/assignments` | Operator-only named assignment/revocation with reason; cannot self-elevate |
| `POST /cases/{id}/review-starts` | Assigned reviewer begins a requested review on an exact package; records actor and start time, not approval |
| `POST /cases/{id}/correction-requests` | Package version/hash, issue IDs, instructions and evidence; atomically queues ordinary tenant accounting work and returns 202/command ID |
| `POST /cases/{id}/attention-items` | Add a sourced finding; cannot override completeness by itself |
| `POST /cases/{id}/attention-items/{issue}/resolutions` | Reason/evidence/new package binding; validated resolution, never a bare force-close flag |
| `POST /cases/{id}/uploads` | Declared MIME/size/hash/purpose; returns short-lived case-bound upload ID and authenticated upload path |
| `PUT /cases/{id}/uploads/{upload}` | Stream bounded bytes; repeat same bytes safely, reject mismatched digest |
| `POST /cases/{id}/uploads/{upload}/finalize` | Validate actual type/size/hash and malware policy, preserve immutable bytes, return evidence handle; not approval |
| `POST /cases/{id}/correspondence` | Import preserved MIME handle, provider message reference and provenance; records only, does not send mail |
| `POST /cases/{id}/review-decisions` | Exact package/version/hash, `changes_requested` or `approved`, reasons, issue references and required human attestation for approval |
| `POST /cases/{id}/submission-attempts` | Register intended manual handoff for approved exact package/destination after current gates; returns stable attempt ID, not a submission claim |
| `POST /cases/{id}/submission-attempts/{attempt}/reports` | Record human-reported outcome, actual time if known, authority reference and evidence handles |
| `POST /cases/{id}/submission-reports` | Retrospective-only report when no attempt exists; exact historical package, destination, provenance and exception reason; creates historical attempt and report atomically |
| `POST /cases/{id}/submission-attempts/{attempt}/evidence` | Append receipt/acceptance/rejection evidence; receipt verification is separate from file upload |
| `POST /cases/{id}/cancellation-requests` | Record request/reason; never deletes prior reports, evidence or billing history |

Upload limits proposed: 25 MiB/file, 100 MiB/package, explicit configurable bounds;
larger packages require an approved limit, not silent truncation. Never fetch arbitrary
user-supplied URLs or accept filesystem paths/foreign-tenant handles. Quarantined
uploads are unavailable for download until cleared. Abandoned staging has bounded
retention; immutable evidence retention follows the approved retention policy.

Corrections remain normal tenant accounting work with full supported Odoo capability;
the professional API does not introduce artificial ledger command allowlists. Enforce
one active accounting job per tenant using the existing scheduler. Repeated commands
do not create duplicate jobs. Changes publish new packages; they never overwrite
approved artifacts. Package publication is internal, not an endpoint that lets a
professional client assert an unverified agent result is complete.

## Human decision boundary

An agent bearer token alone cannot prove a human reviewed a package. A skill saying
“ask for confirmation” is not sufficient enforcement. For approval, propose:

1. Agent requests `POST /cases/{id}/approval-challenges` for exact package digest,
   revision and decision. Server stores an expiring, single-use challenge.
2. Accountant confirms through an independently authenticated approval mechanism
   (identity-provider step-up or hardware-backed CLI confirmation), showing company,
   period and digest. This is an authentication ceremony, not a new case workbench.
3. The decision endpoint consumes the resulting bound attestation atomically.
   Changed package/revision, expired challenge or revoked assignment rejects it.

The concrete identity/attestation adapter must be selected before enabling approval.
A boolean `human_confirmed` sent by the same agent is not accepted as proof. Draft
decisions and correction requests remain useful before this adapter exists. An
alternative human-confirmation mechanism requires an explicit security decision.

The same boundary applies to a professional assertion validating an authority receipt
or acceptance; automated verification may later use an approved evidence adapter.
Agent-parsed text alone is not authoritative acceptance. Preserve whether a submission
was merely reported by the accountant, backed by a received receipt, or verified as
accepted. Human identity and delegated software identity both appear in audit history.

## States, gates and real-world evidence

- Preparation: `not_started`, `preparing`, `needs_input`, `prepared`, `superseded`.
  Prepared means registry-required preparation checks pass with a frozen package
  and no unresolved source blockers in that case. Existing latest-job status is
  an input, not the global authority for all periods/cases.
- Review, mandate, quote/entitlement, consent and payment retain the independent
  states defined in the mandate contract. Professional review can occur before
  payment/mandate completion; readiness for submission cannot bypass them.
- Submission keeps `not_started`, `ready_for_human_submission`, `in_progress`,
  `outcome_unknown`, `receipt_received`, `accepted`, `rejected`. Add a separate
  `report_basis` (`professional_report`, `receipt_evidence`, `verified_authority_evidence`)
  and nullable verification status/time. A professional report without evidence
  is displayed as “Reported submitted — receipt pending”, never “Accepted”.
- Registering an attempt may move to `in_progress`; uncertainty stays
  `outcome_unknown`. Do not automatically retry an uncertain external submission.
- Readiness for submission requires current approved package, resolved blocking
  dependencies, valid mandate and exact scope, applicable owner consent, required
  corporate decisions, authority-access readiness, and approved commercial-policy
  requirements. Missing policy fails closed for readiness, not accounting preparation.
- Unpaid service and unknown payment are distinct; no second review checkout for
  included entitlement. Taxes owed/authority fees remain separate from service fees.
- A relevant package/mandate/consent change invalidates applicability of earlier
  approval/readiness, not its historical record or an earlier payment. Fresh approval
  is necessary before a new affected handoff.
- Never reject truthful retrospective evidence merely because mandate expired,
  payment is now disputed, or a package became stale: record what happened against
  the exact historical version, with an exception and evidence-verification state.
  Recording an irregular act does not authorize it or erase the violation. Missing
  prior attempt can be handled by a report with `retrospective: true` creating a
  historical attempt atomically, without fabricating earlier readiness/approval.
- Revoked users cannot append reports; a currently authorized professional/operator
  can record late evidence with its original provenance. Revocation stops future
  access and actions, not historical audit retention.

## Connected mailbox and client visibility

The accountant may send through their separately connected mailbox under their
authorization. The case API neither exposes mailbox credentials nor sends mail in
phase 1. Preserve raw outbound/inbound MIME and stable Message-ID with provider
account/reference; imported unverified material is labeled reported, not connector-
verified. Same ID with different bytes/content cannot rebind another case/tenant;
explicit thread associations never rely on body text or Reply-To alone.

Do not forward confidential replies to contributors or auto reply-all. Confirm the
intended client routing identity and case before sending; mailbox recipient expansion
is not case authorization. If a send outcome is ambiguous, reconcile the existing
provider message instead of blindly sending again. A later mailbox adapter can
automate evidence ingestion without changing professional case permissions.

Case events have server-enforced visibility: `professional_internal` or
`client_visible`. Client projection publishes curated status, actionable questions,
approved package handles and verified outcomes; not raw internal notes or other-client
material. Public-facing questions require explicit publication intent and safe field
validation. Publish projection updates after committed events through a durable
outbox, with revision/timestamp; failures retry without repeating the business action.

## Concurrency, errors and operations

Store command and canonical body hash atomically with mutation/audit/outbox. Scope
idempotency to actor + action + target; same key/body returns the original result
even if the revision has since advanced, after current access checks. Same key with
different body returns 409. A new command with stale ETag returns 412. Missing
precondition returns 428. Preserve command IDs/results across timeout and restart;
never mint a new key solely because the response was lost. Async status is queried
via `/commands/{id}`. Retention must cover unresolved commands and filing retry
windows; retain deduplication tombstones if detailed command bodies are archived.

Error shape: `{error: {code, message, request_id, blockers: [], current_revision}}`.
Do not include hidden case details or secrets. Use 401 invalid authentication, 403
insufficient global capability, 404 unknown/out-of-assignment resources, 409 illegal
transition/idempotency conflict, 412 stale revision, 413 size, 422 invalid fields,
428 missing preconditions, 429 throttling, 503 temporary unavailable. Return retry
guidance where safe, never “retry submission” after an uncertain external outcome.

Index queue queries by assignment/state/kind/period/deadline and use bounded reads
for the 1,000+ mandate target. No scan of tenant files on each list request. Monitor
command latency, projection lag, queued tenant jobs, upload failures and unresolved
submission outcomes without logging document contents or bearer tokens. Audit reads,
downloads and commands. Restore tests must cover DB/evidence consistency.

## Implementation sequence and acceptance

1. **Case foundation/read API:** schema, professional auth and assignment, internal
   scoped case/package publication, attention/evidence reads and client projections.
   Backfill only explicit evidenced cases; unavailable readiness is honest.
2. **Working API:** corrections through existing tenant scheduler, bounded evidence,
   correspondence import, command journal/outbox and revision-safe resolutions.
3. **Professional decisions/reporting:** selected independent human attestation,
   mandate/commercial gates, manual submission reports and verified receipts.
4. **Skill/MCP packaging:** expose tested operations, case-isolated workflow and
   mailbox evidence procedures. No new authority/computer-use/provider capability.

These are API workstream phases; the parent mandate document still numbers fixture
design as phase 1 and internal preparation as phase 2. No numbering implies live
activation. Identity provider/attestation adapter, professional legal profile,
commercial execution gates, receipt verification policy and retention remain explicit
activation decisions; standard prices and included review fees are already settled.

Acceptance tests use temporary workspaces and mock Odoo only: two tenants and two
professionals; role/assignment revocation; cross-case evidence access; malicious input;
case-scoped blockers; exact fiscal/calendar periods; job serialization; package
supersession during review; replayed/forged approval; command timeout/idempotency;
partial joint mandates; truthful late evidence; contradictory receipts; correspondence
dedupe/privacy; no inferred paid/accepted states; client projection isolation; durable
outbox/restart recovery; paginated queue behavior at 1,000+ fixture mandates. No live
email, payment or authority submission is necessary for these tests.
