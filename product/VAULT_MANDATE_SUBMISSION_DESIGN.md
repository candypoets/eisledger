# Mandate and review/submission — design handoff

Status: interactive design proposal aligned with platform assessment in product/VAULT_MANDATE_SUBMISSION_API.md. No live authority, signature or payment implementation.

## Source of design

Existing OpenDesign project: eisledger-vault-dashboard.
- company.html#mandate: Settings > Mandate, preserves Email contributors.
- review.html#tva-2026: TVA Q2 2026 service request.
- review.html#payroll-2026: August 2026 declaration context.
- review.html#year-end-2025: FY2025 filing context.
- tva.html, payroll.html, year-end.html?year=2025: contextual Review and submission entry sections.
- workflow.css, mandate.js, submission.js: shared presentation/prototype behavior.

Local exported bundle: /tmp/eisledger-mandate-design/ (all eight files). OpenDesign is the design source; local files only enable frontend review when the preview requires authentication.
Preview base: http://127.0.0.1:7456/api/projects/eisledger-vault-dashboard/raw/
Existing artifact navigation and historical content preserved. Settings labels added to the edited filing pages.

## Experience

Mandate is a persistent company relationship in Settings, outside fiscal-year filtering. Display named professional, scope, effective dates and signed evidence. Entry action Arrange your mandate requests preparation/assignment, never silently signs. Review mandate shows complete versioned document before the eventual configured signature process. Signed is not automatically active: include checking/confirmation state. Expired/revoked authority is visible and cannot authorise new work.

Filing pages show Review and submission beside the relevant period. A dedicated detail page holds package, mandate coverage, service quote, service-payment status and submission receipt. The service quote appears beside the work on desktop and above the agreement on mobile.

Initial fixtures have missing-document states to respect existing page evidence. A bottom design-only selector exposes ready and completed states. Never seed these fixtures or controls in production.

Ready flow: inspect exact package, inspect quote and mandate, explicitly agree to the named service/package, Request review and submission, proceed to configured payment flow, wait for verified capture/payment, professional review, authorised submission, preserved receipt and separately evidenced authority acceptance. This is an initial commercial sequence proposal, subject to platform/product decisions; payment timing/refunds are not established policies.

No browser interaction marks the payment successful, signs a mandate or files with an authority. Prototype buttons only demonstrate request/pending states; completed states are explicit design fixtures. Production truth must come from durable platform evidence.

## Independent state dimensions

Mandate: not arranged, requested, ready to sign, signature checking, active, expired, revoked, error.
Package/service: documents missing, quote unavailable, mandate needed, signature pending, ready, package updated, load error.
Payment: not confirmed, confirmation pending, failed, confirmed (refund/cancellation/dispute handling to be settled with platform).
Review: waiting, reviewing, changes require agreement, complete.
Submission: not recorded, needs attention, receipt available.

Do not flatten these into a single success boolean. Confirmed service payment is not a tax payment, salary payment or filing receipt. A human review remains required before external submission, independent of payment. A mandate grants only its named professional the agreed scope, never the accounting agent authority credentials.

Changed package/quote/mandate invalidates stale consent where relevant. UI displays change summary and requires agreement to the current version; no silent reuse of an earlier approval. Missing input for one employee does not block unaffected payroll preparation; complete aggregate declarations according to their actual required roster.

## Quote and document presentation

All €150 / €125 / €25 figures are visibly illustrative, not actual pricing or tax advice. Production must use an issued quote with currency, line items, applicable tax, filing charges, total, scope, expiry, terms and named service provider. No quote means no payment commitment. Tax liabilities, social contributions and salaries are explicitly separate.

Sample professional and mandate dates are labeled illustrative. Live representative identity, scope, dates, signature, receipt and document availability require stored evidence. Fixture document previews have no legal effect.

## Implementation boundaries to coordinate

Platform owns durable requests/versions, tenant-bound owner authorisation, CSRF/origin, idempotency, package/quote fingerprints, payment and signature provider adapters, authenticated callback handling, human reviewer records and receipt projection.
Frontend wP:p4 owns production vault_ui.py and renders platform-authoritative allowed actions/statuses. Accounting agent owns preparation in tenant Odoo/evidence workspace and has no payment/signature/authority credentials.
No new prerequisite for internal accounting calculation or posting.

Agreed first implementation scope: internal immutable mandate/package versions, evidence/projections, owner draft APIs, audit/outbox and temporary tests. Initial states include missing/draft/signed_unverified/preparing/needs_input/prepared/superseded, with quote unquoted, consent not_given, payment not_requested, review not_requested and submission not_started. Do not enable a service-request queue in that phase. Later request handling requires a commercial prerequisite policy and authenticated professional identity; signature/payment adapters follow in gated sandbox/live phases. Fixtures must be explicitly separated from production. Live provider enablement follows actual mandate/service terms, professional assignment, pricing/tax/refund policy and signature/payment-provider decisions.

## Checks

Playwright Chromium: 8 mandate states, 22 filing states, consent gate, request → payment pending, receipt preview, three filing-context links. No JS page errors or 390px horizontal overflow. Desktop/mobile screenshots inspected. Fee precedes consent in the DOM and visually on mobile; keyboard/screen-reader order verified. Paid record retained on changed-quote state.
Screenshots under /tmp/eisledger-mandate-design/.
No production Python changes, commit, deployment, real signatures/payments/submissions or new agents.

## Platform review incorporated

Architecture assessment is complete, not backend implementation. Keep independent mandate/package/quote/consent/payment/review/submission objects and evidence. Production renders server allowed_actions and enforces owner auth, Origin, CSRF, Idempotency-Key and If-Match. Bind exact version IDs and digests including terms.

Expanded scenarios: invalid/expired quote; mandate expiry/revocation after request; submission pending/unknown; paid request with revised quote; provider-authorized payment without capture; receipt_received without acceptance; accepted only with authority evidence. A changed request does not reset paid state or infer active authority. Rework/refund/additional fee needs explicit commercial policy and fresh applicable consent; no automatic charge/refund.

The HTML uses an explicit scenario fixture map for independent displayed dimensions; it is not a production state machine. Loading failures show unavailable state without overwriting prior platform records. Both expired and revoked mandate coverage use the lapse scenario, with exact cause supplied by platform.

Unresolved activation decisions: appointed professional and verification policy, mandate scope/signature method, service provider/pricing/tax/quote validity, capture timing/rework/refund rules, supported filing acceptance evidence, signature/payment provider choices. These block live commercial activation, not accounting preparation or the completed design.


## Native forms and phase numbering clarification

Production uses native forms under the existing CSP; prototype JavaScript does not imply a production JavaScript or CSP expansion. Form equivalents are csrf_token, idempotency_token and expected_revision, with the same canonical control validation as JSON CSRF/idempotency/revision headers. Persist action/target/revision binding. Redisplay and retry reuse the same attempt; resolve status after an ambiguous outcome rather than issuing a fresh token, payment attempt or charge.

Platform document numbering: phase 1 = fixture/design; phase 2 = first implementation phase (internal evidence, immutable versions/drafts/packages and owner APIs); phase 3 = human/commercial queue; phase 4 = provider adapters. Earlier wording “first implementation phase” means document phase 2. The platform document remains an assessment only; no mandate code or live activation is implied.

## Approved navigation update: Review owns handoffs

Review now has Needs your attention and Review and submission sections, filtered by year. Detailed handoff lives in review.html#tva-2026, review.html#payroll-2026, or review.html?year=2025#year-end-2025, with Review selected and a return-to-Review breadcrumb. Accounting pages show a short Professional handoff section and View in Review link. Settings > Mandate remains the permanent relationship record. submission.html is retained as a compatibility redirect into Review, not a second handoff home.

Updated export for this navigation change: /tmp/eisledger-review-design/ (review.html, three accounting pages, workflow.css, submission.js). Settings export remains /tmp/eisledger-mandate-design/company.html. Native-form/backend contracts unchanged; no live wiring. Checked all three accounting-to-Review links, active navigation, request preview, back-to-hub and mobile overflow; no JS errors. Removed the old contradictory email-only approval copy and aligned FY2025 attention with its missing lease evidence.
