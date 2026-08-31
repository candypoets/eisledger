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


def seed_company(env):
    values = _configuration(env)
    company_values = values["company"]
    company = env.company
    country = env.ref("base.lu")
    currency = env.ref("base.EUR")
    company.write(
        {
            "name": company_values["name"],
            "email": company_values["email"],
            "country_id": country.id,
            "currency_id": currency.id,
        }
    )
    admin = env.ref("base.user_admin")
    admin.write(
        {
            "login": values["admin_username"],
            "password": values["admin_password"],
            "company_id": company.id,
            "company_ids": [Command.set([company.id])],
        }
    )
    parameters = env["ir.config_parameter"].sudo()
    parameters.set_param("eisledger.tenant_id", values["tenant_id"])
    parameters.set_param("eisledger.database", values["database"])
