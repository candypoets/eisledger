from __future__ import annotations

import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services.calculator import CALCULATOR_SOURCE_SHA256, CALCULATOR_VERSION
from ..services.fingerprints import canonical_digest, canonical_json


SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"

    def eisledger_rule_payload(self):
        self.ensure_one()
        structures = self._get_parent_structure()
        ordered_ids = []
        seen = set()
        for rule_id, _sequence in structures.get_all_rules():
            if rule_id not in seen:
                seen.add(rule_id)
                ordered_ids.append(rule_id)
        rules = self.env["hr.salary.rule"].browse(ordered_ids).exists().sorted(
            key=lambda rule: (rule.sequence, rule.code or "", rule.id)
        )
        return {
            "schema_version": 2,
            "calculator_version": CALCULATOR_VERSION,
            "calculator_source_sha256": CALCULATOR_SOURCE_SHA256,
            "structure_chain": [structure.code for structure in structures],
            "rules": [
                {
                    "code": rule.code,
                    "sequence": rule.sequence,
                    "active": rule.active,
                    "category": rule.category_id.code,
                    "parent": rule.parent_rule_id.code,
                    "condition_select": rule.condition_select,
                    "condition_range": rule.condition_range,
                    "condition_range_min": rule.condition_range_min,
                    "condition_range_max": rule.condition_range_max,
                    "condition_python": rule.condition_python,
                    "amount_select": rule.amount_select,
                    "amount_fix": rule.amount_fix,
                    "amount_percentage": rule.amount_percentage,
                    "amount_percentage_base": rule.amount_percentage_base,
                    "amount_python_compute": rule.amount_python_compute,
                    "quantity": rule.quantity,
                    "debit_account": rule.account_debit.code,
                    "credit_account": rule.account_credit.code,
                    "appears_on_payslip": rule.appears_on_payslip,
                    "input_codes": sorted(item.code for item in rule.input_ids),
                }
                for rule in rules
            ],
        }

    def eisledger_rules_digest(self):
        self.ensure_one()
        return canonical_digest(self.eisledger_rule_payload())


class LuxembourgPayrollRuleset(models.Model):
    _name = "eisledger.lu.payroll.ruleset"
    _description = "Luxembourg Payroll Knowledge Version"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "valid_from desc, version desc, id desc"

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, index=True, tracking=True)
    version = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        tracking=True,
    )
    structure_id = fields.Many2one(
        "hr.payroll.structure",
        required=True,
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    valid_from = fields.Date(required=True, tracking=True)
    valid_to = fields.Date(tracking=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("recorded", "Recorded"),
            ("retired", "Retired"),
        ],
        required=True,
        default="draft",
        copy=False,
        index=True,
        tracking=True,
    )
    source_references = fields.Text(
        string="Official source references",
        help="Official legal, ACD, CCSS, STATEC or other primary references used by this version.",
        tracking=True,
    )
    source_bundle_sha256 = fields.Char(
        string="Source bundle SHA-256",
        help="SHA-256 of the retained statutory source bundle.",
        tracking=True,
    )
    review_notes = fields.Text(
        help="Optional prior comparisons, reviewer feedback, or implementation notes available to the agent.",
        tracking=True,
    )
    recorded_at = fields.Datetime(readonly=True, copy=False, tracking=True)
    rules_digest = fields.Char(readonly=True, copy=False, index=True, tracking=True)
    rules_payload = fields.Text(
        string="Immutable rule payload",
        readonly=True,
        copy=False,
        help="Canonical calculator and salary-rule snapshot retained for reconstruction.",
    )
    calculator_version = fields.Char(readonly=True, copy=False, tracking=True)

    _sql_constraints = [
        (
            "code_version_company_unique",
            "unique(company_id, code, version)",
            "A payroll knowledge version must be unique within the company.",
        )
    ]

    @api.constrains("valid_from", "valid_to")
    def _check_dates(self):
        for ruleset in self:
            if ruleset.valid_to and ruleset.valid_to < ruleset.valid_from:
                raise ValidationError(
                    _("The payroll knowledge version end date precedes its start date.")
                )

    @api.constrains("company_id", "structure_id")
    def _check_structure_company(self):
        for ruleset in self:
            if ruleset.structure_id.company_id != ruleset.company_id:
                raise ValidationError(_("The salary structure belongs to another company."))
            if ruleset.company_id.country_id.code != "LU":
                raise ValidationError(
                    _("A Luxembourg payroll knowledge version requires a Luxembourg company.")
                )

    @api.constrains("source_bundle_sha256")
    def _check_hashes(self):
        for ruleset in self:
            if ruleset.source_bundle_sha256 and not SHA256_RE.fullmatch(
                ruleset.source_bundle_sha256
            ):
                raise ValidationError(
                    _("Payroll evidence digests must be lowercase SHA-256 values.")
                )

    def current_rules_digest(self):
        self.ensure_one()
        return self.structure_id.eisledger_rules_digest()

    def action_record_version(self):
        for ruleset in self:
            if ruleset.state != "draft":
                raise UserError(_("Only a draft payroll knowledge version can be recorded."))
            structures = ruleset.structure_id._get_parent_structure()
            if not structures.get_all_rules():
                raise UserError(_("The salary structure contains no calculation rules."))
            rules = self.env["hr.salary.rule"].browse(
                [rule_id for rule_id, _sequence in structures.get_all_rules()]
            )
            codes = [rule.code for rule in rules]
            if any(not code for code in codes) or len(codes) != len(set(codes)):
                raise UserError(_("Every salary rule must have a unique non-empty code."))
            rule_payload = ruleset.structure_id.eisledger_rule_payload()
            super(LuxembourgPayrollRuleset, ruleset).write(
                {
                    "rules_digest": canonical_digest(rule_payload),
                    "rules_payload": canonical_json(rule_payload),
                    "calculator_version": CALCULATOR_VERSION,
                    "recorded_at": fields.Datetime.now(),
                    "state": "recorded",
                }
            )
        return True

    def action_retire(self):
        if any(ruleset.state != "recorded" for ruleset in self):
            raise UserError(_("Only a recorded payroll knowledge version can be retired."))
        super(LuxembourgPayrollRuleset, self).write({"state": "retired"})
        return True

    def ensure_applicable(self, date_from, date_to, company, structure):
        self.ensure_one()
        if self.company_id != company or self.structure_id != structure:
            raise UserError(
                _("The payroll knowledge version is bound to another company or salary structure.")
            )
        if date_from < self.valid_from or (self.valid_to and date_to > self.valid_to):
            raise UserError(_("The payroll period is outside the knowledge version dates."))
        return True

    def write(self, values):
        protected = {
            "code",
            "version",
            "company_id",
            "structure_id",
            "valid_from",
            "valid_to",
            "source_references",
            "source_bundle_sha256",
            "review_notes",
            "recorded_at",
            "rules_digest",
            "rules_payload",
            "calculator_version",
            "state",
        }
        if protected.intersection(values):
            if any(ruleset.state in {"recorded", "retired"} for ruleset in self):
                raise UserError(
                    _("Recorded payroll knowledge is retained; create a new version.")
                )
            if {"state", "recorded_at", "rules_digest"}.intersection(values):
                raise UserError(_("Use the payroll knowledge version actions."))
        return super().write(values)

    def unlink(self):
        if any(ruleset.state != "draft" for ruleset in self):
            raise UserError(_("Recorded payroll knowledge is retained as calculation evidence."))
        if self.env["hr.payslip"].sudo().search_count(
            [("lu_ruleset_id", "in", self.ids)], limit=1
        ):
            raise UserError(
                _(
                    "Payroll knowledge referenced by a payslip cannot be deleted; "
                    "retain or retire it instead."
                )
            )
        return super().unlink()
