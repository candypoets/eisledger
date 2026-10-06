"""Carry classified purchase purpose into Odoo's own tax postings.

Only grouping metadata is extended. Odoo calculates amounts and distributes
rounding, including mixed-purpose bills; the annual exporter never reallocates VAT.
Global rounding keeps the original aggregate tax group. Mixed purchase purposes
then remain an explicit annual classification gap instead of changing native cents.
"""
from odoo import api, fields, models
from odoo.tools import frozendict
from odoo.addons.l10n_lu_ecdf_base.services.account_reporting import PURCHASE_CATEGORIES, PURCHASE_BASE_FIELDS


class PurchaseReportingLine(models.Model):
    _inherit = 'account.move.line'

    lu_vat_purchase_category = fields.Selection(PURCHASE_CATEGORIES, copy=True,
        help='Purchase purpose retained on the native tax posting; no independent tax calculation.')

    @api.depends('lu_vat_purchase_category', 'company_id.tax_calculation_rounding_method')
    def _compute_tax_key(self):
        super()._compute_tax_key()
        for line in self:
            if line.tax_repartition_line_id and line.tax_line_id.type_tax_use == 'purchase':
                line.tax_key = frozendict({**line.tax_key,
                    'lu_vat_purchase_category': (line.lu_vat_purchase_category or False)
                    if line.company_id.tax_calculation_rounding_method != 'round_globally' else False})

    @api.depends('account_id', 'account_id.lu_vat_purchase_category', 'company_id.tax_calculation_rounding_method')
    def _compute_all_tax(self):
        super()._compute_all_tax()
        repartitions = self.env['account.tax.repartition.line']
        for line in self:
            grouped = {}
            for key, values in line.compute_all_tax.items():
                repartition = repartitions.browse(key.get('tax_repartition_line_id') or [])
                if repartition and repartition.tax_id.type_tax_use == 'purchase':
                    key = frozendict({**key,
                        'lu_vat_purchase_category': (line.account_id.lu_vat_purchase_category or False)
                        if line.company_id.tax_calculation_rounding_method != 'round_globally' else False})
                grouped[key] = values
            line.compute_all_tax = grouped

    def _lu_purchase_category(self):
        self.ensure_one()
        if self.lu_vat_purchase_category:
            return self.lu_vat_purchase_category
        if self.account_id.lu_vat_purchase_category:
            return self.account_id.lu_vat_purchase_category
        # Existing posted invoices predate the grouping metadata. Reuse a
        # classification only when all contributing native bases agree. Never
        # split an old mixed-purpose tax amount or modify the posted ledger.
        origin = self.move_id.tax_cash_basis_origin_move_id or self.move_id
        categories = {base.account_id.lu_vat_purchase_category for base in origin.invoice_line_ids
            if self.tax_line_id in base.tax_ids.flatten_taxes_hierarchy()}
        return next(iter(categories)) if len(categories) == 1 else False

    def _lu_stock_purchase_field(self):
        self.ensure_one()
        if self.account_id.lu_vat_purchase_category != 'stocks' or self.tax_repartition_line_id:
            return None
        taxes = self.tax_ids.flatten_taxes_hierarchy().filtered(lambda tax: tax.type_tax_use == 'purchase')
        rates = {str(float(tax.amount)) for tax in taxes if tax.amount_type == 'percent'}
        return PURCHASE_BASE_FIELDS.get(next(iter(rates))) if len(rates) == 1 and len(taxes) == 1 else None


class PurchaseCashBasisReporting(models.Model):
    _inherit = 'account.partial.reconcile'

    def _prepare_cash_basis_tax_line_vals(self, tax_line, balance, amount_currency):
        values = super()._prepare_cash_basis_tax_line_vals(tax_line, balance, amount_currency)
        values['lu_vat_purchase_category'] = tax_line._lu_purchase_category()
        return values
