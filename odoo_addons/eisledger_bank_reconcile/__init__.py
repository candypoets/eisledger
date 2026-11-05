from . import models


def post_init_hook(env):
    env['account.reconcile.model']._eisledger_ensure_reference_rule(
        env['res.company'].search([]))
