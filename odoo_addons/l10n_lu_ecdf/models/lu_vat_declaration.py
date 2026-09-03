import base64
import hashlib
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError, ValidationError

from odoo.addons.l10n_lu_ecdf.services.tva_form import (
    TVA_ALL_NUMERIC_FIELDS,
    TVA_NUMERIC_FIELDS,
    build_tva_xml,
    normalize_tva_fields,
    validate_tva_xml,
)
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import build_file_reference, validate_xsd


CENT = Decimal("0.01")
FORMULA_TERM = re.compile(r"([+-]?)\s*LUTAX_(\d{3})\.balance")


class LuVatDeclaration(models.Model):
    _name = "lu.vat.declaration"
    _description = "Luxembourg TVA Declaration"
    _order = "period_start desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, default=lambda self: _("New"))
    period_start = fields.Date(string="Period Start", required=True)
    period_end = fields.Date(string="Period End", required=True)
    period_number = fields.Integer(string="Quarter", compute="_compute_period_number", store=True)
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
        default="TVA_DECT-model-1/2024-2026-regression-v1",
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

    agent_matricule = fields.Char(string="Agent Matricule")
    agent_rcs = fields.Char(string="Agent RCS Number")
    agent_vat = fields.Char(string="Agent VAT Number")

    @api.depends("period_start", "period_end")
    def _compute_period_number(self):
        for declaration in self:
            declaration.period_number = declaration._quarter_number() or 0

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

    @api.constrains("period_start", "period_end")
    def _check_calendar_quarter(self):
        for declaration in self:
            if declaration.period_start and declaration.period_end and not declaration._quarter_number():
                raise ValidationError(_("TVA_DECT model 1 requires exact calendar-quarter dates."))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            values = {}
            if record.name == _("New"):
                values["name"] = "TVA %s Q%s" % (record.period_start.year, record.period_number)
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
            descriptions[field_id] = line.name
            expression = line.expression_ids.filtered(lambda item: item.label == "balance")[:1]
            if expression:
                definitions[field_id] = (expression.engine, expression.formula)
        return definitions, descriptions

    def _evaluate_report_fields(self, direct_values, manual_values):
        definitions, descriptions = self._report_definitions()
        cache = {field_id: self._round(value) for field_id, value in direct_values.items()}
        cache.update({field_id: self._round(value) for field_id, value in manual_values.items()})
        active = set()

        def evaluate(field_id):
            if field_id in manual_values:
                return cache[field_id]
            definition = definitions.get(field_id)
            if not definition:
                return cache.get(field_id, Decimal("0.00"))
            engine, formula = definition
            if engine == "tax_tags":
                return cache.get(formula, Decimal("0.00"))
            if engine == "external":
                return cache.get(field_id, Decimal("0.00"))
            if engine != "aggregation":
                return cache.get(field_id, Decimal("0.00"))
            if field_id in active:
                raise UserError(_("Circular Luxembourg tax-report formula at field %s") % field_id)
            active.add(field_id)
            value = Decimal("0.00")
            for sign, referenced in FORMULA_TERM.findall(formula or ""):
                component = evaluate(referenced)
                value += -component if sign == "-" else component
            active.remove(field_id)
            cache[field_id] = self._round(value)
            return cache[field_id]

        for field_id in definitions:
            evaluate(field_id)
        return cache, descriptions

    def action_compute(self):
        self.ensure_one()
        manual_lines = self.ecdf_field_values.filtered(lambda line: line.source == "manual")
        manual_values = {line.field_id: line.amount for line in manual_lines}
        self.ecdf_field_values.filtered(lambda line: line.source != "manual").unlink()

        direct_values = self.env["account.move.line"]._get_lu_vat_tag_values(
            self.period_start, self.period_end, self.company_id.id
        )
        unsupported = sorted(
            field_id
            for field_id, amount in direct_values.items()
            if self._round(amount) and field_id not in TVA_NUMERIC_FIELDS
        )
        report_values, descriptions = self._evaluate_report_fields(direct_values, manual_values)
        report_values.update({field_id: self._round(value) for field_id, value in manual_values.items()})
        normalized = normalize_tva_fields(report_values)

        rows = []
        for field_id in TVA_ALL_NUMERIC_FIELDS:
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
        )
        for line in self.ecdf_field_values:
            if line.field_id in normalized and line.source == "computed":
                line.amount = float(normalized[line.field_id])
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
        return True

    def action_validate_xml(self):
        self.ensure_one()
        if not self.xml_content:
            raise UserError(_("Generate the TVA XML before validating it."))
        errors = validate_tva_xml(self.xml_content, self.file_reference)
        with tools.file_open(
            "l10n_lu_ecdf_base/resources/ecdf-envelope-v1.1.xsd", "rb"
        ) as schema_file:
            errors.extend(validate_xsd(self.xml_content, schema_file.read()))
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

    def action_generate_pdf(self):
        self.ensure_one()
        if self.state not in {
            "locally_schema_validated", "expert_reviewed", "authority_platform_validated", "externally_submitted"
        }:
            if not self.xml_content:
                self.action_generate_xml()
            self.action_validate_xml()
        report = self.env.ref("l10n_lu_ecdf.action_report_tva_review")
        payload, _content_type = report._render_qweb_pdf(report.report_name, res_ids=self.ids)
        filename = "TVA-%s-Q%s-review.pdf" % (self.period_start.year, self.period_number)
        self.write(
            {
                "pdf_file": base64.b64encode(payload),
                "pdf_filename": filename,
                "pdf_sha256": hashlib.sha256(payload).hexdigest(),
                "pdf_generated_at": fields.Datetime.now(),
            }
        )
        return True

    def action_reset(self):
        self.ensure_one()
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

    _sql_constraints = [
        (
            "declaration_field_unique",
            "unique(declaration_id, field_id)",
            "Each eCDF field may occur only once per TVA declaration.",
        )
    ]
