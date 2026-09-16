# Tenant bank-statement access

The installed Odoo Community ACLs grant statement and statement-line writes to
`account.group_account_user` (Show Full Accounting Features). The retained test
agent had `account.group_account_manager` but not that technical group. Copying the
administrator's groups therefore left both models read-only.

`eisledger_agent_access` 17.0.2.0.1 adds the stock full-accounting group when creating
or configuring the tenant agent. No custom ACL, sudo execution mode, global group
implication or company record-rule change is introduced. Existing tenant-only
company membership remains unchanged. Stock permissions include unlink; this is
consistent with the intentional administrator-equivalent tenant accounting role,
not external payment authority.

Fresh bootstrap and the controlled `ensure` hook apply the change. Rebuilding does
not backfill existing databases; do not claim they were changed. Existing tenant
updates require a scoped controlled ensure operation after checking for active jobs.

Manual existing-instance smoke (new synthetic tenant, retained evidence, no paid
agent job, real mailbox, external bank access or additional serving Odoo):

```
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/bank_access_smoke.py
```

The smoke records ACL checks, actual create/write/read-back, single-company scope
and rejection of an unauthorized company context. It is not a full reconciliation
acceptance test. The synthetic tenant and records are retained, not deleted.
Reports are under `/srv/eisledger-test-library/accounting/runs/bank-access-*/`.
