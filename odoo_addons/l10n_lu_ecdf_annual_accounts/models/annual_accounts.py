import base64
import csv
import hashlib
import io

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.l10n_lu_ecdf_annual_accounts.services.annual_profile import prepare_annual_profile


class LuAnnualAccounts(models.Model):
    _name = "lu.annual.accounts"
    _description = "Luxembourg Annual Accounts"
    _order = "period_end desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("New"), copy=False)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", store=True
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("computed", "Computed"),
            ("locally_validated", "Locally validated"),
            ("expert_reviewed", "Expert reviewed"),
            ("authority_platform_validated", "Authority platform validated"),
            ("externally_submitted", "Externally submitted"),
        ],
        default="draft",
        readonly=True,
        copy=False,
    )
    profile = fields.Char(
        default="CA_PLANCOMPTA/CA_BILANABR/CA_COMPPABR review-v1",
        readonly=True,
    )
    submission_capability = fields.Selection(
        [
            ("review_only", "Review PDF - official interactive template not installed"),
            ("official_template", "Official interactive eCDF PDF template installed"),
        ],
        default="review_only",
        required=True,
        readonly=True,
    )
    source_mode = fields.Selection(
        [
            ("odoo_ledger", "Posted Odoo ledger"),
            ("audited_snapshot", "Audited PCN snapshot CSV"),
        ],
        default="odoo_ledger",
        required=True,
    )
    current_snapshot_csv = fields.Binary(string="Current-year PCN CSV", copy=False)
    current_snapshot_filename = fields.Char(copy=False)
    previous_snapshot_csv = fields.Binary(string="Comparative PCN CSV", copy=False)
    previous_snapshot_filename = fields.Char(copy=False)
    current_snapshot_sha256 = fields.Char(readonly=True, copy=False)
    previous_snapshot_sha256 = fields.Char(readonly=True, copy=False)
    line_ids = fields.One2many("lu.annual.accounts.line", "annual_accounts_id", copy=False)
    computed_at = fields.Datetime(readonly=True, copy=False)
    validated_at = fields.Datetime(readonly=True, copy=False)
    validation_errors = fields.Text(readonly=True, copy=False)
    generation_exceptions = fields.Text(readonly=True, copy=False)

    pcn_pdf = fields.Binary(readonly=True, copy=False)
    pcn_pdf_filename = fields.Char(readonly=True, copy=False)
    pcn_pdf_sha256 = fields.Char(readonly=True, copy=False)
    balance_pdf = fields.Binary(readonly=True, copy=False)
    balance_pdf_filename = fields.Char(readonly=True, copy=False)
    balance_pdf_sha256 = fields.Char(readonly=True, copy=False)
    pnl_pdf = fields.Binary(readonly=True, copy=False)
    pnl_pdf_filename = fields.Char(readonly=True, copy=False)
    pnl_pdf_sha256 = fields.Char(readonly=True, copy=False)
    pdf_generated_at = fields.Datetime(readonly=True, copy=False)

    @api.constrains("period_start", "period_end")
    def _check_financial_year(self):
        for record in self:
            if record.period_start and record.period_end:
                expected_end = record.period_start + relativedelta(years=1, days=-1)
                if record.period_end != expected_end:
                    raise ValidationError(_("Annual accounts require a twelve-month financial year."))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if record.name == _("New"):
                record.name = "Annual accounts %s" % record.period_start.year
        return records

    def _grouped_balances(self, date_to):
        groups = self.env["account.move.line"].read_group(
            [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("date", "<=", date_to),
            ],
            ["balance:sum"],
            ["account_id"],
            lazy=False,
        )
        return {item["account_id"][0]: item["balance"] for item in groups if item["account_id"]}

    @staticmethod
    def _decode_snapshot(payload, label):
        if not payload:
            raise UserError(_("%s PCN snapshot CSV is required.") % label)
        raw = base64.b64decode(payload)
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        required = {"account_code", "account_name", "debit_balance_eur", "credit_balance_eur"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise UserError(_("%s PCN CSV has invalid columns.") % label)
        values = {}
        for row in reader:
            code = (row["account_code"] or "").strip()
            if not code.isdigit():
                raise UserError(_("%s PCN CSV contains invalid account code %s.") % (label, code))
            values[code] = {
                "name": (row["account_name"] or code).strip(),
                "balance": float(row["debit_balance_eur"] or 0) - float(row["credit_balance_eur"] or 0),
            }
        return raw, values

    def _snapshot_profile_inputs(self):
        current_raw, current = self._decode_snapshot(self.current_snapshot_csv, _("Current-year"))
        previous_raw, previous = self._decode_snapshot(self.previous_snapshot_csv, _("Comparative"))
        rows = []
        for code in sorted(set(current) | set(previous)):
            item = current.get(code) or previous[code]
            rows.append(
                {
                    "code": code,
                    "name": item["name"],
                    "account_type": "liability_non_current" if code.startswith(("19", "432", "4422", "4522", "472")) else "",
                    "current": current.get(code, {}).get("balance", 0),
                    "previous": previous.get(code, {}).get("balance", 0),
                }
            )
        return rows, hashlib.sha256(current_raw).hexdigest(), hashlib.sha256(previous_raw).hexdigest()

    def _ledger_profile_inputs(self):
        self.ensure_one()
        previous_start = self.period_start + relativedelta(years=-1)
        previous_end = self.period_end + relativedelta(years=-1)
        ending_current = self._grouped_balances(self.period_end)
        before_current = self._grouped_balances(self.period_start + relativedelta(days=-1))
        ending_previous = self._grouped_balances(previous_end)
        before_previous = self._grouped_balances(previous_start + relativedelta(days=-1))
        account_ids = set(ending_current) | set(ending_previous)
        accounts = self.env["account.account"].browse(account_ids)
        result = []
        for account in accounts:
            current = ending_current.get(account.id, 0.0)
            previous = ending_previous.get(account.id, 0.0)
            if account.code.startswith(("6", "7")):
                current -= before_current.get(account.id, 0.0)
                previous -= before_previous.get(account.id, 0.0)
            result.append(
                {
                    "code": account.code,
                    "name": account.name,
                    "account_type": account.account_type,
                    "current": current,
                    "previous": previous,
                }
            )
        return result

    def _profile_inputs(self):
        self.ensure_one()
        if self.source_mode == "audited_snapshot":
            return self._snapshot_profile_inputs()
        return self._ledger_profile_inputs(), False, False

    def action_compute(self):
        self.ensure_one()
        inputs, current_snapshot_sha256, previous_snapshot_sha256 = self._profile_inputs()
        profile = prepare_annual_profile(inputs)
        self.line_ids.unlink()
        rows = []
        sequence = 10
        for item in profile["pcn"]:
            rows.append(
                {
                    "annual_accounts_id": self.id,
                    "section": "pcn",
                    "field_id": item["code"],
                    "label": item["name"],
                    "current_amount": float(item["current"]),
                    "previous_amount": float(item["previous"]),
                    "sequence": sequence,
                }
            )
            sequence += 10
        for section in ("balance", "pnl"):
            sequence = 10
            for item in profile[section]:
                rows.append(
                    {
                        "annual_accounts_id": self.id,
                        "section": section,
                        "field_id": item["field_id"],
                        "label": item["label"],
                        "current_amount": float(item["current"]),
                        "previous_amount": float(item["previous"]),
                        "sequence": sequence,
                    }
                )
                sequence += 10
        self.env["lu.annual.accounts.line"].create(rows)
        self.write(
            {
                "state": "computed",
                "computed_at": fields.Datetime.now(),
                "validated_at": False,
                "validation_errors": False,
                "generation_exceptions": "\n".join(profile["errors"]) if profile["errors"] else False,
                "current_snapshot_sha256": current_snapshot_sha256,
                "previous_snapshot_sha256": previous_snapshot_sha256,
                "pcn_pdf": False,
                "balance_pdf": False,
                "pnl_pdf": False,
                "pdf_generated_at": False,
            }
        )
        return True

    def action_validate(self):
        self.ensure_one()
        if self.state == "draft" or not self.line_ids:
            self.action_compute()
        errors = [self.generation_exceptions] if self.generation_exceptions else []
        required = {
            "balance": {"201", "405"},
            "pnl": {"669"},
        }
        for section, field_ids in required.items():
            present = set(self.line_ids.filtered(lambda line: line.section == section).mapped("field_id"))
            if not field_ids.issubset(present):
                errors.append("%s fields missing: %s" % (section, ", ".join(sorted(field_ids - present))))
        self.write(
            {
                "validation_errors": "\n".join(errors) if errors else False,
                "validated_at": fields.Datetime.now() if not errors else False,
                "state": "locally_validated" if not errors else "computed",
            }
        )
        if errors:
            raise UserError(_("Annual-account local validation failed:\n%s") % "\n".join(errors))
        return True

    def _render_and_store(self, report_xmlid, binary_field, filename_field, checksum_field, filename):
        report = self.env.ref(report_xmlid)
        payload, _content_type = report._render_qweb_pdf(report.report_name, res_ids=self.ids)
        self.write(
            {
                binary_field: base64.b64encode(payload),
                filename_field: filename,
                checksum_field: hashlib.sha256(payload).hexdigest(),
            }
        )

    def action_generate_pdfs(self):
        self.ensure_one()
        if self.state not in {
            "locally_validated", "expert_reviewed", "authority_platform_validated", "externally_submitted"
        }:
            self.action_validate()
        year = self.period_start.year
        self._render_and_store(
            "l10n_lu_ecdf_annual_accounts.action_report_pcn",
            "pcn_pdf", "pcn_pdf_filename", "pcn_pdf_sha256",
            "annual-accounts-%s-PCN-review.pdf" % year,
        )
        self._render_and_store(
            "l10n_lu_ecdf_annual_accounts.action_report_balance",
            "balance_pdf", "balance_pdf_filename", "balance_pdf_sha256",
            "annual-accounts-%s-balance-sheet-review.pdf" % year,
        )
        self._render_and_store(
            "l10n_lu_ecdf_annual_accounts.action_report_pnl",
            "pnl_pdf", "pnl_pdf_filename", "pnl_pdf_sha256",
            "annual-accounts-%s-profit-loss-review.pdf" % year,
        )
        self.pdf_generated_at = fields.Datetime.now()
        return True

    def action_reset(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write(
            {
                "state": "draft",
                "computed_at": False,
                "validated_at": False,
                "validation_errors": False,
                "generation_exceptions": False,
                "pcn_pdf": False,
                "balance_pdf": False,
                "pnl_pdf": False,
                "pdf_generated_at": False,
            }
        )
        return True


class LuAnnualAccountsLine(models.Model):
    _name = "lu.annual.accounts.line"
    _description = "Luxembourg Annual Accounts Line"
    _order = "section, sequence, id"

    annual_accounts_id = fields.Many2one(
        "lu.annual.accounts", required=True, ondelete="cascade"
    )
    section = fields.Selection(
        [("pcn", "PCN"), ("balance", "Balance sheet"), ("pnl", "Profit and loss")],
        required=True,
    )
    field_id = fields.Char(required=True)
    label = fields.Char(required=True)
    current_amount = fields.Monetary(required=True, currency_field="currency_id")
    previous_amount = fields.Monetary(required=True, currency_field="currency_id")
    sequence = fields.Integer(default=10)
    currency_id = fields.Many2one(
        "res.currency", related="annual_accounts_id.currency_id", store=True
    )

    _sql_constraints = [
        (
            "annual_section_field_unique",
            "unique(annual_accounts_id, section, field_id)",
            "Each annual-account field may occur only once per section.",
        )
    ]
