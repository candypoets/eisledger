"""Odoo adapter for the deterministic Luxembourg payroll engine.

The statutory arithmetic lives in :mod:`services.calculator`; this model owns
the Odoo inputs, exception trail, journal entry and immutable output archive.
No authority submission or salary payment is performed here.
"""

from __future__ import annotations

from .payroll_setup import PayrollSetupError

import base64
import calendar
import hashlib
import json
import re
from datetime import date, datetime, time
from decimal import Decimal, ROUND_HALF_UP

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from pytz import timezone

from ..services.calculator import (
    CALCULATOR_SOURCE_SHA256,
    CALCULATOR_VERSION,
    calculate_payroll,
    parameters_confirmed,
    parameters_for,
)
from ..services.fingerprints import canonical_digest, canonical_json


CENT = Decimal("0.01")
ZERO = Decimal("0")

# Odoo RPC callers control ``env.context``.  A boolean context flag would
# therefore be an authorization bypass for the immutable payroll guards.  The
# module-private, process-local identity below can be propagated by our own
# recordsets but cannot be forged by a JSON-RPC client.
_LU_ENGINE_INTERNAL = object()

_LU_CALCULATED_PAYSLIP_FIELDS = frozenset(
    {
        "move_id",
        "lu_salary_rules_digest",
        "lu_input_digest",
        "lu_output_digest",
        "lu_calculation_trace",
        "lu_effective_paid_hours",
        "lu_effective_theoretical_hours",
        "lu_effective_scheduled_hours",
        "lu_statutory_payload",
        "lu_statutory_result",
        "lu_exception_state",
        "lu_exception_details",
        "lu_exception_payload",
        "lu_finalization_blockers",
        "lu_history_locked",
        "lu_snapshot",
        "lu_payslip_pdf_attachment_id",
        "lu_payslip_pdf_sha256",
    }
)


LU_COMPONENT_TREATMENTS = {
    "LU_REGULAR": ("ordinary", "regular", True, True, True),
    "LU_MONTHLY_ACCESSORY": ("ordinary", "regular", True, True, True),
    "LU_LEAVE_PAY": ("ordinary", "regular", True, True, True),
    "LU_NOTICE_INDEMNITY": ("ordinary", "regular", True, True, True),
    "LU_OVERTIME_BASE": ("exempt", "overtime_base", True, True, False),
    "LU_OVERTIME_PREMIUM": ("exempt", "none", True, True, False),
    "LU_SUNDAY_PREMIUM": ("exempt", "regular", True, True, False),
    "LU_HOLIDAY_BASE": ("ordinary", "regular", True, True, True),
    "LU_HOLIDAY_PREMIUM": ("exempt", "regular", True, True, False),
    "LU_NIGHT_PREMIUM": ("exempt", "regular", True, True, False),
    "LU_GRATUITY": ("nonperiodic", "gratuity", True, True, False),
    "LU_BENEFIT": ("ordinary", "benefit", False, True, True),
    "LU_TAX_EXEMPT_REGULAR": ("exempt", "regular", True, True, True),
    "LU_TAX_EXEMPT_GRATUITY": ("exempt", "gratuity", True, True, False),
    "LU_TAXABLE_SOCIAL_EXEMPT": ("ordinary", "none", True, True, False),
    "LU_FULLY_EXEMPT": ("exempt", "none", True, True, False),
    "LU_REIMBURSEMENT": ("exempt", "none", True, False, False),
    "LU_UNEMPLOYMENT": ("ordinary", "unemployment", True, True, False),
    "LU_SEVERANCE_STATUTORY": ("exempt", "none", True, True, False),
}

LU_COMPONENT_DECSAL_CATEGORIES = {
    "LU_MONTHLY_ACCESSORY": "accessory",
    "LU_OVERTIME_BASE": "overtime",
    "LU_OVERTIME_PREMIUM": "ignored",
    "LU_SUNDAY_PREMIUM": "accessory",
    "LU_HOLIDAY_PREMIUM": "accessory",
    "LU_NIGHT_PREMIUM": "accessory",
    "LU_GRATUITY": "gratuity_benefit",
    "LU_BENEFIT": "gratuity_benefit",
    "LU_TAX_EXEMPT_GRATUITY": "gratuity_benefit",
    "LU_TAXABLE_SOCIAL_EXEMPT": "ignored",
    "LU_FULLY_EXEMPT": "ignored",
    "LU_REIMBURSEMENT": "ignored",
    "LU_UNEMPLOYMENT": "unemployment",
    "LU_SEVERANCE_STATUTORY": "ignored",
}


LU_RESULT_RULES = {
    "LU_EE_HEALTH_CARE": ("EE_HEALTH_CARE", Decimal("-1")),
    "LU_EE_HEALTH_CASH": ("EE_HEALTH_CASH", Decimal("-1")),
    "LU_EE_PENSION": ("EE_PENSION", Decimal("-1")),
    "LU_EE_DEPENDENCY": ("EE_DEPENDENCY", Decimal("-1")),
    "LU_TAX_PERIODIC": ("TAX_PERIODIC", Decimal("-1")),
    "LU_TAX_NONPERIODIC": ("TAX_NONPERIODIC", Decimal("-1")),
    "LU_CIS": ("CIS", Decimal("1")),
    "LU_CI_CO2": ("CI_CO2", Decimal("1")),
    "LU_CISSM": ("CISSM", Decimal("1")),
    "LU_CIM": ("CIM", Decimal("1")),
    "LU_AMVP": ("AMVP", Decimal("1")),
    "LU_NET": ("NET", Decimal("1")),
    "LU_ER_HEALTH": ("ER_HEALTH", Decimal("1")),
    "LU_ER_PENSION": ("ER_PENSION", Decimal("1")),
    "LU_ER_ACCIDENT": ("ER_ACCIDENT", Decimal("1")),
    "LU_ER_MUTUALITY": ("ER_MUTUALITY", Decimal("1")),
    "LU_ER_OCC_HEALTH": ("ER_OCC_HEALTH", Decimal("1")),
    "LU_ER_FAMILY": ("ER_FAMILY", Decimal("1")),
}

LU_TIME_COMPONENT_CODES = frozenset(
    {
        "LU_OVERTIME_BASE",
        "LU_OVERTIME_PREMIUM",
        "LU_SUNDAY_PREMIUM",
        "LU_HOLIDAY_BASE",
        "LU_HOLIDAY_PREMIUM",
        "LU_NIGHT_PREMIUM",
        "LU_UNEMPLOYMENT",
    }
)

LU_CAPPED_SOCIAL_RISKS = (
    "health_care",
    "health_cash",
    "mutuality",
    "pension",
    "accident",
    "occupational_health",
)

LU_CCSS_CALCULATION_STATEMENT_TYPES = frozenset(
    {
        "ccss_calculation_statement",
        "ccss_assessment",
        "ccss_contribution_statement",
        "ccss_decompte",
    }
)

# These codes rely on a legal classification, time record, valuation,
# authority decision, or reimbursement document that cannot be inferred from
# the amount alone.  Keep the evidence reference in the immutable calculator
# payload rather than treating a familiar code as proof of eligibility.
LU_EVIDENCE_REQUIRED_CODES = frozenset(
    {
        "LU_LEAVE_PAY",
        "LU_NOTICE_INDEMNITY",
        "LU_OVERTIME_BASE",
        "LU_OVERTIME_PREMIUM",
        "LU_SUNDAY_PREMIUM",
        "LU_HOLIDAY_BASE",
        "LU_HOLIDAY_PREMIUM",
        "LU_NIGHT_PREMIUM",
        "LU_GRATUITY",
        "LU_BENEFIT",
        "LU_TAX_EXEMPT_REGULAR",
        "LU_TAX_EXEMPT_GRATUITY",
        "LU_TAXABLE_SOCIAL_EXEMPT",
        "LU_FULLY_EXEMPT",
        "LU_REIMBURSEMENT",
        "LU_UNEMPLOYMENT",
        "LU_SEVERANCE_STATUTORY",
    }
)
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def _money(value):
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"

    lu_use_statutory_engine = fields.Boolean(
        string="Use Luxembourg statutory engine",
        default=False,
        help="Compute this structure with Eisledger's effective-dated LU engine.",
    )


class HrPayslipInput(models.Model):
    _inherit = "hr.payslip.input"

    lu_tax_treatment = fields.Selection(
        [("ordinary", "Ordinary"), ("nonperiodic", "Non-periodic"), ("exempt", "Exempt")],
        string="LU tax treatment",
        default="ordinary",
    )
    lu_social_treatment = fields.Selection(
        [
            ("regular", "All regular risks"),
            ("overtime_base", "Overtime base"),
            ("gratuity", "Gratuity / profit share"),
            ("benefit", "Benefit in kind"),
            ("unemployment", "Unemployment replacement income"),
            ("none", "No LU social contribution"),
        ],
        string="LU social treatment",
        default="regular",
    )
    lu_is_cash = fields.Boolean(string="Cash payment", default=True)
    lu_is_gross = fields.Boolean(string="Included in gross", default=True)
    lu_counts_for_minimum_wage = fields.Boolean(
        string="Counts for minimum wage", default=False
    )
    lu_component_hours = fields.Float(string="Related hours", digits=(16, 4))
    lu_treatment_confirmed = fields.Boolean(
        string="LU treatment confirmed",
        default=False,
        help="Confirms that the tax/social classification is supported by retained evidence.",
    )
    lu_decsal_category = fields.Selection(
        [
            ("base", "Base remuneration"),
            ("accessory", "Monthly accessories"),
            ("overtime", "Overtime base"),
            ("gratuity_benefit", "Gratuities / benefits"),
            ("unemployment", "Unemployment compensation"),
            ("ignored", "Not declared as remuneration"),
        ],
        string="DECSAL category",
        help=(
            "Explicit CCSS DECSAL remuneration bucket. Leave empty when the "
            "category still needs client input; payroll can still be calculated, "
            "but DECSAL preparation will exclude the record."
        ),
    )
    lu_evidence_reference = fields.Text(
        string="LU evidence reference",
        help=(
            "Reference to the retained time record, valuation, legal "
            "classification, authority decision, or reimbursement evidence."
        ),
    )
    lu_evidence_sha256 = fields.Char(
        string="LU evidence SHA-256",
        copy=False,
        help="Lowercase SHA-256 digest of the retained supporting evidence.",
    )

    @api.model
    def _lu_defaults_for_code(self, code):
        treatment = LU_COMPONENT_TREATMENTS.get(code)
        if not treatment:
            return {}
        tax, social, cash, gross, minimum = treatment
        values = {
            "lu_tax_treatment": tax,
            "lu_social_treatment": social,
            "lu_is_cash": cash,
            "lu_is_gross": gross,
            "lu_counts_for_minimum_wage": minimum,
            "lu_treatment_confirmed": True,
        }
        if code in LU_COMPONENT_DECSAL_CATEGORIES:
            values["lu_decsal_category"] = LU_COMPONENT_DECSAL_CATEGORIES[code]
        return values

    @api.model_create_multi
    def create(self, values_list):
        for values in values_list:
            for key, value in self._lu_defaults_for_code(values.get("code")).items():
                values.setdefault(key, value)
        return super().create(values_list)

    @api.onchange("code")
    def _onchange_lu_component_code(self):
        for line in self:
            defaults = line._lu_defaults_for_code(line.code)
            for key, value in defaults.items():
                setattr(line, key, value)

    @api.constrains("lu_component_hours")
    def _check_lu_component_hours(self):
        if any(line.lu_component_hours < 0 for line in self):
            raise ValidationError(_("Luxembourg pay-component hours cannot be negative."))

    @api.constrains("lu_evidence_sha256")
    def _check_lu_evidence_sha256(self):
        for line in self:
            if line.lu_evidence_sha256 and not SHA256_RE.fullmatch(
                line.lu_evidence_sha256
            ):
                raise ValidationError(
                    _("Pay-component evidence must use a lowercase SHA-256 digest.")
                )

    @api.constrains(
        "code",
        "lu_tax_treatment",
        "lu_social_treatment",
        "lu_is_cash",
        "lu_is_gross",
        "lu_counts_for_minimum_wage",
        "lu_treatment_confirmed",
        "lu_decsal_category",
    )
    def _check_lu_canonical_component_treatment(self):
        for line in self:
            expected = line._lu_defaults_for_code(line.code)
            for field_name, expected_value in expected.items():
                if line[field_name] != expected_value:
                    raise ValidationError(
                        _(
                            "Luxembourg component %(code)s has a fixed %(field)s classification.",
                            code=line.code,
                            field=field_name,
                        )
                    )

    @api.constrains("payslip_id", "contract_id", "code")
    def _check_lu_input_parent_and_code(self):
        for line in self:
            slip = line.payslip_id
            if not slip or not slip._is_luxembourg():
                continue
            if line.code == "LU_BASIC" or line.code in LU_RESULT_RULES:
                raise ValidationError(
                    _(
                        "Input code %(code)s is reserved for a Luxembourg "
                        "statutory result.",
                        code=line.code,
                    )
                )
            if line.contract_id != slip.contract_id:
                raise ValidationError(
                    _("A Luxembourg input must use its payslip's contract.")
                )
            duplicate = self.search_count(
                [
                    ("id", "!=", line.id),
                    ("payslip_id", "=", slip.id),
                    ("code", "=", line.code),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(
                    _("A Luxembourg payslip cannot contain duplicate input codes.")
                )

    def write(self, values):
        if values.get("payslip_id"):
            destination = self.env["hr.payslip"].browse(values["payslip_id"])
            destination._ensure_lu_history_mutable()
        return super().write(values)


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    lu_tax_card_id = fields.Many2one(
        "eisledger.lu.tax.card",
        string="Applicable tax card",
        copy=False,
        check_company=True,
        domain="[('employee_id', '=', employee_id), ('state', 'in', ('recorded', 'superseded'))]",
        tracking=True,
    )
    lu_uses_statutory_engine = fields.Boolean(
        related="struct_id.lu_use_statutory_engine", readonly=True
    )
    lu_paid_hours = fields.Float(
        string="Paid base hours",
        digits=(16, 4),
        help="Leave at zero to derive from WORK100. Overtime hours are recorded on their input.",
        tracking=True,
    )
    lu_theoretical_hours = fields.Float(
        string="Full-time theoretical period hours",
        digits=(16, 4),
        help="Leave at zero to derive the period hours from the company's full-time calendar; used for CISSM proration.",
        tracking=True,
    )
    lu_contract_scheduled_hours = fields.Float(
        string="Contract scheduled period hours",
        digits=(16, 4),
        help="Leave at zero to derive the period hours from the contract calendar; used for base-salary absence proration.",
        tracking=True,
    )
    lu_salary_proration_percent = fields.Float(
        string="Base salary proration (%)",
        digits=(16, 6),
        help="Leave at zero to derive from paid/theoretical hours, capped at 100 percent.",
        tracking=True,
    )
    lu_effective_paid_hours = fields.Float(
        string="Calculated paid base hours",
        digits=(16, 4),
        readonly=True,
        copy=False,
    )
    lu_effective_theoretical_hours = fields.Float(
        string="Calculated theoretical hours",
        digits=(16, 4),
        readonly=True,
        copy=False,
    )
    lu_effective_scheduled_hours = fields.Float(
        string="Calculated contract scheduled hours",
        digits=(16, 4),
        readonly=True,
        copy=False,
    )
    lu_annual_ordinary_semi_net = fields.Monetary(
        string="Annual ordinary semi-net reference",
        currency_field="company_currency_id",
        help="Authority-method annual reference used for non-periodic withholding; zero uses a disclosed estimate.",
        tracking=True,
    )
    lu_presumed_annual_credit_gross = fields.Monetary(
        string="Reviewed presumed annual credit gross",
        currency_field="company_currency_id",
        help=(
            "Optional evidenced annual gross used for CIS/CI-CO2 during the year. "
            "Leave zero to use cumulative ordinary remuneration annualised over "
            "salary months plus non-periodic pay once. The final allocation "
            "reconciles the eligible monthly fractions against prior grants."
        ),
        tracking=True,
    )
    lu_is_final_allocation_of_year = fields.Boolean(
        string="Final remuneration allocation of the tax year",
        help=(
            "Enable for an evidenced final allocation before December. December "
            "and a full-month contract end are detected automatically."
        ),
        tracking=True,
    )
    lu_ccss_reconciliation_status = fields.Selection(
        [
            ("pending", "Pending agent reconciliation"),
            ("reconciled", "Reconciled to CCSS statement"),
            (
                "prepared_pending_statement",
                "Prepared; authority statement not yet issued",
            ),
        ],
        string="CCSS cumulative reconciliation",
        required=True,
        default="pending",
        copy=False,
        tracking=True,
        help=(
            "For a cumulative ceiling catch-up, the agent either reconciles the "
            "calculation to the archived CCSS statement or records why that later "
            "authority statement is not yet available."
        ),
    )
    lu_ccss_reconciliation_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="CCSS calculation statement",
        check_company=True,
        copy=False,
        tracking=True,
    )
    lu_ccss_reconciliation_note = fields.Text(
        string="CCSS reconciliation work note",
        copy=False,
        tracking=True,
    )
    company_currency_id = fields.Many2one(related="company_id.currency_id")
    lu_statutory_payload = fields.Text(readonly=True, copy=False)
    lu_statutory_result = fields.Text(readonly=True, copy=False)
    lu_exception_state = fields.Selection(
        [
            ("none", "No exception"),
            ("needs_review", "Needs review"),
            ("needs_client_input", "Needs client input"),
            ("needs_agent_action", "Agent action required"),
        ],
        default="none",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
    )
    lu_exception_details = fields.Text(readonly=True, copy=False, tracking=True)
    lu_exception_payload = fields.Text(
        string="Structured payroll exceptions",
        readonly=True,
        copy=False,
        help=(
            "Canonical JSON separating client-supplied documents, autonomous "
            "agent work and final professional-review items."
        ),
    )
    lu_finalization_blockers = fields.Text(readonly=True, copy=False, tracking=True)
    lu_history_locked = fields.Boolean(readonly=True, copy=False, index=True)
    lu_snapshot = fields.Text(readonly=True, copy=False)
    lu_payslip_pdf_attachment_id = fields.Many2one(
        "ir.attachment", string="Archived payslip PDF", readonly=True, copy=False
    )
    lu_payslip_pdf_sha256 = fields.Char(readonly=True, copy=False)
    lu_correction_kind = fields.Selection(
        [("reversal", "Full reversal"), ("replacement", "Replacement")],
        copy=False,
        tracking=True,
    )
    lu_correction_reason = fields.Text(
        string="Correction reason and evidence",
        copy=False,
        tracking=True,
        help="Explain why the immutable original is being reversed or replaced and reference the retained instruction.",
    )

    def _uses_lu_statutory_engine(self):
        self.ensure_one()
        return self._is_luxembourg() and bool(self.struct_id.lu_use_statutory_engine)

    def _lu_authority_document_covers_period(self, document):
        self.ensure_one()
        return bool(
            document
            and document.state == "recorded"
            and document.company_id == self.company_id
            and (not document.effective_from or document.effective_from <= self.date_from)
            and (not document.effective_to or document.effective_to >= self.date_to)
            and document._is_active_recorded_for_period(self.date_from, self.date_to)
        )

    @api.model_create_multi
    def create(self, values_list):
        internal = self.env.context.get("lu_engine_internal") is _LU_ENGINE_INTERNAL
        if not internal:
            for values in values_list:
                supplied_results = {
                    field_name
                    for field_name in _LU_CALCULATED_PAYSLIP_FIELDS
                    if values.get(field_name) not in (None, False, "")
                }
                if supplied_results:
                    raise UserError(
                        _(
                            "Calculated Luxembourg payroll fields cannot be supplied directly."
                        )
                    )
                company = self.env["res.company"].browse(
                    values.get("company_id") or self.env.company.id
                )
                if (
                    values.get("state") in {"done", "cancel"}
                    and company.country_id.code == "LU"
                ):
                    raise UserError(
                        _(
                            "Create Luxembourg payslips in draft and use the payroll workflow."
                        )
                    )
        return super().create(values_list)

    def _ensure_lu_history_mutable(self):
        if self.env.context.get("lu_engine_internal") is _LU_ENGINE_INTERNAL:
            return
        if any(
            slip.lu_history_locked
            or (slip.state in {"done", "cancel"} and slip._is_luxembourg())
            for slip in self
        ):
            raise UserError(
                _(
                    "Finalized or cancelled Luxembourg payroll is immutable; "
                    "create a new evidence-linked request or correction."
                )
            )

    def _lu_assert_record_relations(self):
        """Validate RPC-bypassable parent relationships from current records."""

        self.ensure_one()
        if self.employee_id.company_id != self.company_id:
            raise UserError(_("The employee and Luxembourg payslip companies differ."))
        contract = self.contract_id
        if contract and (
            contract.employee_id != self.employee_id
            or contract.company_id != self.company_id
        ):
            raise UserError(
                _("The contract must belong to the payslip employee and company.")
            )
        if self.struct_id and self.struct_id.company_id != self.company_id:
            raise UserError(_("The salary structure belongs to another company."))
        if contract and contract.struct_id and contract.struct_id != self.struct_id:
            raise UserError(_("The payslip structure differs from the contract structure."))
        run = self.payslip_run_id
        if run and (
            run.company_id != self.company_id
            or run.date_start != self.date_from
            or run.date_end != self.date_to
            or (run.struct_id and run.struct_id != self.struct_id)
        ):
            raise UserError(
                _("The payroll batch must match the payslip company, period, and structure.")
            )
        if any(line.contract_id != contract for line in self.input_line_ids):
            raise UserError(_("Every Luxembourg input must use the payslip contract."))
        if any(line.contract_id != contract for line in self.worked_days_line_ids):
            raise UserError(_("Every Luxembourg worked-day row must use the payslip contract."))
        if any(
            line.contract_id != contract or line.employee_id != self.employee_id
            for line in self.line_ids
        ):
            raise UserError(
                _("Every Luxembourg result line must use the payslip employee and contract.")
            )

    @api.constrains(
        "employee_id",
        "company_id",
        "contract_id",
        "struct_id",
        "payslip_run_id",
        "date_from",
        "date_to",
    )
    def _check_lu_record_relations(self):
        for slip in self:
            if slip._is_luxembourg():
                try:
                    slip._lu_assert_record_relations()
                except UserError as error:
                    raise ValidationError(str(error)) from error

    @api.constrains(
        "lu_paid_hours",
        "lu_theoretical_hours",
        "lu_contract_scheduled_hours",
        "lu_salary_proration_percent",
        "lu_presumed_annual_credit_gross",
    )
    def _check_lu_hours(self):
        for slip in self:
            if (
                slip.lu_paid_hours < 0
                or slip.lu_theoretical_hours < 0
                or slip.lu_contract_scheduled_hours < 0
            ):
                raise ValidationError(_("Luxembourg payroll hours cannot be negative."))
            if slip.lu_salary_proration_percent < 0 or slip.lu_salary_proration_percent > 100:
                raise ValidationError(_("Salary proration must be between 0 and 100 percent."))
            if slip.lu_presumed_annual_credit_gross < 0:
                raise ValidationError(
                    _("The reviewed presumed annual credit gross cannot be negative.")
                )

    @api.constrains(
        "lu_ccss_reconciliation_status",
        "lu_ccss_reconciliation_document_id",
        "lu_ccss_reconciliation_note",
        "company_id",
        "employee_id",
        "date_from",
        "date_to",
    )
    def _check_lu_ccss_reconciliation(self):
        for slip in self:
            document = slip.lu_ccss_reconciliation_document_id
            status = slip.lu_ccss_reconciliation_status
            note = (slip.lu_ccss_reconciliation_note or "").strip()
            if document:
                if document.state != "recorded":
                    raise ValidationError(
                        _("The CCSS calculation statement must be recorded evidence.")
                    )
                if not document._is_active_recorded_for_period(
                    slip.date_from, slip.date_to
                ):
                    raise ValidationError(
                        _(
                            "The CCSS calculation statement has an applicable "
                            "recorded correction; link the latest version."
                        )
                    )
                if document.company_id != slip.company_id:
                    raise ValidationError(
                        _("The CCSS calculation statement belongs to another company.")
                    )
                if document.authority != "ccss":
                    raise ValidationError(
                        _("The cumulative reconciliation document must be classified as CCSS correspondence.")
                    )
                if document.accounting_domain not in {"payroll_social", "payroll"}:
                    raise ValidationError(
                        _("The CCSS calculation statement must be classified in the payroll domain.")
                    )
                if document.document_type not in LU_CCSS_CALCULATION_STATEMENT_TYPES:
                    raise ValidationError(
                        _("The linked evidence is not a recognized CCSS calculation statement.")
                    )
                if document.employee_ids and slip.employee_id not in document.employee_ids:
                    raise ValidationError(
                        _("The CCSS calculation statement does not cover this employee.")
                    )
                if not slip._lu_authority_document_covers_period(document):
                    raise ValidationError(
                        _("The CCSS calculation statement does not cover this payroll period.")
                    )
            if status == "reconciled" and (not document or len(note) < 10):
                raise ValidationError(
                    _(
                        "A reconciled CCSS catch-up requires the recorded statement "
                        "and a substantive reconciliation note."
                    )
                )
            if status == "prepared_pending_statement":
                if document:
                    raise ValidationError(
                        _(
                            "Reconcile the available CCSS statement instead of marking it not yet issued."
                        )
                    )
                if len(note) < 10:
                    raise ValidationError(
                        _(
                            "Explain why the CCSS statement is not yet available before marking the calculation prepared."
                        )
                    )

    def _lu_tax_card_validation_message(self, card):
        """Return why ``card`` cannot drive this slip, or ``False``.

        A selected authority card is never trusted merely because its database
        id was supplied.  A historical superseded version is accepted only for
        an exact full reversal, whose amounts come from the immutable original.
        """

        self.ensure_one()
        if not card:
            return False
        if card.employee_id != self.employee_id:
            return _("The selected tax card belongs to another employee.")
        if card.company_id != self.company_id:
            return _("The selected tax card belongs to another company.")
        historical_reversal = bool(
            self.lu_correction_kind == "reversal" and self.lu_correction_of_id
        )
        if card.state not in {"recorded", "superseded"}:
            return _("Only a recorded tax-card version may drive payroll.")
        if self.date_from and card.valid_from > self.date_from:
            return _("The selected tax card starts after the payslip period begins.")
        if self.date_to and card.valid_to < self.date_to:
            return _("The selected tax card ends before the payslip period finishes.")
        if not historical_reversal and self.date_from and self.date_to:
            authority_document = card.authority_document_id
            if authority_document and not authority_document._is_active_recorded_for_period(
                self.date_from, self.date_to
            ):
                return _(
                    "The selected tax card points to a superseded authority "
                    "projection for this payroll period."
                )
            applicable = self._lu_find_tax_card()
            if applicable and applicable != card:
                return _(
                    "A newer recorded tax-card version supersedes the selected card for this period."
                )
        return False

    @api.constrains(
        "lu_tax_card_id",
        "employee_id",
        "company_id",
        "date_from",
        "date_to",
        "lu_correction_kind",
        "lu_correction_of_id",
    )
    def _check_lu_tax_card_binding(self):
        for slip in self.filtered("lu_tax_card_id"):
            message = slip._lu_tax_card_validation_message(slip.lu_tax_card_id)
            if message:
                raise ValidationError(message)

    @api.constrains(
        "lu_correction_of_id",
        "lu_correction_kind",
        "employee_id",
        "company_id",
        "date_from",
        "date_to",
        "credit_note",
        "struct_id",
    )
    def _check_lu_correction_chain(self):
        for slip in self:
            if (
                slip._uses_lu_statutory_engine()
                and slip.credit_note
                and not slip.lu_correction_of_id
            ):
                raise ValidationError(
                    _(
                        "A Luxembourg statutory credit note must be an explicit full reversal of an immutable original."
                    )
                )
        for slip in self.filtered("lu_correction_of_id"):
            original = slip.lu_correction_of_id
            if original.state != "done" or not original.lu_history_locked:
                raise ValidationError(_("A correction requires an immutable finalized original."))
            if original.credit_note or original.lu_correction_kind == "reversal":
                raise ValidationError(
                    _(
                        "A Luxembourg full reversal cannot itself be corrected; "
                        "link a replacement to the positive payslip it reverses."
                    )
                )
            if not slip.lu_correction_kind:
                raise ValidationError(_("Select whether this is a reversal or replacement."))
            if (
                original.employee_id != slip.employee_id
                or original.company_id != slip.company_id
                or original.date_from != slip.date_from
                or original.date_to != slip.date_to
            ):
                raise ValidationError(
                    _("A payroll correction must retain employee, company and pay period.")
                )
            if slip.lu_correction_kind == "reversal" and not slip.credit_note:
                raise ValidationError(_("A full reversal must be a credit-note payslip."))
            if slip.lu_correction_kind == "reversal":
                later = original._lu_active_later_positive_payslips()
                if later:
                    raise ValidationError(
                        _(
                            "Reverse later finalized payroll first before correcting "
                            "%(period)s; active later periods: %(later)s.",
                            period=original.date_to.strftime("%Y-%m"),
                            later=", ".join(
                                sorted(
                                    {
                                        item.date_to.strftime("%Y-%m")
                                        for item in later
                                    }
                                )
                            ),
                        )
                    )
            if slip.lu_correction_kind == "replacement" and slip.credit_note:
                raise ValidationError(_("A replacement must be a positive payslip."))
            seen = self.browse()
            cursor = original
            while cursor:
                if cursor == slip or cursor in seen:
                    raise ValidationError(_("A payroll correction cannot be recursive."))
                seen |= cursor
                cursor = cursor.lu_correction_of_id

    @api.constrains("employee_id", "company_id", "date_from", "date_to", "lu_correction_of_id")
    def _check_lu_duplicate_period(self):
        for slip in self:
            if not slip._uses_lu_statutory_engine() or slip.lu_correction_of_id:
                continue
            duplicate = self.search_count(
                [
                    ("id", "!=", slip.id),
                    ("employee_id", "=", slip.employee_id.id),
                    ("company_id", "=", slip.company_id.id),
                    ("date_from", "=", slip.date_from),
                    ("date_to", "=", slip.date_to),
                    ("lu_correction_of_id", "=", False),
                    ("state", "in", ("draft", "verify", "done")),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(
                    _("Only one original Luxembourg payslip is allowed per employee and period.")
                )

    @api.onchange("employee_id", "date_from", "date_to")
    def _onchange_lu_tax_card(self):
        for slip in self:
            if slip.employee_id and slip.date_from and slip.date_to and slip._is_luxembourg():
                slip.lu_tax_card_id = slip._lu_find_tax_card()

    def _lu_find_tax_card(self):
        self.ensure_one()
        return self.env["eisledger.lu.tax.card"].search(
            [
                ("employee_id", "=", self.employee_id.id),
                ("company_id", "=", self.company_id.id),
                ("state", "in", ("recorded", "superseded")),
                ("valid_from", "<=", self.date_from),
                ("valid_to", ">=", self.date_to),
            ],
            order="recorded_at desc, valid_from desc, id desc",
            limit=1,
        )

    def _lu_calendar_hours(self, calendar):
        self.ensure_one()
        if not calendar:
            return ZERO
        calendar_timezone = timezone(calendar.tz)
        start = calendar_timezone.localize(datetime.combine(self.date_from, time.min))
        end = calendar_timezone.localize(datetime.combine(self.date_to, time.max))
        return Decimal(
            str(calendar.get_work_hours_count(start, end, compute_leaves=False))
        )

    def _lu_effective_hours(self):
        self.ensure_one()
        contract_hours = Decimal(str(self.contract_id.lu_standard_monthly_hours))
        explicit_full_time = Decimal(str(self.lu_theoretical_hours or 0))
        calendar_full_time = self._lu_calendar_hours(
            self.company_id.resource_calendar_id
        )
        theoretical = explicit_full_time or calendar_full_time or contract_hours
        scheduled = Decimal(str(self.lu_contract_scheduled_hours or 0))
        if not scheduled:
            calendar_scheduled = self._lu_calendar_hours(
                self.contract_id.resource_calendar_id
            )
            if explicit_full_time and calendar_full_time and calendar_scheduled:
                # Preserve the contract calendar's FTE ratio when the caller
                # supplies a normalized full-time denominator (for example
                # 173) that differs from this month's actual calendar hours.
                scheduled = theoretical * min(
                    Decimal("1"), calendar_scheduled / calendar_full_time
                )
            else:
                scheduled = calendar_scheduled or theoretical
        if theoretical <= ZERO or scheduled <= ZERO:
            raise UserError(_("Configure positive full-time and contract scheduled hours."))
        if self.lu_paid_hours:
            paid = Decimal(str(self.lu_paid_hours))
        else:
            work_lines = self.worked_days_line_ids.filtered(lambda line: line.code == "WORK100")
            other_lines = self.worked_days_line_ids.filtered(
                lambda line: line.code != "WORK100" and line.number_of_hours
            )
            if other_lines:
                raise UserError(
                    _(
                        "Record paid base hours explicitly when the period contains leave, incapacity, or other worked-day categories."
                    )
                )
            paid = sum((Decimal(str(line.number_of_hours or 0)) for line in work_lines), ZERO)
            if paid <= ZERO:
                raise UserError(_("Record the paid base hours for this payroll period."))
        return paid, theoretical, scheduled

    def _lu_base_salary(self, paid_hours, scheduled_hours):
        self.ensure_one()
        wage = Decimal(str(self.contract_id.wage or 0))
        if self.contract_id.lu_wage_indexed:
            reference = Decimal(str(self.contract_id.lu_reference_index or 0))
            if reference <= ZERO:
                raise UserError(_("The indexed contract has no valid reference index."))
            wage *= parameters_for(self.date_to).index_number / reference
        if self.lu_salary_proration_percent:
            ratio = Decimal(str(self.lu_salary_proration_percent)) / Decimal("100")
        else:
            ratio = min(Decimal("1"), paid_hours / scheduled_hours)
        return (wage * ratio).quantize(CENT, rounding=ROUND_HALF_UP)

    def _lu_input_components(self):
        self.ensure_one()
        components = []
        for line in self.input_line_ids.sorted(key=lambda item: (item.sequence, item.code, item.id)):
            if line.code == "LU_BASIC" or line.code in LU_RESULT_RULES:
                raise UserError(
                    _(
                        "Input code %(code)s is reserved for a Luxembourg "
                        "statutory result and cannot be used as a pay component.",
                        code=line.code,
                    )
                )
            amount = _money(line.amount)
            if not amount:
                continue
            if line.code in LU_TIME_COMPONENT_CODES and line.lu_component_hours <= 0:
                raise UserError(
                    _(
                        "Record positive hours for Luxembourg time component %(code)s.",
                        code=line.code,
                    )
                )
            if not line.lu_treatment_confirmed:
                raise UserError(
                    _(
                        "Confirm the Luxembourg tax/social treatment for input %(code)s.",
                        code=line.code,
                    )
                )
            if line.code in LU_EVIDENCE_REQUIRED_CODES and not (
                line.lu_evidence_reference and line.lu_evidence_sha256
            ):
                raise UserError(
                    _(
                        "Retain an evidence reference and SHA-256 for Luxembourg input %(code)s.",
                        code=line.code,
                    )
                )
            component = {
                "code": line.code,
                "description": line.name,
                "amount": amount,
                "tax": line.lu_tax_treatment,
                "social": line.lu_social_treatment,
                "cash": line.lu_is_cash,
                "gross": line.lu_is_gross,
                "counts_for_minimum_wage": line.lu_counts_for_minimum_wage,
                "decsal_category": line.lu_decsal_category or None,
                "evidence_reference": line.lu_evidence_reference or None,
                "evidence_sha256": line.lu_evidence_sha256 or None,
            }
            if line.lu_component_hours:
                component["hours"] = Decimal(str(line.lu_component_hours))
            components.append(component)
        return components

    def _lu_tax_card_payload(self, card):
        if not card:
            return {"mode": "missing", "cis": False, "co2": False, "cissm": False}
        message = self._lu_tax_card_validation_message(card)
        if message:
            raise UserError(message)
        return {
            "mode": card.mode,
            "tax_class": card.tax_class,
            "rate": card.additional_rate,
            "deduction": card.monthly_deduction,
            "cim": card.cim_amount,
            "amvp": card.amvp_amount,
            "cis": card.cis_eligible,
            "co2": card.co2_credit_eligible,
            "cissm": card.cissm_eligible,
        }

    def _lu_prior_year_payslips(self):
        self.ensure_one()
        return self.search(
            [
                ("id", "!=", self.id),
                ("employee_id", "=", self.employee_id.id),
                ("company_id", "=", self.company_id.id),
                ("state", "=", "done"),
                ("date_to", ">=", date(self.date_to.year, 1, 1)),
                ("date_to", "<", self.date_from),
                ("lu_history_locked", "=", True),
            ],
            order="date_to, id",
        )

    def _lu_active_later_positive_payslips(self):
        """Return later same-year pay that still depends on this period."""

        self.ensure_one()
        candidates = self.search(
            [
                ("id", "!=", self.id),
                ("employee_id", "=", self.employee_id.id),
                ("company_id", "=", self.company_id.id),
                ("state", "=", "done"),
                ("date_to", ">", self.date_to),
                ("date_to", "<=", date(self.date_to.year, 12, 31)),
                ("credit_note", "=", False),
                ("lu_history_locked", "=", True),
            ],
            order="date_to, id",
        )
        if not candidates:
            return candidates
        reversed_positive_ids = set(
            self.search(
                [
                    ("lu_correction_of_id", "in", candidates.ids),
                    ("lu_correction_kind", "=", "reversal"),
                    ("credit_note", "=", True),
                    ("state", "=", "done"),
                    ("lu_history_locked", "=", True),
                ]
            ).mapped("lu_correction_of_id").ids
        )
        return candidates.filtered(
            lambda candidate: candidate.id not in reversed_positive_ids
        )

    def _lu_history_sign(self):
        self.ensure_one()
        return (
            Decimal("-1")
            if self.credit_note or self.lu_correction_kind == "reversal"
            else Decimal("1")
        )

    @staticmethod
    def _lu_payload_risk_applicability(payload):
        """Return the evidenced capped-risk affiliation for a stored payload."""

        explicit = payload.get("social_risk_applicability")
        if isinstance(explicit, dict):
            return {
                risk: bool(explicit.get(risk, True))
                for risk in LU_CAPPED_SOCIAL_RISKS
            }
        if payload.get("social_scheme", "luxembourg") != "luxembourg":
            return {risk: False for risk in LU_CAPPED_SOCIAL_RISKS}
        scheme = payload.get("contract", {}).get("employment_scheme", "standard")
        if scheme == "student_holiday":
            return {
                risk: risk == "accident" for risk in LU_CAPPED_SOCIAL_RISKS
            }
        if scheme == "occasional":
            occupational = bool(
                Decimal(
                    str(
                        payload.get("employer", {}).get(
                            "occupational_health_rate", 0
                        )
                    )
                )
            )
            return {
                risk: risk == "accident"
                or (risk == "occupational_health" and occupational)
                for risk in LU_CAPPED_SOCIAL_RISKS
            }
        employer = payload.get("employer", {})
        return {
            "health_care": bool(payload.get("health_care_applicable", True)),
            "health_cash": bool(payload.get("health_cash_applicable", True)),
            "mutuality": True,
            "pension": bool(payload.get("pension_applicable", True)),
            "accident": True,
            "occupational_health": bool(
                Decimal(str(employer.get("occupational_health_rate", 0)))
            ),
        }

    @staticmethod
    def _lu_months_before(period_start, first_employment_date):
        first = max(date(period_start.year, 1, 1), first_employment_date)
        cursor = date(first.year, first.month, 1)
        stop = date(period_start.year, period_start.month, 1)
        months = []
        while cursor < stop:
            months.append(cursor.strftime("%Y-%m"))
            cursor = (
                date(cursor.year + 1, 1, 1)
                if cursor.month == 12
                else date(cursor.year, cursor.month + 1, 1)
            )
        return months

    def _lu_prior_statutory_context(self):
        """Build signed YTD facts from immutable finalized payroll snapshots."""

        self.ensure_one()
        previous = self._lu_prior_year_payslips()
        ordinary_gross = ZERO
        nonperiodic_gross = ZERO
        nonperiodic_semi_net = ZERO
        cis_granted = ZERO
        co2_granted = ZERO
        social = {
            risk: {
                "unplafonded_ytd_before": ZERO,
                "assessed_ytd_before": ZERO,
                "ceiling_ytd_before": ZERO,
            }
            for risk in LU_CAPPED_SOCIAL_RISKS
        }
        period_record_balance = {}
        credit_eligibility_by_period = {
            "cis": {},
            "ci_co2": {},
        }
        ceiling_by_period = {
            risk: {} for risk in LU_CAPPED_SOCIAL_RISKS
        }
        for slip in previous:
            try:
                stored_payload = json.loads(slip.lu_statutory_payload or "")
                stored_result = json.loads(slip.lu_statutory_result or "")
                components = stored_payload["components"]
                amounts = stored_result["amounts"]
                bases = stored_result["bases"]
            except (TypeError, KeyError, json.JSONDecodeError) as error:
                raise UserError(
                    _(
                        "Prior Luxembourg payroll lacks a usable immutable YTD snapshot; import or correct the opening context."
                    )
                ) from error
            sign = slip._lu_history_sign()
            period = slip.date_to.strftime("%Y-%m")
            period_record_balance[period] = (
                period_record_balance.get(period, ZERO) + sign
            )
            current_nonperiodic = sum(
                (
                    Decimal(str(component["amount"]))
                    for component in components
                    if component.get("gross", True)
                    and component.get("tax") == "nonperiodic"
                ),
                ZERO,
            )
            current_gross = sum(
                (
                    Decimal(str(component["amount"]))
                    for component in components
                    if component.get("gross", True)
                ),
                ZERO,
            )
            ordinary_gross += sign * (current_gross - current_nonperiodic)
            nonperiodic_gross += sign * current_nonperiodic
            nonperiodic_semi_net += sign * Decimal(
                str(bases.get("nonperiodic_tax", 0))
            )
            cis_granted += sign * Decimal(str(amounts.get("CIS", 0)))
            co2_granted += sign * Decimal(str(amounts.get("CI_CO2", 0)))
            stored_card = stored_payload.get("tax_card") or {}
            for credit, card_key in (("cis", "cis"), ("ci_co2", "co2")):
                by_period = credit_eligibility_by_period[credit]
                by_period[period] = by_period.get(period, ZERO) + sign * Decimal(
                    int(bool(stored_card.get(card_key, False)))
                )

            cumulative = stored_result.get("social_cumulative")
            if not isinstance(cumulative, dict):
                # Upgrade compatibility: re-run only to recover each month's
                # unplafonded basis.  The posted assessed basis remains the
                # immutable stored amount and is never reconstructed.
                historical_payload = dict(stored_payload)
                historical_payload.pop("social_cumulative", None)
                historical_payload.pop("credit_context", None)
                try:
                    cumulative = calculate_payroll(historical_payload)[
                        "social_cumulative"
                    ]
                except (KeyError, TypeError, ValueError) as error:
                    raise UserError(
                        _(
                            "Prior Luxembourg payroll cannot be converted to the cumulative CCSS context."
                        )
                    ) from error
            risk_applicability = stored_result.get(
                "social_risk_applicability"
            )
            if not isinstance(risk_applicability, dict):
                risk_applicability = self._lu_payload_risk_applicability(
                    stored_payload
                )
            for risk in LU_CAPPED_SOCIAL_RISKS:
                try:
                    unplafonded = Decimal(
                        str(cumulative[risk]["current_unplafonded"])
                    )
                    assessed = Decimal(str(bases[risk]))
                    current_ceiling = Decimal(
                        str(
                            cumulative[risk].get(
                                "current_ceiling",
                                stored_result["parameters"]["social_ceiling"]
                                if risk_applicability.get(risk, True)
                                else 0,
                            )
                        )
                    )
                except (KeyError, TypeError, ValueError) as error:
                    raise UserError(
                        _(
                            "Prior Luxembourg payroll has incomplete cumulative CCSS bases."
                        )
                    ) from error
                if not bool(risk_applicability.get(risk, True)):
                    unplafonded = ZERO
                    assessed = ZERO
                    current_ceiling = ZERO
                social[risk]["unplafonded_ytd_before"] += sign * unplafonded
                social[risk]["assessed_ytd_before"] += sign * assessed
                ceiling_by_period[risk][period] = (
                    ceiling_by_period[risk].get(period, ZERO)
                    + sign * current_ceiling
                )

        inconsistent_periods = sorted(
            period
            for period, balance in period_record_balance.items()
            if balance not in {ZERO, Decimal("1")}
        )
        if inconsistent_periods:
            raise UserError(
                _(
                    "Prior Luxembourg correction history is inconsistent for: %s."
                )
                % ", ".join(inconsistent_periods)
            )
        periods = {
            period
            for period, balance in period_record_balance.items()
            if balance == Decimal("1")
        }
        for credit, balances in credit_eligibility_by_period.items():
            invalid = sorted(
                period
                for period, balance in balances.items()
                if (
                    period in periods and balance not in {ZERO, Decimal("1")}
                )
                or (period not in periods and balance != ZERO)
            )
            if invalid:
                raise UserError(
                    _(
                        "Prior Luxembourg tax-credit eligibility is inconsistent "
                        "for %(credit)s in: %(periods)s.",
                        credit=credit,
                        periods=", ".join(invalid),
                    )
                )
        for risk, values in social.items():
            risk_ceilings = [
                amount
                for period, amount in ceiling_by_period[risk].items()
                if period in periods
            ]
            if any(amount < ZERO for amount in risk_ceilings):
                raise UserError(
                    _(
                        "Prior Luxembourg payroll has an invalid signed CCSS ceiling for %(risk)s.",
                        risk=risk,
                    )
                )
            values["ceiling_ytd_before"] = sum(risk_ceilings, ZERO)
            if min(values.values()) < ZERO:
                raise UserError(
                    _("Signed prior payroll produces a negative cumulative CCSS context.")
                )
        if min(
            ordinary_gross,
            nonperiodic_gross,
            nonperiodic_semi_net,
        ) < ZERO:
            raise UserError(
                _("Signed prior payroll produces a negative cumulative tax-credit context.")
            )

        expected_periods = self._lu_months_before(
            self.date_from, self.contract_id.date_start
        )
        return {
            "credit_context": {
                "ordinary_gross_ytd_before": ordinary_gross,
                "nonperiodic_gross_ytd_before": nonperiodic_gross,
                "cis_granted_ytd_before": cis_granted,
                "ci_co2_granted_ytd_before": co2_granted,
                "monthly_allocations_before": len(periods),
                "salary_monthly_allocations_before": len(periods),
                "cis_eligible_months_before": sum(
                    int(credit_eligibility_by_period["cis"].get(period, ZERO))
                    for period in periods
                ),
                "ci_co2_eligible_months_before": sum(
                    int(
                        credit_eligibility_by_period["ci_co2"].get(
                            period, ZERO
                        )
                    )
                    for period in periods
                ),
            },
            "prior_nonperiodic_semi_net": nonperiodic_semi_net,
            "social_cumulative": social,
            "history": {
                "complete": set(expected_periods).issubset(periods),
                "expected_periods": expected_periods,
                "found_periods": sorted(periods),
            },
        }

    def _lu_calculation_context(self):
        self.ensure_one()
        self._lu_assert_record_relations()
        if not self.contract_id:
            raise PayrollSetupError("employment_contract_configuration", _("A contract is required for Luxembourg payroll."))
        if self.lu_correction_of_id:
            if not self.lu_correction_reason:
                raise UserError(
                    _("Document the reason and retained evidence for this payroll correction.")
                )
            sibling_domain = [
                ("id", "!=", self.id),
                ("lu_correction_of_id", "=", self.lu_correction_of_id.id),
                ("lu_correction_kind", "=", self.lu_correction_kind),
                ("state", "in", ("draft", "verify", "done")),
            ]
            if self.search_count(sibling_domain, limit=1):
                raise UserError(
                    _("This payslip already has an active correction of the same kind.")
                )
            if self.lu_correction_kind == "replacement":
                reversal = self.search(
                    [
                        ("lu_correction_of_id", "=", self.lu_correction_of_id.id),
                        ("lu_correction_kind", "=", "reversal"),
                        ("state", "=", "done"),
                        ("lu_history_locked", "=", True),
                    ],
                    limit=1,
                )
                if not reversal:
                    raise UserError(
                        _("Finalize the full reversal before calculating its replacement.")
                    )
            elif self.lu_correction_kind == "reversal":
                return self._lu_original_reversal_context()
        # Only a contract that runs at the same time as this slip's contract
        # is concurrent employment.  A closed predecessor (renewal) that ends
        # before this contract starts is sequential; a mid-month change is
        # then refused below as a starter/leaver period, for its own reason.
        overlap_from = max(self.date_from, self.contract_id.date_start)
        overlap_to = min(self.date_to, self.contract_id.date_end or self.date_to)
        concurrent_contract = self.env["hr.contract"].search(
            [
                ("id", "!=", self.contract_id.id),
                ("employee_id", "=", self.employee_id.id),
                ("company_id", "=", self.company_id.id),
                ("state", "in", ("open", "close")),
                ("date_start", "<=", overlap_to),
                "|",
                ("date_end", "=", False),
                ("date_end", ">=", overlap_from),
            ],
            limit=1,
        )
        if concurrent_contract:
            raise UserError(
                _(
                    "Concurrent employment contracts require one evidenced, "
                    "aggregated employee-period calculation and are not enabled "
                    "in this rule pack."
                )
            )
        period_start = date(self.date_to.year, self.date_to.month, 1)
        period_end = date(
            self.date_to.year,
            self.date_to.month,
            calendar.monthrange(self.date_to.year, self.date_to.month)[1],
        )
        if self.date_from != period_start or self.date_to != period_end:
            raise UserError(
                _(
                    "Partial-period Luxembourg payroll requires the official daily withholding table and is not enabled in this rule pack."
                )
            )
        if self.contract_id.date_start > period_start or (
            self.contract_id.date_end and self.contract_id.date_end < period_end
        ):
            raise UserError(
                _(
                    "Starter or leaver payroll requires a reviewed partial-period calculation and is not enabled in this rule pack."
                )
            )
        before = parameters_for(self.date_from)
        after = parameters_for(self.date_to)
        if before.valid_from != after.valid_from:
            raise UserError(_("Split the payslip at the statutory parameter effective date."))
        if self.company_id.currency_id.name != "EUR":
            raise UserError(_("Luxembourg statutory payroll must be calculated in EUR."))
        company = self.company_id
        if not company.lu_accident_factor or not company.lu_mde_class:
            # A named issue, for the client: the payroll case asks for the notices
            # instead of filing the failure as staff follow-up.
            raise PayrollSetupError(
                "employer_notice_missing", company._lu_employer_notice_request()
            )
        if not self.contract_id.lu_employment_scheme:
            raise UserError(_("State the employment scheme on the contract; none is assumed."))
        paid_hours, theoretical_hours, scheduled_hours = self._lu_effective_hours()
        basic = self._lu_base_salary(paid_hours, scheduled_hours)
        scheme = self.contract_id.lu_employment_scheme
        basic_component = {
            "code": "LU_BASIC",
            "description": "Contractual base salary",
            "amount": basic,
            "tax": "ordinary",
            "social": "regular",
            "cash": True,
            "gross": True,
            "counts_for_minimum_wage": True,
            "decsal_category": "base",
        }
        if scheme == "student_holiday":
            basic_component["risks"] = ["accident"]
        elif scheme == "occasional":
            basic_component["risks"] = ["accident", "occupational_health"]
        components = [basic_component, *self._lu_input_components()]
        if scheme in {"student_holiday", "occasional"}:
            scheme_risks = (
                ["accident"]
                if scheme == "student_holiday"
                else ["accident", "occupational_health"]
            )
            for component in components:
                if component.get("gross") and component.get("social") != "none":
                    component["risks"] = scheme_risks
        if scheme == "foreign_exempt":
            risk_applicability = {
                risk: False for risk in LU_CAPPED_SOCIAL_RISKS
            }
        elif scheme == "student_holiday":
            risk_applicability = {
                risk: risk == "accident"
                for risk in LU_CAPPED_SOCIAL_RISKS
            }
        elif scheme == "occasional":
            risk_applicability = {
                risk: (
                    risk == "accident"
                    or (
                        risk == "occupational_health"
                        and company.lu_occupational_health_applicable
                    )
                )
                for risk in LU_CAPPED_SOCIAL_RISKS
            }
        else:
            risk_applicability = {
                "health_care": self.contract_id.lu_health_applicable,
                "health_cash": self.contract_id.lu_health_cash_applicable,
                "mutuality": True,
                "pension": self.contract_id.lu_pension_applicable,
                "accident": True,
                "occupational_health": (
                    company.lu_occupational_health_applicable
                ),
            }
        card = self.lu_tax_card_id or self._lu_find_tax_card()
        annual_reference = _money(self.lu_annual_ordinary_semi_net)
        prior_context = self._lu_prior_statutory_context()
        credit_context = dict(prior_context["credit_context"])
        if self.lu_presumed_annual_credit_gross:
            credit_context["presumed_annual_gross"] = _money(
                self.lu_presumed_annual_credit_gross
            )
        credit_context["final_allocation_of_year"] = bool(
            self.lu_is_final_allocation_of_year
            or self.date_to.month == 12
            or self.contract_id.date_end == self.date_to
        )
        selected_minimum_status = self.contract_id.lu_minimum_wage_status
        minimum_status = selected_minimum_status
        if scheme == "student_holiday" and minimum_status not in {
            "unknown",
            "not_applicable",
        }:
            minimum_status = {
                "adult_unqualified": "student_adult",
                "adult_qualified": "student_adult",
                "youth_17_18": "student_17_18",
                "youth_15_17": "student_15_17",
            }[minimum_status]
        payload = {
            "date": self.date_to,
            "paid_hours": paid_hours,
            "theoretical_hours": theoretical_hours,
            "contract_scheduled_hours": scheduled_hours,
            "components": components,
            "tax_card": self._lu_tax_card_payload(card),
            "employer": {
                "accident_factor": Decimal(str(company.lu_accident_factor)),
                "mde_class": company.lu_mde_class,
                "occupational_health_rate": (
                    before.occupational_health_rate
                    if company.lu_occupational_health_applicable
                    else ZERO
                ),
                "family_benefit_rate": Decimal(str(company.lu_family_benefit_rate or 0)) / Decimal("100"),
                "authority_evidence": {
                    key: (
                        {
                            "id": document.id,
                            "authority": document.authority,
                            "document_type": document.document_type,
                            "source_message_id": document.source_message_id,
                            "archive_path": document.archive_path,
                            "source_sha256": document.source_sha256,
                            "document_digest": document.document_digest,
                            "fact_digests": sorted(document.fact_ids.mapped("fact_digest")),
                        }
                        if document
                        else None
                    )
                    for key, document in {
                        "ccss_registration": company.lu_ccss_registration_document_id,
                        "acd_registration": company.lu_acd_registration_document_id,
                        "accident_factor": company.lu_accident_factor_document_id,
                        "mde_class": company.lu_mde_class_document_id,
                        "occupational_health": (
                            company.lu_occupational_health_document_id
                        ),
                        "family_benefit": company.lu_family_benefit_document_id,
                    }.items()
                },
            },
            "social_scheme": "foreign" if scheme == "foreign_exempt" else "luxembourg",
            "apply_minimum_contribution_base": scheme not in {"apprentice", "student_holiday", "occasional"},
            "health_care_applicable": self.contract_id.lu_health_applicable,
            "health_cash_applicable": self.contract_id.lu_health_cash_applicable,
            "pension_applicable": self.contract_id.lu_pension_applicable,
            "dependency_applicable": self.contract_id.lu_dependency_applicable,
            "social_risk_applicability": risk_applicability,
            "minimum_wage_status": (
                minimum_status
                if minimum_status not in {"unknown", "not_applicable"}
                else None
            ),
            "prior_nonperiodic_gross": credit_context[
                "nonperiodic_gross_ytd_before"
            ],
            "prior_nonperiodic_semi_net": prior_context[
                "prior_nonperiodic_semi_net"
            ],
            "credit_context": credit_context,
            "social_cumulative": prior_context["social_cumulative"],
            "ccss_reconciliation": {
                "status": self.lu_ccss_reconciliation_status,
                "note": self.lu_ccss_reconciliation_note or None,
                "statement": (
                    {
                        "id": self.lu_ccss_reconciliation_document_id.id,
                        "authority": self.lu_ccss_reconciliation_document_id.authority,
                        "document_type": self.lu_ccss_reconciliation_document_id.document_type,
                        "source_message_id": self.lu_ccss_reconciliation_document_id.source_message_id,
                        "archive_path": self.lu_ccss_reconciliation_document_id.archive_path,
                        "source_sha256": self.lu_ccss_reconciliation_document_id.source_sha256,
                        "document_digest": self.lu_ccss_reconciliation_document_id.document_digest,
                        "fact_digests": sorted(
                            self.lu_ccss_reconciliation_document_id.fact_ids.mapped(
                                "fact_digest"
                            )
                        ),
                    }
                    if self.lu_ccss_reconciliation_document_id
                    else None
                ),
            },
            "history_context": prior_context["history"],
            "contract": {
                "employment_scheme": scheme,
                "employment_scheme_confirmed": bool(
                    self.contract_id.lu_employment_scheme_confirmed
                ),
                "minimum_wage_status": selected_minimum_status,
                "minimum_wage_status_confirmed": bool(
                    self.contract_id.lu_minimum_wage_status_confirmed
                ),
                "wage": Decimal(str(self.contract_id.wage or 0)),
                "date_start": self.contract_id.date_start,
                "date_end": self.contract_id.date_end,
                "standard_monthly_hours": Decimal(
                    str(self.contract_id.lu_standard_monthly_hours or 0)
                ),
                "wage_indexed": self.contract_id.lu_wage_indexed,
                "reference_index": Decimal(
                    str(self.contract_id.lu_reference_index or 0)
                ),
                "classification_evidence_reference": (
                    self.contract_id.lu_payroll_evidence_reference or None
                ),
                "classification_evidence_sha256": (
                    self.contract_id.lu_payroll_evidence_sha256 or None
                ),
                "social_authority_document": (
                    {
                        "id": self.contract_id.lu_social_authority_document_id.id,
                        "authority": self.contract_id.lu_social_authority_document_id.authority,
                        "document_type": self.contract_id.lu_social_authority_document_id.document_type,
                        "source_message_id": self.contract_id.lu_social_authority_document_id.source_message_id,
                        "archive_path": self.contract_id.lu_social_authority_document_id.archive_path,
                        "source_sha256": self.contract_id.lu_social_authority_document_id.source_sha256,
                        "document_digest": self.contract_id.lu_social_authority_document_id.document_digest,
                        "fact_digests": sorted(
                            self.contract_id.lu_social_authority_document_id.fact_ids.mapped(
                                "fact_digest"
                            )
                        ),
                    }
                    if self.contract_id.lu_social_authority_document_id
                    else None
                ),
            },
        }
        if annual_reference:
            payload["annual_ordinary_semi_net"] = annual_reference
        result = calculate_payroll(payload)
        line_values = {"LU_BASIC": basic}
        line_values.update({component["code"]: component["amount"] for component in components[1:]})
        for line_code, (amount_code, sign) in LU_RESULT_RULES.items():
            line_values[line_code] = result["amounts"][amount_code] * sign
        return payload, result, line_values, card

    def _lu_original_reversal_context(self):
        """Return the exact immutable original result for a full reversal.

        A correction can be prepared after company rates, calendars, contract
        data, or master data have changed.  Recalculating those current facts
        would not reverse the original ledger entry.  The original canonical
        payload/result are therefore the only permitted source for a reversal.
        """

        self.ensure_one()
        original = self.lu_correction_of_id
        if not original or original.state != "done" or not original.lu_history_locked:
            raise UserError(_("A full reversal requires an immutable finalized original."))
        try:
            payload = json.loads(original.lu_statutory_payload or "")
            result = json.loads(original.lu_statutory_result or "")
        except (TypeError, json.JSONDecodeError) as error:
            raise UserError(
                _("The original statutory calculation snapshot is unavailable or invalid.")
            ) from error
        if not isinstance(payload, dict) or not isinstance(result, dict):
            raise UserError(_("The original statutory calculation snapshot is invalid."))
        components = payload.get("components")
        amounts = result.get("amounts")
        if not isinstance(components, list) or not isinstance(amounts, dict):
            raise UserError(_("The original statutory calculation detail is incomplete."))
        line_values = {}
        for component in components:
            if not isinstance(component, dict) or not component.get("code"):
                raise UserError(_("The original pay-component snapshot is incomplete."))
            line_values[component["code"]] = Decimal(str(component.get("amount", 0)))
        for line_code, (amount_code, sign) in LU_RESULT_RULES.items():
            if amount_code not in amounts:
                raise UserError(
                    _("The original statutory result is missing amount %(code)s.", code=amount_code)
                )
            line_values[line_code] = Decimal(str(amounts[amount_code])) * sign
        return payload, result, line_values, original.lu_tax_card_id

    def get_payroll_dict(self, contracts):
        result = super().get_payroll_dict(contracts)
        if not self._uses_lu_statutory_engine():
            return result
        try:
            _payload, calculation, line_values, _card = self._lu_calculation_context()
        except ValueError as error:
            raise UserError(_("Invalid Luxembourg payroll input: %s") % error) from error
        for code, value in line_values.items():
            result[code] = float(value)
        result["lu_calculator_version"] = calculation["calculator_version"]
        return result

    def _lu_exception_values(self, payload, calculation, card):
        client = []
        agent = []
        review = []
        blockers = []
        issues = []

        def add_issue(
            category,
            code,
            message,
            *,
            affected_output,
            required_fact_or_document,
            client_safe_request,
            legacy_bucket,
            required_document_type=None,
            blocks_finalization=False,
            blocker_message=None,
        ):
            legacy_bucket.append(message)
            if blocks_finalization:
                blockers.append(blocker_message or message)
            issues.append(
                {
                    "category": category,
                    "code": code,
                    "affected_output": affected_output,
                    "required_fact_or_document": required_fact_or_document,
                    "required_document_type": required_document_type,
                    "client_safe_request": client_safe_request,
                    "technical_details": message,
                    "blocks_finalization": blocks_finalization,
                }
            )

        if not parameters_confirmed(self.date_to):
            month = self.date_to.strftime("%Y-%m")
            add_issue(
                "agent_action",
                "statutory_parameters_unconfirmed",
                "parameters unconfirmed for %s: the official CCSS / ACD "
                "parameters for this month are not yet in the rule pack; this "
                "draft uses the newest recorded parameters and must not be "
                "finalized, declared or paid." % month,
                affected_output="payslip_finalization",
                required_fact_or_document=(
                    "Official CCSS / ACD statutory parameters for %s added as a "
                    "new effective-dated parameter record" % month
                ),
                client_safe_request=False,
                legacy_bucket=agent,
                blocks_finalization=True,
            )
        minimum_status = self.contract_id.lu_minimum_wage_status
        minimum_status_confirmed = bool(
            self.contract_id.lu_minimum_wage_status_confirmed
        )
        if minimum_status == "unknown":
            message = (
                "Minimum-wage classification is missing; retain the employee's "
                "age, qualification and occupation evidence."
            )
            add_issue(
                "client_document",
                "minimum_wage_classification_missing",
                message,
                affected_output="payslip_finalization",
                required_fact_or_document=(
                    "Employee age, qualification and occupation evidence"
                ),
                client_safe_request=(
                    "Please provide the employee's qualification or occupation "
                    "document needed to confirm the applicable minimum wage."
                ),
                legacy_bucket=client,
                required_document_type="employment_qualification",
                blocks_finalization=True,
            )
        elif not minimum_status_confirmed:
            message = (
                "Minimum-wage classification is not evidenced; confirm it from "
                "retained age, qualification, occupation or authority evidence."
            )
            add_issue(
                "client_document",
                "minimum_wage_classification_evidence_missing",
                message,
                affected_output="payslip_finalization",
                required_fact_or_document=(
                    "Evidence supporting the selected minimum-wage classification"
                ),
                client_safe_request=(
                    "Please provide the document supporting this employee's "
                    "minimum-wage classification."
                ),
                legacy_bucket=client,
                required_document_type="employment_qualification",
                blocks_finalization=True,
            )
        if not card:
            add_issue(
                "client_document",
                "electronic_tax_card_missing",
                "Recorded electronic tax card missing; official no-card fallback used.",
                affected_output="wage_tax",
                required_fact_or_document="Effective ACD electronic tax card",
                client_safe_request=(
                    "Please send the current electronic tax card for this employee."
                ),
                legacy_bucket=client,
                required_document_type="tax_card",
            )
        if card and not card.authority_document_id:
            add_issue(
                "client_document",
                "tax_card_email_projection_missing",
                "The tax card is not linked to its recorded email/archive authority projection.",
                affected_output="payslip_finalization",
                required_fact_or_document=(
                    "Recorded ACD tax-card projection with Message-ID, archive path and digest"
                ),
                client_safe_request=(
                    "Please resend the effective electronic tax card only if it is "
                    "not already present in the correspondence archive."
                ),
                legacy_bucket=client,
                required_document_type="tax_card",
                blocks_finalization=True,
            )
        if not self.employee_id.lu_ccss_matricule:
            add_issue(
                "client_document",
                "employee_ccss_matricule_missing",
                "Employee CCSS matricule missing; DECSAL cannot be prepared.",
                affected_output="decsal",
                required_fact_or_document="Employee CCSS matricule evidence",
                client_safe_request=(
                    "Please provide the employee's Luxembourg social-security number."
                ),
                legacy_bucket=client,
                required_document_type="ccss_affiliation",
            )
        if not self.company_id.lu_ccss_employer_matricule:
            add_issue(
                "client_document",
                "employer_ccss_matricule_missing",
                "Employer CCSS matricule missing; DECSAL cannot be prepared.",
                affected_output="decsal",
                required_fact_or_document="Employer CCSS registration notice",
                client_safe_request=(
                    "Please provide the company's current CCSS registration notice."
                ),
                legacy_bucket=client,
                required_document_type="ccss_employer_registration",
            )
        if not self.company_id.lu_seculine_id:
            add_issue(
                "client_document",
                "seculine_identifier_missing",
                "SECUline identifier missing; DECSAL cannot be prepared.",
                affected_output="decsal",
                required_fact_or_document="Employer SECUline identifier notice",
                client_safe_request=(
                    "Please provide the document showing the company's SECUline identifier."
                ),
                legacy_bucket=client,
                required_document_type="seculine_registration",
            )
        company_evidence_requirements = [
            (
                self.company_id.lu_ccss_registration_document_id,
                "ccss_registration_email_projection_missing",
                "Employer CCSS/SECUline registration email projection is missing.",
                "ccss_employer_registration",
                "Please provide the CCSS/SECUline registration notice only if it is not already in the correspondence archive.",
                False,
            ),
            (
                self.company_id.lu_acd_registration_document_id,
                "acd_registration_email_projection_missing",
                "The ACD employer identifier email projection is missing.",
                "acd_employer_registration",
                "Please provide the ACD employer/debtor notice only if it is not already in the correspondence archive.",
                False,
            ),
            (
                self.company_id.lu_accident_factor_document_id,
                "accident_factor_email_projection_missing",
                "The authority-issued accident factor is not linked to its email projection.",
                "accident_factor_notice",
                "Please provide the current AAA bonus/malus notice only if it is not already in the correspondence archive.",
                True,
            ),
            (
                self.company_id.lu_mde_class_document_id,
                "mde_class_email_projection_missing",
                "The MDE class is not linked to its email projection.",
                "mde_class_notice",
                "Please provide the current Mutualité class notice only if it is not already in the correspondence archive.",
                True,
            ),
        ]
        if not self.company_id.lu_occupational_health_applicable:
            company_evidence_requirements.append(
                (
                    self.company_id.lu_occupational_health_document_id,
                    "occupational_health_email_projection_missing",
                    "The occupational-health contribution suppression is not linked to an effective authority projection.",
                    "occupational_health_notice",
                    "Please provide the current occupational-health affiliation decision only if it is not already in the correspondence archive.",
                    True,
                )
            )
        if self.company_id.lu_family_benefit_rate:
            company_evidence_requirements.append(
                (
                    self.company_id.lu_family_benefit_document_id,
                    "family_benefit_email_projection_missing",
                    "The exceptional family-benefit contribution rate is not linked to an effective authority projection.",
                    "family_benefit_notice",
                    "Please provide the authority notice supporting the exceptional family-benefit contribution only if it is not already in the correspondence archive.",
                    True,
                )
            )
        for (
            document,
            code,
            message,
            document_type,
            safe_request,
            blocks_finalization,
        ) in company_evidence_requirements:
            if not self._lu_authority_document_covers_period(document):
                add_issue(
                    "client_document",
                    code,
                    message,
                    affected_output=(
                        "payslip_finalization"
                        if blocks_finalization
                        else "payroll_declarations"
                    ),
                    required_fact_or_document=(
                        "Recorded email/archive authority projection for %s"
                        % document_type
                    ),
                    client_safe_request=safe_request,
                    legacy_bucket=client,
                    required_document_type=document_type,
                    blocks_finalization=blocks_finalization,
                )
        warning_labels = {
            "annual_ordinary_semi_net_inferred": "Annual ordinary semi-net was estimated; review non-periodic tax.",
            "pay_below_statutory_minimum": "Pay is below the configured statutory minimum.",
            "tax_card_missing_official_fallback_applied": "Official missing-card withholding fallback applied.",
        }
        for warning_code in calculation["warnings"]:
            warning = warning_labels.get(warning_code, warning_code)
            add_issue(
                "professional_review",
                "calculation_warning_%s" % warning_code,
                warning,
                affected_output="payslip_review",
                required_fact_or_document="Review the disclosed calculation warning",
                client_safe_request=(
                    "No additional client document is requested for this review item."
                ),
                legacy_bucket=review,
            )
        net_pay = _money(calculation.get("amounts", {}).get("NET", ZERO))
        if net_pay < ZERO:
            negative_net_amount = abs(net_pay)
            message = (
                "Calculated net pay is negative by EUR %.2f. Determine and "
                "record the employee receivable, authorized recovery, or "
                "carry-forward treatment before posting or payment."
                % negative_net_amount
            )
            add_issue(
                "agent_action",
                "negative_net_pay_recovery_required",
                message,
                affected_output="payslip_finalization_and_payment",
                required_fact_or_document=(
                    "Review retained deduction and recovery authorization, then "
                    "record the employee receivable, lawful recovery schedule, "
                    "or carry-forward treatment"
                ),
                client_safe_request=(
                    "No client document is requested until retained payroll and "
                    "recovery-authorization evidence has been checked; request "
                    "the missing authorization or source evidence only if absent."
                ),
                legacy_bucket=agent,
                blocks_finalization=True,
            )
        variable_components = [
            component
            for component in payload["components"]
            if component.get("code") != "LU_BASIC"
            and component.get("gross", True)
        ]
        credit_reconciliation = calculation.get("credit_reconciliation") or {}
        if (
            card
            and (card.cis_eligible or card.co2_credit_eligible)
            and variable_components
            and credit_reconciliation.get("method") == "cumulative_annualised"
        ):
            add_issue(
                "professional_review",
                "tax_credit_annualisation_review",
                "CIS and CI-CO2 use cumulative annualised remuneration; review any known future remuneration or record an evidenced presumed annual gross.",
                affected_output="wage_tax_credits",
                required_fact_or_document=(
                    "Review cumulative annualisation and any evidenced future remuneration"
                ),
                client_safe_request=(
                    "No additional client document is requested unless known future "
                    "remuneration is absent from the payroll records."
                ),
                legacy_bucket=review,
            )
        cumulative_adjustment = any(
            Decimal(str(values["current_assessed"]))
            != min(
                Decimal(str(values["current_unplafonded"])),
                Decimal(str(values["current_ceiling"])),
            )
            for values in calculation.get("social_cumulative", {}).values()
        )
        if cumulative_adjustment:
            reconciliation_status = self.lu_ccss_reconciliation_status
            complex_allocation = any(
                component.get("tax") == "nonperiodic"
                or component.get("social") == "overtime_base"
                for component in payload["components"]
            )
            if reconciliation_status == "reconciled":
                add_issue(
                    "professional_review",
                    "ccss_cumulative_catchup_reconciled",
                    "The cumulative CCSS ceiling catch-up was reconciled to the recorded CCSS statement; review the retained work note and statement projection.",
                    affected_output="social_contributions",
                    required_fact_or_document=(
                        "Review the CCSS statement reconciliation and retained allocation work"
                    ),
                    client_safe_request=(
                        "No additional client document is requested for this final review item."
                    ),
                    legacy_bucket=review,
                )
            elif reconciliation_status == "prepared_pending_statement":
                detail = (
                    "The cumulative CCSS ceiling catch-up was prepared from the "
                    "effective statutory formula before the later CCSS statement "
                    "was available; reconcile the authority correspondence when issued."
                )
                if complex_allocation:
                    detail += (
                        " The retained work note also covers the non-periodic or "
                        "overtime remuneration allocation."
                    )
                add_issue(
                    "professional_review",
                    "ccss_cumulative_catchup_statement_pending",
                    detail,
                    affected_output="social_contributions",
                    required_fact_or_document=(
                        "Review the statutory catch-up calculation and the reason the later CCSS statement is pending"
                    ),
                    client_safe_request=(
                        "No additional client document is requested while the authority statement has not yet been issued."
                    ),
                    legacy_bucket=review,
                )
            else:
                add_issue(
                    "agent_action",
                    "ccss_cumulative_catchup_reconciliation_required",
                    (
                        "A cumulative CCSS ceiling catch-up is included; reconcile "
                        "it to the archived CCSS calculation statement, or record "
                        "that the later statement is not yet issued."
                    ),
                    affected_output="payslip_finalization",
                    required_fact_or_document=(
                        "CCSS calculation statement and reconciliation"
                    ),
                    client_safe_request=(
                        "Please provide the CCSS calculation statement if it has "
                        "been issued and is not already present in the correspondence archive."
                    ),
                    legacy_bucket=agent,
                    required_document_type="ccss_calculation_statement",
                    blocks_finalization=True,
                )
        history = payload.get("history_context", {})
        if not history.get("complete", False):
            missing_periods = sorted(
                set(history.get("expected_periods", ()))
                - set(history.get("found_periods", ()))
            )
            message = (
                "Prior immutable payroll/YTD context is missing for: %s."
                % ", ".join(missing_periods)
            )
            add_issue(
                "client_document",
                "prior_payroll_history_missing",
                message,
                affected_output="payslip_finalization",
                required_fact_or_document="Prior immutable payroll for the missing periods",
                client_safe_request=(
                    "Please provide the prior payroll statements for the missing months."
                ),
                legacy_bucket=client,
                required_document_type="prior_payroll",
                blocks_finalization=True,
            )
        if any(
            component.get("code") == "LU_NOTICE_INDEMNITY"
            for component in payload["components"]
        ):
            message = (
                "Notice indemnity needs an evidenced allocation across every represented reference month; lump-sum finalization and DECSAL are blocked."
            )
            add_issue(
                "agent_action",
                "notice_indemnity_allocation_required",
                message,
                affected_output="payslip_finalization_and_decsal",
                required_fact_or_document=(
                    "Calculate and record the evidenced represented-month allocation"
                ),
                client_safe_request=(
                    "No additional document is requested unless the termination notice "
                    "or represented months are absent from the evidence archive."
                ),
                legacy_bucket=agent,
                blocks_finalization=True,
            )
        if "annual_ordinary_semi_net_inferred" in calculation["warnings"]:
            add_issue(
                "client_document",
                "annual_ordinary_semi_net_missing",
                "Record the evidenced annual ordinary semi-net before finalizing non-periodic withholding.",
                affected_output="payslip_finalization",
                required_fact_or_document=(
                    "Prior payroll needed to establish annual ordinary semi-net"
                ),
                client_safe_request=(
                    "Please provide the prior payroll statement needed to calculate "
                    "withholding on the exceptional payment."
                ),
                legacy_bucket=client,
                required_document_type="prior_payroll",
                blocks_finalization=True,
            )
        if not all(
            (
                payload["health_care_applicable"],
                payload["health_cash_applicable"],
                payload["pension_applicable"],
                payload["dependency_applicable"],
            )
        ):
            social_document = self.contract_id.lu_social_authority_document_id
            social_document_valid = bool(
                self._lu_authority_document_covers_period(social_document)
                and (
                    not social_document.employee_ids
                    or self.employee_id in social_document.employee_ids
                )
            )
            add_issue(
                "professional_review" if social_document_valid else "client_document",
                "social_branch_suppression_review",
                (
                    "One or more social-insurance branches are suppressed; verify the retained authority decision."
                    if social_document_valid
                    else "One or more social-insurance branches are suppressed without an effective authority projection covering this payroll period."
                ),
                affected_output="social_contributions",
                required_fact_or_document=(
                    "Review the retained applicable-legislation evidence"
                    if social_document_valid
                    else "A1 or effective authority decision suppressing the social-insurance branch"
                ),
                client_safe_request=(
                    "No client document is requested for this final review item."
                    if social_document_valid
                    else "Please provide the effective A1 or authority decision supporting the social-insurance exemption."
                ),
                legacy_bucket=review if social_document_valid else client,
                required_document_type=(
                    None if social_document_valid else "a1_decision"
                ),
                blocks_finalization=not social_document_valid,
            )
        missing_decsal = sorted(
            {
                str(component.get("code") or "unnamed input")
                for component in payload["components"]
                if component.get("code") != "LU_BASIC"
                and component.get("social") != "none"
                and not component.get("decsal_category")
            }
        )
        if missing_decsal:
            message = (
                "CCSS DECSAL remuneration category missing for: %s."
                % ", ".join(missing_decsal)
            )
            add_issue(
                "agent_action",
                "decsal_category_configuration_required",
                message,
                affected_output="decsal",
                required_fact_or_document=(
                    "Classify each component in the applicable DECSAL remuneration bucket"
                ),
                client_safe_request=(
                    "No client document is requested unless the underlying payment "
                    "nature is absent from the records."
                ),
                legacy_bucket=agent,
            )
        scheme_messages = {
            "apprentice": "Confirm the effective occupation/year apprentice allowance table and State aid outside the payslip.",
            "student_holiday": "Confirm the holiday-student contract limits and any ACD tax-exemption decision.",
            "occasional": "Confirm the authority-supported occasional-worker classification and annual duration limit.",
            "foreign_exempt": "Luxembourg social contributions are suppressed from retained evidence; foreign contributions and A1/treaty allocation are not calculated by this pack.",
        }
        scheme_message = scheme_messages.get(self.contract_id.lu_employment_scheme)
        if scheme_message:
            scheme = self.contract_id.lu_employment_scheme
            scheme_confirmed = bool(
                self.contract_id.lu_employment_scheme_confirmed
            )
            if scheme in {"student_holiday", "occasional"} and scheme_confirmed:
                add_issue(
                    "professional_review",
                    "employment_scheme_%s_review" % scheme,
                    scheme_message,
                    affected_output="employment_scheme",
                    required_fact_or_document=(
                        "Review the retained special-scheme eligibility and limits"
                    ),
                    client_safe_request=(
                        "No client document is requested for this final review item."
                    ),
                    legacy_bucket=review,
                )
            else:
                add_issue(
                    "agent_action",
                    "employment_scheme_%s" % scheme,
                    scheme_message,
                    affected_output="employment_scheme",
                    required_fact_or_document=(
                        "Complete and evidence the special employment-scheme treatment"
                    ),
                    client_safe_request=(
                        "Please provide the applicable authority or employment document "
                        "only if it is not already in the correspondence archive."
                    ),
                    legacy_bucket=agent,
                )
        if self.contract_id.lu_employment_scheme == "foreign_exempt":
            add_issue(
                "agent_action",
                "foreign_contributions_calculation_required",
                "Foreign social contributions and their payroll/accounting treatment are not calculated by this rule pack.",
                affected_output="payslip_finalization",
                required_fact_or_document=(
                    "Calculate foreign contributions from the effective A1/applicable-law "
                    "decision and jurisdiction pack"
                ),
                client_safe_request=(
                    "Please provide the effective A1 or applicable-legislation decision "
                    "and foreign contribution statement if they are not already present."
                ),
                legacy_bucket=agent,
                required_document_type="a1_decision",
                blocks_finalization=True,
            )
        details = client + agent + review
        if client:
            state = "needs_client_input"
        elif agent:
            state = "needs_agent_action"
        elif review:
            state = "needs_review"
        else:
            state = "none"
        return {
            "lu_exception_state": state,
            "lu_exception_details": "\n".join(details) or False,
            "lu_exception_payload": canonical_json(
                {
                    "schema_version": 1,
                    "state": state,
                    "issues": issues,
                }
            ),
            "lu_finalization_blockers": "\n".join(dict.fromkeys(blockers)) or False,
        }

    def _lu_prepare_statutory_calculation(self):
        self.ensure_one()
        try:
            payload, result, _line_values, card = self._lu_calculation_context()
        except ValueError as error:
            raise UserError(_("Invalid Luxembourg payroll input: %s") % error) from error
        values = {
            "lu_statutory_payload": canonical_json(payload),
            "lu_statutory_result": canonical_json(result),
            "lu_effective_paid_hours": float(payload["paid_hours"]),
            "lu_effective_theoretical_hours": float(payload["theoretical_hours"]),
            "lu_effective_scheduled_hours": float(payload["contract_scheduled_hours"]),
        }
        values.update(self._lu_exception_values(payload, result, card))
        if card and self.lu_tax_card_id != card:
            values["lu_tax_card_id"] = card.id
        self.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(values)

    def _lu_assert_statutory_calculation_current(self):
        """Refuse finalization when any calculation-driving fact has drifted."""

        self.ensure_one()
        try:
            payload, result, line_values, _card = self._lu_calculation_context()
        except ValueError as error:
            raise UserError(_("Invalid Luxembourg payroll input: %s") % error) from error
        if (
            canonical_json(payload) != self.lu_statutory_payload
            or canonical_json(result) != self.lu_statutory_result
        ):
            raise UserError(
                _(
                    "Luxembourg payroll inputs or statutory configuration changed after calculation; recompute the payslip."
                )
            )
        self._lu_assert_statutory_line_values(line_values)

    def _lu_assert_statutory_line_values(self, expected):
        """Reconcile displayed salary-rule lines to deterministic output."""

        self.ensure_one()
        actual = {}
        for line in self.line_ids:
            if line.code in actual:
                raise UserError(
                    _("Duplicate Luxembourg result line code: %s") % line.code
                )
            actual[line.code] = _money(line.total)
        missing = sorted(set(expected).difference(actual))
        if missing:
            raise UserError(
                _("The Luxembourg salary structure is missing result rules: %s")
                % ", ".join(missing)
            )
        unexpected_nonzero = sorted(
            code
            for code, value in actual.items()
            if code not in expected and value != ZERO
        )
        if unexpected_nonzero:
            raise UserError(
                _(
                    "Unexpected non-zero salary-rule output is outside the "
                    "Luxembourg statutory calculation: %s"
                )
                % ", ".join(unexpected_nonzero)
            )
        mismatched = sorted(
            code
            for code, value in expected.items()
            if actual[code] != _money(value)
        )
        if mismatched:
            raise UserError(
                _("Luxembourg salary-rule output differs from the statutory engine: %s")
                % ", ".join(mismatched)
            )

    def compute_sheet(self):
        statutory = self.filtered(lambda slip: slip._uses_lu_statutory_engine())
        for slip in self:
            if slip._uses_lu_statutory_engine():
                slip._lu_prepare_statutory_calculation()
        result = super(
            HrPayslip,
            self.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL),
        ).compute_sheet()
        for slip in statutory:
            slip._lu_assert_statutory_calculation_current()
        return result

    def _lu_subject_snapshot(self):
        self.ensure_one()
        employee = self.employee_id
        contact = employee.work_contact_id
        bank = employee.bank_account_id
        company = self.company_id
        return {
            "schema_version": 1,
            "calculator_version": CALCULATOR_VERSION,
            "calculator_source_sha256": CALCULATOR_SOURCE_SHA256,
            "employer": {
                "name": company.name,
                "vat": company.vat,
                "street": company.street,
                "street2": company.street2,
                "zip": company.zip,
                "city": company.city,
                "country": company.country_id.code,
                "currency": company.currency_id.name,
                "ccss_matricule": company.lu_ccss_employer_matricule,
                "seculine_id": company.lu_seculine_id,
                "acd_employer_identifier": company.lu_acd_employer_identifier,
            },
            "employee": {
                "name": employee.name,
                "family_name": employee.lu_family_name,
                "given_names": employee.lu_given_names,
                "identification_id": employee.identification_id,
                "ccss_matricule": employee.lu_ccss_matricule,
                "residence_country": employee.lu_tax_residence_country_id.code,
                "identity_evidence_reference": employee.lu_identity_evidence_reference,
                "identity_evidence_sha256": employee.lu_identity_evidence_sha256,
                "job": employee.job_id.name,
                "email": employee.work_email,
                "phone": contact.phone,
                "address": {
                    "name": contact.name,
                    "street": contact.street,
                    "street2": contact.street2,
                    "zip": contact.zip,
                    "city": contact.city,
                    "country": contact.country_id.code,
                },
                "bank_account": bank.acc_number,
            },
            "period": {"from": self.date_from, "to": self.date_to},
        }

    def _lu_input_payload(self, ruleset, salary_rules_digest):
        payload = super()._lu_input_payload(ruleset, salary_rules_digest)
        payload.update(
            {
                "schema_version": 2,
                "calculator_version": CALCULATOR_VERSION,
                "calculator_source_sha256": CALCULATOR_SOURCE_SHA256,
                "statutory_payload": json.loads(self.lu_statutory_payload) if self.lu_statutory_payload else None,
                "statutory_result": json.loads(self.lu_statutory_result) if self.lu_statutory_result else None,
                "tax_card": (
                    {
                        "mode": self.lu_tax_card_id.mode,
                        "class": self.lu_tax_card_id.tax_class,
                        "valid_from": self.lu_tax_card_id.valid_from,
                        "valid_to": self.lu_tax_card_id.valid_to,
                        "source_reference": self.lu_tax_card_id.source_reference,
                        "source_sha256": self.lu_tax_card_id.source_sha256,
                        "authority_document": (
                            {
                                "id": self.lu_tax_card_id.authority_document_id.id,
                                "source_message_id": self.lu_tax_card_id.authority_document_id.source_message_id,
                                "archive_path": self.lu_tax_card_id.authority_document_id.archive_path,
                                "source_sha256": self.lu_tax_card_id.authority_document_id.source_sha256,
                                "document_digest": self.lu_tax_card_id.authority_document_id.document_digest,
                            }
                            if self.lu_tax_card_id.authority_document_id
                            else None
                        ),
                    }
                    if self.lu_tax_card_id
                    else None
                ),
                "correction": (
                    {
                        "kind": self.lu_correction_kind,
                        "reason": self.lu_correction_reason,
                        "original_input_digest": self.lu_correction_of_id.lu_input_digest,
                        "original_output_digest": self.lu_correction_of_id.lu_output_digest,
                    }
                    if self.lu_correction_of_id
                    else None
                ),
                "subjects": self._lu_subject_snapshot(),
                "accounting": {
                    "journal": self.company_id.lu_payroll_journal_id.code,
                    "journal_id": self.company_id.lu_payroll_journal_id.id,
                    "journal_type": self.company_id.lu_payroll_journal_id.type,
                    "salary_expense": self.company_id.lu_salary_expense_account_id.code,
                    "salary_expense_id": self.company_id.lu_salary_expense_account_id.id,
                    "salary_expense_type": self.company_id.lu_salary_expense_account_id.account_type,
                    "salary_expense_deprecated": self.company_id.lu_salary_expense_account_id.deprecated,
                    "employer_expense": self.company_id.lu_employer_contribution_expense_account_id.code,
                    "employer_expense_id": self.company_id.lu_employer_contribution_expense_account_id.id,
                    "employer_expense_type": self.company_id.lu_employer_contribution_expense_account_id.account_type,
                    "employer_expense_deprecated": self.company_id.lu_employer_contribution_expense_account_id.deprecated,
                    "net_payable": self.company_id.lu_net_salary_payable_account_id.code,
                    "net_payable_id": self.company_id.lu_net_salary_payable_account_id.id,
                    "net_payable_type": self.company_id.lu_net_salary_payable_account_id.account_type,
                    "net_payable_deprecated": self.company_id.lu_net_salary_payable_account_id.deprecated,
                    "tax_payable": self.company_id.lu_withholding_payable_account_id.code,
                    "tax_payable_id": self.company_id.lu_withholding_payable_account_id.id,
                    "tax_payable_type": self.company_id.lu_withholding_payable_account_id.account_type,
                    "tax_payable_deprecated": self.company_id.lu_withholding_payable_account_id.deprecated,
                    "social_payable": self.company_id.lu_social_security_payable_account_id.code,
                    "social_payable_id": self.company_id.lu_social_security_payable_account_id.id,
                    "social_payable_type": self.company_id.lu_social_security_payable_account_id.account_type,
                    "social_payable_deprecated": self.company_id.lu_social_security_payable_account_id.deprecated,
                    "benefit_clearing": self.company_id.lu_benefit_clearing_account_id.code,
                    "benefit_clearing_id": self.company_id.lu_benefit_clearing_account_id.id,
                    "benefit_clearing_type": self.company_id.lu_benefit_clearing_account_id.account_type,
                    "benefit_clearing_deprecated": self.company_id.lu_benefit_clearing_account_id.deprecated,
                },
            }
        )
        return payload

    def _lu_output_payload(self):
        payload = super()._lu_output_payload()
        payload["schema_version"] = 2
        payload["statutory_result"] = (
            json.loads(self.lu_statutory_result) if self.lu_statutory_result else None
        )
        return payload

    def _lu_preflight_accounting(self):
        self.ensure_one()
        company = self.company_id
        required = {
            _("payroll journal"): company.lu_payroll_journal_id,
            _("salary expense account"): company.lu_salary_expense_account_id,
            _("employer contribution expense account"): company.lu_employer_contribution_expense_account_id,
            _("net salary payable account"): company.lu_net_salary_payable_account_id,
            _("withholding payable account"): company.lu_withholding_payable_account_id,
            _("social-security payable account"): company.lu_social_security_payable_account_id,
        }
        missing = [label for label, record in required.items() if not record]
        result = json.loads(self.lu_statutory_result or "{}")
        component_cost = Decimal(str(result.get("amounts", {}).get("EMPLOYER_COST", 0))) - Decimal(
            str(result.get("amounts", {}).get("ER_TOTAL", 0))
        )
        cash = Decimal(str(result.get("amounts", {}).get("CASH_GROSS", 0)))
        if component_cost - cash and not company.lu_benefit_clearing_account_id:
            missing.append(_("benefit-in-kind clearing account"))
        if missing:
            raise UserError(
                _("Configure Luxembourg payroll accounting: %s") % ", ".join(missing)
            )
        wrong_company = [
            label
            for label, record in {
                **required,
                _("benefit-in-kind clearing account"): (
                    company.lu_benefit_clearing_account_id
                ),
            }.items()
            if record and record.company_id != company
        ]
        if wrong_company:
            raise UserError(
                _("Luxembourg payroll accounting belongs to another company: %s")
                % ", ".join(wrong_company)
            )
        account_requirements = {
            _("salary expense account"): (
                company.lu_salary_expense_account_id,
                {"expense", "expense_direct_cost"},
            ),
            _("employer contribution expense account"): (
                company.lu_employer_contribution_expense_account_id,
                {"expense", "expense_direct_cost"},
            ),
            _("net salary payable account"): (
                company.lu_net_salary_payable_account_id,
                {"liability_payable", "liability_current"},
            ),
            _("withholding payable account"): (
                company.lu_withholding_payable_account_id,
                {"liability_payable", "liability_current"},
            ),
            _("social-security payable account"): (
                company.lu_social_security_payable_account_id,
                {"liability_payable", "liability_current"},
            ),
            _("benefit-in-kind clearing account"): (
                company.lu_benefit_clearing_account_id,
                {"asset_current", "liability_current", "liability_payable"},
            ),
        }
        deprecated = [
            label
            for label, (account, _types) in account_requirements.items()
            if account and account.deprecated
        ]
        if deprecated:
            raise UserError(
                _("Luxembourg payroll accounts are deprecated: %s")
                % ", ".join(deprecated)
            )
        wrong_type = [
            label
            for label, (account, allowed_types) in account_requirements.items()
            if account and account.account_type not in allowed_types
        ]
        if wrong_type:
            raise UserError(
                _("Luxembourg payroll accounts have incompatible types: %s")
                % ", ".join(wrong_type)
            )
        if company.lu_payroll_journal_id.type != "general":
            raise UserError(_("The Luxembourg payroll journal must be a general journal."))

    @api.model
    def _lu_move_line(self, account, name, amount, partner=False):
        amount = _money(amount)
        return {
            "name": name,
            "account_id": account.id,
            "partner_id": partner.id if partner else False,
            "debit": float(max(amount, ZERO)),
            "credit": float(max(-amount, ZERO)),
        }

    def _lu_create_account_move(self):
        self.ensure_one()
        if self.move_id:
            raise UserError(
                _("Luxembourg statutory rules must not also carry salary-rule accounts.")
            )
        amounts = {
            code: Decimal(str(value))
            for code, value in json.loads(self.lu_statutory_result)["amounts"].items()
        }
        sign = Decimal("-1") if self.credit_note else Decimal("1")
        employee_social = (
            amounts["EE_HEALTH"] + amounts["EE_PENSION"] + amounts["EE_DEPENDENCY"]
        )
        employer_social = amounts["ER_TOTAL"]
        component_cost = amounts["EMPLOYER_COST"] - employer_social
        noncash = component_cost - amounts["CASH_GROSS"]
        partner = self.employee_id.work_contact_id
        company = self.company_id
        lines = [
            self._lu_move_line(company.lu_salary_expense_account_id, _("Gross pay and reimbursements"), component_cost * sign),
            self._lu_move_line(company.lu_employer_contribution_expense_account_id, _("Employer social contributions"), employer_social * sign),
            self._lu_move_line(company.lu_social_security_payable_account_id, _("Social-security payable"), -(employee_social + employer_social) * sign),
            self._lu_move_line(company.lu_withholding_payable_account_id, _("Wage withholding payable"), -amounts["TAX_NET"] * sign),
            self._lu_move_line(company.lu_net_salary_payable_account_id, _("Net salary payable"), -amounts["NET"] * sign, partner),
        ]
        if noncash:
            lines.append(
                self._lu_move_line(
                    company.lu_benefit_clearing_account_id,
                    _("Non-cash remuneration clearing"),
                    -noncash * sign,
                    partner,
                )
            )
        lines = [line for line in lines if line["debit"] or line["credit"]]
        balance = sum(Decimal(str(line["debit"])) - Decimal(str(line["credit"])) for line in lines)
        if abs(balance) > CENT:
            raise UserError(_("Luxembourg payroll journal entry is unbalanced: %s") % balance)
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "company_id": company.id,
                "journal_id": company.lu_payroll_journal_id.id,
                "date": self.date or self.date_to,
                "ref": self.number,
                "narration": _("Immutable payroll posting for %s") % self.employee_id.name,
                "line_ids": [(0, 0, line) for line in lines],
            }
        )
        move.action_post()
        self.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
            {"move_id": move.id, "date": move.date}
        )

    def _lu_archive_pdf(self):
        self.ensure_one()
        if self.lu_payslip_pdf_attachment_id:
            return self.lu_payslip_pdf_attachment_id
        report = self.env.ref("payroll.action_report_payslip")
        payload, _content_type = report._render_qweb_pdf(report.report_name, res_ids=self.ids)
        digest = hashlib.sha256(payload).hexdigest()
        filename = "Payslip-%s-%s.pdf" % (
            (self.number or str(self.id)).replace("/", "-"),
            digest[:12],
        )
        attachment = self.env["ir.attachment"].with_context(
            lu_engine_internal=_LU_ENGINE_INTERNAL
        ).create(
            {
                "name": filename,
                "type": "binary",
                "datas": base64.b64encode(payload),
                "mimetype": "application/pdf",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        self.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
            {
                "lu_payslip_pdf_attachment_id": attachment.id,
                "lu_payslip_pdf_sha256": digest,
            }
        )
        return attachment

    def action_open_lu_archived_pdf(self):
        self.ensure_one()
        if not self.lu_payslip_pdf_attachment_id:
            raise UserError(_("No immutable payslip PDF has been archived yet."))
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % self.lu_payslip_pdf_attachment_id.id,
            "target": "self",
        }

    def action_payslip_done(self):
        installed_structure = self.env.ref(
            "eisledger_lu_payroll.structure_lu_monthly", raise_if_not_found=False
        )
        broken_structure = self.filtered(
            lambda slip: slip._is_luxembourg()
            and slip.struct_id == installed_structure
            and not slip.struct_id.lu_use_statutory_engine
        )
        if broken_structure:
            raise UserError(
                _(
                    "The installed Luxembourg salary structure lost its statutory-engine invariant."
                )
            )
        statutory = self.filtered(lambda slip: slip._uses_lu_statutory_engine())
        for slip in statutory:
            if not slip.lu_statutory_result:
                raise UserError(_("Compute the Luxembourg statutory payslip first."))
            slip._lu_assert_statutory_calculation_current()
            if slip.lu_finalization_blockers:
                raise UserError(
                    _(
                        "This Luxembourg payslip remains a calculated draft until these statutory inputs are resolved:\n%s"
                    )
                    % slip.lu_finalization_blockers
                )
            slip._lu_preflight_accounting()
        result = super(
            HrPayslip,
            self.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL),
        ).action_payslip_done()
        for slip in statutory:
            slip._lu_create_account_move()
            snapshot = canonical_json(slip._lu_subject_snapshot())
            slip.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
                {"lu_snapshot": snapshot, "lu_history_locked": True}
            )
            slip._lu_archive_pdf()
        nonstatutory_lu = (self - statutory).filtered(lambda slip: slip._is_luxembourg())
        if nonstatutory_lu:
            nonstatutory_lu.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
                {"lu_history_locked": True}
            )
        return result

    def action_payslip_cancel(self):
        if any(slip.lu_history_locked for slip in self):
            raise UserError(
                _("Finalized Luxembourg payroll cannot be cancelled; post a correction.")
            )
        return super(
            HrPayslip,
            self.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL),
        ).action_payslip_cancel()

    def refund_sheet(self):
        lu_slips = self.filtered(lambda slip: slip._is_luxembourg())
        other = self - lu_slips
        if other and lu_slips:
            raise UserError(_("Refund Luxembourg and non-Luxembourg payslips separately."))
        if other:
            return super(HrPayslip, other).refund_sheet()
        created = self.env["hr.payslip"]
        for original in lu_slips:
            if original.state != "done" or not original.lu_history_locked:
                raise UserError(_("Only an immutable finalized payslip can be reversed."))
            if original.credit_note or original.lu_correction_kind == "reversal":
                raise UserError(
                    _(
                        "A Luxembourg full reversal cannot itself be refunded; "
                        "prepare an evidence-linked replacement when remuneration is due."
                    )
                )
            later = original._lu_active_later_positive_payslips()
            if later:
                raise UserError(
                    _(
                        "Reverse later finalized payroll first before correcting "
                        "%(period)s; active later periods: %(later)s.",
                        period=original.date_to.strftime("%Y-%m"),
                        later=", ".join(
                            sorted(
                                {
                                    item.date_to.strftime("%Y-%m")
                                    for item in later
                                }
                            )
                        ),
                    )
                )
            if original.lu_correction_ids.filtered(
                lambda slip: slip.lu_correction_kind == "reversal"
                and slip.state in {"draft", "verify", "done"}
            ):
                raise UserError(_("A reversal already exists for this payslip."))
            correction = original.with_context(
                lu_engine_internal=_LU_ENGINE_INTERNAL
            ).copy(
                {
                    "name": _("Reversal: %s") % original.name,
                    "number": False,
                    "state": "draft",
                    "credit_note": True,
                    "move_id": False,
                    "lu_correction_of_id": original.id,
                    "lu_correction_kind": "reversal",
                    "lu_correction_reason": False,
                    "lu_source_message_id": False,
                    "lu_request_key": False,
                    "lu_input_digest": False,
                    "lu_output_digest": False,
                    "lu_calculation_trace": False,
                    "lu_statutory_payload": False,
                    "lu_statutory_result": False,
                    "lu_history_locked": False,
                    "lu_snapshot": False,
                    "lu_payslip_pdf_attachment_id": False,
                    "lu_payslip_pdf_sha256": False,
                    # A CCSS statement reconciles one retained remuneration
                    # record.  It cannot be copied as evidence for a newly
                    # created corrective record.
                    "lu_ccss_reconciliation_status": "pending",
                    "lu_ccss_reconciliation_document_id": False,
                    "lu_ccss_reconciliation_note": False,
                }
            )
            created |= correction
        return {
            "name": _("Luxembourg payroll reversal"),
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "view_mode": "form" if len(created) == 1 else "tree,form",
            "res_id": created.id if len(created) == 1 else False,
            "domain": [("id", "in", created.ids)],
            "target": "current",
        }

    def write(self, values):
        internal = self.env.context.get("lu_engine_internal") is _LU_ENGINE_INTERNAL
        if not internal:
            if _LU_CALCULATED_PAYSLIP_FIELDS.intersection(values):
                raise UserError(
                    _("Calculated Luxembourg payroll fields cannot be edited directly.")
                )
            if values.get("state") in {"done", "cancel"}:
                target_company = self.env["res.company"].browse(
                    values.get("company_id")
                )
                if any(
                    (
                        target_company
                        if values.get("company_id")
                        else slip.company_id
                    ).country_id.code
                    == "LU"
                    for slip in self
                ):
                    raise UserError(
                        _(
                            "Use the Luxembourg payroll confirmation or cancellation action; direct state changes are not allowed."
                        )
                    )
        protected = {
            "name",
            "number",
            "date",
            "company_id",
            "credit_note",
            "payslip_run_id",
            "paid",
            "move_id",
            "lu_tax_card_id",
            "lu_paid_hours",
            "lu_theoretical_hours",
            "lu_contract_scheduled_hours",
            "lu_salary_proration_percent",
            "lu_effective_paid_hours",
            "lu_effective_theoretical_hours",
            "lu_effective_scheduled_hours",
            "lu_annual_ordinary_semi_net",
            "lu_presumed_annual_credit_gross",
            "lu_is_final_allocation_of_year",
            "lu_ccss_reconciliation_status",
            "lu_ccss_reconciliation_document_id",
            "lu_ccss_reconciliation_note",
            "lu_statutory_payload",
            "lu_statutory_result",
            "lu_exception_state",
            "lu_exception_details",
            "lu_exception_payload",
            "lu_finalization_blockers",
            "lu_history_locked",
            "lu_snapshot",
            "lu_payslip_pdf_attachment_id",
            "lu_payslip_pdf_sha256",
            "lu_correction_kind",
            "lu_correction_reason",
        }
        if protected.intersection(values) and not (
            self.env.context.get("lu_engine_internal") is _LU_ENGINE_INTERNAL
        ):
            self._ensure_lu_history_mutable()
        return super().write(values)


class HrPayslipWorkedDays(models.Model):
    _inherit = "hr.payslip.worked_days"

    @api.constrains("payslip_id", "contract_id")
    def _check_lu_worked_days_parent(self):
        for line in self:
            if (
                line.payslip_id._is_luxembourg()
                and line.contract_id != line.payslip_id.contract_id
            ):
                raise ValidationError(
                    _("A Luxembourg worked-day row must use its payslip's contract.")
                )

    def write(self, values):
        if values.get("payslip_id"):
            self.env["hr.payslip"].browse(
                values["payslip_id"]
            )._ensure_lu_history_mutable()
        return super().write(values)


class HrPayslipLine(models.Model):
    _inherit = "hr.payslip.line"

    @api.constrains(
        "slip_id", "contract_id", "employee_id", "salary_rule_id", "code"
    )
    def _check_lu_result_parent(self):
        for line in self:
            slip = line.slip_id
            if not slip or not slip._is_luxembourg():
                continue
            if line.contract_id != slip.contract_id or line.employee_id != slip.employee_id:
                raise ValidationError(
                    _(
                        "A Luxembourg result line must use its payslip employee and contract."
                    )
                )
            if line.salary_rule_id.company_id != slip.company_id:
                raise ValidationError(
                    _("A Luxembourg result line's salary rule belongs to another company.")
                )
            duplicate = self.search_count(
                [
                    ("id", "!=", line.id),
                    ("slip_id", "=", slip.id),
                    ("code", "=", line.code),
                ],
                limit=1,
            )
            if duplicate:
                raise ValidationError(
                    _("A Luxembourg payslip cannot contain duplicate result codes.")
                )

    def write(self, values):
        if values.get("slip_id"):
            self.env["hr.payslip"].browse(
                values["slip_id"]
            )._ensure_lu_history_mutable()
        return super().write(values)


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    def _lu_protect_archived_payslips(self):
        if (
            self.env.context.get("lu_engine_internal") is _LU_ENGINE_INTERNAL
            or not self
        ):
            return
        protected = self.env["hr.payslip"].sudo().search_count(
            [("lu_payslip_pdf_attachment_id", "in", self.ids), ("lu_history_locked", "=", True)],
            limit=1,
        )
        if protected:
            raise UserError(_("An archived Luxembourg payslip PDF is immutable."))

    def write(self, values):
        if {
            "name",
            "datas",
            "raw",
            "res_model",
            "res_id",
            "res_field",
            "mimetype",
            "type",
            "url",
            "public",
            "access_token",
            "company_id",
        }.intersection(values):
            self._lu_protect_archived_payslips()
        return super().write(values)

    def unlink(self):
        self._lu_protect_archived_payslips()
        return super().unlink()


class AccountMove(models.Model):
    _inherit = "account.move"

    def _lu_protect_payroll_move(self):
        if (
            self.env.context.get("lu_engine_internal") is _LU_ENGINE_INTERNAL
            or not self
        ):
            return
        protected = self.env["hr.payslip"].sudo().search_count(
            [("move_id", "in", self.ids), ("lu_history_locked", "=", True)],
            limit=1,
        )
        if protected:
            raise UserError(
                _("An immutable Luxembourg payroll journal entry must be corrected by payslip reversal.")
            )

    def write(self, values):
        material = {
            "name",
            "date",
            "journal_id",
            "line_ids",
            "state",
            "ref",
            "narration",
            "company_id",
            "currency_id",
            "auto_post",
            "move_type",
            "partner_id",
            "payment_reference",
        }
        if material.intersection(values):
            self._lu_protect_payroll_move()
        return super().write(values)

    def unlink(self):
        self._lu_protect_payroll_move()
        return super().unlink()

    def _reverse_moves(self, default_values_list=None, cancel=False):
        self._lu_protect_payroll_move()
        return super()._reverse_moves(default_values_list, cancel=cancel)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _lu_protect_payroll_move_line(self):
        self.mapped("move_id")._lu_protect_payroll_move()

    @api.model_create_multi
    def create(self, values_list):
        moves = self.env["account.move"].browse(
            [values["move_id"] for values in values_list if values.get("move_id")]
        )
        moves._lu_protect_payroll_move()
        return super().create(values_list)

    def write(self, values):
        material = {
            "name",
            "move_id",
            "sequence",
            "date",
            "account_id",
            "partner_id",
            "debit",
            "credit",
            "balance",
            "amount_currency",
            "currency_id",
            "date_maturity",
            "analytic_distribution",
            "tax_ids",
            "tax_tag_ids",
            "tax_line_id",
            "tax_repartition_line_id",
            "tax_base_amount",
            "display_type",
            "quantity",
            "price_unit",
            "discount",
            "product_id",
            "product_uom_id",
        }
        if material.intersection(values):
            self._lu_protect_payroll_move_line()
            if values.get("move_id"):
                self.env["account.move"].browse(
                    values["move_id"]
                )._lu_protect_payroll_move()
        return super().write(values)

    def unlink(self):
        self._lu_protect_payroll_move_line()
        return super().unlink()
