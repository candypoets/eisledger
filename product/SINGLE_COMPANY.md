# One sender, one company

Each verified sender address, including a sending alias, manages one active legal
entity in a separate tenant/database/workspace. Contributor intake and new grants
are disabled; historical grants remain audit evidence. CC never grants access.

The accounting agent must refuse replacement of an established legal entity even
after explicit confirmation. Same-entity changes require continuity evidence.
Documents clearly belonging elsewhere are preserved but excluded from accounting;
ambiguous relevance requires a precise client question. Counterparties on invoices
are not evidence of a company mismatch. Supported work in mixed batches continues.

A separate authenticated sending alias can onboard another company while replies
arrive in the same physical inbox. Reuse of the original address requires completed
closure and fresh onboarding. Customer deletion/closure is not implemented; never
advertise a delete button. Future closure must handle retention and revoke access,
and prevent old conversation replies from reaching a replacement tenant.

HTTP acceptance must establish the first company before replaying replacement
requests. Verify unchanged Odoo company identity and accounting history, preserved
attachments, explicit refusal/alias guidance, no unrelated entries, and idempotency.

Manual paid replay on the deployed test host:

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 .venv/bin/python acceptance/replay_company_replacement.py
```

Requires the preserved scenario messages (61/62 and 66–68), the dedicated HTTP-test
Codex login, and test orchestrator port 18083. It creates one fresh test tenant and
up to four real Codex jobs; allow up to 30 minutes per job. It copies attachments,
strips quoted historical replies/links, uses synthetic sender and Message-IDs,
and never changes the production tenant. Evidence is written under
`/srv/eisledger-test-library/accounting/runs/company-boundary-<run>/evidence.json`.
Resources are retained for inspection; the script never drops a database. Review
the consolidated replies semantically after structural gates pass. Missing/expired
test login is a blocker, not a passing acceptance result. Reauthenticate that
dedicated profile using the procedure in TEST_ORCHESTRATOR.md before rerunning.

The source ZIP includes a fictional-scenario answer key, so the initial replay
explicitly declares simulation intent. If an older run stopped after its first
successful job because the agent asked to clarify that intent, resume exactly that
conversation with `EISLEDGER_HTTP_REPLAY_RESUME=<24-character-run-id>` alongside
the opt-in flag. This narrowly supported resume validates the recorded tenant/job
and single existing reply, sends a threaded simulation clarification, and creates
no second tenant. Other partial-run states require inspection rather than blind resume.

For the recorded five-job run that failed only at the final payroll result
contract, also set `EISLEDGER_HTTP_REPLAY_RETRY_FINAL=1`. This validates the exact
failed job, unchanged company/ledger baseline and existing reply count before
retrying the last source message with a fresh Message-ID in the same thread.
It retains the failed attempt and tests duplicate delivery of the new attempt.
The same retry flag supports the recorded four-job run whose final result failed
canonical evidence-path validation. It verifies that exact error and its original
baseline before replay. No other failure types are automatically retried.
