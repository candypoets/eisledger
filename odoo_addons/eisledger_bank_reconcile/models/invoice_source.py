"""Native price-basis adaptation. All tax computation remains in account.tax."""
from odoo import models
from odoo.exceptions import UserError


class AccountTax(models.Model):
    _inherit = 'account.tax'

    def eisledger_price_included(self):
        return self._eisledger_price_basis(True)

    def eisledger_price_excluded(self):
        return self._eisledger_price_basis(False)

    def _eisledger_price_basis(self, included):
        self.ensure_one()
        self.check_access_rights('write')
        self.check_access_rule('write')
        if self.price_include == included or not self.amount:
            return self.id
        if self.amount_type not in ('percent', 'division'):
            raise UserError('Source price-basis adaptation requires a supported native tax type.')
        # Serialize configuration in this company, including independently resumed jobs.
        self.env.cr.execute('SELECT id FROM res_company WHERE id=%s FOR UPDATE', [self.company_id.id])
        marker = 'eisledger.%s.tax.%s' % ('gross' if included else 'net', self.id)
        config = self.env['ir.config_parameter'].sudo()
        existing = self.browse(int(config.get_param(marker, '0'))).exists()
        if existing:
            if existing.company_id != self.company_id or existing.price_include != included or existing.amount != self.amount:
                raise UserError('Previously configured price-basis tax differs from its source tax.')
            return existing.id
        gross = self.copy({'name': self.name + (' (gross source price)' if included else ' (net source price)'), 'price_include': included})
        config.set_param(marker, str(gross.id))
        config.set_param('eisledger.%s.tax.%s' % ('net' if included else 'gross', gross.id), str(self.id))
        return gross.id
