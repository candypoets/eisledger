"""Append-only reconciliation of finalized payroll to later CCSS statements."""

from __future__ import annotations

import hashlib
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from psycopg2 import IntegrityError

from ..services.fingerprints import canonical_json
from .lu_engine import LU_CCSS_CALCULATION_STATEMENT_TYPES


_LU_CCSS_RECONCILIATION_INTERNAL = object()


def _is_internal(recordset):
    return (
        recordset.env.context.get("lu_ccss_reconciliation_internal")
        is _LU_CCSS_RECONCILIATION_INTERNAL
    )


def _normalise_note(value, label, *, required=True):
    if value in (None, False):
        if required:
            raise ValidationError(_("%(label)s is required.", label=label))
        return None
    if not isinstance(value, str):
        raise ValidationError(_("%(label)s must be text.", label=label))
    note = value.strip()
    if any(character in note for character in "\x00"):
        raise ValidationError(_("%(label)s contains an invalid character.", label=label))
    if required and len(note) < 10:
        raise ValidationError(
            _("%(label)s must contain a substantive explanation.", label=label)
        )
    if note and not required and len(note) < 10:
        raise ValidationError(
            _("%(label)s must contain a substantive explanation.", label=label)
        )
    return note or None


class LuxembourgCcssReconciliation(models.Model):
    _name = "eisledger.lu.ccss.reconciliation"
    _description = "Immutable Post-finalization CCSS Reconciliation"
    _order = "payslip_id, version desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True)
    payslip_id = fields.Many2one(
        "hr.payslip",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    authority_document_id = fields.Many2one(
        "eisledger.authority.document",
        string="Recorded CCSS statement projection",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    note = fields.Text(required=True, readonly=True)
    version = fields.Integer(required=True, readonly=True)
    supersedes_id = fields.Many2one(
        "eisledger.lu.ccss.reconciliation",
        readonly=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    superseded_by_ids = fields.One2many(
        "eisledger.lu.ccss.reconciliation",
        "supersedes_id",
        string="Later reconciliation versions",
        readonly=True,
    )
    supersession_reason = fields.Text(readonly=True)
    recorded_at = fields.Datetime(required=True, readonly=True, index=True)
    recorded_by_id = fields.Many2one(
        "res.users", required=True, readonly=True, ondelete="restrict"
    )
    payload_json = fields.Text(required=True, readonly=True)
    payload_sha256 = fields.Char(required=True, readonly=True, index=True)

    _sql_constraints = [
        (
            "payslip_version_unique",
            "unique(payslip_id, version)",
            "A CCSS reconciliation version must be unique for its payslip.",
        ),
        (
            "single_direct_successor",
            "unique(supersedes_id)",
            "A CCSS reconciliation can have only one direct successor.",
        ),
        (
            "version_positive",
            "CHECK(version >= 1)",
            "A CCSS reconciliation version must be positive.",
        ),
    ]

    @api.model
    def _statement_payload(self, document):
        return {
            "id": document.id,
            "authority": document.authority,
            "document_type": document.document_type,
            "accounting_domain": document.accounting_domain,
            "effective_from": document.effective_from,
            "effective_to": document.effective_to,
            "source_message_id": document.source_message_id,
            "archive_path": document.archive_path,
            "source_key": document.source_key,
            "source_sha256": document.source_sha256,
            "document_digest": document.document_digest,
            "fact_digests": sorted(document.fact_ids.mapped("fact_digest")),
        }

    @api.model
    def _payload(
        self,
        payslip,
        document,
        note,
        version,
        recorded_at,
        recorded_by_id,
        supersedes=None,
        supersession_reason=None,
    ):
        return {
            "schema_version": 1,
            "kind": "eisledger_lu_post_finalization_ccss_reconciliation",
            "payslip": {
                "id": payslip.id,
                "number": payslip.number or None,
                "company_id": payslip.company_id.id,
                "employee_id": payslip.employee_id.id,
                "date_from": payslip.date_from,
                "date_to": payslip.date_to,
                "input_digest": payslip.lu_input_digest,
                "output_digest": payslip.lu_output_digest,
                "snapshot_sha256": hashlib.sha256(
                    (payslip.lu_snapshot or "").encode("utf-8")
                ).hexdigest(),
                "original_ccss_reconciliation_status": (
                    payslip.lu_ccss_reconciliation_status
                ),
            },
            "version": version,
            "statement": self._statement_payload(document),
            "note": note,
            "recorded_at": recorded_at,
            "recorded_by_id": recorded_by_id,
            "supersedes": (
                {
                    "id": supersedes.id,
                    "version": supersedes.version,
                    "payload_sha256": supersedes.payload_sha256,
                }
                if supersedes
                else None
            ),
            "supersession_reason": supersession_reason,
        }

    def _expected_payload(self):
        self.ensure_one()
        return self._payload(
            self.payslip_id,
            self.authority_document_id,
            self.note,
            self.version,
            self.recorded_at,
            self.recorded_by_id.id,
            self.supersedes_id,
            self.supersession_reason or None,
        )

    def _assert_integrity(self):
        for reconciliation in self:
            try:
                payload = json.loads(reconciliation.payload_json or "")
            except (TypeError, json.JSONDecodeError) as error:
                raise ValidationError(
                    _("The retained CCSS reconciliation payload is not valid JSON.")
                ) from error
            canonical = canonical_json(payload)
            expected = canonical_json(reconciliation._expected_payload())
            actual_sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if (
                canonical != reconciliation.payload_json
                or canonical != expected
                or actual_sha256 != reconciliation.payload_sha256
            ):
                raise ValidationError(
                    _("The retained CCSS reconciliation failed its integrity check.")
                )
        return True

    def _audit_snapshot(self):
        self.ensure_one()
        self._assert_integrity()
        return {
            "id": self.id,
            "version": self.version,
            "active": not bool(self.superseded_by_ids),
            "payload_sha256": self.payload_sha256,
            "payload": json.loads(self.payload_json),
            "statement_is_active_for_period": (
                self.authority_document_id._is_active_recorded_for_period(
                    self.payslip_id.date_from, self.payslip_id.date_to
                )
            ),
        }

    @api.model_create_multi
    def create(self, values_list):
        if not _is_internal(self):
            raise UserError(
                _(
                    "Use Record post-finalization CCSS reconciliation; these "
                    "records are generated and immutable."
                )
            )
        for values in values_list:
            payload_json = values.get("payload_json") or ""
            try:
                parsed = json.loads(payload_json)
            except (TypeError, json.JSONDecodeError) as error:
                raise ValidationError(
                    _("The CCSS reconciliation payload is not valid JSON.")
                ) from error
            if canonical_json(parsed) != payload_json:
                raise ValidationError(
                    _("The CCSS reconciliation payload is not canonical JSON.")
                )
            expected_sha256 = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
            if values.get("payload_sha256") != expected_sha256:
                raise ValidationError(
                    _("The CCSS reconciliation payload digest does not match.")
                )
        records = super().create(values_list)
        records._assert_integrity()
        return records

    def write(self, values):
        raise UserError(_("Recorded CCSS reconciliations are immutable."))

    def unlink(self):
        raise UserError(_("Recorded CCSS reconciliations are immutable."))

    def copy(self, default=None):
        raise UserError(_("Recorded CCSS reconciliations cannot be copied."))

    @api.model
    def _current_for_payslip(self, payslip):
        current = self.search(
            [
                ("payslip_id", "=", payslip.id),
                ("superseded_by_ids", "=", False),
            ],
            order="version desc, id desc",
            limit=2,
        )
        if len(current) > 1:
            raise ValidationError(
                _("The payslip has multiple active CCSS reconciliation versions.")
            )
        if current:
            current._assert_integrity()
        return current[:1]

    @api.model
    def _validate_statement(self, payslip, document):
        if not document or not document.exists():
            raise ValidationError(_("A recorded CCSS statement projection is required."))
        if document.company_id != payslip.company_id:
            raise ValidationError(_("The CCSS statement belongs to another company."))
        if document.authority != "ccss":
            raise ValidationError(
                _("The reconciliation statement must be classified as CCSS correspondence.")
            )
        if document.accounting_domain not in {"payroll_social", "payroll"}:
            raise ValidationError(
                _("The CCSS statement must be classified in the payroll domain.")
            )
        if document.document_type not in LU_CCSS_CALCULATION_STATEMENT_TYPES:
            raise ValidationError(
                _("The authority projection is not a recognized CCSS calculation statement.")
            )
        if document.employee_ids and payslip.employee_id not in document.employee_ids:
            raise ValidationError(_("The CCSS statement does not cover this employee."))
        if (
            document.effective_from
            and document.effective_from > payslip.date_from
        ) or (document.effective_to and document.effective_to < payslip.date_to):
            raise ValidationError(
                _("The CCSS statement does not cover the complete payroll period.")
            )
        if not document._is_active_recorded_for_period(
            payslip.date_from, payslip.date_to
        ):
            raise ValidationError(
                _(
                    "The CCSS statement is not the latest recorded correction "
                    "covering this payroll period."
                )
            )

    @api.model
    def record_for_payslip(
        self,
        payslip_id,
        authority_document_id,
        note,
        supersession_reason=None,
    ):
        """Append or idempotently reuse a reconciliation and return its ID."""

        if isinstance(payslip_id, bool) or not isinstance(payslip_id, int):
            raise ValidationError(_("The payslip ID must be a positive integer."))
        if isinstance(authority_document_id, bool) or not isinstance(
            authority_document_id, int
        ):
            raise ValidationError(
                _("The authority-document ID must be a positive integer.")
            )
        payslip = self.env["hr.payslip"].browse(payslip_id).exists()
        document = self.env["eisledger.authority.document"].browse(
            authority_document_id
        ).exists()
        if len(payslip) != 1:
            raise ValidationError(_("The payroll payslip does not exist."))
        if len(document) != 1:
            raise ValidationError(_("The authority document does not exist."))
        if (
            payslip.state != "done"
            or not payslip.lu_history_locked
            or not payslip._uses_lu_statutory_engine()
        ):
            raise ValidationError(
                _("Post-finalization CCSS reconciliation requires a locked statutory payslip.")
            )
        if payslip.credit_note or payslip.lu_correction_kind == "reversal":
            raise ValidationError(
                _("A reversal must not inherit or record the original CCSS reconciliation.")
            )
        if payslip.lu_ccss_reconciliation_status != "prepared_pending_statement":
            raise ValidationError(
                _(
                    "Post-finalization reconciliation is available only when the "
                    "locked calculation recorded that the CCSS statement was pending."
                )
            )

        normalised_note = _normalise_note(note, _("Reconciliation note"))
        normalised_reason = _normalise_note(
            supersession_reason, _("Supersession reason"), required=False
        )
        self._validate_statement(payslip, document)
        current = self._current_for_payslip(payslip)
        if current and (
            current.authority_document_id == document
            and current.note == normalised_note
        ):
            if normalised_reason and normalised_reason != current.supersession_reason:
                raise ValidationError(
                    _(
                        "This exact reconciliation already exists with a different "
                        "version reason."
                    )
                )
            return current.id
        if current and not normalised_reason:
            raise ValidationError(
                _("A new reconciliation version requires a supersession reason.")
            )
        if not current and normalised_reason:
            raise ValidationError(
                _("The first reconciliation version cannot have a supersession reason.")
            )

        version = current.version + 1 if current else 1
        recorded_at = fields.Datetime.now()
        payload = self._payload(
            payslip,
            document,
            normalised_note,
            version,
            recorded_at,
            self.env.user.id,
            current,
            normalised_reason,
        )
        payload_json = canonical_json(payload)
        values = {
            "name": "%s — CCSS reconciliation v%s" % (
                payslip.number or payslip.name,
                version,
            ),
            "payslip_id": payslip.id,
            "company_id": payslip.company_id.id,
            "employee_id": payslip.employee_id.id,
            "authority_document_id": document.id,
            "note": normalised_note,
            "version": version,
            "supersedes_id": current.id or False,
            "supersession_reason": normalised_reason or False,
            "recorded_at": recorded_at,
            "recorded_by_id": self.env.user.id,
            "payload_json": payload_json,
            "payload_sha256": hashlib.sha256(payload_json.encode("utf-8")).hexdigest(),
        }
        try:
            with self.env.cr.savepoint():
                record = self.with_context(
                    lu_ccss_reconciliation_internal=_LU_CCSS_RECONCILIATION_INTERNAL
                ).create(values)
        except IntegrityError:
            # Concurrent workers may race on the same payslip/version.  Accept
            # only the exact winning semantic record; never conceal divergence.
            winner = self._current_for_payslip(payslip)
            if winner and (
                winner.authority_document_id == document
                and winner.note == normalised_note
                and winner.supersession_reason == normalised_reason
            ):
                return winner.id
            raise ValidationError(
                _("A different CCSS reconciliation version was recorded concurrently.")
            )
        return record.id


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    lu_ccss_reconciliation_record_ids = fields.One2many(
        "eisledger.lu.ccss.reconciliation",
        "payslip_id",
        string="Post-finalization CCSS reconciliations",
        readonly=True,
        copy=False,
    )

    def _lu_current_ccss_reconciliation(self):
        self.ensure_one()
        return self.env["eisledger.lu.ccss.reconciliation"]._current_for_payslip(
            self
        )

    def record_lu_ccss_reconciliation(
        self, authority_document_id, note, supersession_reason=None
    ):
        """RPC-safe convenience method for the tenant accounting agent."""

        self.ensure_one()
        return self.env["eisledger.lu.ccss.reconciliation"].record_for_payslip(
            self.id,
            authority_document_id,
            note,
            supersession_reason=supersession_reason,
        )
