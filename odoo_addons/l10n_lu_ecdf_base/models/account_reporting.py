"""Reporting classifications live on the native accounting master records."""
import re
from odoo import api, fields, models
from odoo.addons.l10n_lu_ecdf_base.services.account_reporting import PURCHASE_CATEGORIES, account_defaults


class AccountReporting(models.Model):
    _inherit = 'account.account'

    lu_annual_vat_fields = fields.Char(compute='_compute_lu_annual_fields', inverse='_inverse_lu_annual_fields', store=True,
        help='Annual VAT leaf fields, separated by spaces. Configure once on the account; Odoo computes report totals.')
    lu_vat_purchase_category = fields.Selection(PURCHASE_CATEGORIES,
        compute='_compute_lu_purchase_category', inverse='_inverse_lu_purchase_category', store=True)
    lu_annual_vat_override = fields.Char(copy=False)
    lu_annual_vat_override_set = fields.Boolean(copy=False)
    lu_purchase_category_override = fields.Selection(PURCHASE_CATEGORIES, copy=False)
    lu_purchase_category_override_set = fields.Boolean(copy=False)
    lu_default_annual_vat_fields = fields.Char(compute='_compute_lu_annual_fields', store=True)
    lu_default_purchase_category = fields.Selection(PURCHASE_CATEGORIES,
        compute='_compute_lu_purchase_category', store=True)
    lu_reporting_evidence_json = fields.Text(copy=False,
        help='Retained source references and hashes supporting explicit reporting classification.')
    lu_reporting_reason = fields.Text(copy=False)
    lu_reporting_review_required = fields.Boolean(copy=False,
        help='Account purpose changed after explicit classification. Reassess against evidence before clearing.')

    def _inverse_lu_annual_fields(self):
        for account in self:
            account.write({'lu_annual_vat_override': account.lu_annual_vat_fields,
                           'lu_annual_vat_override_set': True})

    def _inverse_lu_purchase_category(self):
        for account in self:
            account.write({'lu_purchase_category_override': account.lu_vat_purchase_category,
                           'lu_purchase_category_override_set': True})

    def write(self, values):
        # Preserve overrides when native dependencies recompute. A changed purpose
        # requires reassessment; it must never silently certify the old choice.
        if set(values) & {'code', 'name', 'account_type', 'tag_ids'}:
            classified = self.filtered(lambda a: a.lu_annual_vat_override_set
                or a.lu_purchase_category_override_set or a.lu_pcn_code)
            if classified:
                super(AccountReporting, classified).write({'lu_reporting_review_required': True})
        return super().write(values)

    lu_default_journal_ids = fields.One2many('account.journal', 'default_account_id')
    lu_pcn_code = fields.Char(help='Explicit official PCN leaf override. Preserved independently of automatic native defaults.')
    lu_default_pcn_code = fields.Char(compute='_compute_lu_default_pcn_code', store=True,
        help='Official PCN leaf for native LU generated bank/cash accounts, identified by journal role.')

    @api.depends('code', 'account_type', 'company_id.country_id',
                 'lu_default_journal_ids', 'lu_default_journal_ids.type')
    def _compute_lu_default_pcn_code(self):
        for account in self:
            journals = account.lu_default_journal_ids.filtered(lambda j: j.company_id == account.company_id)
            code = account.code or ''
            account.lu_default_pcn_code = False
            if account.company_id.country_id.code != 'LU' or account.account_type != 'asset_cash':
                continue
            if re.fullmatch(r'5130\d{2}', code) and any(j.type == 'bank' for j in journals):
                account.lu_default_pcn_code = '5131'
            elif re.fullmatch(r'5160\d{2}', code) and any(j.type == 'cash' for j in journals):
                account.lu_default_pcn_code = '516'

    @api.depends('code', 'account_type', 'tag_ids', 'tag_ids.name',
                 'lu_annual_vat_override', 'lu_annual_vat_override_set')
    def _compute_lu_annual_fields(self):
        for account in self:
            defaults, _ = account_defaults(account.code or '', account.account_type)
            # LU chart account tags also contain three-digit PCN statement IDs.
            # Only explicitly namespaced VAT tags may override VAT defaults.
            tags = [re.match(r'^TVA_DECA:(\d{3})$', tag.name or '') for tag in account.tag_ids]
            account.lu_default_annual_vat_fields = ' '.join(match[1] for match in tags if match) or defaults
            account.lu_annual_vat_fields = (account.lu_annual_vat_override if account.lu_annual_vat_override_set
                                            else account.lu_default_annual_vat_fields)

    @api.depends('code', 'account_type', 'lu_purchase_category_override', 'lu_purchase_category_override_set')
    def _compute_lu_purchase_category(self):
        for account in self:
            _, category = account_defaults(account.code or '', account.account_type)
            account.lu_default_purchase_category = category
            account.lu_vat_purchase_category = (account.lu_purchase_category_override
                if account.lu_purchase_category_override_set else category)

    lu_standard_reporting_defaults = fields.Boolean(default=True,
        help='Use installed standard chart identity defaults when no explicit annual mapping exists. Disable for repurposed accounts.')

    def _lu_annual_reporting_fields(self, year, form='TVA_DECA'):
        """Effective native configuration; explicit overrides always take precedence."""
        from ..services.reporting_defaults import standard_fields, STANDARD_NAMES
        identities = self.get_external_id()
        result = {}
        for account in self:
            explicit = (account.lu_annual_vat_fields or '').split()
            result[account.id] = explicit
            if explicit or account.lu_annual_vat_override_set or not account.lu_standard_reporting_defaults or account.company_id.country_id.code != 'LU':
                continue
            xmlid = identities.get(account.id, '')
            known_name = next((label for key, label in STANDARD_NAMES.items() if xmlid.endswith('_' + key)), None)
            if not known_name or account.with_context(lang='en_US').name != known_name:
                continue  # Renamed/repurposed accounts require explicit classification.
            result[account.id] = standard_fields(xmlid, account.code,
                                                account.account_type, year, form)
        return result
