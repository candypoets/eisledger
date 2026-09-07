# Agent reply HTML email — platform release verification

Local verification, 7 September 2026. No deployment or external test mail authorized.

## Implementation and checks

- Retained the existing branded table layout, warm paper colors, Georgia/Arial,
  rust Ledger CTA, Outlook conditional wrapper and inline cell styling.
- Application-owned shell escapes subject, company, recipient and reply paragraphs;
  explicit line breaks preserve text without CSS whitespace support. Agent HTML is
  never rendered as markup. Malformed/unsafe URLs use the missing-link fallback.
- `workspace.write_outbound` preserves plain text first and adds HTML second in
  `multipart/alternative`. Service passes the application-issued owner Ledger URL,
  not a URL supplied by the accounting agent.
- Delivery uses preserved raw MIME, stable Message-ID, thread headers and a single
  owner recipient. Retry does not regenerate HTML or renew the token. Existing
  contributor privacy checks remain in the integration suite.
- Customer-journey assertions compare preserved and delivered bytes, both MIME
  representations' Ledger URL, hashed-token storage and absence of raw tokens from
  searchable job/outbound records. Raw tokens remain in the restricted saved email.
- Platform inspected the supplied hardened screenshot; the 320/390/800 browser
  checks are reported by the implementation handoff, not newly reproduced here.

## Limits and release gates

- Actual Gmail, classic/new Outlook, Apple Mail and forced dark-mode rendering have
  not been tested. Table/inline-style hardening is not a substitute for those tests.
  No authenticated email-client testing harness or authorized test recipient was
  available. External delivery/inbox placement and sender authentication were not
  exercised by this local verification.
- Link expiry starts at issuance, not when the recipient reads the email. A delayed
  SMTP retry preserves the original deadline and may deliver an expired link;
  existing expired-link recovery permits requesting a fresh owner link. The current
  relative expiry copy is not a countdown from opening the message.
- The shell is English even for non-English accounting replies. Localization and
  unusually large-message clipping remain follow-up acceptance checks, not claims
  of universal client compatibility.
- SMTP ambiguous outcomes can cause duplicate delivery of the same Message-ID;
  stable bytes/idempotency do not promise exactly-once external mail delivery.
- Production release requires explicit authorization. When authorized, use
  `sh scripts/deploy.sh` for production/HTTP-test application and agent image parity.

Platform changes in this verification: defensive URL handling and regression cases
in `email_template.py`/`test_email_template.py`, MIME ordering/privacy assertions in
the existing outbound retry test in `test_mail.py`, and this readiness record.
All other shared changes are preserved.
