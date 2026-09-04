"""Universal-preparation case records for Luxembourg payroll.

The existing ``hr.payslip`` integration remains the calculation and accounting
authority.  These records give the tenant accounting agent a durable place to
prepare one employee-period as far as the available facts permit, including
cases which the current statutory calculator deliberately rejects.

Attempts, issues and review packages are append-only evidence.  Their creation
uses a process-local identity sentinel because an RPC caller controls ordinary
context values and can therefore forge a boolean flag.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services.fingerprints import canonical_json


_logger = logging.getLogger(__name__)

_LU_PAYROLL_CASE_INTERNAL = object()
_ISSUE_CODE_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,127}$")

# Authority correspondence is classified by substance in the tenant archive.
# These aliases are deliberately narrow and versioned in code: accepting an
# arbitrary free-form slug would let unrelated correspondence suppress a real
# client-document request.  Private evidence such as an employment contract is
# not an authority projection and is therefore intentionally absent here.
_AUTHORITY_DOCUMENT_TYPE_ALIASES = {
    "tax_card": frozenset(
        {
            "tax_card",
            "electronic_tax_card",
            "acd_tax_card",
            "fiche_retenue_impot",
        }
    ),
    "a1_decision": frozenset(
        {"a1_decision", "a1_certificate", "applicable_legislation"}
    ),
    "ccss_affiliation": frozenset(
        {"ccss_affiliation", "ccss_affiliation_notice"}
    ),
    "ccss_employer_registration": frozenset(
        {"ccss_employer_registration", "ccss_registration_notice"}
    ),
    "seculine_registration": frozenset(
        {"seculine_registration", "seculine_credentials_notice"}
    ),
    "acd_employer_registration": frozenset(
        {"acd_employer_registration", "acd_employer_identifier_notice"}
    ),
    "ccss_calculation_statement": frozenset(
        {"ccss_calculation_statement", "ccss_contribution_statement"}
    ),
    "accident_factor_notice": frozenset(
        {"accident_factor_notice", "aaa_bonus_malus_notice"}
    ),
    "mde_class_notice": frozenset(
        {"mde_class_notice", "mutuality_class_notice"}
    ),
    "occupational_health_notice": frozenset(
        {
            "occupational_health_notice",
            "stm_affiliation_decision",
            "ccss_payroll_configuration_notice",
        }
    ),
    "family_benefit_notice": frozenset(
        {
            "family_benefit_contribution_notice",
            "ccss_payroll_configuration_notice",
        }
    ),
}

_CASE_GENERATED_FIELDS = frozenset(
    {
        "authority_document_ids",
        "payslip_id",
        "preparation_state",
        "client_input_state",
        "expert_review_readiness",
        "latest_attempt_id",
        "latest_review_package_id",
    }
)
_CASE_DRIVER_FIELDS = frozenset(
    {
        "company_id",
        "employee_id",
        "date_from",
        "date_to",
        "source_message_id",
        "request_key",
        "payslip_run_id",
        "structure_id",
        "journal_id",
    }
)


def _is_internal(recordset):
    return (
        recordset.env.context.get("lu_payroll_case_internal")
        is _LU_PAYROLL_CASE_INTERNAL
    )


def _canonical_payload(value):
    payload_json = canonical_json(value)
    return payload_json, hashlib.sha256(payload_json.encode("utf-8")).hexdigest()


def _assert_canonical_payload(payload_json, payload_sha256):
    try:
        parsed = json.loads(payload_json or "")
    except (TypeError, json.JSONDecodeError) as error:
        raise UserError(_("The immutable payroll payload is not valid JSON.")) from error
    if canonical_json(parsed) != payload_json:
        raise UserError(_("The immutable payroll payload is not canonical JSON."))
    actual = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
    if actual != payload_sha256:
        raise UserError(_("The immutable payroll payload digest does not match."))


def _money_string(value):
    """Return a stable decimal string for review controls."""

    try:
        return format(Decimal(str(value or 0)).quantize(Decimal("0.01")), "f")
    except (InvalidOperation, TypeError, ValueError) as error:
        raise UserError(_("A payroll control amount is not a valid monetary value.")) from error


class LuxembourgPayrollCase(models.Model):
    _name = "eisledger.lu.payroll.case"
    _description = "Luxembourg Payroll Preparation Case"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_to desc, employee_id, id"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
        ondelete="restrict",
        tracking=True,
    )
    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        index=True,
        ondelete="restrict",
        check_company=True,
        tracking=True,
    )
    date_from = fields.Date(required=True, index=True, tracking=True)
    date_to = fields.Date(required=True, index=True, tracking=True)
    source_message_id = fields.Char(
        required=True,
        index=True,
        tracking=True,
        help="Exact preserved inbound Message-ID authorizing preparation.",
    )
    request_key = fields.Char(
        required=True,
        index=True,
        tracking=True,
        help="Stable tenant-local identifier for this employee-period request.",
    )
    payslip_run_id = fields.Many2one(
        "hr.payslip.run",
        string="Payroll batch",
        ondelete="restrict",
        check_company=True,
        tracking=True,
    )
    structure_id = fields.Many2one(
        "hr.payroll.structure",
        required=True,
        ondelete="restrict",
        check_company=True,
        tracking=True,
    )
    journal_id = fields.Many2one(
        "account.journal",
        required=True,
        ondelete="restrict",
        check_company=True,
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]",
        tracking=True,
    )
    payslip_id = fields.Many2one(
        "hr.payslip",
        string="Current prepared payslip",
        readonly=True,
        copy=False,
        ondelete="restrict",
        check_company=True,
    )
    authority_document_ids = fields.Many2many(
        "eisledger.authority.document",
        "eisledger_lu_case_authority_rel",
        "case_id",
        "document_id",
        string="Matching recorded authority evidence",
        readonly=True,
        copy=False,
    )
    preparation_state = fields.Selection(
        [
            ("new", "Not prepared"),
            ("prepared", "Prepared"),
            ("partial", "Prepared with exceptions"),
            ("failed", "Calculation unavailable"),
        ],
        required=True,
        default="new",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
    )
    client_input_state = fields.Selection(
        [("not_needed", "No client document needed"), ("needed", "Client document needed")],
        required=True,
        default="not_needed",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
    )
    expert_review_readiness = fields.Selection(
        [
            ("not_ready", "Further autonomous/client work needed"),
            ("ready_with_exceptions", "Ready for expert review with exceptions"),
            ("ready", "Ready for expert review"),
        ],
        required=True,
        default="not_ready",
        readonly=True,
        copy=False,
        index=True,
        tracking=True,
    )
    attempt_ids = fields.One2many(
        "eisledger.lu.payroll.case.attempt",
        "case_id",
        string="Preparation attempts",
        readonly=True,
    )
    latest_attempt_id = fields.Many2one(
        "eisledger.lu.payroll.case.attempt",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    review_package_ids = fields.One2many(
        "eisledger.lu.payroll.review.package",
        "case_id",
        string="Expert review packages",
        readonly=True,
    )
    latest_review_package_id = fields.Many2one(
        "eisledger.lu.payroll.review.package",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )

    _sql_constraints = [
        (
            "request_key_company_unique",
            "unique(company_id, request_key)",
            "A Luxembourg payroll case request key must be unique in its company.",
        ),
        (
            "period_order",
            "CHECK(date_to >= date_from)",
            "The payroll case end date cannot precede its start date.",
        ),
    ]

    @api.depends("employee_id.name", "date_from", "date_to", "request_key")
    def _compute_name(self):
        for case in self:
            case.name = "%s — %s to %s [%s]" % (
                case.employee_id.name or _("Employee"),
                case.date_from or "?",
                case.date_to or "?",
                case.request_key or "?",
            )

    @api.constrains("source_message_id", "request_key")
    def _check_stable_source_identity(self):
        for case in self:
            for value, label in (
                (case.source_message_id, _("source Message-ID")),
                (case.request_key, _("request key")),
            ):
                if (
                    not value
                    or value != value.strip()
                    or any(character in value for character in "\r\n\x00")
                ):
                    raise ValidationError(
                        _("The payroll case %(label)s must be stable and normalized.", label=label)
                    )

    @api.model_create_multi
    def create(self, values_list):
        if not _is_internal(self):
            for values in values_list:
                if _CASE_GENERATED_FIELDS.intersection(values):
                    raise UserError(
                        _("Payroll case result fields are generated by preparation.")
                    )
        cases = super().create(values_list)
        cases._assert_case_relations()
        return cases

    def write(self, values):
        internal = _is_internal(self)
        if _CASE_GENERATED_FIELDS.intersection(values) and not internal:
            raise UserError(
                _("Payroll case result fields are generated and cannot be edited.")
            )
        if _CASE_DRIVER_FIELDS.intersection(values) and any(
            case.attempt_ids or case.review_package_ids for case in self
        ):
            raise UserError(
                _(
                    "Create a new payroll case instead of changing an audited "
                    "employee, period, source, batch, structure or journal."
                )
            )
        result = super().write(values)
        if _CASE_DRIVER_FIELDS.intersection(values):
            self._assert_case_relations()
        return result

    def unlink(self):
        if any(case.attempt_ids or case.review_package_ids for case in self):
            raise UserError(_("An audited Luxembourg payroll case cannot be deleted."))
        return super().unlink()

    def message_post(self, **kwargs):
        if kwargs.get("attachments") or kwargs.get("attachment_ids"):
            raise UserError(
                _(
                    "Payroll source files enter through verified email and the "
                    "tenant archive; link the recorded authority projection "
                    "instead of attaching Odoo bytes."
                )
            )
        return super().message_post(**kwargs)

    @api.constrains(
        "company_id",
        "employee_id",
        "date_from",
        "date_to",
        "payslip_run_id",
        "structure_id",
        "journal_id",
        "payslip_id",
    )
    def _check_case_relations(self):
        self._assert_case_relations()

    def _assert_case_relations(self):
        for case in self:
            if case.company_id.country_id.code != "LU":
                raise ValidationError(
                    _("A Luxembourg payroll case requires a Luxembourg company.")
                )
            if case.employee_id.company_id != case.company_id:
                raise ValidationError(
                    _("The payroll case employee belongs to another company.")
                )
            if case.structure_id.company_id != case.company_id:
                raise ValidationError(
                    _("The payroll case salary structure belongs to another company.")
                )
            if (
                case.journal_id.company_id != case.company_id
                or case.journal_id.type != "general"
            ):
                raise ValidationError(
                    _("The payroll case journal must be a company general journal.")
                )
            run = case.payslip_run_id
            if run and run.company_id != case.company_id:
                raise ValidationError(
                    _("The payroll case batch belongs to another company.")
                )
            if run and (
                run.date_start != case.date_from
                or run.date_end != case.date_to
                or run.struct_id != case.structure_id
                or run.journal_id != case.journal_id
                or run.lu_source_message_id != case.source_message_id
            ):
                raise ValidationError(
                    _(
                        "The payroll case batch must retain the case period, "
                        "structure, journal and source Message-ID."
                    )
                )
            slip = case.payslip_id
            if slip and (
                slip.company_id != case.company_id
                or slip.employee_id != case.employee_id
                or slip.date_from != case.date_from
                or slip.date_to != case.date_to
                or slip.struct_id != case.structure_id
                or slip.lu_source_message_id != case.source_message_id
                or slip.journal_id != case.journal_id
                or (
                    case.payslip_run_id
                    and slip.payslip_run_id != case.payslip_run_id
                )
                or (
                    case.payslip_run_id
                    and slip.lu_request_key != case._expected_payslip_request_key()
                )
            ):
                raise ValidationError(
                    _("The prepared payslip does not match the payroll case.")
                )

    def _authority_document_snapshot(self, documents=None):
        self.ensure_one()
        documents = documents if documents is not None else self.authority_document_ids
        return [
            {
                "id": document.id,
                "authority": document.authority,
                "document_type": document.document_type,
                "accounting_domain": document.accounting_domain,
                "effective_from": document.effective_from,
                "effective_to": document.effective_to,
                "employee_ids": sorted(document.employee_ids.ids),
                "source_message_id": document.source_message_id,
                "archive_path": document.archive_path,
                "source_key": document.source_key,
                "source_sha256": document.source_sha256,
                "document_digest": document.document_digest,
                "supersedes_id": document.supersedes_id.id or None,
                "state": document.state,
            }
            for document in documents.sorted(key=lambda item: item.id)
        ]

    def _matching_authority_documents(self):
        self.ensure_one()
        candidates = self.env["eisledger.authority.document"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "=", "recorded"),
                (
                    "accounting_domain",
                    "in",
                    ("payroll_social", "payroll", "direct_tax", "employment"),
                ),
                ("source_message_id", "!=", False),
                ("archive_path", "!=", False),
                ("source_sha256", "!=", False),
            ]
        )
        return candidates.filtered(
            lambda document: (
                document.archive_path.startswith("archive/")
                and (
                    document.accounting_domain != "direct_tax"
                    or document.authority == "acd"
                )
                and (not document.employee_ids or self.employee_id in document.employee_ids)
                and (not document.effective_from or document.effective_from <= self.date_to)
                and (not document.effective_to or document.effective_to >= self.date_from)
                and document._is_active_recorded_for_period(
                    self.date_from, self.date_to
                )
            )
        )

    @api.model
    def _authority_document_type_matches(self, document, required_type):
        aliases = _AUTHORITY_DOCUMENT_TYPE_ALIASES.get(required_type)
        return bool(aliases and document.document_type in aliases)

    @api.model
    def _json_field_snapshot(self, raw_value):
        if not raw_value:
            return None
        raw_text = raw_value if isinstance(raw_value, str) else str(raw_value)
        digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        try:
            payload = json.loads(raw_text)
        except (TypeError, json.JSONDecodeError):
            return {"sha256": digest, "valid_json": False, "payload": None}
        return {
            "sha256": digest,
            "valid_json": True,
            "canonical": canonical_json(payload) == raw_text,
            "payload": payload,
        }

    def _declaration_export_snapshot(self, payslip):
        exports = self.env["eisledger.lu.payroll.export"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("payslip_ids", "in", payslip.id),
                ("state", "in", ("prepared", "reviewed", "superseded")),
            ],
            order="export_type, version, id",
        )
        return [
            {
                "id": export.id,
                "name": export.name,
                "type": export.export_type,
                "state": export.state,
                "version": export.version,
                "date_from": export.date_from,
                "date_to": export.date_to,
                "selected_payslip_ids": sorted(export.payslip_ids.ids),
                "included_payslip_count": export.included_payslip_count,
                "excluded_payslip_count": export.excluded_payslip_count,
                "exception_details": export.exception_details or None,
                "artifact": (
                    {
                        "attachment_id": export.attachment_id.id,
                        "name": export.attachment_id.name,
                        "mimetype": export.attachment_id.mimetype,
                        "sha256": export.sha256,
                        "file_size": export.attachment_id.file_size,
                    }
                    if export.attachment_id
                    else None
                ),
                "source": {
                    "format": export.source_format,
                    "version": export.source_version,
                    "url": export.source_url,
                },
                "registration_inputs": {
                    "ccss_employer_matricule": export.ccss_employer_matricule,
                    "seculine_id": export.seculine_id,
                    "acd_employer_identifier": export.authority_employer_identifier,
                },
                "prepared_at": export.prepared_at,
                "prepared_by_id": export.prepared_by_id.id or None,
                "supersedes_id": export.supersedes_id.id or None,
            }
            for export in exports
        ]

    def _batch_roster_snapshot(self):
        """Return the run's immutable, independently-derived roster scope."""

        self.ensure_one()
        run = self.payslip_run_id
        if not run:
            return None
        run._lu_expected_employees()
        try:
            payload = json.loads(run.lu_expected_roster_json or "")
        except (TypeError, json.JSONDecodeError) as error:
            raise UserError(_("The payroll batch roster snapshot is invalid.")) from error
        if canonical_json(payload) != run.lu_expected_roster_json:
            raise UserError(
                _("The payroll batch roster snapshot is not canonical JSON.")
            )
        return {
            "captured_at": run.lu_expected_roster_captured_at,
            "sha256": run.lu_expected_roster_sha256,
            "payload": payload,
        }

    def _payslip_snapshot(self, payslip=None):
        self.ensure_one()
        if payslip is None:
            payslip = self.payslip_id
        if not payslip:
            return None
        move = payslip.move_id
        move_lines = []
        debit = Decimal("0")
        credit = Decimal("0")
        if move:
            for line in move.line_ids.sorted(
                key=lambda item: (item.account_id.code or "", item.id)
            ):
                line_debit = Decimal(str(line.debit or 0))
                line_credit = Decimal(str(line.credit or 0))
                debit += line_debit
                credit += line_credit
                move_lines.append(
                    {
                        "id": line.id,
                        "name": line.name,
                        "account_id": line.account_id.id,
                        "account_code": line.account_id.code,
                        "partner_id": line.partner_id.id or None,
                        "debit": _money_string(line_debit),
                        "credit": _money_string(line_credit),
                        "balance": _money_string(line_debit - line_credit),
                    }
                )
        attachment = payslip.lu_payslip_pdf_attachment_id
        pdf = None
        if attachment:
            try:
                encoded = attachment.datas or b""
                if isinstance(encoded, str):
                    encoded = encoded.encode("ascii")
                pdf_bytes = base64.b64decode(encoded, validate=True)
                actual_pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
            except (ValueError, TypeError):
                actual_pdf_sha256 = None
            pdf = {
                "attachment_id": attachment.id,
                "name": attachment.name,
                "mimetype": attachment.mimetype,
                "file_size": attachment.file_size,
                "recorded_sha256": payslip.lu_payslip_pdf_sha256,
                "actual_sha256": actual_pdf_sha256,
                "digest_matches": bool(
                    actual_pdf_sha256
                    and actual_pdf_sha256 == payslip.lu_payslip_pdf_sha256
                ),
            }
        salary_lines = [
            {
                "id": line.id,
                "code": line.code,
                "name": line.name,
                "sequence": line.sequence,
                "category_code": line.category_id.code,
                "salary_rule_id": line.salary_rule_id.id or None,
                "quantity": str(line.quantity),
                "rate": str(line.rate),
                "amount": _money_string(line.amount),
                "total": _money_string(line.total),
            }
            for line in payslip.line_ids.sorted(
                key=lambda item: (item.sequence, item.code or "", item.id)
            )
        ]
        ccss_reconciliations = [
            reconciliation._audit_snapshot()
            for reconciliation in payslip.lu_ccss_reconciliation_record_ids.sorted(
                key=lambda item: (item.version, item.id)
            )
        ]
        return {
            "id": payslip.id,
            "number": payslip.number,
            "state": payslip.state,
            "credit_note": bool(payslip.credit_note),
            "request_key": payslip.lu_request_key,
            "source_message_id": payslip.lu_source_message_id,
            "input_digest": payslip.lu_input_digest,
            "output_digest": payslip.lu_output_digest,
            "calculation_trace": self._json_field_snapshot(
                payslip.lu_calculation_trace
            ),
            "statutory_input": self._json_field_snapshot(
                payslip.lu_statutory_payload
            ),
            "statutory_result": self._json_field_snapshot(
                payslip.lu_statutory_result
            ),
            "subject_snapshot": self._json_field_snapshot(payslip.lu_snapshot),
            "exception_payload": self._json_field_snapshot(
                payslip.lu_exception_payload
            ),
            "exception_state": payslip.lu_exception_state,
            "exception_details": payslip.lu_exception_details or None,
            "finalization_blockers": payslip.lu_finalization_blockers or None,
            "history_locked": bool(payslip.lu_history_locked),
            "salary_lines": salary_lines,
            "accounting": (
                {
                    "move_id": move.id,
                    "name": move.name,
                    "state": move.state,
                    "date": move.date,
                    "journal_id": move.journal_id.id,
                    "journal_code": move.journal_id.code,
                    "reference": move.ref,
                    "total_debit": _money_string(debit),
                    "total_credit": _money_string(credit),
                    "balanced": debit == credit,
                    "lines": move_lines,
                }
                if move
                else None
            ),
            "payslip_pdf": pdf,
            "declaration_artifacts": self._declaration_export_snapshot(payslip),
            "post_finalization_ccss_reconciliations": ccss_reconciliations,
        }

    @api.model
    def _issue_values(
        self,
        category,
        code,
        affected_output,
        required_fact_or_document,
        client_safe_request,
        technical_details=None,
        required_document_type=None,
        blocks_finalization=False,
    ):
        client_email_request = (
            client_safe_request if category == "client_document" else False
        )
        return {
            "category": category,
            "code": code,
            "affected_output": affected_output,
            "required_fact_or_document": required_fact_or_document,
            "required_document_type": required_document_type or False,
            # Only client_document issues are eligible for the next client
            # email.  Agent/reviewer instructions must never be routed there.
            "client_safe_request": client_email_request,
            "technical_details": technical_details or required_fact_or_document,
            "blocks_finalization": bool(blocks_finalization),
        }

    def _failure_issue(self, error, documents):
        self.ensure_one()
        detail = " ".join(str(error).split())[:4000] or "Payroll calculation failed."
        lowered = detail.lower()
        if "partial-period" in lowered or "starter or leaver" in lowered:
            return self._issue_values(
                "agent_action",
                "unsupported_partial_period",
                "payslip_calculation",
                "Implement and run the evidenced daily-withholding and partial-period calculation",
                _(
                    "Payroll preparation for this partial period is still in progress; "
                    "no additional document has been requested at this stage."
                ),
                detail,
                blocks_finalization=True,
            )
        if "concurrent employment" in lowered:
            return self._issue_values(
                "agent_action",
                "concurrent_employment_aggregation",
                "payslip_calculation",
                "Implement and run the aggregated employee-period and ceiling allocation",
                _(
                    "Payroll preparation for the overlapping employment records is "
                    "still in progress; no additional document has been requested yet."
                ),
                detail,
                blocks_finalization=True,
            )
        if "no payroll contract" in lowered or "a contract is required" in lowered:
            return self._issue_values(
                "client_document",
                "employment_contract_missing",
                "payslip_calculation",
                "Employment contract covering the payroll period",
                _(
                    "Please provide the employment contract or amendment covering "
                    "this payroll period."
                ),
                detail,
                required_document_type="employment_contract",
                blocks_finalization=True,
            )
        if "foreign social" in lowered or "a1" in lowered:
            has_applicable_legislation_evidence = any(
                self._authority_document_type_matches(document, "a1_decision")
                for document in documents
            )
            return self._issue_values(
                (
                    "agent_action"
                    if has_applicable_legislation_evidence
                    else "client_document"
                ),
                (
                    "foreign_social_calculation"
                    if has_applicable_legislation_evidence
                    else "applicable_legislation_document_missing"
                ),
                "social_contributions",
                (
                    "Calculate the evidenced foreign contributions and accounting treatment"
                    if has_applicable_legislation_evidence
                    else "A1 or other applicable-legislation authority document"
                ),
                (
                    _(
                        "The applicable-legislation document is present and payroll "
                        "preparation remains in progress."
                    )
                    if has_applicable_legislation_evidence
                    else _(
                        "Please provide the A1 or other official document confirming "
                        "which country's social-security rules apply."
                    )
                ),
                detail,
                required_document_type=(
                    None
                    if has_applicable_legislation_evidence
                    else "a1_decision"
                ),
                blocks_finalization=True,
            )
        if "evidence" in lowered and (
            "missing" in lowered or "require" in lowered or "record" in lowered
        ):
            return self._issue_values(
                "client_document",
                "payroll_evidence_missing",
                "payslip_calculation",
                detail,
                _("Please provide the missing supporting payroll document for this employee."),
                detail,
                required_document_type="payroll_supporting_document",
                blocks_finalization=True,
            )
        return self._issue_values(
            "agent_action",
            "calculation_follow_up",
            "payslip_calculation",
            "Resolve the recorded calculation or configuration error and retry",
            _(
                "Payroll preparation is still in progress; no additional document "
                "has been requested at this stage."
            ),
            detail,
            blocks_finalization=True,
        )

    def _structured_payslip_issues(self, payslip, documents):
        """Read the additive structured exception payload when available.

        The v1 payslip text fields remain supported.  Newer adapters may expose
        ``lu_exception_payload`` without requiring this case layer to rewrite a
        historical payslip or depend on the newer schema at installation time.
        """

        if "lu_exception_payload" not in payslip._fields:
            return None
        raw_payload = payslip.lu_exception_payload
        if not raw_payload:
            return None
        try:
            payload = json.loads(raw_payload) if isinstance(raw_payload, str) else raw_payload
        except (TypeError, json.JSONDecodeError):
            return [
                self._issue_values(
                    "agent_action",
                    "invalid_structured_exception_payload",
                    "payslip_audit",
                    "Repair or regenerate the malformed structured payroll exception payload",
                    False,
                    "The stored structured exception payload is not valid JSON.",
                    blocks_finalization=True,
                )
            ]
        if not isinstance(payload, dict):
            return [
                self._issue_values(
                    "agent_action",
                    "invalid_structured_exception_payload",
                    "payslip_audit",
                    "Repair or regenerate the malformed structured payroll exception payload",
                    False,
                    "The stored structured exception payload is not an object.",
                    blocks_finalization=True,
                )
            ]

        issues = []
        top_level_issues = payload.get("issues")
        if isinstance(top_level_issues, list):
            category_sources = (("issues", "agent_action", top_level_issues),)
        else:
            category_sources = tuple(
                (key, default_category, payload.get(key, []))
                for key, default_category in (
                    ("client", "client_document"),
                    ("client_input", "client_document"),
                    ("review", "professional_review"),
                    ("professional_review", "professional_review"),
                    ("agent_action", "agent_action"),
                    ("blockers", "agent_action"),
                    ("finalization_blockers", "agent_action"),
                )
            )
        sequence = 0
        for key, default_category, entries in category_sources:
            if isinstance(entries, (str, dict)):
                entries = [entries]
            if not isinstance(entries, list):
                continue
            for entry in entries:
                sequence += 1
                if isinstance(entry, dict):
                    detail = str(
                        entry.get("required_fact_or_document")
                        or entry.get("message")
                        or entry.get("detail")
                        or key
                    )
                    category = entry.get("category", default_category)
                    code = entry.get("code") or "%s_%s" % (key, sequence)
                    affected = entry.get("affected_output") or "payslip_finalization"
                    safe = entry.get("client_safe_request")
                    required_document_type = entry.get("required_document_type")
                    blocks_finalization = bool(entry.get("blocks_finalization"))
                else:
                    detail = str(entry)
                    category = default_category
                    code = "%s_%s" % (key, sequence)
                    affected = "payslip_finalization"
                    safe = None
                    required_document_type = None
                    blocks_finalization = key in {
                        "blockers",
                        "finalization_blockers",
                    }
                if category not in {
                    "agent_action",
                    "client_document",
                    "professional_review",
                }:
                    category = default_category
                code = (
                    re.sub(r"[^a-z0-9_.-]+", "_", str(code).lower()).strip("_")
                    or "payroll_issue_%s" % sequence
                )
                matched_document = (
                    documents.filtered(
                        lambda document: self._authority_document_type_matches(
                            document, required_document_type
                        )
                    )
                    if required_document_type
                    else self.env["eisledger.authority.document"]
                )
                if (
                    category == "agent_action"
                    and required_document_type
                    and not matched_document
                ):
                    category = "client_document"
                    safe = _(
                        "Please provide the missing authority document needed "
                        "to continue this employee's payroll preparation."
                    )
                if category == "client_document" and matched_document:
                    category = "agent_action"
                    suffix = ".apply_recorded_evidence"
                    code = "%s%s" % (code[: 128 - len(suffix)], suffix)
                    safe = _(
                        "The requested authority document is already on file and "
                        "payroll preparation remains in progress."
                    )
                safe = safe or {
                    "agent_action": _(
                        "Payroll preparation is still in progress; no additional "
                        "document has been requested at this stage."
                    ),
                    "client_document": _(
                        "Please provide the missing payroll document or fact for this employee."
                    ),
                    "professional_review": _(
                        "The calculation and supporting documents are ready for final review."
                    ),
                }[category]
                issues.append(
                    self._issue_values(
                        category,
                        code[:128],
                        str(affected),
                        detail,
                        str(safe),
                        str(entry.get("technical_details") or detail)
                        if isinstance(entry, dict)
                        else detail,
                        required_document_type=required_document_type,
                        blocks_finalization=blocks_finalization,
                    )
                )
        if not issues and payslip.lu_exception_state != "none":
            return [
                self._issue_values(
                    "agent_action",
                    "empty_structured_exception_payload",
                    "payslip_audit",
                    "Regenerate the structured issues for the non-clean payslip",
                    False,
                    "The payslip reports an exception state but contains no usable structured issues.",
                    blocks_finalization=True,
                )
            ]
        return issues

    def _post_finalization_ccss_issues(self, payslip, documents, issues):
        """Overlay later CCSS evidence without rewriting the locked payslip."""

        if (
            payslip.lu_ccss_reconciliation_status
            != "prepared_pending_statement"
        ):
            return issues
        reconciliation = payslip._lu_current_ccss_reconciliation()
        if not reconciliation:
            return issues

        issues = [
            issue
            for issue in issues
            if issue.get("code")
            != "ccss_cumulative_catchup_statement_pending"
        ]
        document = reconciliation.authority_document_id
        is_current_statement = bool(
            payslip._lu_authority_document_covers_period(document)
            and self._authority_document_type_matches(
                document, "ccss_calculation_statement"
            )
        )
        if is_current_statement:
            issues.append(
                self._issue_values(
                    "professional_review",
                    "ccss_cumulative_catchup_reconciled_post_finalization",
                    "social_contributions",
                    (
                        "Review the append-only reconciliation of the finalized "
                        "cumulative calculation to the later CCSS statement"
                    ),
                    False,
                    canonical_json(
                        {
                            "reconciliation_id": reconciliation.id,
                            "reconciliation_version": reconciliation.version,
                            "reconciliation_sha256": reconciliation.payload_sha256,
                            "authority_document_id": document.id,
                            "authority_document_digest": document.document_digest,
                        }
                    ),
                )
            )
            return issues

        available_statement = documents.filtered(
            lambda candidate: self._authority_document_type_matches(
                candidate, "ccss_calculation_statement"
            )
        )
        if available_statement:
            issues.append(
                self._issue_values(
                    "agent_action",
                    "ccss_post_finalization_reconciliation_update_required",
                    "social_contributions",
                    (
                        "Append a new reconciliation version using the latest "
                        "recorded CCSS statement"
                    ),
                    False,
                    canonical_json(
                        {
                            "stale_reconciliation_id": reconciliation.id,
                            "stale_authority_document_id": document.id,
                            "available_authority_document_ids": available_statement.ids,
                        }
                    ),
                )
            )
        else:
            issues.append(
                self._issue_values(
                    "client_document",
                    "ccss_post_finalization_statement_correction_required",
                    "social_contributions",
                    "Latest CCSS calculation statement covering the payroll period",
                    _(
                        "Please send the corrected CCSS calculation statement for "
                        "this payroll period if it is not already in the "
                        "correspondence archive."
                    ),
                    canonical_json(
                        {
                            "stale_reconciliation_id": reconciliation.id,
                            "stale_authority_document_id": document.id,
                        }
                    ),
                    required_document_type="ccss_calculation_statement",
                )
            )
        return issues

    def _payslip_issues(self, payslip, documents):
        self.ensure_one()
        structured = self._structured_payslip_issues(payslip, documents)
        if structured is not None:
            return self._post_finalization_ccss_issues(
                payslip, documents, structured
            )
        category = {
            "needs_client_input": "client_document",
            "needs_agent_action": "agent_action",
            "needs_review": "professional_review",
        }.get(payslip.lu_exception_state)
        if not category:
            return self._post_finalization_ccss_issues(
                payslip, documents, []
            )
        details = []
        blocker_details = {
            " ".join(line.split())
            for line in (payslip.lu_finalization_blockers or "").splitlines()
            if line.strip()
        }
        for block in (payslip.lu_exception_details, payslip.lu_finalization_blockers):
            for line in (block or "").splitlines():
                line = " ".join(line.split())
                if line and line not in details:
                    details.append(line)
        if not details:
            details = [_('Calculated payroll requires review.')]
        result = []
        for index, detail in enumerate(details, start=1):
            issue_category = (
                "agent_action" if detail in blocker_details else category
            )
            safe_request = (
                _("Please provide the missing payroll document or fact for this employee.")
                if issue_category == "client_document"
                else False
            )
            result.append(self._issue_values(
                issue_category,
                "%s_%s" % (payslip.lu_exception_state, index),
                "payslip_finalization",
                detail,
                safe_request,
                detail,
                blocks_finalization=detail in blocker_details,
            ))
        return self._post_finalization_ccss_issues(
            payslip, documents, result
        )

    def _validate_linked_run(self):
        self.ensure_one()
        run = self.payslip_run_id
        if not run:
            raise UserError(
                _(
                    "Attach a payroll batch before calculation so the existing "
                    "idempotent Luxembourg batch workflow can be used."
                )
            )
        mismatches = []
        if run.company_id != self.company_id:
            mismatches.append(_("company"))
        if run.date_start != self.date_from or run.date_end != self.date_to:
            mismatches.append(_("period"))
        if run.struct_id != self.structure_id:
            mismatches.append(_("salary structure"))
        if run.journal_id != self.journal_id:
            mismatches.append(_("journal"))
        if run.lu_source_message_id != self.source_message_id:
            mismatches.append(_("source Message-ID"))
        if mismatches:
            raise UserError(
                _("The linked payroll batch differs from the case: %s")
                % ", ".join(mismatches)
            )
        return run

    def _expected_payslip_request_key(self):
        self.ensure_one()
        run = self._validate_linked_run()
        wizard = self.env["hr.payslip.employees"]
        return wizard._lu_batch_request_key(run, self.employee_id)

    def _assert_prepared_payslip(self, payslip):
        self.ensure_one()
        if (
            payslip.company_id != self.company_id
            or payslip.employee_id != self.employee_id
            or payslip.date_from != self.date_from
            or payslip.date_to != self.date_to
            or payslip.struct_id != self.structure_id
            or payslip.lu_source_message_id != self.source_message_id
            or payslip.journal_id != self.journal_id
            or (
                self.payslip_run_id
                and payslip.payslip_run_id != self.payslip_run_id
            )
            or (
                self.payslip_run_id
                and payslip.lu_request_key != self._expected_payslip_request_key()
            )
        ):
            raise UserError(
                _(
                    "The prepared payslip company, employee, period, source, "
                    "batch, structure or journal differs from the payroll case."
                )
            )
        return payslip

    def _prepare_current_payslip(self):
        self.ensure_one()
        if self.payslip_id:
            payslip = self.payslip_id
            self._assert_prepared_payslip(payslip)
            if payslip.state in {"draft", "verify"}:
                payslip.compute_sheet()
                return payslip, "resumed"
            if payslip.state == "done" and payslip.lu_history_locked:
                return payslip, "reused"
            if payslip.state == "cancel":
                raise UserError(
                    _(
                        "A cancelled payroll cannot be reused; create a new "
                        "employee-period case with a new source instruction."
                    )
                )
            raise UserError(
                _(
                    "Only a mutable draft/verify payslip or a finalized immutable "
                    "payslip can be used by a payroll case."
                )
            )
        run = self._validate_linked_run()
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [Command.set(self.employee_id.ids)]}
        )
        payslip, outcome = wizard._lu_prepare_employee(run, self.employee_id)
        self._assert_prepared_payslip(payslip)
        if payslip.state in {"draft", "verify"}:
            payslip.compute_sheet()
            return payslip, "resumed"
        if payslip.state == "done" and payslip.lu_history_locked:
            return payslip, outcome
        if payslip.state == "cancel":
            raise UserError(
                _(
                    "A cancelled payroll cannot be reused; create a new "
                    "employee-period case with a new source instruction."
                )
            )
        raise UserError(
            _(
                "Only a mutable draft/verify payslip or a finalized immutable "
                "payslip can be used by a payroll case."
            )
        )

    def _attempt_payload(self, outcome, payslip, documents, issue_values):
        self.ensure_one()
        return {
            "schema_version": 1,
            "kind": "eisledger_lu_payroll_case_attempt",
            "case": {
                "id": self.id,
                "company_id": self.company_id.id,
                "company_name": self.company_id.name,
                "employee_id": self.employee_id.id,
                "employee_name": self.employee_id.name,
                "employee_ccss_matricule": self.employee_id.lu_ccss_matricule,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "source_message_id": self.source_message_id,
                "request_key": self.request_key,
                "run_id": self.payslip_run_id.id or None,
                "structure_id": self.structure_id.id,
                "structure_code": self.structure_id.code,
                "journal_id": self.journal_id.id or None,
                "journal_code": self.journal_id.code or None,
            },
            "attempted_at": fields.Datetime.now(),
            "attempted_by_id": self.env.user.id,
            "outcome": outcome,
            "batch_roster": self._batch_roster_snapshot(),
            "payslip": self._payslip_snapshot(payslip),
            "authority_documents": self._authority_document_snapshot(documents),
            "issues": issue_values,
        }

    def _assert_finalized_payslip_artifacts(self, payslip):
        """Require the complete internal result before expert handoff."""

        self.ensure_one()
        self._assert_prepared_payslip(payslip)
        if payslip.state != "done" or not payslip.lu_history_locked:
            raise UserError(
                _("The payroll payslip is not finalized and history-locked.")
            )
        snapshot = self._payslip_snapshot(payslip)
        for key in (
            "calculation_trace",
            "statutory_input",
            "statutory_result",
            "subject_snapshot",
            "exception_payload",
        ):
            item = snapshot.get(key)
            if not item or not item.get("valid_json") or not item.get("canonical"):
                raise UserError(
                    _(
                        "The finalized payslip has a missing or non-canonical "
                        "%(artifact)s artifact.",
                        artifact=key.replace("_", " "),
                    )
                )
        accounting = snapshot.get("accounting")
        if not accounting or accounting.get("state") != "posted":
            raise UserError(_("The payroll accounting entry is not posted."))
        if not accounting.get("balanced"):
            raise UserError(_("The payroll accounting entry is not balanced."))
        pdf = snapshot.get("payslip_pdf")
        if not pdf or pdf.get("mimetype") != "application/pdf":
            raise UserError(_("The immutable payslip PDF is missing."))
        if not pdf.get("digest_matches"):
            raise UserError(_("The immutable payslip PDF digest does not match its bytes."))
        return snapshot

    def _finalization_failure_issue(self, error):
        detail = " ".join(str(error).split())[:4000] or "Payroll finalization failed."
        return self._issue_values(
            "agent_action",
            "payslip_finalization_failed",
            "payslip_accounting_and_pdf",
            "Resolve the finalization, accounting or immutable-PDF failure and retry",
            False,
            detail,
            blocks_finalization=True,
        )

    def _matching_prepared_export(self, export_type, date_from, date_to, payslips):
        self.ensure_one()
        candidates = self.env["eisledger.lu.payroll.export"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("export_type", "=", export_type),
                ("date_from", "=", date_from),
                ("date_to", "=", date_to),
                ("state", "in", ("prepared", "reviewed")),
            ],
            order="version desc, id desc",
        )
        expected_ids = set(payslips.ids)
        return candidates.filtered(
            lambda export: set(export.payslip_ids.ids) == expected_ids
            and export.attachment_id
            and export.sha256
            and export.included_payslip_count == len(expected_ids)
            and export.excluded_payslip_count == 0
        )[:1]

    def _prepare_export_artifact(
        self,
        export_type,
        date_from,
        date_to,
        payslips,
        *,
        authority_identifier=None,
    ):
        self.ensure_one()
        existing = self._matching_prepared_export(
            export_type, date_from, date_to, payslips
        )
        if existing:
            return existing, None
        export_model = self.env["eisledger.lu.payroll.export"]
        predecessor = export_model.search(
            [
                ("company_id", "=", self.company_id.id),
                ("export_type", "=", export_type),
                ("date_from", "=", date_from),
                ("date_to", "=", date_to),
                ("state", "in", ("prepared", "reviewed")),
                ("superseded_by_id", "=", False),
            ],
            order="version desc, id desc",
            limit=1,
        )
        values = {
            "company_id": self.company_id.id,
            "export_type": export_type,
            "date_from": date_from,
            "date_to": date_to,
            "payslip_ids": [Command.set(payslips.ids)],
            "ccss_employer_matricule": self.company_id.lu_ccss_employer_matricule,
            "seculine_id": self.company_id.lu_seculine_id,
            "authority_employer_identifier": authority_identifier or False,
        }
        if predecessor:
            export = export_model.search(
                [
                    ("supersedes_id", "=", predecessor.id),
                    ("state", "=", "draft"),
                ],
                order="version desc, id desc",
                limit=1,
            )
            if not export:
                action = predecessor.action_new_version()
                export = export_model.browse(action["res_id"])
            export.write(values)
        else:
            export = export_model.create(values)
        try:
            export.action_prepare()
        except (UserError, ValidationError) as error:
            return export, " ".join(str(error).split())[:4000]
        if (
            export.state != "prepared"
            or not export.attachment_id
            or not export.sha256
            or export.included_payslip_count != len(payslips)
            or export.excluded_payslip_count
        ):
            detail = export.exception_details or _(
                "The declaration artifact did not include every finalized payslip."
            )
            return export, " ".join(str(detail).split())[:4000]
        return export, None

    def _declaration_preparation_issues(self, payslip):
        """Prepare batch workpapers when their objective inputs are available."""

        self.ensure_one()
        run = self.payslip_run_id
        run_cases = self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("payslip_run_id", "=", run.id),
            ]
        )
        expected_employee_ids = set(run._lu_expected_employees().ids)
        # Explicit employee cases also form part of the retained instruction
        # even where the employee's missing contract is the very exception to
        # resolve.  The active-contract roster itself is captured independently
        # when the batch is created, so a selected subset cannot shrink it.
        expected_employee_ids.update(run_cases.employee_id.ids)
        case_counts = {}
        for run_case in run_cases:
            case_counts[run_case.employee_id.id] = (
                case_counts.get(run_case.employee_id.id, 0) + 1
            )
        statutory_slips = run.slip_ids.filtered(
            lambda slip: slip._uses_lu_statutory_engine()
        )
        slip_counts = {}
        for run_slip in statutory_slips:
            slip_counts[run_slip.employee_id.id] = (
                slip_counts.get(run_slip.employee_id.id, 0) + 1
            )
        missing_case_ids = sorted(
            expected_employee_ids.difference(case_counts)
        )
        duplicate_case_ids = sorted(
            employee_id
            for employee_id, count in case_counts.items()
            if count != 1
        )
        missing_slip_ids = sorted(
            expected_employee_ids.difference(slip_counts)
        )
        duplicate_slip_ids = sorted(
            employee_id
            for employee_id, count in slip_counts.items()
            if count != 1
        )
        unexpected_slip_ids = sorted(
            set(slip_counts).difference(expected_employee_ids)
        )
        if (
            missing_case_ids
            or duplicate_case_ids
            or duplicate_slip_ids
            or unexpected_slip_ids
        ):
            details = {
                "expected_employee_ids": sorted(expected_employee_ids),
                "missing_case_employee_ids": missing_case_ids,
                "duplicate_case_employee_ids": duplicate_case_ids,
                "missing_payslip_employee_ids": missing_slip_ids,
                "duplicate_payslip_employee_ids": duplicate_slip_ids,
                "unexpected_payslip_employee_ids": unexpected_slip_ids,
                "roster_sha256": run.lu_expected_roster_sha256,
            }
            return [
                self._issue_values(
                    "agent_action",
                    "payroll_batch_roster_incomplete",
                    "payroll_batch_and_declarations",
                    "Create and complete exactly one employee case and statutory payslip for every employee in the captured company roster",
                    False,
                    canonical_json(details),
                    blocks_finalization=False,
                )
            ]
        unfinished_cases = run_cases.filtered(
            lambda case: case != self
            and (
                not case.payslip_id
                or case.payslip_id.state != "done"
                or not case.payslip_id.lu_history_locked
            )
        )
        unfinished_slips = statutory_slips.filtered(
            lambda slip: slip.state != "done" or not slip.lu_history_locked
        )
        if missing_slip_ids or unfinished_cases or unfinished_slips:
            incomplete_employee_ids = set(missing_slip_ids)
            incomplete_employee_ids.update(unfinished_cases.employee_id.ids)
            incomplete_employee_ids.update(unfinished_slips.employee_id.ids)
            waiting_only_for_client = True
            for employee_id in incomplete_employee_ids:
                employee_cases = run_cases.filtered(
                    lambda case: case.employee_id.id == employee_id
                )
                latest = employee_cases.latest_attempt_id
                categories = set(latest.issue_ids.mapped("category")) if latest else set()
                if len(employee_cases) != 1 or not categories or (
                    "agent_action" in categories
                    or "client_document" not in categories
                ):
                    waiting_only_for_client = False
                    break
            if waiting_only_for_client:
                return [
                    self._issue_values(
                        "professional_review",
                        "payroll_batch_declarations_deferred_for_client_input",
                        "payroll_declarations",
                        "Review this finalized employee payslip separately; aggregate declarations remain gated by another employee's requested client document",
                        False,
                        canonical_json(
                            {
                                "incomplete_employee_ids": sorted(
                                    incomplete_employee_ids
                                ),
                                "roster_sha256": run.lu_expected_roster_sha256,
                            }
                        ),
                    )
                ]
            return [
                self._issue_values(
                    "agent_action",
                    "payroll_batch_completion_required",
                    "payroll_declarations",
                    "Complete every employee case in the payroll batch before building aggregate declarations",
                    False,
                    _(
                        "The linked payroll batch still contains or expects an "
                        "employee case without finalized immutable payroll."
                    ),
                )
            ]

        payslips = statutory_slips.filtered(
            lambda slip: slip.state == "done"
            and slip.lu_history_locked
            and slip._uses_lu_statutory_engine()
        )
        if not payslips or payslip not in payslips:
            return [
                self._issue_values(
                    "agent_action",
                    "declaration_scope_incomplete",
                    "payroll_declarations",
                    "Resolve the finalized payslip membership of the payroll batch",
                    False,
                    "The case payslip is absent from the finalized statutory batch scope.",
                )
            ]

        issues = []
        current_month_start = fields.Date.context_today(self).replace(day=1)
        if self.date_to >= current_month_start:
            _export, error = self._prepare_export_artifact(
                "DECSAL_REVIEW", self.date_from, self.date_to, payslips
            )
            if error:
                issues.append(
                    self._issue_values(
                        "agent_action",
                        "decsal_review_artifact_preparation_failed",
                        "decsal_review",
                        "Resolve the retained DECSAL review-preview exceptions and regenerate it",
                        False,
                        error,
                    )
                )
            else:
                issues.append(
                    self._issue_values(
                        "professional_review",
                        "decsal_not_yet_eligible",
                        "decsal",
                        "Review the complete DECSAL preview; generate the strict submission-eligible version after the reference month closes",
                        False,
                        _(
                            "A complete immutable DECSAL review preview is attached. "
                            "CCSS does not yet accept this reference month; it is "
                            "explicitly not a submission-eligible file."
                        ),
                    )
                )
        else:
            _export, error = self._prepare_export_artifact(
                "DECSAL", self.date_from, self.date_to, payslips
            )
            if error:
                issues.append(
                    self._issue_values(
                        "agent_action",
                        "decsal_artifact_preparation_failed",
                        "decsal",
                        "Resolve the retained DECSAL preparation exceptions and regenerate the batch artifact",
                        False,
                        error,
                    )
                )

        authority_identifier = self.company_id.lu_acd_employer_identifier
        if not authority_identifier:
            issues.append(
                self._issue_values(
                    "client_document",
                    "acd_employer_identifier_missing",
                    "rts_and_ecsp",
                    "ACD employer/debtor identifier from retained authority correspondence",
                    _(
                        "Please provide the ACD notice showing the company's "
                        "employer or debtor identifier."
                    ),
                    required_document_type="acd_employer_registration",
                )
            )
            return issues

        _export, error = self._prepare_export_artifact(
            "RTS_REVIEW",
            self.date_from,
            self.date_to,
            payslips,
            authority_identifier=authority_identifier,
        )
        if error:
            issues.append(
                self._issue_values(
                    "agent_action",
                    "rts_review_artifact_preparation_failed",
                    "rts_review",
                    "Resolve the retained RTS workpaper exceptions and regenerate it",
                    False,
                    error,
                )
            )

        if self.date_to.month == 12:
            year_start = date(self.date_to.year, 1, 1)
            year_end = date(self.date_to.year, 12, 31)
            annual_payslips = self.env["hr.payslip"].search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("date_from", ">=", year_start),
                    ("date_to", "<=", year_end),
                    ("state", "=", "done"),
                    ("lu_history_locked", "=", True),
                ]
            ).filtered(lambda slip: slip._uses_lu_statutory_engine())
            _export, error = self._prepare_export_artifact(
                "ECSP_PREPARATION",
                year_start,
                year_end,
                annual_payslips,
                authority_identifier=authority_identifier,
            )
            if error:
                issues.append(
                    self._issue_values(
                        "agent_action",
                        "ecsp_control_workpaper_preparation_failed",
                        "ecsp_control_workpaper",
                        "Resolve the retained annual control-workpaper exceptions and regenerate it",
                        False,
                        error,
                    )
                )
        return issues

    def _create_attempt(self, outcome, payslip, documents, issue_values):
        self.ensure_one()
        attempt_number = len(self.attempt_ids) + 1
        payload = self._attempt_payload(outcome, payslip, documents, issue_values)
        payload["attempt_number"] = attempt_number
        payload_json, payload_sha256 = _canonical_payload(payload)
        attempt = self.env["eisledger.lu.payroll.case.attempt"].with_context(
            lu_payroll_case_internal=_LU_PAYROLL_CASE_INTERNAL
        ).create(
            {
                "case_id": self.id,
                "attempt_number": attempt_number,
                "company_id": self.company_id.id,
                "employee_id": self.employee_id.id,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "run_id": self.payslip_run_id.id or False,
                "structure_id": self.structure_id.id,
                "journal_id": self.journal_id.id or False,
                "payslip_id": payslip.id if payslip else False,
                "attempted_at": payload["attempted_at"],
                "attempted_by_id": self.env.user.id,
                "outcome": outcome,
                "payload_json": payload_json,
                "payload_sha256": payload_sha256,
                "authority_document_ids": [Command.set(documents.ids)],
                "issue_ids": [
                    Command.create(
                        {
                            "company_id": self.company_id.id,
                            "employee_id": self.employee_id.id,
                            **values,
                        }
                    )
                    for values in issue_values
                ],
            }
        )
        has_client = any(
            values["category"] == "client_document" for values in issue_values
        )
        has_agent = any(
            values["category"] == "agent_action" for values in issue_values
        )
        has_expert = any(
            values["category"] == "professional_review" for values in issue_values
        )
        finalized = bool(
            payslip and payslip.state == "done" and payslip.lu_history_locked
        )
        if finalized and not issue_values:
            preparation_state = "prepared"
        elif payslip:
            preparation_state = "partial"
        else:
            preparation_state = "failed"
        if has_client or has_agent or not finalized:
            readiness = "not_ready"
        elif has_expert:
            readiness = "ready_with_exceptions"
        else:
            readiness = "ready"
        self.with_context(
            lu_payroll_case_internal=_LU_PAYROLL_CASE_INTERNAL
        ).write(
            {
                "authority_document_ids": [Command.set(documents.ids)],
                "payslip_id": payslip.id if payslip else False,
                "preparation_state": preparation_state,
                "client_input_state": "needed" if has_client else "not_needed",
                "expert_review_readiness": readiness,
                "latest_attempt_id": attempt.id,
                "latest_review_package_id": False,
            }
        )
        return attempt

    def _prepare_maximally_one(self):
        self.ensure_one()
        documents = self._matching_authority_documents()
        payslip = self.env["hr.payslip"]
        outcome = "failed"
        issue_values = []
        try:
            with self.env.cr.savepoint():
                payslip, outcome = self._prepare_current_payslip()
        except Exception as error:  # isolate one employee/case, including addon failures
            if not isinstance(error, (UserError, ValidationError)):
                _logger.exception(
                    "Unexpected Luxembourg payroll case calculation failure for case %s",
                    self.id,
                )
            issue_values = [self._failure_issue(error, documents)]
            payslip = self.env["hr.payslip"]
            outcome = "failed"
        else:
            issue_values = self._payslip_issues(payslip, documents)
            unfinished = any(
                issue["category"] in {"client_document", "agent_action"}
                for issue in issue_values
            )
            if not unfinished:
                try:
                    with self.env.cr.savepoint():
                        was_finalized = (
                            payslip.state == "done" and payslip.lu_history_locked
                        )
                        if payslip.state != "done":
                            payslip.action_payslip_done()
                        self._assert_finalized_payslip_artifacts(payslip)
                        if not was_finalized:
                            outcome = "finalized"
                except Exception as error:
                    if not isinstance(error, (UserError, ValidationError)):
                        _logger.exception(
                            "Unexpected Luxembourg payroll case finalization failure for case %s",
                            self.id,
                        )
                    issue_values.append(self._finalization_failure_issue(error))
                else:
                    issue_values.extend(
                        self._declaration_preparation_issues(payslip)
                    )
        attempt = self._create_attempt(
            outcome, payslip, documents, issue_values
        )
        return {
            "case_id": self.id,
            "request_key": self.request_key,
            "attempt_id": attempt.id,
            "attempt_digest": attempt.payload_sha256,
            "outcome": outcome,
            "payslip_id": payslip.id or None,
            "preparation_state": self.preparation_state,
            "client_input_state": self.client_input_state,
            "expert_review_readiness": self.expert_review_readiness,
            "issues": attempt._issue_payloads(),
        }

    def prepare_maximally(self):
        """Prepare every case independently and retain every attempt.

        There is deliberately no knowledge-version or human-approval gate.
        Missing inputs and unsupported treatments become structured issues and
        do not roll back another case in the same recordset.
        """

        results_by_case = {}
        for case in self.sorted(key=lambda item: item.id):
            try:
                with self.env.cr.savepoint():
                    results_by_case[case.id] = case._prepare_maximally_one()
            except Exception as error:  # an audit-write failure must not hide other cases
                _logger.exception(
                    "Could not retain Luxembourg payroll preparation case %s", case.id
                )
                results_by_case[case.id] = (
                    {
                        "case_id": case.id,
                        "request_key": case.request_key,
                        "outcome": "audit_failure",
                        "error": " ".join(str(error).split())[:1000],
                    }
                )
        # A shared batch is necessarily prepared employee by employee.  Retry
        # only the cases that were waiting for another selected case, after the
        # first pass has completed the whole recordset.  This produces a second
        # immutable attempt rather than rewriting the first observation.
        retry_cases = self.filtered(
            lambda case: case.latest_attempt_id
            and bool(
                {
                    "payroll_batch_completion_required",
                    "payroll_batch_roster_incomplete",
                }.intersection(case.latest_attempt_id.issue_ids.mapped("code"))
            )
        )
        for case in retry_cases.sorted("id"):
            try:
                with self.env.cr.savepoint():
                    results_by_case[case.id] = case._prepare_maximally_one()
            except Exception as error:
                _logger.exception(
                    "Could not retain the completed-batch retry for payroll case %s",
                    case.id,
                )
                results_by_case[case.id] = {
                    "case_id": case.id,
                    "request_key": case.request_key,
                    "outcome": "audit_failure",
                    "error": " ".join(str(error).split())[:1000],
                }
        return {
            "schema_version": 1,
            "cases": [results_by_case[case.id] for case in self.sorted("id")],
        }

    def _inspection_payload(self):
        self.ensure_one()
        latest = self.latest_attempt_id
        return {
            "id": self.id,
            "name": self.name,
            "request_key": self.request_key,
            "source_message_id": self.source_message_id,
            "company_id": self.company_id.id,
            "employee_id": self.employee_id.id,
            "period": {"from": self.date_from, "to": self.date_to},
            "run_id": self.payslip_run_id.id or None,
            "structure_id": self.structure_id.id,
            "journal_id": self.journal_id.id or None,
            "payslip": self._payslip_snapshot(),
            "preparation_state": self.preparation_state,
            "client_input_state": self.client_input_state,
            "expert_review_readiness": self.expert_review_readiness,
            "authority_documents": self._authority_document_snapshot(),
            "latest_attempt": (
                {
                    "id": latest.id,
                    "attempt_number": latest.attempt_number,
                    "outcome": latest.outcome,
                    "payload_sha256": latest.payload_sha256,
                    "issues": latest._issue_payloads(),
                }
                if latest
                else None
            ),
            "latest_review_package": (
                {
                    "id": self.latest_review_package_id.id,
                    "version": self.latest_review_package_id.version,
                    "state": self.latest_review_package_id.state,
                    "payload_sha256": self.latest_review_package_id.payload_sha256,
                }
                if self.latest_review_package_id
                else None
            ),
        }

    def inspect(self):
        """Return an RPC-safe, structured view of current preparation state."""

        return {
            "schema_version": 1,
            "cases": [case._inspection_payload() for case in self.sorted("id")],
        }

    def _review_package_payload(self, attempt, version):
        self.ensure_one()
        attempt_payload = json.loads(attempt.payload_json)
        return {
            "schema_version": 1,
            "kind": "eisledger_lu_payroll_expert_review_package",
            "review_status": "ready_for_expert_review_not_reviewed_or_submitted",
            "version": version,
            "prepared_at": fields.Datetime.now(),
            "prepared_by_id": self.env.user.id,
            "case": {
                "id": self.id,
                "company_id": self.company_id.id,
                "employee_id": self.employee_id.id,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "source_message_id": self.source_message_id,
                "request_key": self.request_key,
                "preparation_state": self.preparation_state,
                "client_input_state": self.client_input_state,
                "expert_review_readiness": self.expert_review_readiness,
            },
            "attempt": {
                "id": attempt.id,
                "attempt_number": attempt.attempt_number,
                "outcome": attempt.outcome,
                "payload_sha256": attempt.payload_sha256,
            },
            # Consume the immutable attempt snapshots, never a mutable draft
            # payslip or a later authority projection with the same record ID.
            "payslip": attempt_payload.get("payslip"),
            "authority_documents": attempt_payload.get(
                "authority_documents", []
            ),
            "issues": attempt_payload.get("issues", []),
        }

    def _build_review_package_one(self):
        self.ensure_one()
        attempt = self.latest_attempt_id
        if not attempt:
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": "not_available",
                "reason": "Prepare the payroll case before building its review package.",
            }
        blocking_issues = attempt.issue_ids.filtered(
            lambda issue: (
                issue.category in {"agent_action", "client_document"}
                or issue.blocks_finalization
            )
        )
        if blocking_issues:
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": "not_ready",
                "reason": (
                    "Complete remaining agent actions and obtain required client "
                    "documents before expert review."
                ),
                "issues": attempt._issue_payloads(),
            }
        payslip = attempt.payslip_id
        if not payslip:
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": "not_ready",
                "reason": "A finalized payroll payslip is not available.",
            }
        try:
            current_snapshot = self._assert_finalized_payslip_artifacts(payslip)
        except (UserError, ValidationError) as error:
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": "not_ready",
                "reason": " ".join(str(error).split())[:1000],
            }
        attempt_payload = json.loads(attempt.payload_json)
        if canonical_json(attempt_payload.get("batch_roster")) != canonical_json(
            self._batch_roster_snapshot()
        ):
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": "not_ready",
                "reason": (
                    "The payroll batch roster differs from the retained attempt; "
                    "rerun maximal preparation before expert handoff."
                ),
            }
        if canonical_json(attempt_payload.get("payslip")) != canonical_json(
            current_snapshot
        ):
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": "not_ready",
                "reason": (
                    "Payroll artifacts changed after the retained attempt; rerun "
                    "maximal preparation before expert handoff."
                ),
            }
        latest = self.latest_review_package_id
        if latest and latest.attempt_id == attempt:
            return {
                "case_id": self.id,
                "request_key": self.request_key,
                "status": latest.state,
                "package_id": latest.id,
                "version": latest.version,
                "payload_sha256": latest.payload_sha256,
            }
        version = len(self.review_package_ids) + 1
        payload = self._review_package_payload(attempt, version)
        payload_json, payload_sha256 = _canonical_payload(payload)
        package = self.env["eisledger.lu.payroll.review.package"].with_context(
            lu_payroll_case_internal=_LU_PAYROLL_CASE_INTERNAL
        ).create(
            {
                "name": _("Payroll review — %(case)s — v%(version)s", case=self.name, version=version),
                "case_id": self.id,
                "attempt_id": attempt.id,
                "version": version,
                "company_id": self.company_id.id,
                "employee_id": self.employee_id.id,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "payslip_id": attempt.payslip_id.id or False,
                "prepared_at": payload["prepared_at"],
                "prepared_by_id": self.env.user.id,
                "state": "ready_for_expert_review",
                "payload_json": payload_json,
                "payload_sha256": payload_sha256,
                "authority_document_ids": [
                    Command.set(attempt.authority_document_ids.ids)
                ],
                "issue_ids": [Command.set(attempt.issue_ids.ids)],
            }
        )
        self.with_context(
            lu_payroll_case_internal=_LU_PAYROLL_CASE_INTERNAL
        ).write({"latest_review_package_id": package.id})
        return {
            "case_id": self.id,
            "request_key": self.request_key,
            "status": package.state,
            "package_id": package.id,
            "version": package.version,
            "payload_sha256": package.payload_sha256,
        }

    def build_review_package(self):
        """Append immutable expert-review packets without asserting review."""

        results = []
        for case in self.sorted("id"):
            try:
                with self.env.cr.savepoint():
                    results.append(case._build_review_package_one())
            except Exception as error:
                _logger.exception(
                    "Could not build Luxembourg payroll review package for case %s",
                    case.id,
                )
                results.append(
                    {
                        "case_id": case.id,
                        "request_key": case.request_key,
                        "status": "package_failure",
                        "error": " ".join(str(error).split())[:1000],
                    }
                )
        return {"schema_version": 1, "packages": results}


class LuxembourgPayrollCaseAttempt(models.Model):
    _name = "eisledger.lu.payroll.case.attempt"
    _description = "Immutable Luxembourg Payroll Case Attempt"
    _order = "attempted_at desc, id desc"
    _check_company_auto = True

    case_id = fields.Many2one(
        "eisledger.lu.payroll.case",
        required=True,
        index=True,
        readonly=True,
        ondelete="restrict",
    )
    attempt_number = fields.Integer(required=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, index=True, readonly=True, ondelete="restrict"
    )
    employee_id = fields.Many2one(
        "hr.employee", required=True, index=True, readonly=True, ondelete="restrict"
    )
    date_from = fields.Date(required=True, readonly=True)
    date_to = fields.Date(required=True, readonly=True)
    run_id = fields.Many2one("hr.payslip.run", readonly=True, ondelete="restrict")
    structure_id = fields.Many2one(
        "hr.payroll.structure", required=True, readonly=True, ondelete="restrict"
    )
    journal_id = fields.Many2one("account.journal", readonly=True, ondelete="restrict")
    payslip_id = fields.Many2one("hr.payslip", readonly=True, ondelete="restrict")
    attempted_at = fields.Datetime(required=True, readonly=True, index=True)
    attempted_by_id = fields.Many2one(
        "res.users", required=True, readonly=True, ondelete="restrict"
    )
    outcome = fields.Selection(
        [
            ("prepared", "Prepared"),
            ("resumed", "Resumed"),
            ("reused", "Already present"),
            ("finalized", "Finalized with immutable artifacts"),
            ("failed", "Calculation unavailable"),
        ],
        required=True,
        readonly=True,
        index=True,
    )
    payload_json = fields.Text(required=True, readonly=True)
    payload_sha256 = fields.Char(required=True, readonly=True, index=True)
    authority_document_ids = fields.Many2many(
        "eisledger.authority.document",
        "eisledger_lu_case_attempt_authority_rel",
        "attempt_id",
        "document_id",
        readonly=True,
    )
    issue_ids = fields.One2many(
        "eisledger.lu.payroll.case.issue",
        "attempt_id",
        readonly=True,
    )

    _sql_constraints = [
        (
            "case_attempt_number_unique",
            "unique(case_id, attempt_number)",
            "A payroll case attempt number must be unique.",
        ),
        (
            "attempt_number_positive",
            "CHECK(attempt_number >= 1)",
            "A payroll case attempt number must be positive.",
        ),
    ]

    @api.model_create_multi
    def create(self, values_list):
        if not _is_internal(self):
            raise UserError(_("Payroll case attempts are generated by preparation."))
        for values in values_list:
            _assert_canonical_payload(
                values.get("payload_json"), values.get("payload_sha256")
            )
        return super().create(values_list)

    def write(self, values):
        raise UserError(_("Payroll case attempts are immutable."))

    def unlink(self):
        raise UserError(_("Payroll case attempts are immutable."))

    def copy(self, default=None):
        raise UserError(_("Payroll case attempts are immutable."))

    def _issue_payloads(self):
        self.ensure_one()
        return [issue._payload() for issue in self.issue_ids.sorted("id")]


class LuxembourgPayrollCaseIssue(models.Model):
    _name = "eisledger.lu.payroll.case.issue"
    _description = "Immutable Structured Luxembourg Payroll Issue"
    _order = "category, code, id"
    _check_company_auto = True

    attempt_id = fields.Many2one(
        "eisledger.lu.payroll.case.attempt",
        required=True,
        index=True,
        readonly=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        "res.company", required=True, index=True, readonly=True, ondelete="restrict"
    )
    employee_id = fields.Many2one(
        "hr.employee", required=True, index=True, readonly=True, ondelete="restrict"
    )
    category = fields.Selection(
        [
            ("agent_action", "Agent action"),
            ("client_document", "Client fact or document"),
            ("professional_review", "Professional review"),
        ],
        required=True,
        readonly=True,
        index=True,
    )
    code = fields.Char(required=True, readonly=True, index=True)
    affected_output = fields.Char(required=True, readonly=True)
    required_fact_or_document = fields.Text(required=True, readonly=True)
    required_document_type = fields.Char(readonly=True, index=True)
    client_safe_request = fields.Text(
        string="Client email request",
        readonly=True,
        help="Present only when this issue genuinely requires a client fact or document.",
    )
    technical_details = fields.Text(required=True, readonly=True)
    blocks_finalization = fields.Boolean(required=True, readonly=True)

    @api.model_create_multi
    def create(self, values_list):
        if not _is_internal(self):
            raise UserError(_("Payroll case issues are generated by preparation."))
        for values in values_list:
            if not _ISSUE_CODE_RE.fullmatch(values.get("code") or ""):
                raise UserError(_("A payroll issue code must be a stable machine code."))
            category = values.get("category")
            has_client_request = bool(
                (values.get("client_safe_request") or "").strip()
            )
            if category == "client_document" and not has_client_request:
                raise UserError(
                    _("A client-document payroll issue requires client email text.")
                )
            if category != "client_document" and has_client_request:
                raise UserError(
                    _(
                        "Only client-document payroll issues may contain text for "
                        "the client email."
                    )
                )
        return super().create(values_list)

    def write(self, values):
        raise UserError(_("Payroll case issues are immutable."))

    def unlink(self):
        raise UserError(_("Payroll case issues are immutable."))

    def copy(self, default=None):
        raise UserError(_("Payroll case issues are immutable."))

    def _payload(self):
        self.ensure_one()
        return {
            "id": self.id,
            "category": self.category,
            "code": self.code,
            "affected_output": self.affected_output,
            "required_fact_or_document": self.required_fact_or_document,
            "required_document_type": self.required_document_type or None,
            "client_email_request": self.client_safe_request or None,
            "technical_details": self.technical_details,
            "blocks_finalization": bool(self.blocks_finalization),
        }


class LuxembourgPayrollReviewPackage(models.Model):
    _name = "eisledger.lu.payroll.review.package"
    _description = "Immutable Luxembourg Payroll Expert Review Package"
    _order = "prepared_at desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True)
    case_id = fields.Many2one(
        "eisledger.lu.payroll.case",
        required=True,
        index=True,
        readonly=True,
        ondelete="restrict",
    )
    attempt_id = fields.Many2one(
        "eisledger.lu.payroll.case.attempt",
        required=True,
        index=True,
        readonly=True,
        ondelete="restrict",
    )
    version = fields.Integer(required=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, index=True, readonly=True, ondelete="restrict"
    )
    employee_id = fields.Many2one(
        "hr.employee", required=True, index=True, readonly=True, ondelete="restrict"
    )
    date_from = fields.Date(required=True, readonly=True)
    date_to = fields.Date(required=True, readonly=True)
    payslip_id = fields.Many2one("hr.payslip", readonly=True, ondelete="restrict")
    prepared_at = fields.Datetime(required=True, readonly=True, index=True)
    prepared_by_id = fields.Many2one(
        "res.users", required=True, readonly=True, ondelete="restrict"
    )
    state = fields.Selection(
        [("ready_for_expert_review", "Ready for expert review — not reviewed")],
        required=True,
        readonly=True,
        index=True,
    )
    payload_json = fields.Text(required=True, readonly=True)
    payload_sha256 = fields.Char(required=True, readonly=True, index=True)
    authority_document_ids = fields.Many2many(
        "eisledger.authority.document",
        "eisledger_lu_case_package_authority_rel",
        "package_id",
        "document_id",
        readonly=True,
    )
    issue_ids = fields.Many2many(
        "eisledger.lu.payroll.case.issue",
        "eisledger_lu_case_package_issue_rel",
        "package_id",
        "issue_id",
        readonly=True,
    )

    _sql_constraints = [
        (
            "case_package_version_unique",
            "unique(case_id, version)",
            "A payroll review package version must be unique.",
        ),
        (
            "package_version_positive",
            "CHECK(version >= 1)",
            "A payroll review package version must be positive.",
        ),
    ]

    @api.model_create_multi
    def create(self, values_list):
        if not _is_internal(self):
            raise UserError(
                _("Payroll expert-review packages are generated by preparation.")
            )
        for values in values_list:
            if values.get("state") != "ready_for_expert_review":
                raise UserError(
                    _(
                        "This workflow can prepare an expert-review package but "
                        "cannot assert expert review or submission."
                    )
                )
            _assert_canonical_payload(
                values.get("payload_json"), values.get("payload_sha256")
            )
        return super().create(values_list)

    def write(self, values):
        raise UserError(_("Payroll expert-review packages are immutable."))

    def unlink(self):
        raise UserError(_("Payroll expert-review packages are immutable."))

    def copy(self, default=None):
        raise UserError(_("Payroll expert-review packages are immutable."))
