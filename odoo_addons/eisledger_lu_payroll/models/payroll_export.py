"""Immutable preparation records for Luxembourg payroll declarations.

The model deliberately stops at generation of review/preparation artifacts.
It has no transport, credential, signing, or authority-submission capability.
Finalized payslips are read through their immutable Luxembourg snapshots and
calculation payloads; mutable employee master data is never used to fill a
missing declaration fact.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services.declarations import (
    DECLARATION_SOURCES_RETRIEVED_ON,
    ECSP_CONTROL_WORKPAPER_KIND,
    ECSP_CORRECTIONS_SOURCE_URL,
    ECSP_REFERENCE_TAX_YEAR,
    ECSP_SOURCE_URL,
    NOT_AUTHORITY_SUBMISSION,
    RTS_REVIEW_KIND,
    RTS_SOURCE_URL,
    DeclarationValidationError,
    EcspControlRecord,
    RtsRecord,
    build_ecsp_control_workpaper,
    build_rts_review,
)
from ..services.decsal import (
    DECSAL_FORMAT_VERSION,
    DECSAL_SOURCE_URL,
    DecsalRecord,
    DecsalValidationError,
    export_decsal,
)
from ..services.documents import DOCUMENT_TYPES, check_binding, evidence, generate_document, generator_contract


CENT = Decimal("0.01")
ZERO = Decimal("0.00")
ECSP_BATCH_FORMAT = "EISLEDGER_LU_ECSP_CONTROL_WORKPAPER_BATCH"
ECSP_BATCH_VERSION = "2"

# JSON-RPC clients control their context.  Only this unforgeable process-local
# identity may bypass guards while the model performs its own atomic state
# transitions.
_LU_PAYROLL_EXPORT_INTERNAL = object()

RTS_EMPLOYER_BONIFIED_CREDITS = (
    "CIS",
    "CI_CO2",
    "CISSM",
    "CIM",
)
_GENERATED_FIELDS = frozenset(
    {
        "state",
        "attachment_id",
        "sha256",
        "source_format",
        "source_version",
        "source_url",
        "prepared_at",
        "prepared_by_id",
        "reviewed_at",
        "reviewed_by_id",
        "exception_details",
        "included_payslip_count",
        "excluded_payslip_count",
        "superseded_by_id",
        "supersedes_id",
        "version",
        "request_sha256",
    }
)
_DRAFT_INPUT_FIELDS = frozenset(
    {
        "company_id",
        "export_type",
        "date_from",
        "date_to",
        "payslip_ids",
        "ccss_employer_matricule",
        "seculine_id",
        "authority_employer_identifier",
        "document_payload_json",
        "document_evidence_json",
        "request_key",
    }
)


def _canonical_json_bytes(payload):
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _decimal(value, field_name, *, signed=True):
    if isinstance(value, bool) or value is None:
        raise ValueError("%s is missing" % field_name)
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("%s is not a valid decimal amount" % field_name) from exc
    if not amount.is_finite():
        raise ValueError("%s must be finite" % field_name)
    try:
        quantized = amount.quantize(CENT)
    except InvalidOperation as exc:
        raise ValueError("%s cannot be represented as cents" % field_name) from exc
    if amount != quantized:
        raise ValueError("%s contains a fraction smaller than one cent" % field_name)
    if not signed and quantized < ZERO:
        raise ValueError("%s cannot be negative" % field_name)
    return ZERO if quantized == 0 else quantized


def _whole_hours(value, field_name):
    """Apply the CCSS trace's commercial rounding before integer validation."""

    try:
        hours = Decimal(str(value if value is not None else 0))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("%s is not a valid number" % field_name) from exc
    if not hours.is_finite() or hours < ZERO:
        raise ValueError("%s must be a finite non-negative number" % field_name)
    rounded = int(hours.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if rounded > 999:
        raise ValueError("%s exceeds the DECSAL three-digit field" % field_name)
    return rounded


def _hours_decimal(value, field_name):
    try:
        hours = Decimal(str(value if value is not None else 0))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("%s is not a valid number" % field_name) from exc
    if not hours.is_finite() or hours < ZERO:
        raise ValueError("%s must be a finite non-negative number" % field_name)
    return hours


def _required_mapping_value(mapping, key, label):
    if key not in mapping:
        raise ValueError("%s is missing" % label)
    return mapping[key]


class LuxembourgPayrollExport(models.Model):
    _name = "eisledger.lu.payroll.export"
    _description = "Luxembourg payroll declaration preparation"
    _order = "date_from desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True, copy=False, default=lambda self: _("New"))
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    export_type = fields.Selection(
        [
            ("DECSAL", "CCSS DECSAL.dta"),
            (
                "DECSAL_REVIEW",
                "DECSAL review preview (not submission-eligible)",
            ),
            ("RTS_REVIEW", "RTS review (not a submission)"),
            ("ECSP_PREPARATION", "Annual ECSP control workpaper (not a filing)"),
            ("DECMAL", "CCSS incapacity declaration DECMAL.dta"),
            ("DECAFF", "CCSS entry/exit declaration DECAFF.dta"),
            ("RTS_XML", "ACD RTS XML for MyGuichet"),
            ("ECSP_XML", "ACD annual ECSP XML"),
            ("SALARY_CERTIFICATE", "Employee annual salary certificate PDF"),
        ],
        required=True,
        default="DECSAL",
        index=True,
    )
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    payslip_ids = fields.Many2many(
        "hr.payslip",
        "eisledger_lu_payroll_export_payslip_rel",
        "export_id",
        "payslip_id",
        string="Finalized immutable payslips",
        check_company=True,
        copy=False,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("prepared", "Prepared"),
            ("reviewed", "Reviewed"),
            ("superseded", "Superseded"),
        ],
        required=True,
        default="draft",
        readonly=True,
        copy=False,
        index=True,
    )

    # These are copied into the preparation record instead of being related
    # fields so the inputs cannot drift after preparation.
    ccss_employer_matricule = fields.Char(
        string="CCSS employer matricule",
        copy=False,
        help="13-digit subscriber matricule used in DECSAL. Confirm against CCSS evidence.",
    )
    seculine_id = fields.Char(
        string="SECUline identifier",
        copy=False,
        help="6-character SECUline identifier used in the DECSAL header.",
    )
    authority_employer_identifier = fields.Char(
        string="ACD employer/debtor identifier",
        copy=False,
        help=(
            "Authority-supported ACD employer/debtor identifier for RTS or ECSP. "
            "It is deliberately not inferred from the VAT or CCSS number."
        ),
    )

    attachment_id = fields.Many2one(
        "ir.attachment",
        string="Immutable prepared artifact",
        readonly=True,
        copy=False,
    )
    document_payload_json = fields.Text(
        string="Document source facts (JSON)", copy=True,
        help="Explicit facts selected by the accounting agent for this document. "
             "Do not infer absent authority fields from current employee data.",
    )
    request_key = fields.Char(index=True, copy=False,
                              help="Tenant-local inbound Message-ID plus document identity for retry safety.")
    request_sha256 = fields.Char(readonly=True, copy=False)
    document_evidence_json = fields.Text(
        string="Source evidence (JSON)", copy=True,
        help="Nonempty list of {reference, sha256} objects identifying retained source evidence.",
    )
    sha256 = fields.Char(string="Artifact SHA-256", readonly=True, copy=False)
    source_format = fields.Char(readonly=True, copy=False)
    source_version = fields.Char(readonly=True, copy=False)
    source_url = fields.Char(string="Official source", readonly=True, copy=False)
    prepared_at = fields.Datetime(readonly=True, copy=False)
    prepared_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    reviewed_at = fields.Datetime(readonly=True, copy=False)
    reviewed_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    exception_details = fields.Text(
        string="Preparation exceptions",
        readonly=True,
        copy=False,
        help="Exact records excluded or facts that prevented preparation.",
    )
    included_payslip_count = fields.Integer(readonly=True, copy=False)
    excluded_payslip_count = fields.Integer(readonly=True, copy=False)

    version = fields.Integer(required=True, readonly=True, copy=False, default=1)
    supersedes_id = fields.Many2one(
        "eisledger.lu.payroll.export",
        string="Supersedes",
        readonly=True,
        copy=False,
        check_company=True,
    )
    superseded_by_id = fields.Many2one(
        "eisledger.lu.payroll.export",
        string="Superseded by",
        readonly=True,
        copy=False,
        check_company=True,
    )

    _sql_constraints = [
        ("request_key_unique", "UNIQUE(company_id, request_key)",
         "A document request key must be unique within its company."),
        (
            "version_positive",
            "CHECK(version >= 1)",
            "The export version must be positive.",
        ),
        (
            "supersedes_unique",
            "unique(supersedes_id)",
            "A prepared export can have only one direct successor.",
        ),
    ]

    @api.onchange("company_id")
    def _onchange_company_identifiers(self):
        for export in self.filtered(lambda item: item.state == "draft"):
            export.ccss_employer_matricule = export.company_id.lu_ccss_employer_matricule
            export.seculine_id = export.company_id.lu_seculine_id

    @api.onchange("export_type", "date_from")
    def _onchange_ecsp_period(self):
        for export in self:
            if export.export_type == "ECSP_PREPARATION" and export.date_from:
                export.date_from = date(export.date_from.year, 1, 1)
                export.date_to = date(export.date_from.year, 12, 31)

    @api.model_create_multi
    def create(self, values_list):
        for values in values_list:
            if not (
                self.env.context.get("lu_payroll_export_internal")
                is _LU_PAYROLL_EXPORT_INTERNAL
            ):
                if values.get("state", "draft") != "draft":
                    raise UserError(_("A payroll export must be created in draft."))
                supplied_generated = {
                    field_name
                    for field_name in _GENERATED_FIELDS.difference({"state", "version"})
                    if values.get(field_name)
                }
                if supplied_generated or values.get("version", 1) != 1:
                    raise UserError(
                        _("Generated payroll export metadata cannot be supplied on creation.")
                    )
                values["name"] = _("New")
            company = self.env["res.company"].browse(
                values.get("company_id") or self.env.company.id
            )
            values.setdefault(
                "ccss_employer_matricule", company.lu_ccss_employer_matricule
            )
            values.setdefault("seculine_id", company.lu_seculine_id)
            if values.get("supersedes_id"):
                predecessor = self.browse(values["supersedes_id"])
                values.setdefault("version", predecessor.version + 1)
        records = super().create(values_list)
        for export in records.filtered(lambda item: item.name == _("New")):
            export.with_context(
                lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL
            ).write(
                {"name": export._generated_name()}
            )
        return records

    def _generated_name(self):
        self.ensure_one()
        return _("Luxembourg payroll export #%s") % self.id

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for export in self:
            if export.date_from and export.date_to and export.date_from > export.date_to:
                raise ValidationError(_("The export start date must not follow its end date."))
            if (
                export.export_type == "ECSP_PREPARATION"
                and export.date_from
                and export.date_to
                and (
                    export.date_from != date(export.date_from.year, 1, 1)
                    or export.date_to != date(export.date_from.year, 12, 31)
                )
            ):
                raise ValidationError(
                    _("An ECSP control workpaper must cover one complete calendar year.")
                )

    @api.constrains("payslip_ids", "company_id", "date_from", "date_to")
    def _check_selected_payslips(self):
        for export in self:
            for slip in export.payslip_ids:
                if slip.company_id != export.company_id:
                    raise ValidationError(
                        _("Every selected payslip must belong to the export company.")
                    )
                if slip.state != "done" or not slip.lu_history_locked:
                    raise ValidationError(
                        _("Only finalized immutable Luxembourg payslips may be selected.")
                    )
                if slip.date_from < export.date_from or slip.date_to > export.date_to:
                    raise ValidationError(
                        _("Every selected payslip must fall inside the export date range.")
                    )

    @api.constrains(
        "supersedes_id",
        "company_id",
        "export_type",
        "date_from",
        "date_to",
    )
    def _check_predecessor(self):
        for export in self.filtered("supersedes_id"):
            predecessor = export.supersedes_id
            if predecessor == export:
                raise ValidationError(_("An export cannot supersede itself."))
            if (
                predecessor.company_id != export.company_id
                or predecessor.export_type != export.export_type
                or predecessor.date_from != export.date_from
                or predecessor.date_to != export.date_to
            ):
                raise ValidationError(
                    _("An export version must retain company, type, and date range.")
                )

    def write(self, values):
        if not (
            self.env.context.get("lu_payroll_export_internal")
            is _LU_PAYROLL_EXPORT_INTERNAL
        ):
            if _GENERATED_FIELDS.intersection(values):
                raise UserError(_("Generated payroll export metadata is immutable."))
            if _DRAFT_INPUT_FIELDS.intersection(values) and any(export.request_sha256 for export in self):
                raise UserError(_("Keyed document inputs are retained for retries; use a new request key."))
            if _DRAFT_INPUT_FIELDS.intersection(values) and any(
                export.state != "draft" for export in self
            ):
                raise UserError(
                    _("Prepared payroll export inputs are immutable; create a new version.")
                )
            if "request_key" in values:
                raise UserError(_("The document request key is immutable; create a new request/version."))
            if "name" in values:
                raise UserError(_("The payroll export audit reference is immutable."))
        return super().write(values)

    def unlink(self):
        if any(export.state != "draft" or export.request_sha256 for export in self):
            raise UserError(_("A prepared payroll export cannot be deleted."))
        return super().unlink()

    def copy(self, default=None):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Use New Version to replace a prepared export."))
        values = dict(default or {})
        values.setdefault("name", _("New"))
        values.setdefault("payslip_ids", [(6, 0, self.payslip_ids.ids)])
        return super().copy(values)

    def _notification(self, message, *, warning=False):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Payroll export") if not warning else _("Payroll export exception"),
                "message": message,
                "type": "warning" if warning else "success",
                "sticky": bool(warning),
                "next": {
                    "type": "ir.actions.act_window",
                    "res_model": self._name,
                    "res_id": self.id,
                    "view_mode": "form",
                    "target": "current",
                },
            },
        }

    def _slip_reference(self, slip, snapshot=None):
        snapshot = snapshot or {}
        reference = snapshot.get("number") or slip.number
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError("immutable payslip number is missing")
        if reference != reference.strip():
            raise ValueError("immutable payslip number has surrounding whitespace")
        return reference

    def _json_dict(self, slip, field_name, label):
        raw = slip[field_name]
        if not raw:
            raise ValueError("immutable %s is missing" % label)
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("immutable %s is not valid JSON" % label) from exc
        if not isinstance(payload, dict):
            raise ValueError("immutable %s must be a JSON object" % label)
        return payload

    def _slip_facts(self, slip):
        if slip.state != "done" or not slip.lu_history_locked:
            raise ValueError("payslip is not finalized and history-locked")
        if slip.company_id != self.company_id:
            raise ValueError("payslip belongs to another company")
        snapshot = self._json_dict(slip, "lu_snapshot", "subject snapshot")
        payload = self._json_dict(slip, "lu_statutory_payload", "statutory payload")
        result = self._json_dict(slip, "lu_statutory_result", "statutory result")
        period = snapshot.get("period")
        if not isinstance(period, dict):
            raise ValueError("immutable snapshot period is missing")
        if period.get("from") != slip.date_from.isoformat() or period.get(
            "to"
        ) != slip.date_to.isoformat():
            raise ValueError("immutable snapshot period does not match the payslip")
        components = payload.get("components")
        amounts = result.get("amounts")
        if not isinstance(components, list):
            raise ValueError("statutory payload components are missing")
        if not isinstance(amounts, dict):
            raise ValueError("statutory result amounts are missing")
        employer = snapshot.get("employer")
        if not isinstance(employer, dict):
            raise ValueError("immutable employer identity is missing")
        snapshot_currency = employer.get("currency")
        if snapshot_currency != self.company_id.currency_id.name:
            raise ValueError(
                "immutable payroll currency does not match the export company currency"
            )
        return {
            "snapshot": snapshot,
            "payload": payload,
            "result": result,
            "components": components,
            "amounts": amounts,
            "reference": self._slip_reference(slip, snapshot),
        }

    def _component_amount(self, component, index):
        if not isinstance(component, dict):
            raise ValueError("component %s is not an object" % index)
        return _decimal(
            _required_mapping_value(
                component, "amount", "component %s amount" % index
            ),
            "component %s amount" % index,
            signed=False,
        )

    def _prepare_decsal_record(self, slip):
        facts = self._slip_facts(slip)
        snapshot = facts["snapshot"]
        employer = snapshot.get("employer")
        employee = snapshot.get("employee")
        if not isinstance(employer, dict) or not isinstance(employee, dict):
            raise ValueError("immutable employer or employee identity is missing")
        if employer.get("ccss_matricule") != self.ccss_employer_matricule:
            raise ValueError(
                "snapshot CCSS employer matricule does not match this export"
            )
        if employer.get("seculine_id") != self.seculine_id:
            raise ValueError("snapshot SECUline identifier does not match this export")
        employee_matricule = employee.get("ccss_matricule")

        base = ZERO
        accessories = ZERO
        overtime = ZERO
        overtime_hours = ZERO
        gratuities = ZERO
        unemployment = ZERO
        unemployment_hours = ZERO
        for index, component in enumerate(facts["components"], start=1):
            amount = self._component_amount(component, index)
            social = component.get("social")
            code = component.get("code")
            if not isinstance(code, str) or not code:
                raise ValueError("component %s code is missing" % index)
            category = component.get("decsal_category")
            if category == "base":
                if social != "regular":
                    raise ValueError(
                        "component %s has a base DECSAL category but social treatment %r"
                        % (code, social)
                    )
                base += amount
            elif category == "accessory":
                if social != "regular":
                    raise ValueError(
                        "component %s has an accessory DECSAL category but social treatment %r"
                        % (code, social)
                    )
                accessories += amount
            elif category == "overtime":
                if social != "overtime_base":
                    raise ValueError(
                        "component %s has an overtime DECSAL category but social treatment %r"
                        % (code, social)
                    )
                overtime += amount
                overtime_hours += _hours_decimal(
                    component.get("hours"), "%s overtime hours" % code
                )
            elif category == "gratuity_benefit":
                if social not in {"gratuity", "benefit"}:
                    raise ValueError(
                        "component %s has a gratuity/benefit DECSAL category but social treatment %r"
                        % (code, social)
                    )
                gratuities += amount
            elif category == "unemployment":
                if social != "unemployment":
                    raise ValueError(
                        "component %s has an unemployment DECSAL category but social treatment %r"
                        % (code, social)
                    )
                unemployment += amount
                unemployment_hours += _hours_decimal(
                    component.get("hours"), "%s unemployment hours" % code
                )
            elif category == "ignored":
                if social != "none":
                    raise ValueError(
                        "component %s cannot be ignored by DECSAL with social treatment %r"
                        % (code, social)
                    )
                continue
            else:
                raise ValueError(
                    "component %s needs an explicit supported DECSAL remuneration category"
                    % code
                )

        if slip.credit_note or slip.lu_correction_kind == "reversal":
            raise ValueError(
                "a negative reversal cannot be serialized in the unsigned DECSAL trace; "
                "prepare the authority-supported replacement record separately"
            )
        paid_hours = _whole_hours(
            _required_mapping_value(
                facts["payload"], "paid_hours", "paid base hours"
            ),
            "paid base hours",
        )
        reference = facts["reference"]
        return DecsalRecord(
            employer_matricule=self.ccss_employer_matricule,
            employee_matricule=employee_matricule,
            period="%04d%02d" % (slip.date_to.year, slip.date_to.month),
            base_remuneration=base,
            paid_base_hours=paid_hours,
            monthly_accessories=accessories,
            overtime_base=overtime,
            overtime_hours=_whole_hours(overtime_hours, "overtime hours"),
            gratuities_and_benefits=gratuities,
            unemployment_compensation=unemployment,
            unemployment_hours=_whole_hours(
                unemployment_hours, "unemployment hours"
            ),
            # DECSAL field 16 is an optional, evidence-heavy declaration that
            # the *reported remuneration* was capped at 7 SSM and that DECCOM
            # will follow.  A 5-SSM contribution-base cap is unrelated.  This
            # adapter reports full remuneration and therefore never invents Y.
            capped_at_7ssm=False,
            internal_reference=reference,
        )

    def _latest_decsal_reference_month(self, prepared_at):
        """Return the last CCSS-acceptable reference month at preparation."""

        prepared_datetime = fields.Datetime.to_datetime(prepared_at)
        prepared_in_luxembourg = fields.Datetime.context_timestamp(
            self.with_context(tz="Europe/Luxembourg"), prepared_datetime
        )
        previous_month_end = prepared_in_luxembourg.date().replace(
            day=1
        ) - timedelta(days=1)
        return previous_month_end.strftime("%Y%m"), prepared_in_luxembourg.date()

    def _prepare_decsal(self, prepared_at, *, submission_eligible=True):
        latest_period, preparation_date = self._latest_decsal_reference_month(
            prepared_at
        )
        format_name = (
            "CCSS DECSAL.dta"
            if submission_eligible
            else "EISLEDGER LU DECSAL REVIEW PREVIEW — NOT SUBMISSION-ELIGIBLE"
        )
        candidates = []
        errors = []
        for slip in self.payslip_ids.sorted(
            key=lambda item: (item.date_to, item.employee_id.id, item.number or "", item.id)
        ):
            try:
                reference_period = "%04d%02d" % (
                    slip.date_to.year,
                    slip.date_to.month,
                )
                if submission_eligible and reference_period > latest_period:
                    raise ValueError(
                        "DECSAL reference period %s is later than the latest "
                        "CCSS-accepted period %s at preparation date %s"
                        % (reference_period, latest_period, preparation_date.isoformat())
                    )
                record = self._prepare_decsal_record(slip)
                # Validate every mapped row independently so one malformed
                # employee does not suppress otherwise usable declaration work.
                export_decsal(
                    self.ccss_employer_matricule, self.seculine_id, [record]
                )
                candidates.append((slip, record))
            except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
                errors.append(self._exception_line(slip, exc))
        by_key = defaultdict(list)
        for slip, record in candidates:
            by_key[
                (record.employer_matricule, record.employee_matricule, record.period)
            ].append((slip, record))
        records = []
        for key in sorted(by_key):
            group = by_key[key]
            if len(group) > 1:
                for slip, _record in group:
                    errors.append(
                        self._exception_line(
                            slip,
                            ValueError(
                                "multiple selected DECSAL records share employer, employee, "
                                "and month; select the reviewed active record or supply "
                                "authority-supported non-overlapping status periods"
                            ),
                        )
                    )
                continue
            records.append(group[0][1])
        if not records:
            return None, errors, 0, {
                "format": format_name,
                "version": DECSAL_FORMAT_VERSION,
                "url": DECSAL_SOURCE_URL,
                "extension": "dta",
                "mimetype": "text/plain",
            }
        try:
            artifact = export_decsal(
                self.ccss_employer_matricule, self.seculine_id, records
            )
        except DecsalValidationError as exc:
            errors.append("[DECSAL file] %s" % exc)
            return None, errors, 0, {
                "format": format_name,
                "version": DECSAL_FORMAT_VERSION,
                "url": DECSAL_SOURCE_URL,
                "extension": "dta",
                "mimetype": "text/plain",
            }
        metadata = {
            "format": format_name,
            "version": DECSAL_FORMAT_VERSION,
            "url": DECSAL_SOURCE_URL,
            "extension": "dta",
            "mimetype": "text/plain",
        }
        return artifact, errors, len(records), metadata

    def _result_amount(self, facts, code):
        return _decimal(
            _required_mapping_value(
                facts["amounts"], code, "statutory result amount %s" % code
            ),
            "statutory result amount %s" % code,
        )

    def _record_sign(self, slip):
        return Decimal("-1") if slip.credit_note or slip.lu_correction_kind == "reversal" else Decimal("1")

    def _prepare_rts_record(self, slip):
        facts = self._slip_facts(slip)
        gross_tax = self._result_amount(facts, "TAX_GROSS")
        component_tax = self._result_amount(
            facts, "TAX_PERIODIC"
        ) + self._result_amount(facts, "TAX_NONPERIODIC")
        if gross_tax != component_tax:
            raise ValueError(
                "TAX_GROSS does not reconcile to periodic plus non-periodic withholding"
            )
        # AMVP is an income deduction under LIR article 129g, not an
        # employer-bonified credit.  It must not be subtracted again here.
        credits = sum(
            (
                self._result_amount(facts, code)
                for code in RTS_EMPLOYER_BONIFIED_CREDITS
            ),
            ZERO,
        )
        sign = self._record_sign(slip)
        currency = facts["snapshot"].get("employer", {}).get("currency")
        return RtsRecord(
            employer_identifier=self.authority_employer_identifier,
            year=slip.date_to.year,
            month=slip.date_to.month,
            currency=currency,
            source_record_id=facts["reference"],
            tax_withheld=gross_tax * sign,
            tax_credits=credits * sign,
        )

    def _prepare_rts(self):
        candidates = []
        errors = []
        for slip in self.payslip_ids.sorted(
            key=lambda item: (item.date_to, item.employee_id.id, item.number or "", item.id)
        ):
            try:
                record = self._prepare_rts_record(slip)
                build_rts_review([record])
                candidates.append((slip, record))
            except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
                errors.append(self._exception_line(slip, exc))
        metadata = {
            "format": RTS_REVIEW_KIND,
            "version": "review-v1 / sources %s" % DECLARATION_SOURCES_RETRIEVED_ON,
            "url": RTS_SOURCE_URL,
            "extension": "csv",
            "mimetype": "text/csv",
        }
        by_source_id = defaultdict(list)
        for slip, record in candidates:
            by_source_id[record.source_record_id].append((slip, record))
        records = []
        for source_id in sorted(by_source_id):
            group = by_source_id[source_id]
            if len(group) > 1:
                for slip, _record in group:
                    errors.append(
                        self._exception_line(
                            slip,
                            ValueError(
                                "duplicate immutable RTS source record identifier %s"
                                % source_id
                            ),
                        )
                    )
                continue
            records.append(group[0][1])
        if not records:
            return None, errors, 0, metadata
        try:
            review = build_rts_review(records)
        except DeclarationValidationError as exc:
            errors.append("[RTS review] %s" % exc)
            return None, errors, 0, metadata
        return review.csv_bytes, errors, len(records), metadata

    def _ecsp_name_parts(self, snapshot):
        employee = snapshot.get("employee")
        if not isinstance(employee, dict):
            raise ValueError("immutable employee identity is missing")
        family = employee.get("family_name")
        given = employee.get("given_names")
        if isinstance(family, str) and family.strip() and isinstance(given, str) and given.strip():
            return family.strip(), given.strip()
        full_name = employee.get("name")
        if isinstance(full_name, str) and full_name.count(",") == 1:
            family, given = (part.strip() for part in full_name.split(",", 1))
            if family and given:
                return family, given
        raise ValueError(
            "immutable family and given names are unavailable; record them in the "
            "identity source before finalizing payroll (a 'Family, Given' snapshot name is accepted)"
        )

    def _root_reference(self, slip):
        seen = self.env["hr.payslip"]
        cursor = slip
        while cursor.lu_correction_of_id:
            if cursor in seen:
                raise ValueError("correction chain is recursive")
            seen |= cursor
            cursor = cursor.lu_correction_of_id
        snapshot = self._json_dict(cursor, "lu_snapshot", "root subject snapshot")
        return self._slip_reference(cursor, snapshot)

    def _prepare_ecsp_record(self, slip):
        facts = self._slip_facts(slip)
        snapshot = facts["snapshot"]
        employee = snapshot.get("employee")
        employer = snapshot.get("employer")
        if not isinstance(employee, dict) or not isinstance(employer, dict):
            raise ValueError("immutable employer or employee identity is missing")
        residence_country = employee.get("residence_country")
        if not residence_country:
            raise ValueError(
                "immutable tax-residence country is missing; a work/private address "
                "country is not sufficient ECSP residence evidence"
            )
        employee_identifier = employee.get("ccss_matricule") or employee.get(
            "identification_id"
        )
        if not employee_identifier:
            raise ValueError("immutable employee identifier is missing")
        family, given = self._ecsp_name_parts(snapshot)
        currency = employer.get("currency")
        sign = self._record_sign(slip)
        gross = self._result_amount(facts, "GROSS") * sign
        tax = self._result_amount(facts, "TAX_GROSS") * sign
        csto = self._result_amount(
            facts, "EE_SOCIAL_TOTAL_EXCL_DEPENDENCY"
        ) * sign
        csnd = self._result_amount(
            facts, "EE_OVERTIME_HEALTH_NONDEDUCTIBLE"
        ) * sign
        deductible = self._result_amount(facts, "EE_SOCIAL_DEDUCTIBLE") * sign
        if csto - csnd != deductible:
            raise ValueError(
                "employee social controls do not reconcile: deductible must equal CSTO minus CSND"
            )
        current_reference = facts["reference"]
        correction_reference = None
        annulment_reference = None
        if slip.lu_correction_kind == "replacement":
            correction_reference = current_reference
        elif slip.lu_correction_kind == "reversal" or slip.credit_note:
            annulment_reference = current_reference
        return EcspControlRecord(
            employer_identifier=self.authority_employer_identifier,
            employee_identifier=employee_identifier,
            employee_family_name=family,
            employee_given_names=given,
            tax_year=slip.date_to.year,
            month=slip.date_to.month,
            residence_country=residence_country,
            currency=currency,
            original_identifier=self._root_reference(slip),
            correction_identifier=correction_reference,
            annulment_identifier=annulment_reference,
            gross_remuneration=gross,
            tax_withheld_before_credits=tax,
            credit_cis=self._result_amount(facts, "CIS") * sign,
            credit_cim=self._result_amount(facts, "CIM") * sign,
            credit_ci_co2=self._result_amount(facts, "CI_CO2") * sign,
            credit_cissm=self._result_amount(facts, "CISSM") * sign,
            social_contributions_total_excluding_dependency=csto,
            social_contributions_nondeductible_overtime=csnd,
            amvp_tax_base_deduction=self._result_amount(facts, "AMVP") * sign,
        )

    def _prepare_ecsp(self):
        records_by_employee = defaultdict(list)
        errors = []
        included = 0
        for slip in self.payslip_ids.sorted(
            key=lambda item: (item.date_to, item.employee_id.id, item.number or "", item.id)
        ):
            try:
                record = self._prepare_ecsp_record(slip)
                build_ecsp_control_workpaper([record])
            except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
                errors.append(self._exception_line(slip, exc))
                continue
            records_by_employee[record.employee_identifier].append(record)
            included += 1

        metadata = {
            "format": ECSP_BATCH_FORMAT,
            "version": "%s; internal-v%s; ACD reference tax year %s"
            % (DECLARATION_SOURCES_RETRIEVED_ON, ECSP_BATCH_VERSION, ECSP_REFERENCE_TAX_YEAR),
            "url": ECSP_SOURCE_URL,
            "extension": "json",
            "mimetype": "application/json",
        }
        employees = []
        for employee_identifier in sorted(records_by_employee):
            records = records_by_employee[employee_identifier]
            try:
                preparation = build_ecsp_control_workpaper(records)
            except DeclarationValidationError as exc:
                errors.append("[ECSP employee %s] %s" % (employee_identifier, exc))
                included -= len(records)
                continue
            employees.append(
                {
                    "employee_identifier": employee_identifier,
                    "preparation_sha256": preparation.sha256,
                    "preparation": json.loads(preparation.json_bytes.decode("utf-8")),
                }
            )
        if not employees:
            return None, errors, 0, metadata
        payload = {
            "artifact_kind": ECSP_BATCH_FORMAT,
            "artifact_status": NOT_AUTHORITY_SUBMISSION,
            "authority_submission": False,
            "annual_salary_certificate": False,
            "schema_valid_authority_xml": False,
            "schema_note": (
                "Internal batch wrapper around deterministic employee ECSP amount-control "
                "workpapers. It is not an annual salary certificate or ACD XML and must "
                "not be submitted."
            ),
            "tax_year": self.date_from.year,
            "employer_identifier": self.authority_employer_identifier,
            "provenance": {
                "employee_payload_kind": ECSP_CONTROL_WORKPAPER_KIND,
                "official_source_url": ECSP_SOURCE_URL,
                "official_corrections_source_url": ECSP_CORRECTIONS_SOURCE_URL,
                "reference_tax_year": ECSP_REFERENCE_TAX_YEAR,
                "sources_retrieved_on": DECLARATION_SOURCES_RETRIEVED_ON,
            },
            "employees": employees,
        }
        return _canonical_json_bytes(payload), errors, included, metadata

    def _exception_line(self, slip, error):
        reference = slip.number or "record-%s" % slip.id
        text = str(error).strip() or error.__class__.__name__
        return "[%s] %s" % (reference, text)

    def _preparation_failure(self, errors, metadata):
        details = "\n".join(sorted(set(errors))) or _("No valid payslip record was available.")
        self.with_context(
            lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL
        ).write(
            {
                "exception_details": details,
                "included_payslip_count": 0,
                "excluded_payslip_count": len(self.payslip_ids),
                "source_format": metadata["format"],
                "source_version": metadata["version"],
                "source_url": metadata["url"],
            }
        )
        return self._notification(
            _("No artifact was generated. Review the retained preparation exceptions."),
            warning=True,
        )

    def _preparation_timestamp(self):
        """Capture one timestamp for validation and immutable provenance."""

        return fields.Datetime.now()

    def _prepare_independent_document(self, prepared_at):
        """Prepare the document the agent selected, retaining every input fact.

        These documents are not necessarily payslip-derived: an entry can be
        declared before any salary exists. No artificial payslip prerequisite.
        """
        metadata = {"format": self.export_type, "version": "", "url": ""}
        try:
            if len(self.document_payload_json or "") > 2_000_000:
                raise ValueError("Document input exceeds the preparation size bound")
            payload = json.loads(self.document_payload_json or "null")
            sources = evidence(json.loads(self.document_evidence_json or "null"))
            if not isinstance(payload, dict):
                raise ValueError("Document source facts must be a JSON object")
            if self.export_type == "DECMAL":
                # Prevent future-dated caller input from bypassing the collection
                # window. Freeze the actual preparation date in the input record.
                payload["prepared_on"] = fields.Date.to_string(prepared_at.date())
                self.with_context(lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL).write(
                    {"document_payload_json": json.dumps(payload, sort_keys=True, ensure_ascii=False)})
            if self.export_type == "SALARY_CERTIFICATE":
                payload["evidence_refs"] = [source["reference"] for source in sources]
                self.with_context(lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL).write(
                    {"document_payload_json": json.dumps(payload, sort_keys=True, ensure_ascii=False)})
            artifact, metadata = generate_document(self.export_type, payload)
            predecessor = None
            if self.supersedes_id and self.supersedes_id.document_payload_json:
                predecessor = json.loads(self.supersedes_id.document_payload_json)
            check_binding(
                self.export_type, payload,
                ccss_identifier=self.ccss_employer_matricule,
                authority_identifier=self.authority_employer_identifier,
                start=self.date_from, end=self.date_to, predecessor_payload=predecessor,
            )
        except (ValueError, KeyError, TypeError) as exc:
            return None, ["[%s] %s" % (self.export_type, exc)], 0, metadata
        return artifact, [], len(self.payslip_ids), metadata

    @api.model
    def describe_document_generator(self, kind):
        """Read the installed input contract/format through ordinary tenant RPC."""
        try:
            return generator_contract(kind)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    @api.model
    def prepare_document_package(self, requests):
        """Prepare explicitly selected independent documents via ordinary RPC.

        Each request is {key, values}; values are normal export creation values.
        A failing document remains a draft with precise exceptions; supported
        documents remain prepared. No filing, approval, signature or payment.
        Keys combine the preserved inbound Message-ID and document identity.
        Identical retries reuse retained results; changed inputs require a new key.
        """
        if not isinstance(requests, list) or not requests or len(requests) > 1000:
            raise ValidationError(_("Supply between 1 and 1000 document requests."))
        keys = [item.get("key") for item in requests if isinstance(item, dict)]
        if (len(keys) != len(requests) or any(not isinstance(key, str) or not key.strip() for key in keys)
                or len(set(keys)) != len(keys)):
            raise ValidationError(_("Document request keys must be nonempty and unique."))
        results = []
        for request in requests:
            try:
                with self.env.cr.savepoint():
                    values = request.get("values")
                    if not isinstance(values, dict) or values.get("export_type") not in DOCUMENT_TYPES:
                        raise ValidationError(_("Select an independent payroll document type."))
                    values = dict(values)
                    if "request_key" in values:
                        raise ValidationError(_("Supply the request key in the package key field."))
                    digest = hashlib.sha256(_canonical_json_bytes(values)).hexdigest()
                    company_id = values.get("company_id") or self.env.company.id
                    export = self.search([("company_id", "=", company_id),
                                          ("request_key", "=", request["key"])], limit=1)
                    if export:
                        if export.request_sha256 != digest:
                            raise ValidationError(_("Request key reused with different input; use a new key."))
                    else:
                        values["request_key"] = request["key"]
                        export = self.create(values)
                        export.with_context(lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL).write(
                            {"request_sha256": digest})
                        export.action_prepare()
                    results.append({
                        "key": request["key"], "export_id": export.id,
                        "status": "prepared" if export.state == "prepared" else "needs_review",
                        "attachment_id": export.attachment_id.id or None,
                        "sha256": export.sha256 or None,
                        "exception": export.exception_details or None,
                    })
            except (ValueError, TypeError, UserError, ValidationError) as exc:
                results.append({"key": request["key"], "status": "needs_review", "exception": str(exc)})
        return results

    def action_prepare(self):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(_("Only a draft export can be prepared."))
        independent_document = self.export_type in DOCUMENT_TYPES
        if not self.payslip_ids and not independent_document:
            raise UserError(_("Select at least one finalized immutable payslip."))
        if self.supersedes_id and self.supersedes_id.state not in {"prepared", "reviewed"}:
            raise UserError(_("The predecessor must still be prepared or reviewed."))
        prepared_at = self._preparation_timestamp()
        if independent_document:
            artifact, errors, included, metadata = self._prepare_independent_document(prepared_at)
        elif self.export_type == "DECSAL":
            artifact, errors, included, metadata = self._prepare_decsal(prepared_at)
        elif self.export_type == "DECSAL_REVIEW":
            artifact, errors, included, metadata = self._prepare_decsal(
                prepared_at, submission_eligible=False
            )
        elif self.export_type == "RTS_REVIEW":
            artifact, errors, included, metadata = self._prepare_rts()
        elif self.export_type == "ECSP_PREPARATION":
            artifact, errors, included, metadata = self._prepare_ecsp()
        else:
            raise UserError(_("Unsupported payroll export type."))
        if artifact is None:
            return self._preparation_failure(errors, metadata)

        digest = hashlib.sha256(artifact).hexdigest()
        filename = "%s-%s-v%s-%s.%s" % (
            self.export_type.lower(),
            self.date_from,
            self.version,
            digest[:12],
            metadata["extension"],
        )
        attachment = self.env["ir.attachment"].with_context(
            lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL
        ).create(
            {
                "name": filename,
                "type": "binary",
                "datas": base64.b64encode(artifact),
                "mimetype": metadata["mimetype"],
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        excluded = len(self.payslip_ids) - included
        details = "\n".join(sorted(set(errors))) or False
        self.with_context(
            lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL
        ).write(
            {
                "attachment_id": attachment.id,
                "sha256": digest,
                "source_format": metadata["format"],
                "source_version": metadata["version"],
                "source_url": metadata["url"],
                "prepared_at": prepared_at,
                "prepared_by_id": self.env.user.id,
                "exception_details": details,
                "included_payslip_count": included,
                "excluded_payslip_count": excluded,
                "state": "prepared",
            }
        )
        if self.supersedes_id:
            predecessor = self.supersedes_id
            if predecessor.state not in {"prepared", "reviewed"}:
                raise UserError(
                    _("The predecessor must still be prepared or reviewed.")
                )
            predecessor.with_context(
                lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL
            ).write(
                {"state": "superseded", "superseded_by_id": self.id}
            )
        if errors:
            return self._notification(
                _(
                    "Artifact prepared with %(included)s included and %(excluded)s excluded payslips.",
                    included=included,
                    excluded=excluded,
                ),
                warning=True,
            )
        return self._notification(_("Immutable payroll artifact prepared."))

    def action_mark_reviewed(self):
        raise UserError(
            _(
                "Professional review is a separate workflow. The tenant "
                "accounting agent may prepare this artifact but cannot mark "
                "it reviewed."
            )
        )

    def action_new_version(self):
        self.ensure_one()
        if self.state not in {"prepared", "reviewed"}:
            raise UserError(_("Create a new version from a prepared or reviewed export."))
        if self.superseded_by_id:
            raise UserError(_("This export already has a successor version."))
        successor = self.search(
            [("supersedes_id", "=", self.id), ("state", "=", "draft")],
            order="version desc, id desc",
            limit=1,
        )
        if not successor:
            successor = self.with_context(
                lu_payroll_export_internal=_LU_PAYROLL_EXPORT_INTERNAL
            ).create(
                {
                    "company_id": self.company_id.id,
                    "export_type": self.export_type,
                    "date_from": self.date_from,
                    "date_to": self.date_to,
                    "payslip_ids": [(6, 0, self.payslip_ids.ids)],
                    "ccss_employer_matricule": self.ccss_employer_matricule,
                    "seculine_id": self.seculine_id,
                    "authority_employer_identifier": self.authority_employer_identifier,
                    "document_payload_json": self.document_payload_json,
                    "document_evidence_json": self.document_evidence_json,
                    "supersedes_id": self.id,
                    "version": self.version + 1,
                }
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Payroll export version"),
            "res_model": self._name,
            "res_id": successor.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_download(self):
        self.ensure_one()
        if not self.attachment_id:
            raise UserError(_("No prepared artifact is available."))
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % self.attachment_id.id,
            "target": "self",
        }


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    def _lu_protect_payroll_exports(self):
        if (
            self.env.context.get("lu_payroll_export_internal")
            is _LU_PAYROLL_EXPORT_INTERNAL
            or not self
        ):
            return
        protected = self.env["eisledger.lu.payroll.export"].sudo().search_count(
            [
                ("attachment_id", "in", self.ids),
                ("state", "in", ("prepared", "reviewed", "superseded")),
            ],
            limit=1,
        )
        if protected:
            raise UserError(_("A prepared Luxembourg payroll artifact is immutable."))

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
            self._lu_protect_payroll_exports()
        return super().write(values)

    def unlink(self):
        self._lu_protect_payroll_exports()
        return super().unlink()
