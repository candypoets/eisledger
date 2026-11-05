from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # Earlier versions shipped the rule as data for base.main_company only, and a
    # first chart load deleted it. Give every company the rule.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['account.reconcile.model']._eisledger_ensure_reference_rule(env['res.company'].search([]))
