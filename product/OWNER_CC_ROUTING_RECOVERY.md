# Known-owner ordinary-CC routing fix and recovery handoff

2026-09-08. Initial fix was local only. User subsequently authorized deployment,
exact-message audited recovery and normal owner reply in the existing simulation
context. See the execution record below for actual completion status.

## Routing change

`_receive_contribution` now returns to the existing owner authentication/intake path
when the service mailbox is visibly addressed, the sender has an existing routing
tenant, and no visible recipient identifies a verified tenant. Unknown CCs do not
create delegated intent, membership, Vault rights or reply recipients.

Do not union the sender's own tenant into explicit recipient targets: a contributor
may own a different company. A unique different recipient tenant still requires its
active exact-sender grant. Multiple visible tenant targets still reject. Existing
owner pinned authentication, original-byte preservation and Message-ID collision
checks remain unchanged. No configuration or tenant profile changes are required.

## Incident-specific recovery: proposed, NOT executed

- Sender: sender@client.example; expected tenant `tnt_7981433caca954a7bb8d`.
- Message-ID: `<010001dd3f0e$a9549e50$fbfddaf0$@gmail.com>`.
- Preserved MIME supplied by trust:
  `/srv/eisledger/control/mail-quarantine/e3/e3e4ee6c8813e81deedefa6fa6006a8c56316d4787903e254c0a2df2a65a6eee.eml`.
- Prior rejection: `contributor_verified_client_missing`, 2026-09-07 21:20:51 UTC.

Blind replay is deliberately still blocked by `mail_intake_fingerprints.disposition`.
Also, `_record_authentication_decision` retains an existing rejected decision on
ordinary re-intake. Resetting only the fingerprint would leave misleading rejected
authentication provenance on a subsequently accepted message. Do not delete either
record or change the original Message-ID to bypass these protections.

Before an authorized recovery:

1. Deploy the tested fix only after authorization, using `sh scripts/deploy.sh` for
   production and HTTP-test image parity. Obtain explicit authorization for recovery
   and reply processing; intake can enqueue automatically consumed accounting work.
2. Revalidate exact original bytes/hash, Message-ID, sender, current routing/profile,
   trusted receiver evidence and intended tenant. Confirm no accepted/staged message,
   job or outbound already exists. Do not use synthetic authentication in production
   or trust unverified Authentication-Results supplied by a replay caller.
3. Implement/test a narrowly scoped operator recovery transaction before use. Bind
   the release to exact fingerprint/raw digest/tenant and rejection reason. Preserve
   the original authentication decision and rejection audit as append-only evidence;
   record a separate recovery authorization and revalidation decision, with operator,
   reason and timestamp. Accepted-message provenance must explicitly reference that
   later decision rather than falsely presenting the initial rejection as acceptance.
4. Release and accept exactly once under intake/DB concurrency protection, without
   an unguarded `rejected -> seen` interval. Recheck all routing/authentication and
   Message-ID bindings; record recovery, acceptance and ordinary job atomically.
   Retry returns the same recovered job; conflicting content/tenant fails closed.
5. Preserve the tenant's separately established fictional simulation configuration.
   Before executing the recovered accounting job, flag that this historical message
   will encounter the current simulation context; user/operator must resolve intent
   without silently resetting the profile or reopening cancelled drafts.
6. Verify owner-only reply and Ledger access, unchanged raw MIME/Message-ID, original
   rejection evidence plus new recovery event, one job, and correct delivery history.

Implemented operator-only `python -m eisledger.mail_recovery`: exact Message-ID,
tenant, raw SHA-256, company-profile SHA-256, operator and authorization are required.
It reads only the original receiver-preserved quarantine evidence, compares reparsed
authentication with the original decision, and revalidates current pinned owner
authentication/routing under the intake transaction. There is no HTTP recovery route.
An append-only `inbound_mail_recoveries` row and audit event accompany acceptance;
the original rejected decision remains unchanged. Job message provenance includes
both decisions and the authorized company-profile snapshot. `--process` explicitly
runs the recovered job; normal durable outbox delivery sends only to the owner.
Recovery retries return the same job. Normal intake still has no rejection bypass.
Cross-process job claims serialize each tenant, and queued workers wait rather than
losing their scheduling notification when an operator process owns the active job.

## Execution record

- Authorization: user expressly approved recovery and reply in the current fictional
  EisLedger simulation context; do not restore the retired company scenario.
- Raw SHA-256: `e3e4ee6c8813e81deedefa6fa6006a8c56316d4787903e254c0a2df2a65a6eee`.
- Company profile SHA-256: `1ae9a21c5441dfe27a82ffe304ee444b2be3e35c3158d2240d9626f5aeedbfd0`.
- Pre-deployment SQLite backup (integrity check: ok) and unchanged company profile:
  `/srv/eisledger/control/owner-cc-recovery-20260908-2Nfz4y/`.
- Previous app/agent/vault images retained with suffix
  `before-owner-cc-recovery-20260908`.
- Verification: 640 tests passed; agent-context validation and diff check passed.
- Deployed with `sh scripts/deploy.sh`; all four app/Vault services healthy.
  Production and HTTP-test app image:
  `sha256:6c3a0c947c45ca604d6983b287bd196a0f641787af93854f24fc4f59c66afe61`.
  Production and HTTP-test Vault image:
  `sha256:9b96fae6af1dbc3f0f02544f1cbd25c165cc0a6a5d08bd27913db20f8a73f0b1`.
  Both orchestrators use `eisledger-agent:local`, resolving to
  `sha256:9190f63bb839912d7b7d9d8553a86827639a4e779c8a665f6874747ce9011759`;
  the actual recovered-job container was verified on that image.
- Recovery created `job_d0f558c7a84e473faf21` once, started
  `2026-09-08T09:13:47.928382+00:00`. Original rejected decision unchanged; job
  provenance contains new acceptance, original rejection and simulation snapshot.
- Job succeeded at `2026-09-08T09:22:23.150731+00:00`; accounting result
  `needs_client_input`, no filing artifacts. Two current-scenario Luxentis invoices
  (total EUR 409.50) posted as moves 5/6. Read-only verification confirms old moves
  1/2/3/4 remain cancelled. Annual workpaper is explicitly TEST / SIMULATION.
- Outbound `mail_d0f558c7a84e473faf21` delivered via normal SMTP outbox at
  `2026-09-08T09:22:32.106104+00:00`, one attempt, recipient
  `sender@client.example` only; no CC/BCC. From is
  `Eisledger <eisledger@eisledger.example>`, multipart plain-text/HTML, original
  In-Reply-To preserved. Reply Message-ID:
  `<reply-job_d0f558c7a84e473faf21@eisledger.example>`.
- Preserved outbound SHA-256:
  `cc2c68ab326a0beb7b6115018c7e373a43c640acf21c4f09d74bf34740450872`.
- Final evidence checks passed: exact quarantine/inbound bytes, unchanged original
  rejected decision, one job, unchanged company profile, owner-only Ledger link,
  no contributor or routing identity created for the CC.
- Delivery means SMTP accepted, not proof of inbox placement or reading. Reply
  requests fiscal-year confirmation and missing close/payment/registration facts;
  no authority submission/payment occurred. The workpaper is simulation-labeled,
  but the generated email does not repeat an explicit simulation disclaimer.
  No extra follow-up email was sent to alter the preserved delivered reply.

## Regression coverage

Temporary-workspace/mock-Odoo tests cover owner with unregistered named CC and
no-CC baseline; exact raw evidence and duplicate intake; changed-recipient Message-ID
collision; owner-only reply/no CC magic link or contributor grant; missing/untrusted/
failing/profile-changed authentication; owner contributing to another tenant with
and without grant; explicit multiple-target ambiguity; missing service recipient;
and previously rejected messages remaining sticky. Existing shared-contributor,
revocation and authentication tests remain in the suite.
