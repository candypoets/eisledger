from odoo import models


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _post_load_data(self, template_code, company, template_data):
        result = super()._post_load_data(template_code, company, template_data)
        # A first chart load deletes the company's reconcile models; restore ours.
        self.env['account.reconcile.model']._eisledger_ensure_reference_rule(
            company or self.env.company)
        return result
