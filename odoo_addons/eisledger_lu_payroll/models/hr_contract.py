import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


# Full time in Luxembourg: 40 hours a week is 173 hours a month.
FULL_TIME_WEEKLY_HOURS = 40.0
FULL_TIME_MONTHLY_HOURS = 173.0


class HrContract(models.Model):
    _inherit = "hr.contract"

    lu_employment_scheme = fields.Selection(
        [
            ("standard", "Standard employee"),
            ("apprentice", "Apprentice"),
            ("student_holiday", "Pupil/student holiday contract"),
            ("student_term", "Term-time student employee"),
            ("occasional", "Occasional worker"),
            ("pensioner", "Pensioner in employment"),
            ("foreign_exempt", "Foreign social-security exemption"),
        ],
        string="Luxembourg employment scheme",
        # A draft may be kept with the scheme not stated yet (written as False, never
        # assumed); a running contract always has one (_check_lu_running_contract_scheme).
        default="standard",
        tracking=True,
    )
    lu_minimum_wage_status = fields.Selection(
        [
            ("unknown", "Needs classification"),
            ("not_applicable", "Not applicable"),
            ("adult_unqualified", "Adult unqualified"),
            ("adult_qualified", "Adult qualified"),
            ("youth_17_18", "Youth aged 17 to under 18"),
            ("youth_15_17", "Youth aged 15 to under 17"),
        ],
        string="Luxembourg minimum-wage status",
        required=True,
        default="unknown",
        tracking=True,
    )
    lu_minimum_wage_status_confirmed = fields.Boolean(
        string="Minimum-wage classification evidenced",
        default=False,
        tracking=True,
        help=(
            "Confirm only after retaining the age, qualification, occupation, "
            "contract or authority evidence supporting this classification."
        ),
    )
    lu_employment_scheme_confirmed = fields.Boolean(
        string="Non-standard employment-scheme conditions checked",
        default=False,
        tracking=True,
        help=(
            "Confirm after the agent has checked the retained contract, age, "
            "duration and authority conditions for a non-standard scheme. "
            "Leave false for the standard scheme; this is not a general contract-review flag."
        ),
    )
    lu_social_authority_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="Social-security authority projection",
        ondelete="restrict",
        tracking=True,
        help=(
            "Recorded email/archive projection for an A1, applicable-law or "
            "other authority decision controlling social risks."
        ),
    )
    lu_health_cash_applicable = fields.Boolean(
        string="Health cash-benefit contribution", default=True, tracking=True
    )
    lu_pension_applicable = fields.Boolean(
        string="Pension contribution", default=True, tracking=True
    )
    lu_health_applicable = fields.Boolean(
        string="Health-care contribution", default=True, tracking=True
    )
    lu_dependency_applicable = fields.Boolean(
        string="Dependency contribution", default=True, tracking=True
    )
    # No default: a contract's hours are stated, per month or per week, never assumed.
    lu_standard_monthly_hours = fields.Float(
        string="Standard monthly hours",
        digits=(16, 4),
        tracking=True,
        help="Normal monthly hours used for hourly conversions and minimum-wage checks.",
    )
    lu_standard_weekly_hours = fields.Float(
        string="Standard weekly hours",
        digits=(16, 4),
        tracking=True,
        help=(
            "Weekly hours as the contract prints them. Full time is 40 hours a week, "
            "173 hours a month; the one not stated is filled from the other."
        ),
    )
    lu_hours_disagree = fields.Boolean(
        string="Weekly and monthly hours disagree",
        compute="_compute_lu_hours_disagree",
        help="Both are stated and do not correspond at 40 hours a week = 173 hours a month.",
    )
    lu_wage_indexed = fields.Boolean(
        string="Wage is index-linked",
        default=False,
        tracking=True,
        help=(
            "Enable only when the contractual wage is stated at a reference "
            "index and must be re-indexed."
        ),
    )
    lu_reference_index = fields.Float(
        string="Contract wage reference index",
        digits=(16, 3),
        tracking=True,
        help="Index value at which the contractual wage was agreed.",
    )
    lu_payroll_evidence_reference = fields.Text(
        string="Payroll classification evidence",
        tracking=True,
        help=(
            "References for qualification, apprenticeship, student/occasional "
            "status, CBA, A1 or other facts controlling payroll treatment."
        ),
    )
    lu_payroll_evidence_sha256 = fields.Char(
        string="Payroll evidence SHA-256",
        copy=False,
        tracking=True,
    )

    @api.constrains("state", "lu_employment_scheme")
    def _check_lu_running_contract_scheme(self):
        for contract in self:
            if contract.state in ("open", "close") and not contract.lu_employment_scheme:
                raise ValidationError(
                    _("State the employment scheme before the contract runs; none is assumed.")
                )

    @api.depends("lu_standard_monthly_hours", "lu_standard_weekly_hours")
    def _compute_lu_hours_disagree(self):
        for contract in self:
            weekly, monthly = contract.lu_standard_weekly_hours, contract.lu_standard_monthly_hours
            contract.lu_hours_disagree = bool(
                weekly > 0
                and monthly > 0
                and abs(self._lu_monthly_from_weekly(weekly) - monthly) > 0.01
            )

    @api.model
    def _lu_monthly_from_weekly(self, weekly):
        return round(weekly * FULL_TIME_MONTHLY_HOURS / FULL_TIME_WEEKLY_HOURS, 4)

    @api.model
    def _lu_weekly_from_monthly(self, monthly):
        return round(monthly * FULL_TIME_WEEKLY_HOURS / FULL_TIME_MONTHLY_HOURS, 4)

    @api.model
    def _lu_fill_hours(self, vals):
        """Fill the hours not stated from the ones stated; both stated are kept as printed."""
        weekly = float(vals.get("lu_standard_weekly_hours") or 0)
        monthly = float(vals.get("lu_standard_monthly_hours") or 0)
        if weekly > 0 and monthly <= 0:
            vals["lu_standard_monthly_hours"] = self._lu_monthly_from_weekly(weekly)
        elif monthly > 0 and weekly <= 0:
            vals["lu_standard_weekly_hours"] = self._lu_weekly_from_monthly(monthly)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._lu_fill_hours(vals)
            if float(vals.get("lu_standard_monthly_hours") or 0) <= 0:
                raise ValidationError(
                    _("State the contract's working hours, per month or per week; none is assumed.")
                )
        return super().create(vals_list)

    def write(self, vals):
        stated = {"lu_standard_monthly_hours", "lu_standard_weekly_hours"} & set(vals)
        if len(stated) == 1:
            # One of the two is restated: the other follows it.
            vals = dict(vals)
            vals.pop(
                "lu_standard_weekly_hours"
                if "lu_standard_monthly_hours" in stated
                else "lu_standard_monthly_hours",
                None,
            )
            self._lu_fill_hours(vals)
        return super().write(vals)

    @api.constrains(
        "lu_standard_monthly_hours",
        "lu_wage_indexed",
        "lu_reference_index",
        "lu_employment_scheme",
        "lu_minimum_wage_status",
        "lu_minimum_wage_status_confirmed",
        "lu_employment_scheme_confirmed",
        "lu_social_authority_document_id",
        "lu_health_cash_applicable",
        "lu_pension_applicable",
        "lu_health_applicable",
        "lu_dependency_applicable",
        "lu_payroll_evidence_reference",
        "lu_payroll_evidence_sha256",
    )
    def _check_lu_payroll_configuration(self):
        for contract in self:
            if contract.lu_standard_monthly_hours <= 0:
                raise ValidationError(_("Standard monthly hours must be greater than zero."))
            if contract.lu_reference_index < 0:
                raise ValidationError(
                    _("The contract wage reference index cannot be negative.")
                )
            if contract.lu_payroll_evidence_sha256 and not re.fullmatch(
                r"[a-f0-9]{64}", contract.lu_payroll_evidence_sha256
            ):
                raise ValidationError(
                    _("Payroll classification evidence must use a lowercase SHA-256 digest.")
                )
            if (
                contract.lu_minimum_wage_status == "unknown"
                and contract.lu_minimum_wage_status_confirmed
            ):
                raise ValidationError(
                    _("An unknown minimum-wage status cannot be confirmed.")
                )
            if (
                contract.lu_minimum_wage_status_confirmed
                and not (
                    contract.lu_payroll_evidence_reference
                    and contract.lu_payroll_evidence_sha256
                )
            ):
                raise ValidationError(
                    _(
                        "A confirmed minimum-wage classification requires "
                        "retained evidence."
                    )
                )
            if contract.lu_employment_scheme in {
                "apprentice",
                "student_holiday",
                "occasional",
                "foreign_exempt",
            } and not (
                contract.lu_payroll_evidence_reference
                and contract.lu_payroll_evidence_sha256
            ):
                raise ValidationError(
                    _("This employment scheme requires retained classification evidence.")
                )
            document = contract.lu_social_authority_document_id
            if document:
                if document.state != "recorded":
                    raise ValidationError(
                        _("Social-security authority evidence must be recorded.")
                    )
                if not document._is_active_recorded_for_period(
                    contract.date_start, contract.date_end
                ):
                    raise ValidationError(
                        _(
                            "Social-security authority evidence has an applicable "
                            "recorded correction; link the latest version."
                        )
                    )
                if document.company_id != contract.company_id:
                    raise ValidationError(
                        _("Social-security authority evidence belongs to another company.")
                    )
                if document.accounting_domain != "payroll_social":
                    raise ValidationError(
                        _("Social-security authority evidence must use the payroll/social domain.")
                    )
                if document.employee_ids and contract.employee_id not in document.employee_ids:
                    raise ValidationError(
                        _("Social-security authority evidence covers another employee.")
                    )
                if document.effective_from and contract.date_end and (
                    document.effective_from > contract.date_end
                ):
                    raise ValidationError(
                        _("Social-security evidence starts after the contract ends.")
                    )
                if document.effective_to and document.effective_to < contract.date_start:
                    raise ValidationError(
                        _("Social-security evidence ends before the contract starts.")
                    )
            if contract.lu_employment_scheme_confirmed and (
                contract.lu_employment_scheme == "standard"
            ):
                raise ValidationError(
                    _("The standard employment scheme needs no special-scheme confirmation.")
                )
            if contract.lu_employment_scheme in {"foreign_exempt"} and (
                contract.lu_employment_scheme_confirmed and not document
            ):
                raise ValidationError(
                    _("A confirmed foreign exemption requires recorded authority evidence.")
                )
            if not all(
                (
                    contract.lu_health_cash_applicable,
                    contract.lu_pension_applicable,
                    contract.lu_health_applicable,
                    contract.lu_dependency_applicable,
                )
            ) and not (
                contract.lu_payroll_evidence_reference
                and contract.lu_payroll_evidence_sha256
            ):
                raise ValidationError(
                    _(
                        "Suppressing a Luxembourg social-insurance branch requires retained authority evidence."
                    )
                )
            if not all(
                (
                    contract.lu_health_cash_applicable,
                    contract.lu_pension_applicable,
                    contract.lu_health_applicable,
                    contract.lu_dependency_applicable,
                )
            ) and not document:
                raise ValidationError(
                    _(
                        "Suppressing a social-insurance branch requires its recorded "
                        "email/archive authority projection."
                    )
                )
            if contract.lu_wage_indexed and not contract.lu_reference_index:
                raise ValidationError(
                    _(
                        "An index-linked wage requires its contractual reference "
                        "index."
                    )
                )
