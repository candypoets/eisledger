import json
import os

from odoo import Command


def _configuration(env):
    path = os.environ.get("EISLEDGER_TENANT_CONFIG")
    if not path:
        raise RuntimeError("EISLEDGER_TENANT_CONFIG is required")
    with open(path, encoding="utf-8") as stream:
        values = json.load(stream)
    if values.get("database") != env.cr.dbname:
        raise RuntimeError("tenant bootstrap secret is bound to another database")
    return values


def configure_agent_user(env):
    values = _configuration(env)
    company = env.company
    readonly_group = env.ref("account.group_account_readonly")
    internal_group = env.ref("base.group_user")
    user_values = {
        "name": "Eisledger Accounting Agent",
        "login": values["username"],
        "email": values["company"]["email"],
        "password": values["password"],
        "company_id": company.id,
        "company_ids": [Command.set([company.id])],
        "groups_id": [Command.set([internal_group.id, readonly_group.id])],
        "share": False,
        "active": True,
    }
    user = env["res.users"].with_context(no_reset_password=True).search(
        [("login", "=", values["username"])], limit=1
    )
    if user:
        user.write(user_values)
    else:
        env["res.users"].with_context(no_reset_password=True).create(user_values)
