import base64
import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError, ValidationError

from odoo.addons.l10n_lu_ecdf.services.tva_form import (
    TVA_ALL_NUMERIC_FIELDS,
    TVA_NUMERIC_FIELDS,
    build_tva_xml,
    calendar_month_number,
    normalize_tva_fields,
    validate_tva_xml,
    require_periodic_tax_amounts,
    regime_choices,
    evaluate_report_definitions,
)
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import build_file_reference, validate_xsd, validate_official_v2


from odoo.addons.l10n_lu_ecdf_base.services.profiles import load_profile, calculate_fields

CENT = Decimal("0.01")


class LuVatDeclaration(models.Model):
    _name = "lu.vat.declaration"
    _description = "Luxembourg TVA Declaration"
    _order = "period_start desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, default=lambda self: _("New"))
    filing_frequency = fields.Selection([('quarterly', 'Quarterly'), ('monthly', 'Monthly')], required=True)
    accounting_regime = fields.Selection([('accrual', 'Sales/accrual'), ('cash', 'Receipts/native cash recognition')], required=True, default='accrual')
    period_start = fields.Date(string="Period Start", required=True)
    period_end = fields.Date(string="Period End", required=True)
    period_number = fields.Integer(string="Period Number", compute="_compute_period_number", store=True)
    language = fields.Selection(
        [("FR", "French"), ("DE", "German"), ("EN", "English")],
        required=True,
        default="FR",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("generated", "Generated"),
            ("locally_schema_validated", "Locally validated"),
            ("expert_reviewed", "Expert reviewed"),
            ("authority_platform_validated", "Authority platform validated"),
            ("externally_submitted", "Externally submitted"),
        ],
        string="Status",
        default="draft",
        readonly=True,
        copy=False,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company, required=True
    )
    currency_id = fields.Many2one(
        "res.currency", string="Currency", related="company_id.currency_id", store=True
    )
    ecdf_field_values = fields.One2many(
        "lu.vat.declaration.line", "declaration_id", string="eCDF Field Values", copy=False
    )
    file_reference = fields.Char(string="eCDF File Reference", copy=False, readonly=True)
    xml_filename = fields.Char(string="XML Filename", copy=False, readonly=True)
    xml_content = fields.Text(string="Generated XML", readonly=True, copy=False)
    xml_file = fields.Binary(string="Download XML", readonly=True, copy=False)
    xml_sha256 = fields.Char(string="XML SHA-256", readonly=True, copy=False)
    schema_profile = fields.Char(
        string="Local Validation Profile",
        default="not-prepared",
        readonly=True,
    )
    generated_at = fields.Datetime(string="Generated At", readonly=True, copy=False)
    validated_at = fields.Datetime(string="Locally Validated At", readonly=True, copy=False)
    validation_errors = fields.Text(string="Validation Errors", readonly=True, copy=False)
    generation_exceptions = fields.Text(string="Generation Exceptions", readonly=True, copy=False)
    pdf_file = fields.Binary(string="TVA Review PDF", readonly=True, copy=False)
    pdf_filename = fields.Char(readonly=True, copy=False)
    pdf_sha256 = fields.Char(string="PDF SHA-256", readonly=True, copy=False)
    pdf_generated_at = fields.Datetime(readonly=True, copy=False)
    pdf_submission_capability = fields.Selection(
        [("review_only", "Review PDF - official interactive template not installed")],
        default="review_only",
        required=True,
        readonly=True,
    )

    filing_version_id = fields.Many2one('ecdf.filing.version', readonly=True, copy=False)
    calculation_trace_json = fields.Text(readonly=True, copy=False)

    def _invalidate_artifacts(self):
        # Keep historical immutable versions; detach only the current output.
        super(LuVatDeclaration, self).write({key: False for key in (
            'xml_content','xml_file','xml_filename','xml_sha256','generated_at',
            'validated_at','validation_errors','pdf_file','pdf_filename','pdf_sha256',
            'pdf_generated_at','filing_version_id','calculation_trace_json',
        )})
        super(LuVatDeclaration, self).write({'state':'draft'})

    def write(self, values):
        if set(values) & {'filing_frequency','accounting_regime','period_start','period_end','company_id','language','agent_matricule','agent_rcs','agent_vat'}:
            self._invalidate_artifacts()
            values={**values,'file_reference':False}
        return super().write(values)

    agent_matricule = fields.Char(string="Agent Matricule")
    agent_rcs = fields.Char(string="Agent RCS Number")
    agent_vat = fields.Char(string="Agent VAT Number")

    @api.onchange("company_id")
    def _onchange_company_filing_frequency(self):
        if self.company_id:
            self.filing_frequency = self.company_id._lu_vat_declaration_regime(periodic=True)

    @api.depends("period_start", "period_end", "filing_frequency")
    def _compute_period_number(self):
        for declaration in self:
            if declaration.filing_frequency == 'monthly':
                try:
                    declaration.period_number = calendar_month_number(declaration.period_start, declaration.period_end)
                except ValueError:
                    declaration.period_number = 0
            else:
                declaration.period_number = declaration._quarter_number() or 0

    def _form_type(self):
        self.ensure_one()
        return 'TVA_DECM' if self.filing_frequency == 'monthly' else 'TVA_DECT'

    def _quarter_number(self):
        self.ensure_one()
        if not self.period_start or not self.period_end:
            return False
        boundaries = {
            (1, 1, 3, 31): 1,
            (4, 1, 6, 30): 2,
            (7, 1, 9, 30): 3,
            (10, 1, 12, 31): 4,
        }
        key = (
            self.period_start.month,
            self.period_start.day,
            self.period_end.month,
            self.period_end.day,
        )
        if self.period_start.year != self.period_end.year:
            return False
        return boundaries.get(key)

    @api.constrains("period_start", "period_end", "filing_frequency")
    def _check_calendar_quarter(self):
        for declaration in self:
            if declaration.filing_frequency == 'monthly':
                try:
                    calendar_month_number(declaration.period_start, declaration.period_end)
                except ValueError as exc:
                    raise ValidationError(str(exc)) from exc
            elif declaration.period_start and declaration.period_end and not declaration._quarter_number():
                raise ValidationError(_("TVA_DECT model 1 requires exact calendar-quarter dates."))

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for values in vals_list:
            values = dict(values)
            if "filing_frequency" not in values:
                company = self.env["res.company"].browse(
                    values.get("company_id") or self.env.company.id)
                values["filing_frequency"] = company._lu_vat_declaration_regime(periodic=True)
            prepared.append(values)
        records = super().create(prepared)
        for record in records:
            values = {}
            if record.name == _("New"):
                values["name"] = "TVA %s %s%s" % (record.period_start.year, "M" if record.filing_frequency == "monthly" else "Q", record.period_number)
            company = record.company_id
            if not record.agent_matricule:
                values["agent_matricule"] = company.l10n_lu_ecdf_matricule
            if not record.agent_rcs:
                values["agent_rcs"] = company.company_registry
            if not record.agent_vat:
                values["agent_vat"] = record._vat_number(company.vat)
            record.write(values)
        return records

    @staticmethod
    def _vat_number(value):
        normalized = (value or "").replace(" ", "").upper()
        return normalized[2:] if normalized.startswith("LU") else normalized

    @staticmethod
    def _round(value):
        return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)

    def _report_definitions(self):
        lines = self.env["account.report.line"].search([("code", "like", "LUTAX_%")])
        definitions = {}
        descriptions = {}
        for line in lines:
            field_id = (line.code or "").removeprefix("LUTAX_")
            if not re.fullmatch(r"\d{3}", field_id):
                continue
            if field_id in definitions:
                raise UserError('Duplicate Luxembourg report definition: ' + field_id)
            descriptions[field_id] = line.name
            expression = line.expression_ids.filtered(lambda item: item.label == "balance")
            if len(expression) != 1:
                raise UserError('Exactly one balance expression required for Luxembourg report field ' + field_id)
            if expression.date_scope != 'strict_range':
                raise UserError('Unsupported Luxembourg report date scope for field ' + field_id)
            definitions[field_id] = (expression.engine, expression.formula, expression.subformula)
        return definitions, descriptions

    def _evaluate_report_fields(self, direct_values, manual_values):
        definitions, descriptions = self._report_definitions()
        try:
            return evaluate_report_definitions(definitions, direct_values, manual_values), descriptions
        except ValueError as exc:
            raise UserError(str(exc)) from exc

    def action_compute(self):
        self.ensure_one()
        if self.company_id != self.env.company or self.currency_id.name != 'EUR':
            raise UserError('Select the declaration company; periodic TVA supports EUR ledger amounts only.')
        # Recomputed figures invalidate every artifact and validation result.
        # Retain manual overrides through the same reset path used by the UI.
        self.action_reset()
        manual_lines = self.ecdf_field_values.filtered(lambda line: line.source == "manual")
        manual_values = {line.field_id: line.amount for line in manual_lines}
        self.ecdf_field_values.filtered(lambda line: line.source != "manual").unlink()

        period_lines = self.env['account.move.line'].search([
            ('company_id', '=', self.company_id.id), ('parent_state', '=', 'posted'),
            ('date', '>=', self.period_start), ('date', '<=', self.period_end)])
        def cash_sale(line):
            taxes = line.tax_ids | line.tax_line_id
            if line.move_id.tax_cash_basis_rec_id:
                origin = line.move_id.tax_cash_basis_origin_move_id
                taxes |= origin.line_ids.tax_ids | origin.line_ids.tax_line_id
            return any(tax.type_tax_use == 'sale' and tax.tax_exigibility == 'on_payment'
                       for tax in taxes)
        sales_cash_inputs = period_lines.filtered(cash_sale)
        # 204/205 is the SALES/RECEIPTS regime. A purchase-side on-payment
        # tax changes deduction recognition, not the company's sales regime.
        if sales_cash_inputs and self.accounting_regime != 'cash':
            raise UserError('Native sales cash-basis inputs detected; explicitly select cash accounting_regime before export.')
        if self.accounting_regime == 'cash' and not self.company_id.tax_exigibility:
            raise UserError('Configure native Odoo cash-basis accounting before selecting the cash regime.')
        eligible = self.env['account.move.line'].search(
            [('id', 'in', period_lines.ids)] + self.env['account.move.line']._get_tax_exigible_domain())

        direct_values = self.env["account.move.line"]._get_lu_vat_tag_values(
            self.period_start, self.period_end, self.company_id.id
        )
        profile = load_profile(self._form_type(), self.period_start.year)
        unsupported = sorted(
            field_id
            for field_id, amount in direct_values.items()
            if self._round(amount) and field_id not in profile["fields"]
        )
        report_values, descriptions = self._evaluate_report_fields(direct_values, manual_values)
        report_values.update({field_id: self._round(value) for field_id, value in manual_values.items()})
        # Official year-specific form totals replace Odoo aggregation formulas.
        # Keep source tags/manual facts; report aggregate fields are checked below.
        raw_values = {**direct_values, **manual_values}
        # Standard l10n_lu derives other sales (472) from taxable/exempt turnover
        # less separately tagged private use and special telecom sales. Ordinary
        # invoice taxes carry rate-grid tags, not an additional +472 tag. Retain
        # that localization-derived input; otherwise official 012/022 become zero
        # while 037 is nonzero. Explicit tagged/manual 472 always takes precedence.
        # Only official form totals are calculated; preserve supplied tax leaves.
        report_inputs = {}
        if "472" not in raw_values and "472" in report_values:
            raw_values["472"] = report_values["472"]
            report_inputs["472"] = str(report_values["472"])
        try:
            require_periodic_tax_amounts(profile, raw_values)
            normalized, adjustments = calculate_fields(profile, raw_values, aliases=(("103", "076"), ("104", "102")), rates=False)
        except ValueError as exc:
            raise UserError(str(exc)) from exc

        rows = []
        for field_id in sorted(k for k,v in profile["fields"].items() if v in {"N","I"}):
            if field_id in manual_values:
                continue
            rows.append(
                {
                    "declaration_id": self.id,
                    "field_id": field_id,
                    "description": descriptions.get(field_id, "eCDF field %s" % field_id),
                    "amount": float(normalized[field_id]),
                    "source": "computed",
                }
            )
        self.env["lu.vat.declaration.line"].create(rows)
        self.generation_exceptions = (
            "Non-zero Odoo Luxembourg tax fields outside the tested TVA profile: %s"
            % ", ".join(unsupported)
            if unsupported
            else False
        )
        self.schema_profile = "%s/%s/model-1/public-rules+legacy-envelope" % (self._form_type(), self.period_start.year)
        self.calculation_trace_json = json.dumps({'type':self._form_type(),'year':self.period_start.year,'period':self.period_number,'accounting_regime':self.accounting_regime,'choices':regime_choices(self.accounting_regime),'company_id':self.company_id.id,'recognition_provider':'odoo.account.move.line._get_tax_exigible_domain','tax_report_eligible_ids':eligible.ids,'tax_recalculated':False,'raw_fields':raw_values,'odoo_report_derived_fields':report_inputs,'fields':{k:str(v) for k,v in normalized.items()},'rounding_adjustments':adjustments,'profile_sha256':profile['sha256']},sort_keys=True,default=str)
        if self.state != "draft":
            self.state = "draft"
        return True

    def _identifiers(self):
        company = self.company_id
        declarer = {
            "MatrNbr": (company.l10n_lu_ecdf_matricule or "").strip(),
            "RCSNbr": (company.company_registry or "NE").strip().upper(),
            "VATNbr": self._vat_number(company.vat) or "NE",
        }
        agent = {
            "MatrNbr": (self.agent_matricule or declarer["MatrNbr"]).strip(),
            "RCSNbr": (self.agent_rcs or declarer["RCSNbr"]).strip().upper(),
            "VATNbr": self._vat_number(self.agent_vat) or declarer["VATNbr"],
        }
        errors = []
        for role, identifiers in (("agent", agent), ("declarer", declarer)):
            if not re.fullmatch(r"\d{11}|\d{13}", identifiers["MatrNbr"]):
                errors.append("%s matricule must contain 11 or 13 digits" % role)
            if identifiers["RCSNbr"] != "NE" and not re.fullmatch(r"[A-Z][0-9]{1,7}", identifiers["RCSNbr"]):
                errors.append("%s RCS number is invalid" % role)
            if identifiers["VATNbr"] != "NE" and not re.fullmatch(r"\d{8}", identifiers["VATNbr"]):
                errors.append("%s VAT number must contain 8 digits without LU" % role)
        if errors:
            raise UserError("\n".join(errors))
        return agent, declarer

    def _ensure_file_reference(self, generated_at):
        if self.file_reference:
            return self.file_reference
        prefix = self.company_id.l10n_lu_ecdf_file_prefix
        reference = build_file_reference(prefix, generated_at, ((self.id - 1) % 99) + 1)
        self.file_reference = reference
        return reference

    def action_generate_xml(self):
        self.ensure_one()
        self.action_compute()
        if self.generation_exceptions:
            raise UserError(self.generation_exceptions)
        company = self.company_id
        interface = (company.l10n_lu_ecdf_interface or "").strip()
        if not interface:
            raise UserError(_("Configure the company's eCDF interface identifier first."))
        agent, declarer = self._identifiers()
        generated_at = fields.Datetime.now()
        reference = self._ensure_file_reference(generated_at)
        values = {line.field_id: line.amount for line in self.ecdf_field_values}
        xml_content, normalized = build_tva_xml(
            file_reference=reference,
            interface=interface,
            agent=agent,
            declarer=declarer,
            year=self.period_start.year,
            period=self.period_number,
            fields=values,
            language=self.language,
            form_type=self._form_type(),
            accounting_regime=self.accounting_regime,
        )
        payload = xml_content.encode("UTF-8")
        self.write(
            {
                "xml_content": xml_content,
                "xml_file": base64.b64encode(payload),
                "xml_filename": "%s.xml" % reference,
                "xml_sha256": hashlib.sha256(payload).hexdigest(),
                "generated_at": generated_at,
                "validated_at": False,
                "validation_errors": False,
                "state": "generated",
            }
        )
        snapshot=json.loads(self.calculation_trace_json)
        snapshot['fields']={k:str(v) for k,v in normalized.items()}
        snapshot['forms']={self._form_type():{**snapshot['fields'],**snapshot['choices']}}
        self.filing_version_id=self.env['ecdf.filing.version'].prepare_version(self.name,self._name,self.id,snapshot,xml_content,{'state':'generated','implemented_public_controls':'passed','schema_scope':'public v2 XSD available; action_validate_xml checks schema','authority_acceptance':False})
        return True

    def action_validate_xml(self):
        self.ensure_one()
        if not self.xml_content:
            raise UserError(_("Generate the TVA XML before validating it."))
        errors = validate_tva_xml(self.xml_content, self.file_reference, form_type=self._form_type(), accounting_regime=self.accounting_regime)
        with tools.file_open(
            "l10n_lu_ecdf_base/resources/ecdf-envelope-v1.1.xsd", "rb"
        ) as schema_file:
            errors.extend(validate_xsd(self.xml_content, schema_file.read()))
        errors.extend(validate_official_v2(self.xml_content))
        if self.generation_exceptions:
            errors.append(self.generation_exceptions)
        self.write(
            {
                "validation_errors": "\n".join(errors) if errors else False,
                "validated_at": fields.Datetime.now() if not errors else False,
                "state": "locally_schema_validated" if not errors else "generated",
            }
        )
        if errors:
            raise UserError(_("Local TVA validation failed:\n%s") % "\n".join(errors))
        return True

    def action_prepare_review(self):
        """Native figures for review, independent of XML transport credentials."""
        self.ensure_one()
        self.action_compute()
        if self.generation_exceptions:
            raise UserError(self.generation_exceptions)
        snapshot = json.loads(self.calculation_trace_json)
        snapshot.update(company_name=self.company_id.name,
                        period_start=str(self.period_start), period_end=str(self.period_end),
                        purpose='review_only', filing_ready=False)
        snapshot['forms'] = {self._form_type(): {**snapshot['fields'], **snapshot['choices']}}
        self.filing_version_id = self.env['ecdf.filing.version'].prepare_version(
            self.name, self._name, self.id, snapshot, '',
            {'state': 'review_only', 'authority_acceptance': False,
             'filing_ready': False, 'calculation_provider': 'odoo'})
        return True

    def action_generate_review_pdf(self):
        self.ensure_one()
        version = self.filing_version_id
        if not version or json.loads(version.validation_report).get('state') != 'review_only':
            raise UserError('Prepare a review snapshot before rendering.')
        version.action_generate_pdf()
        return True

    def action_generate_pdf(self):
        self.ensure_one()
        if self.state not in {
            "locally_schema_validated", "expert_reviewed", "authority_platform_validated", "externally_submitted"
        }:
            if not self.xml_content:
                self.action_generate_xml()
            self.action_validate_xml()
        if not self.filing_version_id:
            self.action_generate_xml()
        self.filing_version_id.action_generate_pdf()
        self.write({'pdf_file':self.filing_version_id.pdf_file,'pdf_sha256':self.filing_version_id.pdf_sha256,'pdf_filename':"TVA-%s-%s%s-review.pdf" % (self.period_start.year,"M" if self.filing_frequency == "monthly" else "Q",self.period_number),'pdf_generated_at':fields.Datetime.now()})
        return True

    def action_reset(self):
        self.ensure_one()
        self._invalidate_artifacts()
        self.write(
            {
                "state": "draft",
                "xml_content": False,
                "xml_file": False,
                "xml_filename": False,
                "xml_sha256": False,
                "generated_at": False,
                "validated_at": False,
                "validation_errors": False,
                "generation_exceptions": False,
                "pdf_file": False,
                "pdf_filename": False,
                "pdf_sha256": False,
                "pdf_generated_at": False,
            }
        )
        self.ecdf_field_values.filtered(lambda line: line.source != "manual").unlink()
        return True


class LuVatDeclarationLine(models.Model):
    _name = "lu.vat.declaration.line"
    _description = "Luxembourg TVA Declaration Line"
    _order = "id"

    declaration_id = fields.Many2one(
        "lu.vat.declaration", string="Declaration", required=True, ondelete="cascade"
    )
    field_id = fields.Char(string="eCDF Field ID", required=True)
    description = fields.Char(string="Description")
    amount = fields.Monetary(string="Amount", required=True, currency_field="currency_id")
    source = fields.Selection(
        [("computed", "Computed"), ("manual", "Manual override")],
        required=True,
        default="computed",
    )
    currency_id = fields.Many2one(
        "res.currency", string="Currency", related="declaration_id.company_id.currency_id", store=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        records=super().create(vals_list)
        records.mapped('declaration_id')._invalidate_artifacts()
        return records

    def write(self, values):
        parents=self.mapped('declaration_id')
        result=super().write(values)
        (parents | self.mapped('declaration_id'))._invalidate_artifacts()
        return result

    def unlink(self):
        parents=self.mapped('declaration_id')
        result=super().unlink()
        parents._invalidate_artifacts()
        return result

    _sql_constraints = [
        (
            "declaration_field_unique",
            "unique(declaration_id, field_id)",
            "Each eCDF field may occur only once per TVA declaration.",
        )
    ]
