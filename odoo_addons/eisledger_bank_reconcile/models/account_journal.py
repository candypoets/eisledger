from copy import deepcopy

from odoo import api, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    @api.model_create_multi
    def create(self, vals_list):
        # Core fills liquidity-account IDs into vals in place. If PostgreSQL
        # aborts this transaction, Odoo retries with the same RPC arguments;
        # reusing a rolled-back account ID then violates the journal FK.
        # Let each native attempt derive its own values, without write retries
        # or changing recovery/identity rules at the caller.
        return super().create(deepcopy(vals_list))
