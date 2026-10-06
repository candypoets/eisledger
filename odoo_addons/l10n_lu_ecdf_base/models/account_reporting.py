"""Reporting classifications live on the native accounting master records."""
import re
from odoo import api, fields, models
from odoo.addons.l10n_lu_ecdf_base.services.account_reporting import PURCHASE_CATEGORIES, account_defaults


class AccountReporting(models.Model):
    _inherit = 'account.account'

    lu_annual_vat_fields = fields.Char(compute='_compute_lu_annual_fields', store=True, readonly=False,
        help='Annual VAT leaf fields, separated by spaces. Configure once on the account; Odoo computes report totals.')
    lu_vat_purchase_category = fields.Selection(PURCHASE_CATEGORIES,
        compute='_compute_lu_purchase_category', store=True, readonly=False)
    lu_pcn_code = fields.Char(help='Official PCN leaf for a custom account; defaults to its native code. Used by all annual reports.')

    @api.depends('code', 'account_type', 'tag_ids', 'tag_ids.name')
    def _compute_lu_annual_fields(self):
        for account in self:
            defaults, _ = account_defaults(account.code or '', account.account_type)
            # LU chart account tags also contain three-digit PCN statement IDs.
            # Only explicitly namespaced VAT tags may override VAT defaults.
            tags = [re.match(r'^TVA_DECA:(\d{3})$', tag.name or '') for tag in account.tag_ids]
            account.lu_annual_vat_fields = ' '.join(match[1] for match in tags if match) or defaults

    @api.depends('code', 'account_type')
    def _compute_lu_purchase_category(self):
        for account in self:
            _, account.lu_vat_purchase_category = account_defaults(account.code or '', account.account_type)
