> **Pricing superseded.** The EUR 299/399 bundles and recurring payroll below are replaced by the EUR 99/year subscription plus one-time per-period service packages; see [approved commercial decisions](COMMERCIAL_DECISIONS.md).

# Vault Mandate and Review/submission — proposed contract v1

**Architecture assessment and proposal only. These endpoints, tables, adapters and
commercial actions are not implemented.** Existing contributor implementation is
preserved. The commercial prices below are user-approved; no live signature,
payment, authority action, deployment or provider activation is authorized.
OpenDesign may use fixture-only records/states below.

## Approved commercial assumptions (2026-09-07)

All prices are EUR, excluding VAT. Human review and submission of covered work are
included in the purchased service entitlement: **there is no second review fee**.

| Service | Approved price and coverage |
| --- | --- |
| Core | EUR 299/year: EUR 99 bookkeeping/email/Ledger + EUR 200 year-end and agreed annual business tax filings |
| Quarterly TVA add-on | EUR 100/year, including the annual TVA return; core plus this add-on is EUR 399/year |
| Payroll | EUR 15/employee/month, including review and submission for covered payroll work |
| Outside standard scope | Monthly TVA, catch-up and complex work require a separate quote |

Authority charges must be clearly disclosed separately from service fees; do not
invent their amounts or imply they are included. VAT calculation/treatment remains
explicit rather than inferred from the price approval.

Introduce a versioned service entitlement binding the tenant, purchased plan/add-ons,
service dates, agreed filing scope and commercial terms to its billing evidence.
For each filing, resolve coverage server-side against that entitlement. A covered
package's quote/service snapshot references the entitlement and records
`pricing_basis: included_entitlement` and `additional_service_fee: "0.00"` in EUR.
This zero is an explicit absence of an additional service charge, not a claim that
the subscription was free or paid. Out-of-scope work uses `separate_quote`; unknown
coverage uses `undetermined` and must not default to either free or chargeable.

Keep immutable package/quote/mandate/consent bindings. The quote object for included
work is a versioned scope and entitlement snapshot, not another checkout. Payment
references the underlying subscription/payroll billing obligation; never create a
second payment attempt simply because a covered filing enters human review.
Package revisions still require applicable fresh consent/review, but do not by
themselves create another fee. Additional charges require genuinely out-of-scope
work and an explicitly accepted separate quote.

Target at least 1,000 mandates: use paginated, indexed, assignment-scoped professional
queues and case access checks, durable asynchronous notifications, and immutable
evidence references rather than loading every tenant workspace per request. This
is a design target, not a measured capacity claim. Accountant access is independent
of client/contributor identities and limited to authorized cases.

## Architecture and ownership

- Professional operations are designed in [Professional case API](PROFESSIONAL_CASE_API.md).
  The accountant uses an agent/skill over that API; no separate accountant workbench
  frontend is planned. The client Review UI remains. This is a proposed API, not
  implemented access or live submission authority.

- Settings > Mandate describes the represented company, appointed representative,
  effective scope/dates, versioned terms, signed evidence and current verification
  status. Uploading a file is not proof of a valid signature or sufficient authority.
- Review/submission belongs to one filing case and exact immutable package version.
  It combines references to package, mandate, quote and review request without
  collapsing their independent states into one green “done” badge.
- Reuse tenant isolation, durable workspace evidence, opaque handles, owner Vault
  sessions/CSRF/origin, control socket and durable outbox. Gateway stays read-only
  against projections except explicitly authorized commands forwarded to orchestrator.
- Existing payroll exports already provide versioned immutable filing artifacts;
  existing authority evidence can retain receipts and provenance. A cross-filing
  package manifest/quote/review workflow is still needed. Document lists are not
  structured mandates, quotes, payments or submission records.
- Preparation remains ordinary tenant accounting work, even with missing mandate,
  price or provider. Missing inputs block only affected work and are recorded precisely.
- Owner consent to request service is **not** professional approval to submit. Human
  review and a separately authorized professional execution boundary must precede
  external filing/payment acts. Tenant accounting agents receive no authority,
  LuxTrust, signing-service or payment credentials.

## Mandate template and pre-signature population (proposed integration)

Source draft: [French mandate](templates/MANDAT_EISLEDGER_FR.md), template v1.0,
and [research/activation notes](templates/MANDAT_EISLEDGER_REVIEW.md). These are
drafting inputs, not authority-approved wording. Implementation remains unassigned.
The appointed firm is **Eisledger's operating legal entity**, not an invented
external representative. Its actual legal details and signing powers remain missing.

Use a fixed, versioned template plus a versioned typed input schema, not ad-hoc
replacement of bracketed prose. Proposed field groups and authoritative sources:

| Typed field group | Population and validation |
| --- | --- |
| `firm` | Operator-maintained, verified legal profile version: legal name/form, address, RCS, national identifier, notification/revocation address and authorized representatives. Never tenant-editable firm identity. |
| `client` | Tenant-bound verified company/evidence records: legal name/form, address, RCS, national identifier, TVA number and conditional employer identifier. Preserve identifiers as strings. |
| `representation.client`, `representation.firm` | Named signers, capacity, individual/joint signing rule and dated current representation evidence handles. Email authentication or a Vault session does not establish representation powers. Use signer arrays, not a fixed two-person maximum. |
| `scopes[]` | Explicit selected authority/action codes, frequency where applicable, exact first/last periods or explicitly agreed recurring-until-termination coverage, historical period list and restrictions. Source: accepted engagement/entitlement scope, never plan price alone. |
| `term` | Agreed effective date and exactly one of fixed end date or indefinite duration. Historical service periods do not backdate signatures. |
| `references` | Exact engagement/service agreement and privacy notice IDs, versions and digests; mandate reference; template/schema versions. Prices remain in the service agreement, with no additional covered review/submission fee. |

Represent each sourced fact with its evidence handle, source version, verification
status and verification time/actor. An identifier has explicit `present`,
`not_applicable` (with reason), `missing` or `conflicting` state; do not substitute
zero, empty strings or guessed identifiers. Conditional validation follows selected
scope, including employer identification for social filings. Keep TVA periodic/
annual, recapitulative statements, eCDF annual-account preparation/transmission,
LBR deposit, explicitly agreed ACD company taxes/forms, payroll RTS/ECSP and CCSS
actions distinct. A mandate scope is not proof of implemented platform capability.

Proposed draft projection adds `template_version`, `input_schema_version`,
`input_snapshot_handle`, `source_versions`, `required_signers`, `preview_handle`,
`blockers` and server-derived `allowed_actions`. Each blocker carries a stable code,
field path, reason and precise requested fact/evidence. Missing or contradictory
facts produce draft blockers and questions for the next owner-directed client email
through the ordinary accounting workflow; creating a draft does not itself send
mail. Continue unaffected accounting preparation. Do not expand authority to clear
a blocker or mistake paid entitlement for granted representation powers.

Pre-signature sequence:

1. Resolve verified sources and explicitly accepted scope into a typed draft.
2. Validate required/conditional fields, period selections, explicit inapplicability,
   current representation and every required client and firm signer. Render escaped
   values through the fixed template into a complete human-readable PDF preview;
   prohibit unresolved prose placeholders. Signature fields remain intentionally
   empty until signing; signing timestamps come from evidence, never guessed dates.
3. Let the client inspect the completed preview. Freeze template/schema versions,
   structured input/provenance snapshot, source versions, final PDF digest and exact
   signer identities/roles before issuing an envelope. Recheck source revisions
   atomically at issuance, using existing revision/idempotency rules.
4. Collect all required client **and firm** signatures on the same document version.
   Provider-added signature bytes yield a distinct signed-original digest; preserve
   both the frozen unsigned PDF and complete signed original and their binding.
5. Verify signed-original integrity, signer identities and representation, provider
   validation/audit evidence and agreed effective date before `active`. A completed
   envelope initially yields `signed_unverified`, not automatic authority.

QES is the recommended digital option in the research draft; handwritten signing is
its stated alternative. Final signature policy/legal review and provider selection
remain open. LuxTrust authentication alone does not sign the mandate. Store complete
originals, validation evidence and delivery records; a pasted signature image or
uploaded PDF does not prove a qualified signature. A relevant source change while
signing supersedes the draft/envelope and requires a new version; never patch a
signed PDF. Late callbacks for a superseded envelope are retained as evidence but
cannot activate the replacement. Scope extensions require a signed amendment.

Maintain authority-access readiness independently from contractual mandate validity.
The researcher reports that the CTIE quick guide dated 2025-10-10 uses eCDF
`Déclarants / Gestion des déclarants / Créer un déclarant` and TVA/Comptes annuels
rights: do not build the obsolete CI.MAN flow. Its public workflow does not show
client mandate upload or client LuxTrust countersignature. This is documentation
evidence, **not** approval of this wording or a ruling on minimum signature level;
see the linked research notes for official sources and qualifications. Retain the
private mandate at the firm; Eisledger professionals use their own authorized
LuxTrust Pro access. eCDF preparation/transmission does not replace LBR/RCS deposit;
CCSS and ACD may require additional formalities, tracked as separate readiness
evidence for the affected action. No authority credentials enter tenant agents.

Bind filings to the immutable mandate version and recheck exact scope, effective
dates, representation changes and revocation before human-approved submission.
Revocation is not conditional on payment; record affected scopes, effective time,
platform-right removal tasks and uncertain prior submissions separately. The
mandate confers no salary/tax/social payment or other movement-of-funds authority.
Firm collaborators require separately assigned professional case access; appointing
another firm as substitute requires the client's written agreement and applicable
formalities, not merely an internal role grant.

Implementation placement: document phase 2 owns schema/source resolution, draft
validation, immutable snapshots and previews; phase 3 owns professional verification
and manual signed-evidence handling under approved policy; phase 4 owns any signature
provider adapter. None is activated by this integration note. Additional tests must
cover cross-tenant source handles, unverified/joint representation, conditional IDs,
scope/period conflicts, rendering injection/unresolved placeholders, source changes
during signing, partial signatures, superseded callbacks and digest validation.

## Immutable record bindings

Every record is tenant-scoped; public IDs are opaque. Versions are append-only,
content-addressed where possible. Mutable workflow aggregates carry a `revision`.

| Record | Required binding |
| --- | --- |
| Mandate version | Company; representative identity/type and verification references; exact scope/authority/action codes; effective/expiry dates; terms/document hashes; signer identities and signature evidence; predecessor |
| Filing package version | Filing kind; exact period; company; ordered artifact handles/hashes/content types; source record revisions; preparation exceptions; schema/template version; predecessor; canonical manifest SHA-256 |
| Quote version | Package version **and digest**; scope of service; exact currency/decimal fee components and taxes if determined; total; expiry; commercial-terms version; predecessor |
| Service entitlement version | Tenant; plan/add-ons; covered service dates and exact agreed scope; approved price/terms version; billing obligation references; predecessor. Included quote snapshots reference this version; coverage is not payment proof. |
| Review request | Owner actor/session audit ID; package/quote/mandate version IDs; acknowledged terms/version; request ID/idempotency key; immutable request snapshot |
| Owner consent version | Exact package/quote/mandate/terms versions and digests; authorized service action; owner actor/time; predecessor; withdrawal evidence. Applicability can become stale without rewriting the consent. |
| Professional decision | Reviewer identity/role; exact reviewed package digest; decision/reasons; timestamp; authority-scope check and mandate version; any required changes |
| Signature/payment/submission attempt | Adapter/capability; stable attempt ID; bound versions; provider references; raw event/receipt digest; independent state; audit links |

Package changes never overwrite reviewed or quoted material. A replacement package
invalidates applicability of the earlier quote/review decision; history remains visible.
Mandate changes do not silently widen an existing request. Revalidate scope, validity
and revocation immediately before any external execution, not only at checkout.

## Proposed owner-facing API

All owner mutations require current session, server-derived tenant, exact allowed
Origin, session-bound CSRF, `Idempotency-Key`, and expected aggregate revision
(`If-Match`). Reusing a key with a different canonical body returns 409. Stale revision
returns 409 without side effects. IDs from another tenant return 404 without disclosure.
Contributors have no access to these actions.

The existing no-JS, server-rendered Vault uses equivalent hidden form fields:
`csrf_token`, `idempotency_token`, and `expected_revision`. The server issues and
persists the opaque idempotency token bound to owner/action/target/revision; it binds
the canonical validated command digest on first submission. Gateway normalizes these
fields into the same control command used by JSON `Idempotency-Key`/`If-Match` headers.
Missing, conflicting header/form representations, wrong bindings and stale revisions
fail identically. User-entered business values are not hidden authority claims.

Validation-error redisplay and browser retries retain the same attempt token and
revision. A timeout/ambiguous outcome does **not** mint a new token or repeat a payment/
signature/submission attempt. A session-authorized command-status read resolves the
existing attempt, including after reload; a new intent is issued only for an explicitly
new operation once the previous outcome is resolved. Successful form actions use
POST/redirect/GET. No new JavaScript/CSP permission is required or assumed.

```text
GET  /vault/mandate
GET  /vault/filings
GET  /vault/filings/{filing_id}
POST /vault/mandate/drafts
POST /vault/mandate/{id}/versions
POST /vault/mandate/{id}/signature-requests        [adapter-gated, later phase]
POST /vault/mandate/{id}/revocation-requests       [human/legal handling policy needed]
POST /vault/filings/{id}/review-requests
POST /vault/review-requests/{id}/cancellation-requests
POST /vault/review-requests/{id}/payment-attempts  [adapter-gated, later phase]
GET  /vault/evidence/{opaque_handle}              [authenticated, manifest-scoped]
```

Evidence upload needs a bounded, authenticated staging endpoint through the control
boundary or a dedicated tenant-bound upload adapter. Validate actual MIME/signature,
size, malware policy and hash; archive durable bytes before referencing a version.
Do not give gateway database/workspace write credentials or accept arbitrary paths.
Representative legal-name/contact changes are versioned; their verification state
is separate. Authority coverage uses explicit codes, not free-text instructions.

No owner endpoint marks payment successful, validates a signature, approves a
professional review or sets `submitted`. Owner actions express intent only. A
server-generated quote cannot be edited by submitting a different amount/currency.

Example filing view (fixture values, **not real prices or provider choices**):

```json
{
  "schema_version": 1,
  "id": "fil_fixture",
  "revision": 3,
  "period": {"date_from": "2025-01-01", "date_to": "2025-12-31"},
  "package": {"version_id": "pkg_fixture_v1", "sha256": "<digest>", "state": "prepared"},
  "mandate": {"version_id": null, "state": "missing", "coverage": "unknown"},
  "quote": {"version_id": null, "state": "unquoted", "currency": null, "total": null},
  "review": {"request_id": null, "state": "not_requested"},
  "consent": {"version_id": null, "state": "not_given", "bound_versions": null},
  "payment": {"state": "not_requested", "paid_amount": null, "currency": null},
  "submission": {"state": "not_started", "receipt_handle": null},
  "allowed_actions": ["view_package"],
  "blockers": [{"code": "commercial_terms_not_configured", "scope": "review_request"}],
  "generated_at": "2026-09-07T10:00:00Z"
}
```

`allowed_actions` is calculated server-side and enforced again on commands; it is
not authorization supplied by the UI. Read responses include source timestamps,
evidence handles and reasons. Null amounts/dates remain unknown, never zero/signed/paid.

## Independent state contracts

| Concern | Proposed states and evidence boundary |
| --- | --- |
| Mandate | `missing`, `draft`, `awaiting_signature`, `signed_unverified`, `active`, `rejected`, `expired`, `revoked`, `superseded`. `active` requires verified signature/representative/scope evidence under an agreed policy, not merely a PDF. |
| Mandate coverage for filing | `unknown`, `covered`, `not_covered`, `expired`, `revoked`; derived for the exact authority/action/company/time, independently of payment. |
| Package | `preparing`, `needs_input`, `prepared`, `superseded`; preparation says nothing about review or filing. |
| Quote | `unquoted`, `quoted`, `accepted`, `expired`, `withdrawn`, `superseded`; acceptance binds exact immutable version and package digest. |
| Review request | `not_requested`, `requested`, `awaiting_prerequisites`, `in_review`, `changes_requested`, `approved`, `declined`, `cancellation_requested`, `cancelled`. Approved is a named professional decision on the exact package. |
| Owner consent | `not_given`, `current`, `stale`, `withdrawn`; exact package/quote/mandate/terms bindings are checked independently of review and payment. |
| Payment | `not_requested`, `pending`, `authorized`, `paid`, `failed`, `cancelled`, `partially_refunded`, `refunded`, `disputed`, `unknown`. Provider-verified events establish monetary outcomes. |
| Submission | `not_started`, `ready_for_human_submission`, `in_progress`, `outcome_unknown`, `receipt_received`, `accepted`, `rejected`. A transport receipt is not necessarily authority acceptance. |

Payment success never transitions submission to accepted. Submission action without
a verified receipt remains pending/unknown, never “filed” based on a generated export.
Receipt display includes authority, reference, received/submitted timestamps where
supported, and immutable evidence; do not invent missing dates or numbers.

A stale request does **not** imply an active mandate or unpaid payment. A previously
paid request whose package changes stays paid against its original quote. Its consent
and review applicability become stale; replacement work awaits fresh consent/review
and an explicit commercial decision about entitlement applicability, genuinely
out-of-scope additional fees, cancellation or
refund. Never charge again, reset `paid` to pending, refund automatically, or silently
transfer the earlier consent/payment binding. Design must render these independent
objects instead of deriving them from a single prototype stage variable.

## Provider-neutral adapters and event evidence

Signature adapter: create/cancel/query an envelope for fixed document hashes and
signer roles; normalize completion/decline/expiry; retrieve signed bytes and audit
certificate. Payment adapter: create/query/cancel an attempt bound to immutable quote
amount/currency; normalize authorization/capture/failure/refund/dispute. No provider
name, provider fee or signing method is assumed. Approved service prices above do
not select or enable a payment provider.

Webhook ingress is outside owner-session endpoints and initially disabled. When a
provider is chosen it must verify signatures against configured credentials, timestamp
and replay window **before** interpreting a payload. Persist exact event bytes/hash,
verified provider account/environment, stable event ID and verification metadata.
Resolve provider references through stored attempt bindings; never trust a tenant ID,
amount, currency or package ID asserted only by an event body. Enforce event idempotency,
amount/currency checks and monotonic/valid transitions; tolerate out-of-order events
by reconciliation/query, not blind status assignment. Unknown/replayed/contradictory
events produce an exception trail. Browser redirects are never payment/signature proof.

External professional submission may initially be manual. A separately authenticated
reviewer records execution and uploads receipt evidence. Provider automation, if
approved later, uses narrowly scoped external credentials outside tenant agents, human
approval tied to exact package/mandate, idempotent attempt IDs, and an `outcome_unknown`
state after timeouts. Do not blindly retry an uncertain authority submission.

## Implementation phases and initial usable states

1. **Fixture/design now:** all labels may be prototyped using explicit fixture data.
   Real missing state remains `mandate:missing`, `quote:unquoted`,
   `review:not_requested`, `payment:not_requested`, `submission:not_started`.
   Existing prepared artifact versions can be represented without provider actions.
2. **Internal preparation/evidence:** immutable package/mandate version records,
   bounded evidence ingestion, tenant projections, owner APIs, audit/outbox and
   concurrency/idempotency tests. `draft`, `signed_unverified`, `prepared`,
   `needs_input`, `superseded` are usable without a live provider. No automatic active
   mandate or “signed” claim from upload alone.
3. **Human service workflow:** reviewer identity/authorization, commercial quote
   policy, owner request/cancellation, human mandate verification, review decisions
   and recorded manual submission evidence. Enable `requested/awaiting_prerequisites`
   only after deciding whether incomplete mandates/unquoted work may enter the queue.
   No real checkout or authority automation is necessary for internal preparation.
4. **Optional provider integrations:** signature/payment sandbox adapters, verified
   event intake/reconciliation, then separately approved live enablement. Charging
   and submission gates follow explicit commercial policy. Production authority
   automation is a separate scope, not an automatic next step of this proposal.

Required tests: cross-tenant/role/CSRF isolation; contributor denial; immutable version
and quote binding; stale-revision/idempotency conflicts; supersession/revocation at
execution; scope/expiry checks; webhook signature, replay, account/environment and
amount mismatch; out-of-order events; cancellation/refund races; duplicate/uncertain
submission; receipt versus acceptance versus payment; durable evidence/outbox recovery.

## Missing decisions / blockers to real activation

- Eisledger's operating legal entity is the appointed firm. Its verified legal
  profile, representatives/signing powers and applicable professional authorization
  remain to be supplied. Which authenticated professional role
  verifies mandates, reviews work and performs submissions? No such reviewer
  identity/work queue/authority execution boundary is established by owner sessions.
- Mandate wording, exact authorities/actions, signer/representation verification,
  effective date, expiry, revocation handling and legally adequate signature/evidence
  requirements need approved policy. This is not a legal conclusion about sufficiency.
- Standard service prices and included review/submission are approved above. Still
  decide the invoice issuer, applicable VAT treatment, exact agreed annual filing
  scope, entitlement dates/renewals, employee-month billing basis/proration, quote
  validity, and out-of-scope/rework/refiling terms. No second review fee for covered
  services; no invented tax rate or authority charge.
- When are authorization/capture required: before review, after approval, or before
  submission? What happens on rejection, rework, mandate withdrawal, cancellation,
  partial completion, refunds and disputes? Payment cannot answer these questions.
- Which signature/payment providers and supported methods, test/live accounts,
  credential ownership, verified webhook mechanisms, retention and reconciliation
  policies are approved? Interfaces can be built without choosing a vendor.
- Which filings are initially supported, who checks deadlines, which receipt types
  establish transport versus legal acceptance, and who handles uncertain outcomes?

These decisions block real commercial/signature/submission activation, not supported
tenant accounting preparation or fixture-only design.
