import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from ..services.reference_client import allocate_reference, reference_request_key, ReferenceAllocationError

from ..services.ecdf import DEFAULT_ECDF_INTERFACE, resolve_ecdf_interface, DEFAULT_ECDF_FILE_PREFIX, resolve_ecdf_file_prefix, next_file_reference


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
        default=DEFAULT_ECDF_FILE_PREFIX,
        help="Submitting-organisation configuration, not a client fact. Default 000000 "
             "is synthetic/developer-test only, not an assigned prefix; it cannot "
             "establish submission readiness or a mandate.",
    )
    l10n_lu_ecdf_interface = fields.Char(
        string="eCDF Interface",
        default=DEFAULT_ECDF_INTERFACE,
        help="Software integration identifier. Defaults to operator-selected ZILFMC; "
             "this does not establish CTIE assignment, activation or filing authorization. "
             "Preserve an explicit integration override; do not request it from clients.",
    )

    def _lu_ecdf_interface(self):
        self.ensure_one()
        return resolve_ecdf_interface(self.l10n_lu_ecdf_interface)

    def _lu_ecdf_file_prefix(self):
        self.ensure_one()
        return resolve_ecdf_file_prefix(self.l10n_lu_ecdf_file_prefix)

    def _lu_reference_key(self, source_model, source_id, payload):
        self.ensure_one()
        return reference_request_key(source_model, source_id, {
            'company_id': self.id, 'interface': self._lu_ecdf_interface(),
            'prefix': self._lu_ecdf_file_prefix(), 'payload': payload})

    def _lu_reference_for(self, source, payload, reference_field):
        """Reuse a saved reservation only for the same generation inputs.

        Existing pre-allocator references remain retained; new/changed inputs use
        the shared reservation key. A failed Odoo transaction can retry that key.
        """
        self.ensure_one()
        source.ensure_one()
        key = self._lu_reference_key(source._name, source.id, payload)
        existing = source[reference_field]
        prior_key = source.ecdf_reference_request_key
        if existing and (prior_key == key or not prior_key):
            if not prior_key:
                source.ecdf_reference_request_key = key
            return existing
        reference = self._lu_next_ecdf_file_reference(key)
        source.write({reference_field: reference, 'ecdf_reference_request_key': key})
        return reference

    def _lu_next_ecdf_file_reference(self, request_key):
        self.ensure_one()
        prefix = self._lu_ecdf_file_prefix()
        parameters = self.env['ir.config_parameter'].sudo()
        mode = parameters.get_param('l10n_lu_ecdf.allocator_mode', 'shared')
        if mode == 'shared':
            try:
                return allocate_reference(
                    parameters.get_param('l10n_lu_ecdf.allocator_url'),
                    parameters.get_param('l10n_lu_ecdf.allocator_token'), prefix, request_key)
            except ReferenceAllocationError as exc:
                raise UserError(str(exc)) from None
        if mode != 'local_test':
            raise UserError('Unknown eCDF allocator mode; configure the shared integration')
        # Explicit isolated-test compatibility only; never a failure fallback.
        # No cross-tenant access or external submission coordination is performed.
        self.env.cr.execute("SELECT pg_advisory_xact_lock(%s)", [1936024678])
        parameters = self.env['ir.config_parameter'].sudo()
        key = 'l10n_lu_ecdf.last_file_reference.' + prefix
        # set_param may leave the preceding allocation pending in the ORM.
        # Flush before reading through SQL so repeated calls in one transaction
        # observe the latest allocation, not an older persisted value.
        parameters.flush_model(['key', 'value'])
        self.env.cr.execute("SELECT value FROM ir_config_parameter WHERE key = %s", [key])
        row = self.env.cr.fetchone()
        previous = row[0] if row else None
        reference = next_file_reference(prefix, fields.Datetime.now(), previous)
        parameters.set_param(key, reference)
        return reference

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
