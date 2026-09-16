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
    admin = env.ref("base.user_admin")
    # Keep a distinct user for audit attribution while granting the same Odoo
    # application permissions as this tenant database's administrator.
    # Community's Accounting Manager group does not necessarily imply the
    # technical full-accounting group. Stock bank statement ACLs belong to the
    # latter. Keep normal ACLs/company rules; do not bypass them with sudo mode.
    administrator_groups = admin.groups_id | env.ref("account.group_account_user")
    user_values = {
        "name": "Eisledger Accounting Agent",
        "login": values["username"],
        "email": values["company"]["email"],
        "password": values["password"],
        "company_id": company.id,
        "company_ids": [Command.set([company.id])],
        "groups_id": [Command.set(administrator_groups.ids)],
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
