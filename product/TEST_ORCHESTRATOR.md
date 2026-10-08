# HTTP behaviour-test environment on befree

Production and test are services in the same compose.yaml. Test services extend
the production definitions and inherit the identical image/build, worker image,
Odoo connection and runtime settings. Only configuration differs; no application
fork or test-specific accounting engine exists.

| Resource | Production | Test |
| --- | --- | --- |
| Orchestrator | 127.0.0.1:18081 | 127.0.0.1:18083 |
| Mail | IMAP/SMTP | HTTP mock intake and stored outbox |
| Data | /srv/eisledger | /srv/eisledger-test |
| Vault | Public live domain | 127.0.0.1:18084 |
| Vault volumes/socket | Production volumes | Separate test volumes |
| Agent profile | /srv/eisledger/codex | /srv/eisledger-test/codex |

Test has no mailbox credentials or Traefik routing. Its Odoo provisioning mode
inherits production (live on befree), creating fresh opaque tenant databases on
the shared Odoo server. Test tenants are tracked solely in the test control DB;
do not target an existing company database or clone it. Real Codex runs consume
the authenticated account's usage. Test identity and scenario evidence are
selected explicitly; the evidence library is not mounted into agent containers.

## Deployment and parity

From /root/code/eisledger, use `sh scripts/deploy.sh`. This builds each image once,
updates both environments, waits for health, and fails on unequal running image
IDs. The agent image setting is inherited, so new jobs use the same worker image.
Already-running jobs retain their original image until completion.

Do not deploy only one orchestrator after rebuilding: a shared mutable image tag
does not update an already-running container. Compose cannot prevent a manual
single-service deployment; the paired deployment command verifies parity.

For initial startup with existing production images:
`docker compose up -d --no-build --wait orchestrator-test vault-test`.
Compose 2.24.4+ is required for the configuration override tags.

Initialize the test Codex directory with mode 0700, owned by 10001:10001.
It needs its own auth.json and config.toml; do not copy production sessions,
memories or logs. If the reused login expires, use scripts/login_codex.sh with
EISLEDGER_HOST_CODEX_HOME=/srv/eisledger-test/codex to authenticate this profile.

## HTTP conversation

POST http://127.0.0.1:18083/v1/mock-mail/inbound with a unique message_id, a
synthetic `from` address, subject, text and optional attachments containing
filename, content_type and content_base64. Follow-up messages use in_reply_to
and references. Preserve each response's job.id and tenant_id. Poll
GET /v1/jobs/{job_id} and read GET /v1/clients/{tenant_id}/outbox for replies.
The mock receiver supplies synthetic authentication; this tests accounting and
conversation handling, not real SMTP delivery or receiver authentication.

Use fresh routing addresses for independent runs. Replay an identical message_id
to check idempotency. Keep the controlled scenario journal outside the tenant.
Library: /srv/eisledger-test-library/accounting.

To browse locally, forward both ports:
`ssh -L 18083:127.0.0.1:18083 -L 18084:127.0.0.1:18084 befree`.
The generated test vault links then open through the forwarded local port.

Simulated-date injection and scheduled scenario events are not implemented by
this deployment. A historical date mentioned in email is not a controlled clock.

## Hybrid operator trial

Set `EISLEDGER_TEST_AGENT_ENGINE=hybrid` to trial one Sol accounting session with
the tenant-local `eisledger-workflow` batch tool. Production keeps its configured
`EISLEDGER_AGENT_ENGINE`. Deploy both environments with `sh scripts/deploy.sh`.
The operator instructions are `agent_context/hybrid/AGENTS.md`. This mode requires
explicit live provisioning in the dedicated test environment. It replaces the
mail-interpreter, recovery and correspondence model invocations; JS still owns
durable scheduling, settlement and reply persistence. Successful batch items are
summarized and exceptions are read selectively. Direct native Odoo records are
read back and published as ordinary accounting events before vault refresh.

### Compact hybrid tool contract

`eisledger-workflow run PLAN.json` returns completed-work counts, pending keys,
blocker ownership and source references. `brief` resumes this working set without
rerunning accounting. `inspect KEY` opens one overview; its explicit `content`,
`detail` and `sources` sections preserve access to full evidence. `record` publishes
verified native changes and `replay` requests ordinary dispatch after a cause
changes. The operator groups shared causes and batches native reads and writes;
successful batch items are not a second manual document-review queue.

Group independent operations, with projected responses normally below 6 KB. These are interface guidelines,
not accounting authority restrictions or completion gates. More work is permitted
when it resolves a specific remaining question. Internal runtime defects are
preserved, not debugged by the tenant accounting operator.

Hybrid pure-source selections persist in the tenant's private workflow directory.
Reuse requires an identical complete packet (including source facts and company
snapshot); changed facts miss the cache. Native reads, account/tax decisions and
failed calls are not persisted there. Ordinary read receipts no longer change the
operator settlement epoch; unknown or potentially mutating calls still do,
including uncertain dispatched writes. This avoids refreshing unchanged reports
merely because the operator read back a record.

The 24,000-token total-context compaction experiment timed out and did not
establish a saving. The current command uses Codex's default compaction policy.
Retry traces append independent threads, preserving missing usage from failed
attempts. `brief` reads current durable event buckets after publication, rather
than treating an old batch snapshot as the remaining work-list.
The operator keeps a small private state memo so compaction does not require
rereading the batch. Account/tax prompt projections omit repeated Gemini field
fingerprints while keeping every value, quotation and normalization explanation.
The full original packet is retained and remains the pure-cache identity.
Existing hash-matching local receipts outside canonical artifact folders are
copied into `internal/operator-evidence` without rerunning the model. Publication
preserves references to events completed before its dispatch rather than failing
verified native records or reopening those completed events.

## Matched full Sol comparison

`sol-baseline` is an explicitly enabled simulation-only comparison adapter,
not a production scheduler. It runs the entire native Odoo accounting request
without the JS batch tree, using the same agent image, `gpt-6.1-sol` with medium
reasoning, source renderer and result contract as hybrid. It requires live tenant
Odoo and a trusted simulation profile; ordinary mail cannot enable it.
Use it only in dedicated fresh test tenants. Keep the configured production and
HTTP test images identical; choose the comparison adapter in the isolated test
service instance. Never clone an existing client's database.

Both routes must receive identical source bytes, email ordering, fiscal context,
preparation requests and empty native starting ledgers. Compare native records,
artifacts and unresolved evidence/capability gaps, not just posted counts. Preserve
all attempt traces and unknown usage; record models, images and cache conditions.
Historical main GrandRoute began with 42 existing moves and used `gpt-5.6-sol`, so
its aggregate is not a matched baseline for fresh `gpt-6.1-sol` hybrid execution.
