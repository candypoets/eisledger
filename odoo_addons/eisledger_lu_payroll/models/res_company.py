from __future__ import annotations

import json
import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


CCSS_MATRICULE_RE = re.compile(r"^[0-9]{13}$")
SECULINE_RE = re.compile(r"^[A-Za-z0-9]{6}$")

# One contract for discovery and validation. These are consumer requirements,
# not an allowlist for archiving other kinds of authority correspondence.
PAYROLL_EVIDENCE = (
    ('lu_ccss_registration_document_id', ('ccss',),
     ('ccss_employer_registration', 'ccss_registration_notice', 'ccss_payroll_configuration_notice'),
     (('ccss_employer_matricule', 'lu_ccss_employer_matricule'), ('seculine_id', 'lu_seculine_id'))),
    ('lu_acd_registration_document_id', ('acd',),
     ('acd_employer_registration', 'acd_employer_identifier_notice'),
     (('acd_employer_identifier', 'lu_acd_employer_identifier'),)),
    ('lu_accident_factor_document_id', ('aaa',), ('accident_factor_notice', 'aaa_bonus_malus_notice'),
     (('accident_factor', 'lu_accident_factor'),)),
    ('lu_mde_class_document_id', ('ccss', 'other'),
     ('mde_class_notice', 'mutuality_class_notice', 'ccss_payroll_configuration_notice'),
     (('mde_class', 'lu_mde_class'),)),
    ('lu_occupational_health_document_id', ('ccss', 'other'),
     ('occupational_health_notice', 'stm_affiliation_decision', 'ccss_payroll_configuration_notice'),
     (('occupational_health_applicable', 'lu_occupational_health_applicable'),)),
    ('lu_family_benefit_document_id', ('ccss', 'other'),
     ('family_benefit_contribution_notice', 'ccss_payroll_configuration_notice'),
     (('family_benefit_rate', 'lu_family_benefit_rate'),)),
)


class ResCompany(models.Model):
    _inherit = "res.company"

    lu_ccss_employer_matricule = fields.Char(
        string="Luxembourg CCSS employer matricule",
        copy=False,
        tracking=True,
    )
    lu_seculine_id = fields.Char(
        string="SECUline identifier",
        copy=False,
        tracking=True,
    )
    lu_acd_employer_identifier = fields.Char(
        string="ACD employer/debtor identifier",
        copy=False,
        tracking=True,
        help=(
            "Exact employer/debtor identifier supported by ACD correspondence; "
            "it is never inferred from the VAT or CCSS number."
        ),
    )
    lu_ccss_registration_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="CCSS/SECUline email evidence",
        ondelete="restrict",
        help="Recorded email/archive projection carrying the employer registration facts.",
    )
    lu_acd_registration_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="ACD employer-ID email evidence",
        ondelete="restrict",
    )
    lu_accident_factor_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="AAA factor email evidence",
        ondelete="restrict",
    )
    lu_mde_class_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="MDE class email evidence",
        ondelete="restrict",
    )
    lu_occupational_health_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="Occupational-health applicability evidence",
        ondelete="restrict",
    )
    lu_family_benefit_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="Family-benefit contribution evidence",
        ondelete="restrict",
    )
    lu_accident_factor = fields.Float(
        string="Accident-insurance factor",
        digits=(16, 6),
        tracking=True,
        help="Exact bonus-malus factor communicated by the Accident Insurance Association.",
    )
    lu_mde_class = fields.Selection(
        [("1", "Class 1"), ("2", "Class 2"), ("3", "Class 3"), ("4", "Class 4")],
        string="Mutualité des employeurs class",
        tracking=True,
        help="Class communicated by the Mutualité des employeurs.",
    )
    lu_occupational_health_applicable = fields.Boolean(
        string="Occupational-health contribution applies",
        default=True,
        tracking=True,
    )
    lu_family_benefit_rate = fields.Float(
        string="Exceptional family-benefit employer rate (%)",
        digits=(16, 6),
        tracking=True,
        help="Leave zero for ordinary private employers; set only from authority-supported status.",
    )
    lu_payroll_journal_id = fields.Many2one(
        "account.journal",
        string="Payroll journal",
        check_company=True,
        domain="[('type', '=', 'general')]",
        tracking=True,
    )
    lu_salary_expense_account_id = fields.Many2one(
        "account.account",
        string="Gross salary expense account",
        check_company=True,
        domain=(
            "[('deprecated', '=', False), "
            "('account_type', 'in', ('expense', 'expense_direct_cost'))]"
        ),
        tracking=True,
    )
    lu_employer_contribution_expense_account_id = fields.Many2one(
        "account.account",
        string="Employer contribution expense account",
        check_company=True,
        domain=(
            "[('deprecated', '=', False), "
            "('account_type', 'in', ('expense', 'expense_direct_cost'))]"
        ),
        tracking=True,
    )
    lu_net_salary_payable_account_id = fields.Many2one(
        "account.account",
        string="Net salary payable account",
        check_company=True,
        domain=(
            "[('deprecated', '=', False), "
            "('account_type', 'in', ('liability_payable', 'liability_current'))]"
        ),
        tracking=True,
    )
    lu_withholding_payable_account_id = fields.Many2one(
        "account.account",
        string="Wage withholding payable account",
        check_company=True,
        domain=(
            "[('deprecated', '=', False), "
            "('account_type', 'in', ('liability_payable', 'liability_current'))]"
        ),
        tracking=True,
    )
    lu_social_security_payable_account_id = fields.Many2one(
        "account.account",
        string="Social-security payable account",
        check_company=True,
        domain=(
            "[('deprecated', '=', False), "
            "('account_type', 'in', ('liability_payable', 'liability_current'))]"
        ),
        tracking=True,
    )
    lu_benefit_clearing_account_id = fields.Many2one(
        "account.account",
        string="Benefit-in-kind clearing account",
        check_company=True,
        domain=(
            "[('deprecated', '=', False), "
            "('account_type', 'in', ('asset_current', 'liability_current', 'liability_payable'))]"
        ),
        tracking=True,
    )

    @api.constrains(
        "lu_ccss_employer_matricule",
        "lu_seculine_id",
        "lu_acd_employer_identifier",
    )
    def _check_lu_registration_identifiers(self):
        for company in self:
            if company.lu_ccss_employer_matricule and not CCSS_MATRICULE_RE.fullmatch(
                company.lu_ccss_employer_matricule
            ):
                raise ValidationError(_("The CCSS employer matricule must contain 13 digits."))
            if company.lu_seculine_id and not SECULINE_RE.fullmatch(company.lu_seculine_id):
                raise ValidationError(
                    _("The SECUline identifier must contain 6 ASCII alphanumeric characters.")
                )
            identifier = company.lu_acd_employer_identifier
            if identifier and (
                identifier != identifier.strip()
                or any(character in identifier for character in "\r\n\x00")
            ):
                raise ValidationError(
                    _("The ACD employer/debtor identifier must be normalized.")
                )

    @api.model
    def _evidence_application_contract(self):
        return {'links': [dict(field=field, authorities=list(authorities),
                              document_types=list(types), facts=dict(facts),
                              accounting_domains=['direct_tax', 'payroll_social']
                              if authorities == ('acd',) else ['payroll_social'])
                          for field, authorities, types, facts in PAYROLL_EVIDENCE],
                'requirements': [
                    'Only applicable links are required; do not add optional evidence without a source.',
                    'Linked documents must be active, recorded for the same company; facts must match configured values.',
                    'Ordinary zero family-benefit rate needs no link; disabling occupational health requires evidence.']}

    @api.model
    def _authority_fact(self, document, fact_key):
        facts = document.fact_ids.filtered(lambda fact: fact.fact_key == fact_key)
        if len(facts) != 1 or not facts.canonical_value_json:
            raise ValidationError(
                _(
                    "Authority evidence must contain exactly one recorded %(fact)s fact.",
                    fact=fact_key,
                )
            )
        payload = json.loads(facts.canonical_value_json)
        return payload.get("value"), facts

    @api.constrains(
        "lu_ccss_employer_matricule",
        "lu_seculine_id",
        "lu_acd_employer_identifier",
        "lu_accident_factor",
        "lu_mde_class",
        "lu_ccss_registration_document_id",
        "lu_acd_registration_document_id",
        "lu_accident_factor_document_id",
        "lu_mde_class_document_id",
        "lu_occupational_health_applicable",
        "lu_family_benefit_rate",
        "lu_occupational_health_document_id",
        "lu_family_benefit_document_id",
    )
    def _check_lu_authority_evidence(self):
        for company in self:
            for field, authorities, document_types, mappings in PAYROLL_EVIDENCE:
                document = company[field]
                facts = [(key, company[value_field]) for key, value_field in mappings]
                if not document:
                    continue
                if document.state != "recorded" or document.company_id != company:
                    raise ValidationError(
                        _("Payroll authority evidence must be recorded for this company.")
                    )
                if not document._is_active_recorded_for_period():
                    raise ValidationError(
                        _(
                            "Payroll authority evidence has a recorded correction; "
                            "link the latest version."
                        )
                    )
                if document.authority not in authorities:
                    raise ValidationError(
                        _("Payroll authority evidence identifies the wrong authority.")
                    )
                if document.accounting_domain != "payroll_social" and document.authority != "acd":
                    raise ValidationError(
                        _("Social-security evidence must be classified as payroll/social.")
                    )
                if document.authority == "acd" and document.accounting_domain not in {
                    "direct_tax",
                    "payroll_social",
                }:
                    raise ValidationError(
                        _("ACD employer evidence must be classified as direct tax or payroll.")
                    )
                if document.document_type not in document_types:
                    raise ValidationError(
                        _(
                            "Payroll authority evidence has an incompatible document type. "
                            "For %(facts)s, accepted types are: %(types)s. "
                            "Select only a type supported by the retained document.",
                            facts=", ".join(key for key, _value in facts),
                            types=", ".join(sorted(document_types)),
                        )
                    )
                for fact_key, configured_value in facts:
                    recorded_value, _fact = company._authority_fact(document, fact_key)
                    if fact_key in {"accident_factor", "family_benefit_rate"}:
                        equal = abs(
                            float(recorded_value) - float(configured_value or 0)
                        ) < 0.000001
                    elif fact_key == "occupational_health_applicable":
                        equal = isinstance(recorded_value, bool) and (
                            recorded_value == bool(configured_value)
                        )
                    else:
                        equal = str(recorded_value) == str(configured_value or "")
                    if not equal:
                        raise ValidationError(
                            _(
                                "Configured %(fact)s does not match its recorded "
                                "authority evidence.",
                                fact=fact_key,
                            )
                        )
            if (
                not company.lu_occupational_health_applicable
                and not company.lu_occupational_health_document_id
            ):
                raise ValidationError(
                    _(
                        "Disabling the occupational-health contribution requires "
                        "recorded authority evidence."
                    )
                )
            if (
                company.lu_family_benefit_rate
                and not company.lu_family_benefit_document_id
            ):
                raise ValidationError(
                    _(
                        "An exceptional family-benefit contribution requires "
                        "recorded authority evidence."
                    )
                )

    def _lu_employer_notice_request(self):
        """The sentence asking the client for the employer notices still missing."""
        self.ensure_one()
        missing = []
        if not self.lu_accident_factor:
            missing.append(
                _(
                    "the notice of the Accident Insurance Association (AAA) stating "
                    "your bonus-malus factor"
                )
            )
        if not self.lu_mde_class:
            missing.append(
                _("the notice of the Mutualité des employeurs stating your class")
            )
        if len(missing) == 2:
            return _(
                "To compute your payslips we need two notices your company received: "
                "%(first)s, and %(second)s. Please send both.",
                first=missing[0],
                second=missing[1],
            )
        return _(
            "To compute your payslips we need a notice your company received: "
            "%(notice)s. Please send it.",
            notice=missing[0] if missing else _("the employer notice"),
        )

    @api.constrains("lu_accident_factor")
    def _check_lu_accident_factor(self):
        for company in self:
            allowed = (0.85, 1.0, 1.1, 1.3, 1.5)
            if company.lu_accident_factor and not any(
                abs(company.lu_accident_factor - value) < 0.000001 for value in allowed
            ):
                raise ValidationError(
                    _(
                        "The accident-insurance factor must be an authority-issued "
                        "value: 0.85, 1.00, 1.10, 1.30 or 1.50."
                    )
                )

    @api.constrains("lu_family_benefit_rate")
    def _check_lu_family_benefit_rate(self):
        for company in self:
            if company.lu_family_benefit_rate < 0 or company.lu_family_benefit_rate > 100:
                raise ValidationError(_("The family-benefit rate must be between 0 and 100."))

    @api.constrains(
        "lu_payroll_journal_id",
        "lu_salary_expense_account_id",
        "lu_employer_contribution_expense_account_id",
        "lu_net_salary_payable_account_id",
        "lu_withholding_payable_account_id",
        "lu_social_security_payable_account_id",
        "lu_benefit_clearing_account_id",
    )
    def _check_lu_payroll_accounting_configuration(self):
        """Keep payroll postings inside the tenant company and account class.

        ``check_company`` is useful UI/ORM defence, but it is deliberately not
        the only invariant here: a caller can have several allowed companies.
        The payroll journal and accounts must belong to the company being
        configured, not merely to one of the caller's allowed companies.
        """

        account_requirements = {
            "lu_salary_expense_account_id": (
                _("Gross salary expense account"),
                {"expense", "expense_direct_cost"},
            ),
            "lu_employer_contribution_expense_account_id": (
                _("Employer contribution expense account"),
                {"expense", "expense_direct_cost"},
            ),
            "lu_net_salary_payable_account_id": (
                _("Net salary payable account"),
                {"liability_payable", "liability_current"},
            ),
            "lu_withholding_payable_account_id": (
                _("Wage withholding payable account"),
                {"liability_payable", "liability_current"},
            ),
            "lu_social_security_payable_account_id": (
                _("Social-security payable account"),
                {"liability_payable", "liability_current"},
            ),
            "lu_benefit_clearing_account_id": (
                _("Benefit-in-kind clearing account"),
                {"asset_current", "liability_current", "liability_payable"},
            ),
        }
        for company in self:
            journal = company.lu_payroll_journal_id
            if journal and journal.company_id != company:
                raise ValidationError(_("The payroll journal belongs to another company."))
            if journal and journal.type != "general":
                raise ValidationError(_("The payroll journal must be a miscellaneous journal."))

            for field_name, (label, account_types) in account_requirements.items():
                account = company[field_name]
                if not account:
                    continue
                if account.company_id != company:
                    raise ValidationError(_("%(account)s belongs to another company.", account=label))
                if account.deprecated:
                    raise ValidationError(_("%(account)s is deprecated.", account=label))
                if account.account_type not in account_types:
                    raise ValidationError(
                        _(
                            "%(account)s has an incompatible account type.",
                            account=label,
                        )
                    )
