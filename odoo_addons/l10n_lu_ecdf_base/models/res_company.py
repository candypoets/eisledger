import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_lu_vat_filing_regime = fields.Selection(
        [("unknown", "Needs confirmation"), ("annual_only", "Annual only"),
         ("quarterly", "Quarterly with annual return"),
         ("monthly", "Monthly with annual return")],
        string="VAT filing regime", required=True, default="unknown",
        help="Current regime established from attributable authority/company evidence. "
             "Unknown needs investigation, not a guessed quarterly default. An annual "
             "return alone does not establish annual-only status. Record the source "
             "and effective period in retained evidence. Historical declarations keep "
             "their own evidenced regime; changing this field does not rewrite them. "
             "Unknown and annual-only supply no periodic declaration default.",
    )

    def _lu_vat_declaration_regime(self, periodic=False):
        self.ensure_one()
        regime = self.l10n_lu_vat_filing_regime
        if regime == "unknown" or (periodic and regime == "annual_only"):
            return False
        return regime

    l10n_lu_ecdf_matricule = fields.Char(
        string="eCDF Matricule",
        help="Luxembourg national identification number used in eCDF files.",
    )
    l10n_lu_ecdf_file_prefix = fields.Char(
        string="eCDF File Prefix",
        size=6,
        help="Six-character prefix assigned for eCDF file references.",
    )
    l10n_lu_ecdf_interface = fields.Char(
        string="eCDF Interface",
        help="Interface identifier supplied for the eCDF XML workflow.",
    )

    @api.constrains("l10n_lu_ecdf_matricule")
    def _check_ecdf_matricule(self):
        for company in self:
            value = (company.l10n_lu_ecdf_matricule or "").strip()
            if value and not re.fullmatch(r"\d{11}|\d{13}", value):
                raise ValidationError(_("The eCDF matricule must contain 11 or 13 digits."))

    @api.constrains("l10n_lu_ecdf_file_prefix")
    def _check_ecdf_file_prefix(self):
        for company in self:
            value = (company.l10n_lu_ecdf_file_prefix or "").strip().upper()
            if value and not re.fullmatch(r"[0-9A-Z]{6}", value):
                raise ValidationError(_("The eCDF file prefix must contain 6 letters or digits."))

    @api.constrains("l10n_lu_ecdf_interface")
    def _check_ecdf_interface(self):
        for company in self:
            value = (company.l10n_lu_ecdf_interface or "").strip()
            if value and not re.fullmatch(r"[0-9A-Za-z_-]{1,20}", value):
                raise ValidationError(_("The eCDF interface identifier is invalid."))
