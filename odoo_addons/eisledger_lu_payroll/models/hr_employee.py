from __future__ import annotations

import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


CCSS_MATRICULE_RE = re.compile(r"^[0-9]{13}$")


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    lu_ccss_matricule = fields.Char(
        string="Luxembourg CCSS matricule",
        copy=False,
        index=True,
        tracking=True,
        groups="payroll.group_payroll_user",
        help="The employee's 13-digit Luxembourg social-security identification number.",
    )
    lu_employee_reference = fields.Char(
        string="Employer's employee reference",
        copy=False,
        index=True,
        tracking=True,
        help=(
            "The reference the employment contract prints for this person (for "
            "example EMP-A). Pay registers that name people by reference only are "
            "matched on it; it is never guessed."
        ),
    )
    lu_tax_card_ids = fields.One2many(
        "eisledger.lu.tax.card",
        "employee_id",
        string="Luxembourg tax cards",
        groups="payroll.group_payroll_manager",
    )
    lu_family_name = fields.Char(
        string="Legal family name",
        groups="payroll.group_payroll_user",
        tracking=True,
    )
    lu_given_names = fields.Char(
        string="Legal given names",
        groups="payroll.group_payroll_user",
        tracking=True,
    )
    lu_tax_residence_country_id = fields.Many2one(
        "res.country",
        string="Tax-residence country",
        groups="payroll.group_payroll_user",
        tracking=True,
        help="Use only the country supported by the employee's tax-residence evidence; do not infer it from an address.",
    )
    lu_identity_evidence_reference = fields.Text(
        string="Identity/residence evidence",
        groups="payroll.group_payroll_user",
        tracking=True,
    )
    lu_identity_evidence_sha256 = fields.Char(
        string="Identity evidence SHA-256",
        groups="payroll.group_payroll_user",
        copy=False,
        tracking=True,
    )

    _sql_constraints = [
        (
            "lu_ccss_matricule_company_unique",
            "unique(company_id, lu_ccss_matricule)",
            "A Luxembourg CCSS matricule must be unique within the company.",
        )
    ]

    @api.constrains("lu_ccss_matricule", "company_id")
    def _check_lu_ccss_matricule(self):
        for employee in self.filtered("lu_ccss_matricule"):
            if not CCSS_MATRICULE_RE.fullmatch(employee.lu_ccss_matricule):
                raise ValidationError(
                    _("The employee CCSS matricule must contain exactly 13 digits.")
                )
            if employee.company_id.country_id.code != "LU":
                raise ValidationError(
                    _("A Luxembourg CCSS matricule requires a Luxembourg employer.")
                )

    @api.constrains("lu_identity_evidence_sha256")
    def _check_lu_identity_evidence_sha256(self):
        for employee in self.filtered("lu_identity_evidence_sha256"):
            if not re.fullmatch(r"[a-f0-9]{64}", employee.lu_identity_evidence_sha256):
                raise ValidationError(
                    _("Identity evidence must use a lowercase SHA-256 digest.")
                )
