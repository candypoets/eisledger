# Professional review MCP server

Status: implemented (13 Oct 2026), not yet deployed. Extends
[`PROFESSIONAL_CASE_API.md`](PROFESSIONAL_CASE_API.md) with decisions taken on
13 Oct 2026: reviewers are Eisledger staff only, reviewers edit the ledger
directly, and client email goes from the official Eisledger mailbox under the
reviewer's own name.

## Shape

```
Reviewer's Claude (Code / Desktop)
   │ remote MCP (Streamable HTTP, JSON) + OAuth 2.1 (PKCE S256, DCR)
   ▼
review gateway  (eisledger-vault image, review_gateway.py; no secrets, no DB)
   │ unix socket review-control/review.sock
   ▼
orchestrator: ReviewService (review_service.py)
   ├─ control DB: reviewers, cases, sessions, events, decisions, emails, tokens
   ├─ tenant Odoo as the reviewer's own Odoo user (review_odoo.py)
   ├─ tenant workspace + frozen packages (control/filing-packages, review-packages)
   └─ mail worker → official mailbox (review_mail.py)
```

## Cases

- A case is opened for every paid `service_orders` row (`tva_annual YYYY`,
  `year_end YYYY`, `payroll_employee_month YYYY-MM`). An operator can open a
  courtesy case without an order (`case-open`).
- Reviewers claim cases themselves. `list_available_cases` shows unclaimed cases,
  oldest first, with the company, service, period and payment date only.
  `claim_case` gives one reviewer exclusive access to that case. The claim is atomic,
  so if two reviewers try at once only one wins, and the client sees the reviewer's
  name. `release_case` returns a case to the pool, but only before any decision or
  client email. After that, an operator reassigns it with `review_admin assign`,
  which remains the override.
- Covered packages are the current filing preparations whose kind and period fall
  inside the order: TVA covers every `tva_periodic` and `tva_annual` starting in
  the year, year-end covers `year_end` ending in the year, payroll covers the month.
- Package refs: `fpv:<filing case>:<version>` (agent preparation) and
  `rpv:<id>` (drafts regenerated when a reviewer edit session ends). Each carries
  the SHA-256 of its frozen payload; decisions bind to that digest.

## Notifications

- Reviewers are emailed at the staff address the operator registered with
  `reviewer-add`, which is also their login. Mail goes from the official mailbox as
  "Eisledger Review" and is marked `Auto-Submitted`.
- **New paid case:** every active reviewer is told.
- **Still unclaimed:** a reminder goes to every active reviewer every 2 days.
- **Claimed but idle:** after 3 days without reviewer activity, a reminder goes to
  the holder, then every 3 days. Activity resets the timer.
- Each notification is sent once per case, reviewer and reminder period. The
  orchestrator checks once a minute.
- If a reviewer replies from their staff address, the reply is quarantined and
  audited. It never starts client onboarding.

## Tools

| Scope | Tools |
|---|---|
| `review:read` | `list_available_cases`, `list_cases`, `get_case`, `list_documents`, `read_document`, `download_link`, `get_correspondence`, `odoo_read`, `run_review_checks` |
| `review:work` | `claim_case`, `release_case`, `start_edit_session`, `end_edit_session`, `odoo_execute`, `workbench`, `add_note`, `draft_client_email`, `send_client_email`, `discard_client_email`, `release_client_message` |
| `review:attest` | `record_review_decision`, `report_submission` |

- **Edits.** `start_edit_session` takes the tenant's single-operator lock:
  autonomous jobs that start meanwhile are held (`review_held_jobs`) and
  resumed when the session ends or idles out (4 h). `odoo_execute` calls any native
  method and `workbench` runs the agent's `eisledger-odoo` CLI with receipts in
  `jobs/<session>/`. Both need a reason and are audited. They run as a per-tenant
  Odoo user created for the reviewer (groups copied from the agent user), so Odoo's
  chatter names them. If Odoo refuses user management they fall back to the agent
  user, recorded as `odoo_identity: tenant_agent`. Identity, module, access and
  server-configuration models are reserved for the operator.
- **End of session.** Runs the native settlement refresh (`refresh_reports`), freezes the regenerated
  drafts outside the workspace and lists them as new `rpv:` packages.
- **Checks.** `run_review_checks` covers:
  - package blockers and unverified checks;
  - posted balances by account (Odoo `read_group`) and unbalanced totals;
  - draft entries and unreconciled bank lines;
  - posted bills without an attachment;
  - EU customers without a VAT number;
  - foreign-currency drafts;
  - open items due by the period end;
  - lock dates.

  These checks are read-only and never recalculate anything.
- **Email.** `draft_client_email` renders the exact MIME message:
  - From `Name (Eisledger) <official sender>`, To the verified client address;
  - signed with the reviewer's name and title;
  - optionally threaded on a message from the correspondence.

  `send_client_email` needs the draft's SHA-256 and is annotated as destructive, so the
  client asks first. The mail worker delivers it. Client replies on that thread
  become `review_routed` jobs: they are held for the case, never answered by the
  agent, until the reviewer calls `release_client_message` or the case closes.
- **Approval.** `record_review_decision(approved)` returns a 15-minute browser
  link (`/attest/<token>`). Approval is recorded only after the reviewer
  re-enters their password and authenticator code there. The package digest and
  the absence of an open session are re-checked at that moment. `changes_requested`
  is recorded directly. `report_submission` records an authority reference
  after the reviewer filed it themselves, and needs an attested approval.
- **Untrusted content.** Client emails and attachments are always returned
  marked untrusted, and the server instructions tell the client the same.

Eisledger still holds no eCDF, LBR, MyGuichet, LuxTrust, CCSS or payment
authority.

## Security

- Reviewer login is email + scrypt password + RFC 6238 TOTP (single-use steps). After 5
  failures the account locks for 15 min.
- Access tokens last 1 h. Refresh tokens last 30 days and rotate; reusing one
  revokes its family. Only hashes are stored. Disabling a reviewer or resetting
  their TOTP revokes all their tokens.
- Clients register dynamically, as public clients only. Redirect URIs must be https, or
  http on loopback.
- The gateway runs read-only with no capabilities and no secrets, behind Traefik rate
  limits. The control socket is reachable only through the private Compose volume.

## Operate

```sh
# inside the orchestrator container
python -m eisledger.review_admin reviewer-add --email marie@eisledger.com --name "Marie Dupont"
python -m eisledger.review_admin cases                       # syncs paid orders
python -m eisledger.review_admin assign --case rcase_… --reviewer marie@eisledger.com
python -m eisledger.review_admin case-open --tenant tnt_… --service year_end --period 2025
python -m eisledger.review_admin sessions | session-end --case … | case-close --case …
python -m eisledger.review_admin reviewer-disable | reviewer-reset-totp | reviewer-password --email …
```

`reviewer-add` prints the `otpauth://` enrolment URI once, to the operator's
terminal only.

### Enable on a deployment

1. Point DNS for the review host (jeff: `review.eisledger.com`) at the edge.
2. In the deployment env, add `review` to `COMPOSE_PROFILES` and set
   `EISLEDGER_REVIEW_ENABLED=1` (and `EISLEDGER_REVIEW_HOST` if it differs).
3. Run `sh scripts/deploy.sh`. It starts `review` and `review-test` and checks that they use
   the same image as `vault`.

### Connect a reviewer's Claude

```sh
claude mcp add --transport http eisledger-review https://review.eisledger.com/mcp
```

On first use the client opens the Eisledger sign-in page (email, password and
authenticator code). In Claude Desktop, add the same URL as a custom connector.

## Not yet done

- The client-facing Ledger "Review" view does not render `client_visible` review
  events (approved, changes requested, submission reported, notes) yet.
- A per-tenant Odoo reviewer user needs the agent user to hold user-management
  rights. Otherwise edits are attributed in Eisledger's audit only.
- Review prices follow the deployed packages (€200 year-end, €100 TVA year,
  €15 per employee-month). `COMMERCIAL_DECISIONS.md` still marks them superseded.
