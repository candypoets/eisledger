from __future__ import annotations

import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
TAX_CARD_DOCUMENT_TYPES = {
    "tax_card",
    "electronic_tax_card",
    "acd_tax_card",
    "fiche_retenue_impot",
}


class LuxembourgTaxCard(models.Model):
    _name = "eisledger.lu.tax.card"
    _description = "Luxembourg Employee Tax Card"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "valid_from desc, valid_to desc, id desc"

    @api.model
    def _evidence_application_contract(self):
        return {'links': [{'field': 'authority_document_id', 'authorities': ['acd'],
                           'document_types': sorted(TAX_CARD_DOCUMENT_TYPES),
                           'accounting_domains': ['direct_tax', 'payroll_social']}],
                'requirements': [
                    'The active recorded document must belong to company_id and explicitly include employee_id.',
                    'Document effective dates must cover valid_from/valid_to.',
                    'source_reference must equal archive_path; source_sha256 must match the original document.',
                    'mode is a treatment, not a document format; inspect fields for accepted values.',
                    'A correction must concern the same underlying document/facts, not unrelated employer correspondence.']}

    name = fields.Char(compute="_compute_name", store=True)
    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    mode = fields.Selection(
        [
            ("main", "Main tax card"),
            ("main_rate", "Main percentage-rate tax card"),
            ("additional", "Additional tax card"),
            ("missing", "Missing tax card"),
            ("exempt", "Tax-exempt"),
        ],
        string="Tax-card treatment",
        help="Select the evidenced treatment (main, main_rate, additional, missing or exempt), not the document format. Electronic is not a treatment.",
        required=True,
        default="missing",
        index=True,
        tracking=True,
    )
    tax_class = fields.Selection(
        [("1", "Class 1"), ("1a", "Class 1a"), ("2", "Class 2")],
        tracking=True,
    )
    additional_rate = fields.Float(
        string="Percentage withholding rate (%)",
        digits=(16, 6),
        tracking=True,
        help="Exact percentage printed on a main or additional percentage-rate tax card.",
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        readonly=True,
    )
    monthly_deduction = fields.Monetary(
        string="Monthly tax-card deduction",
        currency_field="currency_id",
        tracking=True,
        help="Monthly deduction explicitly recorded on the employee's tax card.",
    )
    cim_amount = fields.Monetary(
        string="Monthly CIM amount",
        currency_field="currency_id",
        tracking=True,
        help="Monthly single-parent tax credit amount printed on the tax card.",
    )
    amvp_amount = fields.Monetary(
        string="Monthly AMVP tax-base deduction",
        currency_field="currency_id",
        tracking=True,
        help="2026 active-ageing deduction printed on the electronic tax card; this reduces taxable semi-net remuneration, not tax euro for euro.",
    )
    cis_eligible = fields.Boolean(string="CIS applicable", tracking=True)
    co2_credit_eligible = fields.Boolean(string="CI-CO2 applicable", tracking=True)
    cissm_eligible = fields.Boolean(string="CISSM applicable", tracking=True)
    valid_from = fields.Date(required=True, index=True, tracking=True)
    valid_to = fields.Date(index=True, tracking=True, help="Leave empty for an open-ended multiannual tax card; corrections remain effective-dated.")
    source_reference = fields.Text(
        required=True,
        tracking=True,
        help="Reference to the retained tax card or authority evidence.",
    )
    source_sha256 = fields.Char(
        string="Source SHA-256",
        required=True,
        tracking=True,
        help="Lowercase SHA-256 digest of the retained source document.",
    )
    authority_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="Email/archive authority projection",
        ondelete="restrict",
        check_company=True,
        tracking=True,
        help=(
            "Recorded projection of the exact ACD attachment received by email. "
            "The source bytes remain only in the tenant inbox/archive."
        ),
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("recorded", "Recorded"),
            ("superseded", "Superseded"),
        ],
        required=True,
        default="draft",
        copy=False,
        index=True,
        tracking=True,
    )
    recorded_at = fields.Datetime(readonly=True, copy=False, tracking=True)
    supersedes_id = fields.Many2one(
        "eisledger.lu.tax.card",
        string="Supersedes tax card",
        copy=False,
        ondelete="restrict",
        tracking=True,
        domain="[('employee_id', '=', employee_id), ('state', '=', 'recorded')]",
        help="Use for a replacement electronic card, including retroactive cards; the prior immutable version remains retained.",
    )
    superseded_by_ids = fields.One2many(
        "eisledger.lu.tax.card",
        "supersedes_id",
        string="Replacement tax cards",
        readonly=True,
    )

    @api.depends("employee_id.name", "mode", "valid_from", "valid_to")
    def _compute_name(self):
        # Selection labels are deliberately resolved without translated values so
        # the stored display name remains stable across the writer's language.
        mode_labels = {
            "main": "Main",
            "main_rate": "Main percentage rate",
            "additional": "Additional",
            "missing": "Missing",
            "exempt": "Exempt",
        }
        for card in self:
            employee = card.employee_id.name or "Employee"
            mode = mode_labels.get(card.mode, card.mode or "")
            period = "%s – %s" % (card.valid_from or "?", card.valid_to or _("Open-ended"))
            card.name = "%s — %s (%s)" % (employee, mode, period)

    @api.model_create_multi
    def create(self, values_list):
        if any(
            values.get("state", "draft") != "draft" or values.get("recorded_at")
            for values in values_list
        ):
            raise UserError(_("Create the tax card as a draft, then use the Record action."))
        return super().create(values_list)

    @api.constrains("valid_from", "valid_to")
    def _check_dates(self):
        for card in self:
            if card.valid_to and card.valid_to < card.valid_from:
                raise ValidationError(
                    _("The tax-card end date precedes its start date.")
                )

    @api.constrains("company_id", "employee_id")
    def _check_employee_company(self):
        for card in self:
            if card.employee_id.company_id != card.company_id:
                raise ValidationError(
                    _("The tax card and employee must belong to the same company.")
                )
            if card.company_id.country_id.code != "LU":
                raise ValidationError(_("A Luxembourg tax card requires a Luxembourg company."))

    @api.constrains("source_sha256")
    def _check_source_sha256(self):
        for card in self:
            if not SHA256_RE.fullmatch(card.source_sha256 or ""):
                raise ValidationError(
                    _("The tax-card source digest must be a lowercase SHA-256 value.")
                )

    @api.constrains(
        "authority_document_id",
        "employee_id",
        "company_id",
        "valid_from",
        "valid_to",
        "source_reference",
        "source_sha256",
    )
    def _check_authority_document(self):
        for card in self.filtered("authority_document_id"):
            document = card.authority_document_id
            if document.state != "recorded":
                raise ValidationError(
                    _("A tax card may use only a recorded authority projection.")
                )
            if not document._is_active_recorded_for_period(
                card.valid_from, card.valid_to
            ):
                raise ValidationError(
                    _(
                        "The tax-card authority projection has an applicable "
                        "recorded correction; link the latest version."
                    )
                )
            if document.company_id != card.company_id:
                raise ValidationError(
                    _("The tax card authority projection belongs to another company.")
                )
            if document.authority != "acd":
                raise ValidationError(
                    _("A tax card authority projection must identify the ACD.")
                )
            if document.accounting_domain not in {"direct_tax", "payroll_social"}:
                raise ValidationError(
                    _("A tax card projection must be classified as direct tax or payroll.")
                )
            if document.document_type not in TAX_CARD_DOCUMENT_TYPES:
                raise ValidationError(
                    _(
                        "The linked authority projection is not a recognized tax card. "
                        "Accepted types are: %(types)s. Select only a type supported "
                        "by the retained document.",
                        types=", ".join(sorted(TAX_CARD_DOCUMENT_TYPES)),
                    )
                )
            if card.employee_id not in document.employee_ids:
                raise ValidationError(
                    _("The tax card projection must explicitly identify the employee.")
                )
            if (
                document.effective_from
                and document.effective_from > card.valid_from
            ) or (
                document.effective_to and (not card.valid_to or document.effective_to < card.valid_to)
            ):
                raise ValidationError(
                    _("The authority projection does not cover the tax-card validity.")
                )
            if document.source_sha256 != card.source_sha256:
                raise ValidationError(
                    _("The tax card and authority projection source digests differ.")
                )
            if document.archive_path != card.source_reference:
                raise ValidationError(
                    _("The tax-card source reference must equal the archived attachment path.")
                )

    @api.constrains(
        "mode",
        "tax_class",
        "additional_rate",
        "monthly_deduction",
        "cim_amount",
        "amvp_amount",
    )
    def _check_card_values(self):
        for card in self:
            if card.mode == "main" and not card.tax_class:
                raise ValidationError(_("A main tax card requires tax class 1, 1a, or 2."))
            if card.mode != "main" and card.tax_class:
                raise ValidationError(_("Only a main tax card can specify a tax class."))
            if card.mode not in {"main_rate", "additional"} and card.additional_rate:
                raise ValidationError(
                    _("Only a percentage-rate tax card can specify a withholding rate.")
                )
            if card.additional_rate < 0 or card.additional_rate > 100:
                raise ValidationError(
                    _(
                        "The additional withholding rate must be between 0 and "
                        "100 percent."
                    )
                )
            if card.monthly_deduction < 0 or card.cim_amount < 0 or card.amvp_amount < 0:
                raise ValidationError(_("Tax-card deductions and credits cannot be negative."))
            if card.amvp_amount > 750:
                raise ValidationError(_("Monthly AMVP cannot exceed EUR 750."))
            if card.amvp_amount and card.mode not in {"main", "main_rate"}:
                raise ValidationError(_("AMVP may be applied only from a main tax card."))
            if card.amvp_amount and card.valid_from.year < 2026:
                raise ValidationError(_("AMVP is available only from 2026."))

    def _superseded_ancestor_ids(self):
        self.ensure_one()
        ancestors = self.browse()
        cursor = self.supersedes_id
        while cursor:
            if cursor == self or cursor in ancestors:
                raise ValidationError(_("A tax-card replacement chain cannot be recursive."))
            ancestors |= cursor
            cursor = cursor.supersedes_id
        return ancestors.ids

    @api.constrains(
        "employee_id",
        "company_id",
        "valid_from",
        "valid_to",
        "supersedes_id",
    )
    def _check_overlapping_cards(self):
        for card in self:
            if card.supersedes_id and (
                card.supersedes_id.employee_id != card.employee_id
                or card.supersedes_id.company_id != card.company_id
            ):
                raise ValidationError(
                    _("A replacement tax card must retain employee and company.")
                )
            ancestor_ids = card._superseded_ancestor_ids()
            overlap = self.sudo().search(
                [
                    ("id", "!=", card.id),
                    ("employee_id", "=", card.employee_id.id),
                    ("company_id", "=", card.company_id.id),
                    *([("valid_from", "<=", card.valid_to)] if card.valid_to else []),
                    "|", ("valid_to", "=", False), ("valid_to", ">=", card.valid_from),
                ],
            )
            unrelated = overlap.filtered(lambda existing: existing.id not in ancestor_ids)
            if unrelated:
                raise ValidationError(
                    _(
                        "Tax-card validity periods cannot overlap for the same "
                        "employee and company unless the new card explicitly "
                        "supersedes every overlapping prior version."
                    )
                )

    def action_record(self):
        for card in self:
            if card.state != "draft":
                raise UserError(_("Only a draft tax card can be recorded."))
            if not card.authority_document_id:
                raise UserError(
                    _(
                        "Record the email/archive ACD authority projection before "
                        "recording the tax card."
                    )
                )
            card._check_authority_document()
            if card.supersedes_id:
                if card.supersedes_id.state != "recorded":
                    raise UserError(_("Only the currently recorded tax card can be superseded."))
                successor = self.search(
                    [
                        ("id", "!=", card.id),
                        ("supersedes_id", "=", card.supersedes_id.id),
                        ("state", "in", ("recorded", "superseded")),
                    ],
                    limit=1,
                )
                if successor:
                    raise UserError(_("That tax card already has a recorded replacement."))
                super(LuxembourgTaxCard, card.supersedes_id).write(
                    {"state": "superseded"}
                )
            super(LuxembourgTaxCard, card).write(
                {"state": "recorded", "recorded_at": fields.Datetime.now()}
            )
        return True

    def write(self, values):
        protected = {
            "employee_id",
            "company_id",
            "mode",
            "tax_class",
            "additional_rate",
            "monthly_deduction",
            "cim_amount",
            "amvp_amount",
            "cis_eligible",
            "co2_credit_eligible",
            "cissm_eligible",
            "valid_from",
            "valid_to",
            "source_reference",
            "source_sha256",
            "authority_document_id",
            "state",
            "recorded_at",
            "supersedes_id",
        }
        if protected.intersection(values):
            if any(card.state in {"recorded", "superseded"} for card in self):
                raise UserError(
                    _(
                        "A recorded tax card is immutable; create a new "
                        "effective-dated card."
                    )
                )
            if {"state", "recorded_at"}.intersection(values):
                raise UserError(_("Use the Record action to finalize a tax card."))
        return super().write(values)

    def unlink(self):
        if any(card.state in {"recorded", "superseded"} for card in self):
            raise UserError(_("A recorded tax card is retained as payroll evidence."))
        return super().unlink()

    def message_post(self, **kwargs):
        if kwargs.get("attachments") or kwargs.get("attachment_ids"):
            raise UserError(
                _(
                    "Tax-card source files enter through verified email and the "
                    "tenant archive; attach the recorded authority projection instead."
                )
            )
        return super().message_post(**kwargs)


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    _EMAIL_ARCHIVE_PROJECTION_MODELS = frozenset(
        {
            "eisledger.authority.document",
            "eisledger.authority.fact",
            "eisledger.lu.tax.card",
            "eisledger.lu.payroll.case",
            "eisledger.lu.payroll.case.attempt",
            "eisledger.lu.payroll.case.issue",
            "eisledger.lu.payroll.review.package",
            "eisledger.lu.ccss.reconciliation",
        }
    )

    @api.model_create_multi
    def create(self, values_list):
        if any(
            values.get("res_model") in self._EMAIL_ARCHIVE_PROJECTION_MODELS
            for values in values_list
        ):
            raise UserError(
                _(
                    "Source correspondence must remain in the verified email/archive "
                    "workflow; these Odoo records accept references, not uploads."
                )
            )
        return super().create(values_list)

    def write(self, values):
        destination = values.get("res_model")
        if destination in self._EMAIL_ARCHIVE_PROJECTION_MODELS or any(
            attachment.res_model in self._EMAIL_ARCHIVE_PROJECTION_MODELS
            for attachment in self
        ):
            raise UserError(
                _(
                    "Odoo attachments cannot be linked to email/archive evidence "
                    "projection records."
                )
            )
        return super().write(values)
