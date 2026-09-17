from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from psycopg2 import IntegrityError


SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
SLUG_RE = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
MIMETYPE_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9!#$&^_.+~-]*/[A-Za-z0-9][A-Za-z0-9!#$&^_.+~-]*$"
)


def _canonical_json(value):
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValidationError(_("The authority fact cannot be represented as JSON.")) from exc


def _canonical_digest(value):
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _parse_json(value):
    try:
        return json.loads(
            value,
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=lambda constant: (_ for _ in ()).throw(
                ValueError("non-finite JSON number: %s" % constant)
            ),
        )
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValidationError(_("The authority fact contains invalid JSON.")) from exc


def _date_json(value):
    return value.isoformat() if value else None


def _normalise_record_id(value, label, *, required=False):
    if value in (None, False):
        if required:
            raise ValidationError(_("%(label)s is required.", label=label))
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(_("%(label)s must be a positive record ID.", label=label))
    return value


def _normalise_record_ids(value, label):
    if not isinstance(value, list):
        raise ValidationError(_("%(label)s must be a list of record IDs.", label=label))
    return sorted(
        {
            _normalise_record_id(item, label, required=True)
            for item in value
        }
    )


def _normalise_optional_text(value, label):
    if value in (None, False):
        return None
    if not isinstance(value, str):
        raise ValidationError(_("%(label)s must be text.", label=label))
    return value or None


def _normalise_date(value, label):
    if value in (None, False):
        return None
    try:
        parsed = fields.Date.to_date(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(_("%(label)s is not a valid date.", label=label)) from exc
    if not parsed:
        raise ValidationError(_("%(label)s is not a valid date.", label=label))
    return parsed.isoformat()


def _normalise_datetime(value, label, *, required=False):
    if value in (None, False):
        if required:
            raise ValidationError(_("%(label)s is required.", label=label))
        return None
    try:
        # Mail metadata carries ISO-8601 offsets. Convert an explicit offset to
        # Odoo UTC, never reinterpret it as the server/local timezone. Legacy
        # naive Odoo datetimes retain their existing UTC convention.
        if isinstance(value, str) and "T" in value:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            parsed = fields.Datetime.to_datetime(value)
        if parsed and parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError) as exc:
        raise ValidationError(_("%(label)s is not a valid date and time.", label=label)) from exc
    if not parsed:
        raise ValidationError(_("%(label)s is not a valid date and time.", label=label))
    return parsed.isoformat(timespec="seconds")


class AuthorityDocument(models.Model):
    """Projection of an authority document retained in the tenant archive.

    Odoo intentionally stores neither a second upload channel nor a second copy of
    the source bytes.  ``archive_path`` and ``source_sha256`` identify the exact
    attachment preserved by the tenant mailbox/archive workflow.
    """

    _name = "eisledger.authority.document"
    _description = "Authority Correspondence Evidence"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="restrict",
    )
    authority = fields.Selection(
        [
            ("acd", "Administration des contributions directes (ACD)"),
            ("ccss", "Centre commun de la sécurité sociale (CCSS)"),
            ("cns", "Caisse nationale de santé (CNS)"),
            ("aaa", "Association d'assurance accident (AAA)"),
            ("adem", "Agence pour le développement de l'emploi (ADEM)"),
            ("cnap", "Caisse nationale d'assurance pension (CNAP)"),
            ("cae", "Caisse pour l'avenir des enfants (CAE)"),
            ("itm", "Inspection du travail et des mines (ITM)"),
            ("other", "Other authority"),
        ],
        required=True,
        index=True,
    )
    document_type = fields.Char(
        required=True,
        index=True,
        help="Extensible lowercase slug describing the document by substance.",
    )
    accounting_domain = fields.Selection(
        [
            ("payroll_social", "Payroll and social security"),
            ("direct_tax", "Direct tax"),
            ("indirect_tax", "VAT and indirect tax"),
            ("general_accounting", "General accounting"),
            ("employment", "Employment"),
            ("corporate_legal", "Corporate and legal"),
            ("other", "Other"),
        ],
        required=True,
        default="payroll_social",
        index=True,
    )

    # The mailbox/archive is authoritative.  These fields are an immutable
    # projection of its provenance; they do not authenticate the purported issuer.
    source_message_id = fields.Char(
        string="Email Message-ID",
        required=True,
        index=True,
        copy=False,
    )
    archive_path = fields.Char(
        required=True,
        copy=False,
        help="Tenant-workspace-relative path of the preserved attachment.",
    )
    source_key = fields.Char(
        required=True,
        readonly=True,
        copy=False,
        index=True,
        help="Stable key derived from the Message-ID and archive-relative path.",
    )
    source_sha256 = fields.Char(
        string="Archived attachment SHA-256",
        required=True,
        copy=False,
        index=True,
    )
    source_filename = fields.Char(required=True, copy=False)
    source_mimetype = fields.Char(required=True, copy=False)

    received_at = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    issued_date = fields.Date(index=True)
    effective_from = fields.Date(index=True)
    effective_to = fields.Date(index=True)
    authority_reference = fields.Char(index=True)
    response_deadline = fields.Date(index=True)
    parser_name = fields.Char(
        help="Extractor/parser identifier, or 'manual' for reviewed manual extraction."
    )
    parser_version = fields.Char()
    classification_notes = fields.Text(
        help="Classification context only; the projection does not authenticate the issuer."
    )

    employee_ids = fields.Many2many(
        "hr.employee",
        "eisledger_authority_document_employee_rel",
        "document_id",
        "employee_id",
        string="Affected employees",
    )
    fact_ids = fields.One2many(
        "eisledger.authority.fact",
        "document_id",
        string="Extracted facts",
        copy=False,
    )
    supersedes_id = fields.Many2one(
        "eisledger.authority.document",
        string="Corrects or supersedes",
        copy=False,
        index=True,
        ondelete="restrict",
    )
    supersession_reason = fields.Text(
        help="Why the later authority correspondence corrects or replaces the earlier evidence."
    )
    superseded_by_ids = fields.One2many(
        "eisledger.authority.document",
        "supersedes_id",
        string="Later corrections",
        readonly=True,
    )

    state = fields.Selection(
        [("draft", "Draft projection"), ("recorded", "Recorded evidence")],
        required=True,
        default="draft",
        readonly=True,
        copy=False,
        index=True,
    )
    recorded_at = fields.Datetime(readonly=True, copy=False)
    recorded_by_id = fields.Many2one(
        "res.users", readonly=True, copy=False, ondelete="restrict"
    )
    document_digest = fields.Char(readonly=True, copy=False, index=True)

    _sql_constraints = [
        (
            "source_key_company_unique",
            "unique(company_id, source_key)",
            "This archived authority attachment already has an evidence projection.",
        ),
        (
            "single_direct_superseder",
            "unique(supersedes_id)",
            "An authority evidence document already has a direct correction.",
        ),
    ]

    _INGEST_FIELDS = {
        "name",
        "company_id",
        "authority",
        "document_type",
        "accounting_domain",
        "source_message_id",
        "archive_path",
        "source_sha256",
        "source_filename",
        "source_mimetype",
        "received_at",
        "issued_date",
        "effective_from",
        "effective_to",
        "authority_reference",
        "response_deadline",
        "parser_name",
        "parser_version",
        "classification_notes",
        "supersedes_id",
        "supersession_reason",
    }
    _INGEST_REQUIRED_FIELDS = {
        "name",
        "authority",
        "document_type",
        "accounting_domain",
        "source_message_id",
        "archive_path",
        "source_sha256",
        "source_filename",
        "source_mimetype",
        "received_at",
    }

    @staticmethod
    def _normalise_message_id(value):
        if not isinstance(value, str):
            raise ValidationError(_("A stable email Message-ID is required."))
        message_id = value.strip()
        if not message_id or any(character in message_id for character in "\r\n\x00"):
            raise ValidationError(_("A stable email Message-ID is required."))
        return message_id

    @staticmethod
    def _normalise_archive_path(value):
        if not isinstance(value, str):
            raise ValidationError(_("The archive path must be a safe relative POSIX path."))
        archive_path = value.strip()
        if (
            not archive_path
            or archive_path.startswith("/")
            or "\\" in archive_path
            or any(character in archive_path for character in "\r\n\x00")
        ):
            raise ValidationError(_("The archive path must be a safe relative POSIX path."))
        parts = PurePosixPath(archive_path).parts
        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise ValidationError(_("The archive path must be a safe relative POSIX path."))
        normalised = "/".join(parts)
        if normalised != archive_path or len(parts) < 2 or parts[0] != "archive":
            raise ValidationError(
                _("The archive path must be normalized and begin with archive/.")
            )
        return normalised

    @staticmethod
    def _normalise_filename(value):
        if not isinstance(value, str):
            raise ValidationError(_("The archived source filename is required."))
        filename = value.strip()
        if (
            not filename
            or filename in {".", ".."}
            or "/" in filename
            or "\\" in filename
            or any(character in filename for character in "\r\n\x00")
        ):
            raise ValidationError(_("The archived source filename is invalid."))
        return filename

    @staticmethod
    def _normalise_mimetype(value):
        if not isinstance(value, str):
            raise ValidationError(_("The archived source MIME type is required."))
        mimetype = value.strip().lower()
        if not MIMETYPE_RE.fullmatch(mimetype):
            raise ValidationError(_("The archived source MIME type is invalid."))
        return mimetype

    @classmethod
    def _make_source_key(cls, message_id, archive_path):
        return "email:" + _canonical_digest(
            {"archive_path": archive_path, "message_id": message_id}
        )

    @classmethod
    def _prepare_identity_values(cls, values):
        values = dict(values)
        if "source_key" in values:
            raise UserError(_("The authority evidence source key is generated by Odoo."))
        message_id = cls._normalise_message_id(values.get("source_message_id"))
        archive_path = cls._normalise_archive_path(values.get("archive_path"))
        source_sha256_value = values.get("source_sha256")
        source_sha256 = (
            source_sha256_value.strip()
            if isinstance(source_sha256_value, str)
            else ""
        )
        if not SHA256_RE.fullmatch(source_sha256):
            raise ValidationError(
                _("The archived attachment digest must be a lowercase SHA-256 value.")
            )
        values.update(
            {
                "source_message_id": message_id,
                "archive_path": archive_path,
                "source_key": cls._make_source_key(message_id, archive_path),
                "source_sha256": source_sha256,
            }
        )
        if "source_filename" in values:
            values["source_filename"] = cls._normalise_filename(
                values["source_filename"]
            )
        if "source_mimetype" in values:
            values["source_mimetype"] = cls._normalise_mimetype(
                values["source_mimetype"]
            )
        return values

    @api.model_create_multi
    def create(self, values_list):
        prepared = []
        for incoming in values_list:
            if incoming.get("state", "draft") != "draft" or any(
                key in incoming
                for key in ("recorded_at", "recorded_by_id", "document_digest")
            ):
                raise UserError(_("Use Record Evidence to lock an authority document."))
            values = dict(incoming)
            values.pop("state", None)
            prepared.append(self._prepare_identity_values(values))
        return super().create(prepared)

    def write(self, values):
        if any(document.state == "recorded" for document in self):
            raise UserError(
                _("Recorded authority evidence is immutable; create a linked correction.")
            )
        if any(
            key in values
            for key in (
                "state",
                "source_key",
                "recorded_at",
                "recorded_by_id",
                "document_digest",
            )
        ):
            raise UserError(_("Use Record Evidence to lock an authority document."))
        prepared = dict(values)
        if {"source_message_id", "archive_path", "source_sha256"}.intersection(values):
            if len(self) != 1:
                raise UserError(
                    _("Edit archived source identity on one authority document at a time.")
                )
            identity = {
                "source_message_id": values.get(
                    "source_message_id", self[:1].source_message_id
                ),
                "archive_path": values.get("archive_path", self[:1].archive_path),
                "source_sha256": values.get("source_sha256", self[:1].source_sha256),
            }
            prepared.update(self._prepare_identity_values(identity))
        if "source_filename" in values:
            prepared["source_filename"] = self._normalise_filename(
                values["source_filename"]
            )
        if "source_mimetype" in values:
            prepared["source_mimetype"] = self._normalise_mimetype(
                values["source_mimetype"]
            )
        result = super().write(prepared)
        self.fact_ids._refresh_snapshot()
        return result

    def unlink(self):
        if any(document.state == "recorded" for document in self):
            raise UserError(
                _("Recorded authority evidence is retained; record a linked correction.")
            )
        return super().unlink()

    def _latest_recorded_correction_for_period(self, date_from=None, date_to=None):
        """Return the last recorded version in this correction chain that applies.

        Draft corrections never displace recorded evidence.  A recorded correction
        displaces an ancestor for every period it overlaps.  This preserves
        historical use of an effective-dated ancestor while failing closed for a
        correction that begins or ends inside a payroll period.

        The database permits only one direct successor.  The explicit cycle and
        branch checks below nevertheless fail closed if legacy or manually altered
        data violates that invariant.
        """

        self.ensure_one()
        period_from = fields.Date.to_date(date_from) if date_from else None
        period_to = fields.Date.to_date(date_to) if date_to else None
        if period_from and period_to and period_to < period_from:
            raise ValidationError(
                _("The authority-evidence lookup period is not chronological.")
            )

        def applies(document):
            if not period_from and not period_to:
                return True
            return bool(
                (
                    not period_to
                    or not document.effective_from
                    or document.effective_from <= period_to
                )
                and (
                    not period_from
                    or not document.effective_to
                    or document.effective_to >= period_from
                )
            )

        latest = self.browse()
        cursor = self
        seen_ids = set()
        while cursor:
            if cursor.id in seen_ids:
                raise ValidationError(
                    _("The authority evidence correction chain is recursive.")
                )
            seen_ids.add(cursor.id)
            if cursor.state == "recorded" and applies(cursor):
                latest = cursor
            successors = cursor.superseded_by_ids.filtered(
                lambda document: document.state == "recorded"
            )
            if len(successors) > 1:
                raise ValidationError(
                    _("The authority evidence correction chain has multiple recorded successors.")
                )
            cursor = successors[:1]
        return latest

    def _is_active_recorded_for_period(self, date_from=None, date_to=None):
        """Whether this exact recorded version is the applicable chain tip."""

        self.ensure_one()
        return bool(
            self.state == "recorded"
            and self._latest_recorded_correction_for_period(date_from, date_to) == self
        )

    @api.constrains("document_type")
    def _check_document_type(self):
        for document in self:
            if not SLUG_RE.fullmatch(document.document_type or ""):
                raise ValidationError(
                    _("The authority document type must be a lowercase extensible slug.")
                )

    @api.constrains("effective_from", "effective_to")
    def _check_effective_dates(self):
        for document in self:
            if (
                document.effective_from
                and document.effective_to
                and document.effective_to < document.effective_from
            ):
                raise ValidationError(_("The effective end precedes the effective start."))

    @api.constrains("parser_name", "parser_version")
    def _check_parser_identity(self):
        for document in self:
            if bool(document.parser_name) != bool(document.parser_version):
                raise ValidationError(
                    _("Parser name and parser version must be supplied together.")
                )

    @api.constrains(
        "company_id",
        "employee_ids",
        "supersedes_id",
        "supersession_reason",
        "authority",
        "accounting_domain",
        "document_type",
    )
    def _check_company_links(self):
        for document in self:
            foreign_employees = document.employee_ids.filtered(
                lambda employee: employee.company_id != document.company_id
            )
            if foreign_employees:
                raise ValidationError(
                    _("Every affected employee must belong to the evidence company.")
                )
            if document.supersedes_id:
                if document.supersedes_id == document:
                    raise ValidationError(_("A document cannot supersede itself."))
                if document.supersedes_id.company_id != document.company_id:
                    raise ValidationError(
                        _("A correction cannot supersede another company's evidence.")
                    )
                if document.supersedes_id.state != "recorded":
                    raise ValidationError(
                        _("A correction may only supersede recorded authority evidence.")
                    )
                if document.supersedes_id.authority != document.authority:
                    raise ValidationError(
                        _("A correction must come from the same classified authority.")
                    )
                if (
                    document.supersedes_id.accounting_domain
                    != document.accounting_domain
                ):
                    raise ValidationError(
                        _("A correction must remain in the same accounting domain.")
                    )
                if not document.supersession_reason:
                    raise ValidationError(
                        _("A linked correction requires a supersession reason.")
                    )
                if (
                    document.supersedes_id.document_type != document.document_type
                    and len(document.supersession_reason.strip()) < 10
                ):
                    raise ValidationError(
                        _(
                            "Changing document type in a correction requires an explicit justification."
                        )
                    )
            elif document.supersession_reason:
                raise ValidationError(
                    _("A supersession reason requires a document being superseded.")
                )

    def _record_payload(self, employee_ids):
        self.ensure_one()
        facts = self.fact_ids.sorted(
            key=lambda fact: (
                fact.fact_key,
                fact.employee_id.id,
                fact.valid_from or fields.Date.from_string("0001-01-01"),
                fact.id,
            )
        )
        return {
            "schema_version": 1,
            "name": self.name,
            "company_id": self.company_id.id,
            "authority": self.authority,
            "document_type": self.document_type,
            "accounting_domain": self.accounting_domain,
            "source_message_id": self.source_message_id,
            "archive_path": self.archive_path,
            "source_key": self.source_key,
            "source_sha256": self.source_sha256,
            "source_filename": self.source_filename,
            "source_mimetype": self.source_mimetype,
            "received_at": _date_json(self.received_at),
            "issued_date": _date_json(self.issued_date),
            "effective_from": _date_json(self.effective_from),
            "effective_to": _date_json(self.effective_to),
            "authority_reference": self.authority_reference or None,
            "response_deadline": _date_json(self.response_deadline),
            "parser_name": self.parser_name or None,
            "parser_version": self.parser_version or None,
            "classification_notes": self.classification_notes or None,
            "employee_ids": sorted(employee_ids),
            "supersedes_digest": self.supersedes_id.document_digest or None,
            "supersession_reason": self.supersession_reason or None,
            "fact_digests": [fact.fact_digest for fact in facts],
        }

    def _ingest_semantic_payload(self):
        """Return the complete normalized meaning of this ingestible projection."""

        self.ensure_one()
        facts = [fact._ingest_semantic_payload() for fact in self.fact_ids]
        facts.sort(key=_canonical_json)
        employee_ids = sorted(
            set(self.employee_ids.ids)
            | {
                fact.employee_id.id
                for fact in self.fact_ids
                if fact.employee_id
            }
        )
        return {
            "schema_version": 1,
            "name": self.name,
            "company_id": self.company_id.id,
            "authority": self.authority,
            "document_type": self.document_type,
            "accounting_domain": self.accounting_domain,
            "source_message_id": self.source_message_id,
            "archive_path": self.archive_path,
            "source_sha256": self.source_sha256,
            "source_filename": self.source_filename,
            "source_mimetype": self.source_mimetype,
            "received_at": _date_json(self.received_at),
            "issued_date": _date_json(self.issued_date),
            "effective_from": _date_json(self.effective_from),
            "effective_to": _date_json(self.effective_to),
            "authority_reference": self.authority_reference or None,
            "response_deadline": _date_json(self.response_deadline),
            "parser_name": self.parser_name or None,
            "parser_version": self.parser_version or None,
            "classification_notes": self.classification_notes or None,
            "employee_ids": employee_ids,
            "supersedes_id": self.supersedes_id.id or None,
            "supersession_reason": self.supersession_reason or None,
            "facts": facts,
        }

    @api.model
    def _normalise_ingest_payload(self, payload, values):
        incoming_facts = payload.get("facts", [])
        if not isinstance(incoming_facts, list):
            raise ValidationError(_("facts must be a list of objects."))
        fact_payloads = []
        fact_employee_ids = set()
        for fact_values in incoming_facts:
            normalized = self.env["eisledger.authority.fact"]._normalise_ingest_payload(
                fact_values
            )
            fact_payloads.append(normalized)
            if normalized["employee_id"]:
                fact_employee_ids.add(normalized["employee_id"])
        fact_payloads.sort(key=_canonical_json)

        employee_ids = set(
            _normalise_record_ids(payload.get("employee_ids", []), "employee_ids")
        )
        employee_ids.update(fact_employee_ids)
        return {
            "schema_version": 1,
            "name": _normalise_optional_text(values.get("name"), _("Name")),
            "company_id": _normalise_record_id(
                values.get("company_id"), _("Company"), required=True
            ),
            "authority": _normalise_optional_text(
                values.get("authority"), _("Authority")
            ),
            "document_type": _normalise_optional_text(
                values.get("document_type"), _("Document type")
            ),
            "accounting_domain": _normalise_optional_text(
                values.get("accounting_domain"), _("Accounting domain")
            ),
            "source_message_id": values["source_message_id"],
            "archive_path": values["archive_path"],
            "source_sha256": values["source_sha256"],
            "source_filename": values["source_filename"],
            "source_mimetype": values["source_mimetype"],
            "received_at": _normalise_datetime(
                values.get("received_at"), _("Received at"), required=True
            ),
            "issued_date": _normalise_date(values.get("issued_date"), _("Issued date")),
            "effective_from": _normalise_date(
                values.get("effective_from"), _("Effective from")
            ),
            "effective_to": _normalise_date(
                values.get("effective_to"), _("Effective to")
            ),
            "authority_reference": _normalise_optional_text(
                values.get("authority_reference"), _("Authority reference")
            ),
            "response_deadline": _normalise_date(
                values.get("response_deadline"), _("Response deadline")
            ),
            "parser_name": _normalise_optional_text(
                values.get("parser_name"), _("Parser name")
            ),
            "parser_version": _normalise_optional_text(
                values.get("parser_version"), _("Parser version")
            ),
            "classification_notes": _normalise_optional_text(
                values.get("classification_notes"), _("Classification notes")
            ),
            "employee_ids": sorted(employee_ids),
            "supersedes_id": _normalise_record_id(
                values.get("supersedes_id"), _("Superseded document")
            ),
            "supersession_reason": _normalise_optional_text(
                values.get("supersession_reason"), _("Supersession reason")
            ),
            "facts": fact_payloads,
        }

    @api.model
    def _return_exact_ingest_retry(self, existing, incoming_payload):
        existing.ensure_one()
        existing_payload = existing._ingest_semantic_payload()
        if _canonical_json(existing_payload) != _canonical_json(incoming_payload):
            differences = sorted(
                key
                for key in incoming_payload
                if incoming_payload.get(key) != existing_payload.get(key)
            )
            raise ValidationError(
                _(
                    "The archived authority source already exists with different "
                    "projection data: %(fields)s.",
                    fields=", ".join(differences),
                )
            )
        return existing.id

    def action_record(self):
        for document in self:
            if document.state == "recorded":
                for fact in document.fact_ids:
                    expected_value = _canonical_json(fact._typed_value())
                    expected_digest = _canonical_digest(fact._snapshot_payload())
                    if (
                        fact.canonical_value_json != expected_value
                        or fact.fact_digest != expected_digest
                    ):
                        raise ValidationError(
                            _("Recorded authority evidence failed its fact integrity check.")
                        )
                employee_ids = sorted(
                    (document.employee_ids | document.fact_ids.mapped("employee_id")).ids
                )
                expected_document_digest = _canonical_digest(
                    document._record_payload(employee_ids)
                )
                if (
                    not document.recorded_at
                    or not document.recorded_by_id
                    or document.document_digest != expected_document_digest
                ):
                    raise ValidationError(
                        _("Recorded authority evidence failed its document integrity check.")
                    )
                continue
            if document.state != "draft":
                raise UserError(_("Only a draft authority projection can be recorded."))
            document.fact_ids._refresh_snapshot()
            fact_employees = document.fact_ids.mapped("employee_id")
            employee_ids = sorted((document.employee_ids | fact_employees).ids)
            document._check_company_links()
            document.fact_ids._check_employee_company()
            for fact in document.fact_ids:
                fact._validate_value()
            payload = document._record_payload(employee_ids)
            super(AuthorityDocument, document).write(
                {
                    "employee_ids": [(6, 0, employee_ids)],
                    "recorded_at": fields.Datetime.now(),
                    "recorded_by_id": self.env.user.id,
                    "document_digest": _canonical_digest(payload),
                    "state": "recorded",
                }
            )
        return True

    @api.model
    def describe_application(self, model):
        """Read the installed consumer contract without recording/applying evidence.

        Unpublished contracts are explicitly unknown, never implicitly compatible.
        Ordinary model access and consumer constraints still apply to mutations.
        """
        if not isinstance(model, str) or model not in self.env:
            raise ValidationError(_("Supply an installed destination model."))
        target = self.env[model]
        target.check_access_rights('read')
        describe = getattr(target, '_evidence_application_contract', None)
        return {'model': model, 'contract_available': bool(describe),
                'contract': describe() if describe else {},
                'application_validated': False}

    def record_and_apply(self, model, values, record_ids=None):
        """Record evidence and create/write its consumer in ONE transaction.

        Consumer constraints remain authoritative. A failed application rolls
        back recording too, even if an internal caller catches the exception.
        No sudo, automatic retries, calculations or external actions are added.
        This convenience operation does not restrict ordinary tenant RPCs.
        """
        if not self or not isinstance(model, str) or not isinstance(values, dict):
            raise ValidationError(_("Supply evidence IDs, an Odoo model and one values object."))
        target = self.env[model]
        if record_ids is not None:
            ids = _normalise_record_ids(record_ids, _("Target records"))
            if not ids:
                raise ValidationError(_("Target record IDs must not be empty."))
            target = target.browse(ids).exists()
            if set(target.ids) != set(ids):
                raise ValidationError(_("Not all target records exist; no evidence recorded."))
        with self.env.cr.savepoint():
            self.action_record()
            if record_ids is None:
                target = target.create(values)
            else:
                target.write(values)
            return {"model": model, "ids": target.ids, "evidence_ids": self.ids,
                    "operation": "create" if record_ids is None else "write"}

    @api.model
    def ingest_document(self, payload):
        """Create an idempotent draft projection and return its integer ID.

        The caller must already have preserved the attachment in the tenant archive
        and calculated its SHA-256.  This method never uploads or authenticates it.
        """

        if not isinstance(payload, dict):
            raise ValidationError(_("Authority evidence ingestion expects an object."))
        payload = dict(payload)
        # A display title is metadata, not an accounting fact. Keep an explicit
        # title, otherwise use the supplied original filename without invention.
        if "name" not in payload:
            payload["name"] = payload.get("source_filename")
        missing = self._INGEST_REQUIRED_FIELDS - set(payload)
        if missing:
            raise ValidationError(
                _("Missing authority evidence fields: %s")
                % ", ".join(sorted(missing))
            )
        unknown = set(payload) - self._INGEST_FIELDS - {"employee_ids", "facts"}
        if unknown:
            raise ValidationError(
                _("Unsupported authority evidence fields: %s")
                % ", ".join(sorted(unknown))
            )
        values = {key: payload[key] for key in self._INGEST_FIELDS if key in payload}
        company_id = values.get("company_id") or self.env.company.id
        values["company_id"] = company_id
        identity = self._prepare_identity_values(values)
        incoming_payload = self._normalise_ingest_payload(payload, identity)
        values["received_at"] = datetime.fromisoformat(incoming_payload["received_at"])
        existing = self.search(
            [("company_id", "=", company_id), ("source_key", "=", identity["source_key"])],
            limit=1,
        )
        if existing:
            return self._return_exact_ingest_retry(existing, incoming_payload)

        if "employee_ids" in payload:
            values["employee_ids"] = [
                (6, 0, _normalise_record_ids(payload["employee_ids"], "employee_ids"))
            ]
        if "facts" in payload:
            if not isinstance(payload["facts"], list):
                raise ValidationError(_("facts must be a list of objects."))
            fact_values = []
            for fact in payload["facts"]:
                if not isinstance(fact, dict):
                    raise ValidationError(_("Every authority fact must be an object."))
                unknown_fact = set(fact) - AuthorityFact._INGEST_FIELDS
                if unknown_fact:
                    raise ValidationError(
                        _("Unsupported authority fact fields: %s")
                        % ", ".join(sorted(unknown_fact))
                    )
                fact_values.append((0, 0, fact))
            values["fact_ids"] = fact_values
        try:
            with self.env.cr.savepoint():
                document = self.create(values)
        except IntegrityError:
            # A second worker can win the source-key insert between our search and
            # create.  The unique constraint remains the arbiter; after its
            # savepoint rolls back, accept only the same complete projection.
            existing = self.search(
                [
                    ("company_id", "=", company_id),
                    ("source_key", "=", identity["source_key"]),
                ],
                limit=1,
            )
            if not existing:
                raise
            return self._return_exact_ingest_retry(existing, incoming_payload)
        return document.id


class AuthorityFact(models.Model):
    _name = "eisledger.authority.fact"
    _description = "Extracted Authority Evidence Fact"
    _order = "fact_key, valid_from, id"
    _rec_name = "fact_key"

    document_id = fields.Many2one(
        "eisledger.authority.document",
        required=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        related="document_id.company_id", store=True, readonly=True, index=True
    )
    employee_id = fields.Many2one(
        "hr.employee", index=True, ondelete="restrict"
    )
    fact_key = fields.Char(
        required=True,
        index=True,
        help="Extensible lowercase slug naming the extracted fact.",
    )
    value_type = fields.Selection(
        [
            ("text", "Text"),
            ("integer", "Integer"),
            ("decimal", "Exact decimal"),
            ("boolean", "Boolean"),
            ("date", "Date"),
            ("datetime", "Date and time"),
            ("json", "Structured JSON"),
            ("reference", "External reference"),
        ],
        required=True,
        default="text",
    )
    value_text = fields.Text()
    value_integer = fields.Integer()
    value_decimal = fields.Char(help="Exact finite base-10 decimal, stored without float loss.")
    value_boolean = fields.Boolean()
    value_date = fields.Date()
    value_datetime = fields.Datetime()
    value_json = fields.Text()
    value_reference = fields.Char()
    value_present = fields.Boolean(
        readonly=True,
        copy=False,
        help="Distinguishes an explicit false or zero from an omitted extracted value.",
    )
    unit = fields.Char()
    valid_from = fields.Date(index=True)
    valid_to = fields.Date(index=True)
    source_locator = fields.Char(
        help="Page, XML path, table cell, or other locator within the archived attachment."
    )
    extraction_notes = fields.Text()
    canonical_value_json = fields.Text(readonly=True, copy=False)
    fact_digest = fields.Char(readonly=True, copy=False, index=True)

    _INGEST_FIELDS = {
        "employee_id",
        "fact_key",
        "value_type",
        "value_text",
        "value_integer",
        "value_decimal",
        "value_boolean",
        "value_date",
        "value_datetime",
        "value_json",
        "value_reference",
        "unit",
        "valid_from",
        "valid_to",
        "source_locator",
        "extraction_notes",
    }
    _VALUE_FIELD_BY_TYPE = {
        "text": "value_text",
        "integer": "value_integer",
        "decimal": "value_decimal",
        "boolean": "value_boolean",
        "date": "value_date",
        "datetime": "value_datetime",
        "json": "value_json",
        "reference": "value_reference",
    }

    @api.model
    def _normalise_ingest_payload(self, values):
        if not isinstance(values, dict):
            raise ValidationError(_("Every authority fact must be an object."))
        unknown = set(values) - self._INGEST_FIELDS
        if unknown:
            raise ValidationError(
                _("Unsupported authority fact fields: %s")
                % ", ".join(sorted(unknown))
            )
        value_type = values.get("value_type", "text")
        if value_type not in self._VALUE_FIELD_BY_TYPE:
            raise ValidationError(_("The authority fact value type is invalid."))
        selected_field = self._VALUE_FIELD_BY_TYPE[value_type]
        transient = self.new(values)
        transient.update({"value_present": selected_field in values})
        if not SLUG_RE.fullmatch(transient.fact_key or ""):
            raise ValidationError(
                _("The authority fact key must be a lowercase extensible slug.")
            )
        if (
            transient.valid_from
            and transient.valid_to
            and transient.valid_to < transient.valid_from
        ):
            raise ValidationError(_("The fact validity end precedes its start."))
        if values.get("employee_id"):
            _normalise_record_id(
                values["employee_id"], _("Fact employee"), required=True
            )
        transient._validate_value()
        return transient._ingest_semantic_payload()

    def _ingest_semantic_payload(self):
        self.ensure_one()
        return {
            "employee_id": self.employee_id.id or None,
            "fact_key": self.fact_key,
            "typed_value": self._typed_value(),
            "unit": self.unit or None,
            "valid_from": _date_json(self.valid_from),
            "valid_to": _date_json(self.valid_to),
            "source_locator": self.source_locator or None,
            "extraction_notes": self.extraction_notes or None,
        }

    @api.model_create_multi
    def create(self, values_list):
        prepared = []
        for incoming in values_list:
            if {"canonical_value_json", "fact_digest", "value_present"}.intersection(
                incoming
            ):
                raise UserError(_("Authority fact digests are generated by Odoo."))
            values = dict(incoming)
            value_type = values.get("value_type", "text")
            values["value_present"] = (
                self._VALUE_FIELD_BY_TYPE.get(value_type) in values
            )
            document = self.env["eisledger.authority.document"].browse(
                values.get("document_id")
            )
            if document and document.state == "recorded":
                raise UserError(_("Recorded authority facts are immutable."))
            prepared.append(values)
        records = super().create(prepared)
        records._refresh_snapshot()
        return records

    def write(self, values):
        if any(fact.document_id.state == "recorded" for fact in self):
            raise UserError(_("Recorded authority facts are immutable."))
        if {"canonical_value_json", "fact_digest", "value_present"}.intersection(values):
            raise UserError(_("Authority fact digests are generated by Odoo."))
        if "document_id" in values:
            target = self.env["eisledger.authority.document"].browse(
                values["document_id"]
            )
            if target.state == "recorded":
                raise UserError(_("Recorded authority facts are immutable."))
        for fact in self:
            prepared = dict(values)
            value_type = prepared.get("value_type", fact.value_type)
            selected_field = self._VALUE_FIELD_BY_TYPE.get(value_type)
            if "value_type" in prepared:
                prepared["value_present"] = selected_field in prepared
            elif selected_field in prepared:
                prepared["value_present"] = True
            super(AuthorityFact, fact).write(prepared)
        self._refresh_snapshot()
        return True

    def unlink(self):
        if any(fact.document_id.state == "recorded" for fact in self):
            raise UserError(_("Recorded authority facts are immutable."))
        return super().unlink()

    @api.constrains("fact_key")
    def _check_fact_key(self):
        for fact in self:
            if not SLUG_RE.fullmatch(fact.fact_key or ""):
                raise ValidationError(
                    _("The authority fact key must be a lowercase extensible slug.")
                )

    @api.constrains("valid_from", "valid_to")
    def _check_valid_dates(self):
        for fact in self:
            if fact.valid_from and fact.valid_to and fact.valid_to < fact.valid_from:
                raise ValidationError(_("The fact validity end precedes its start."))

    @api.constrains("document_id", "employee_id")
    def _check_employee_company(self):
        for fact in self:
            if fact.employee_id and fact.employee_id.company_id != fact.company_id:
                raise ValidationError(
                    _("The authority fact employee belongs to another company.")
                )

    @api.constrains(
        "value_type",
        "value_text",
        "value_integer",
        "value_decimal",
        "value_boolean",
        "value_date",
        "value_datetime",
        "value_json",
        "value_reference",
        "value_present",
    )
    def _check_value(self):
        for fact in self:
            fact._validate_value()

    @staticmethod
    def _canonical_decimal(value):
        if not isinstance(value, str) or len(value) > 128:
            raise ValidationError(_("The authority fact decimal is invalid."))
        try:
            decimal_value = Decimal(value.strip())
        except (InvalidOperation, AttributeError) as exc:
            raise ValidationError(_("The authority fact decimal is invalid.")) from exc
        if not decimal_value.is_finite():
            raise ValidationError(_("The authority fact decimal must be finite."))
        if decimal_value and abs(decimal_value.adjusted()) > 1000:
            raise ValidationError(_("The authority fact decimal magnitude is invalid."))
        if decimal_value == 0:
            return "0"
        canonical = format(decimal_value.normalize(), "f")
        if "." in canonical:
            canonical = canonical.rstrip("0").rstrip(".")
        return canonical

    def _typed_value(self):
        self.ensure_one()
        if not self.value_present:
            raise ValidationError(
                _("An authority fact needs an explicitly supplied typed value.")
            )
        value_type = self.value_type
        values = {
            "text": self.value_text,
            "integer": self.value_integer,
            "decimal": self.value_decimal,
            "boolean": self.value_boolean,
            "date": self.value_date,
            "datetime": self.value_datetime,
            "json": self.value_json,
            "reference": self.value_reference,
        }
        selected = values[value_type]
        for key, value in values.items():
            if key != value_type and value not in (False, None, "", 0):
                raise ValidationError(
                    _("Only the value field matching the authority fact type may be set.")
                )
        if value_type in {"text", "reference"}:
            if not selected or not selected.strip():
                raise ValidationError(_("The authority fact value is required."))
            value = selected
        elif value_type == "integer":
            value = int(selected)
        elif value_type == "decimal":
            value = self._canonical_decimal(selected)
        elif value_type == "boolean":
            value = bool(selected)
        elif value_type in {"date", "datetime"}:
            if not selected:
                raise ValidationError(_("The authority fact value is required."))
            value = _date_json(selected)
        else:
            if not selected or not selected.strip():
                raise ValidationError(_("The authority fact JSON value is required."))
            if len(selected.encode("utf-8")) > 1_000_000:
                raise ValidationError(_("The authority fact JSON value is too large."))
            value = _parse_json(selected)
        return {"type": value_type, "value": value}

    def _validate_value(self):
        self.ensure_one()
        self._typed_value()
        return True

    def _snapshot_payload(self):
        self.ensure_one()
        typed_value = self._typed_value()
        return {
            "schema_version": 1,
            "company_id": self.company_id.id,
            "document_source_key": self.document_id.source_key,
            "employee_id": self.employee_id.id or None,
            "fact_key": self.fact_key,
            "typed_value": typed_value,
            "unit": self.unit or None,
            "valid_from": _date_json(self.valid_from),
            "valid_to": _date_json(self.valid_to),
            "source_locator": self.source_locator or None,
            "extraction_notes": self.extraction_notes or None,
        }

    def _refresh_snapshot(self):
        for fact in self:
            typed_value = fact._typed_value()
            super(AuthorityFact, fact).write(
                {
                    "canonical_value_json": _canonical_json(typed_value),
                    "fact_digest": _canonical_digest(fact._snapshot_payload()),
                }
            )
        return True


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _ensure_recorded_authority_links_preserved(self):
        if not self:
            return
        document_model = self.env["eisledger.authority.document"].sudo()
        if document_model.search_count(
            [
                ("state", "=", "recorded"),
                "|",
                ("employee_ids", "in", self.ids),
                ("fact_ids.employee_id", "in", self.ids),
            ],
            limit=1,
        ):
            raise UserError(
                _(
                    "An employee referenced by recorded authority evidence cannot be moved or deleted."
                )
            )

    def write(self, values):
        if "company_id" in values and any(
            employee.company_id.id != values["company_id"] for employee in self
        ):
            self._ensure_recorded_authority_links_preserved()
        return super().write(values)

    def unlink(self):
        self._ensure_recorded_authority_links_preserved()
        return super().unlink()
