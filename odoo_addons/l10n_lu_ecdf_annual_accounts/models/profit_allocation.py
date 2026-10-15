import base64
import hashlib
import json
from decimal import Decimal

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_lu_ecdf_annual_accounts.services.profit_allocation import prepare_profit_allocation

FINAL_ACCOUNTS = {"locally_validated", "expert_reviewed", "authority_platform_validated", "externally_submitted"}
MONTHS_FR = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
             "novembre", "décembre")
AMOUNT_FIELDS = ("capital", "result", "brought_forward", "legal_reserve", "free_reserves", "legal_allocation",
                 "available", "from_free_reserves", "carried_forward", "withholding")


class LuProfitAllocation(models.Model):
    """Annual shareholders' decision approving the accounts and allocating the result."""
    _name = "lu.profit.allocation"
    _description = "Luxembourg annual profit allocation and dividend decision"
    _order = "decision_date desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("New"), copy=False)
    annual_accounts_id = fields.Many2one("lu.annual.accounts", required=True, ondelete="restrict",
                                         help="Approved annual accounts of the financial year being allocated")
    company_id = fields.Many2one(related="annual_accounts_id.company_id", store=True)
    currency_id = fields.Many2one(related="annual_accounts_id.currency_id", store=True)
    legal_form = fields.Selection([("sarl", "S.à r.l."), ("sa", "S.A.")], required=True, default="sarl")
    decision_form = fields.Selection(
        [("sole_shareholder", "Decision of the sole shareholder"),
         ("written_resolutions", "Written resolutions of the shareholders"),
         ("general_meeting", "Minutes of the ordinary general meeting")],
        required=True, default="sole_shareholder")
    decision_date = fields.Date(required=True)
    meeting_place = fields.Char(help="General meeting only")
    dividend_amount = fields.Monetary(required=True, currency_field="currency_id",
                                      help="Gross dividend agreed by the shareholders")
    payment_date = fields.Date(help="Date from which the dividend is payable, when agreed")
    manager_names = fields.Char(help="Managers or directors receiving discharge, comma separated")
    discharge = fields.Boolean(default=True, help="Grant discharge to the managers for the financial year")
    source_evidence_json = fields.Text(
        default="[]", help="Sources of the agreed amount, shareholders, units and exemptions: "
                           "[{field, message_id or path, sha256}]")
    shareholder_ids = fields.One2many("lu.profit.allocation.shareholder", "allocation_id", copy=True)

    state = fields.Selection(
        [("draft", "Draft"), ("computed", "Computed"), ("generated", "Document generated"),
         ("signed", "Signed copy received"), ("posted", "Allocation posted")],
        default="draft", readonly=True, copy=False)
    computation_json = fields.Text(readonly=True, copy=False)
    computation_errors = fields.Text(readonly=True, copy=False)
    capital = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    result = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    brought_forward = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    legal_reserve = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    free_reserves = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    legal_allocation = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    available = fields.Monetary(readonly=True, copy=False, currency_field="currency_id",
                                help="Maximum gross dividend for this decision")
    from_free_reserves = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    carried_forward = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    withholding = fields.Monetary(readonly=True, copy=False, currency_field="currency_id")
    withholding_rate = fields.Float(readonly=True, copy=False, digits=(5, 4))

    document = fields.Binary(readonly=True, copy=False, attachment=True)
    document_filename = fields.Char(readonly=True, copy=False)
    document_sha256 = fields.Char(readonly=True, copy=False)
    signed_filename = fields.Char(copy=False, help="Signed copy as received from the client")
    signed_sha256 = fields.Char(copy=False)
    signed_source = fields.Char(copy=False, help="Message-ID or workspace path of the signed copy")
    move_id = fields.Many2one("account.move", readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if record.name == _("New"):
                record.name = "Affectation du résultat %s" % record.annual_accounts_id.period_end.year
        return records

    def _inputs(self):
        accounts = self.annual_accounts_id
        if accounts.state not in FINAL_ACCOUNTS:
            raise UserError(_("Validate the annual accounts before preparing the profit allocation."))
        if self.decision_date <= accounts.period_end:
            raise UserError(_("The decision must be dated after the end of the financial year."))
        lines = accounts.line_ids
        balance = {line.field_id: Decimal(str(line.current_amount)) for line in lines if line.section == "balance"}
        pcn = {line.field_id: Decimal(str(line.current_amount)) for line in lines if line.section == "pcn"}
        holders = [{"units": item.units, "withholding_exempt": item.withholding_exempt}
                   for item in self.shareholder_ids]
        return balance, pcn, holders

    def action_compute(self):
        self.ensure_one()
        if self.state in {"signed", "posted"}:
            raise UserError(_("A signed decision cannot be recomputed."))
        for holder in self.shareholder_ids.filtered("withholding_exempt"):
            if not holder.exemption_basis:
                raise UserError(_("State the evidenced basis of the withholding exemption for %s.") % holder.name)
        balance, pcn, holders = self._inputs()
        out = prepare_profit_allocation(balance=balance, pcn=pcn, dividend=Decimal(str(self.dividend_amount)),
                                        shareholders=holders)
        for holder, line in zip(self.shareholder_ids, out["shareholders"] or [{}] * len(self.shareholder_ids)):
            holder.write({key: float(line.get(key, 0)) for key in ("gross", "withholding", "net")})
        values = {key: float(out[key]) for key in AMOUNT_FIELDS}
        values.update(withholding_rate=float(out["withholding_rate"]),
                      computation_json=json.dumps(out, default=str, sort_keys=True),
                      computation_errors="\n".join(out["errors"]) or False,
                      state="computed" if not out["errors"] else "draft",
                      document=False, document_filename=False, document_sha256=False)
        self.write(values)
        if out["errors"]:
            raise UserError(_("Profit allocation cannot be prepared:\n%s") % "\n".join(out["errors"]))
        return True

    def action_generate_document(self):
        self.ensure_one()
        if self.state not in {"computed", "generated"}:
            self.action_compute()
        report = self.env.ref("l10n_lu_ecdf_annual_accounts.action_report_profit_allocation")
        payload, _content_type = report._render_qweb_pdf(report.report_name, res_ids=self.ids)
        self.write({"document": base64.b64encode(payload),
                    "document_filename": "decision-affectation-resultat-%s.pdf" % self.annual_accounts_id.period_end.year,
                    "document_sha256": hashlib.sha256(payload).hexdigest(),
                    "state": "generated"})
        return True

    def action_record_signed(self):
        """Record the signed copy received from the client; the agent never signs."""
        self.ensure_one()
        if self.state != "generated":
            raise UserError(_("Generate the decision before recording its signed copy."))
        if not (self.signed_filename and self.signed_sha256 and self.signed_source):
            raise UserError(_("The signed copy needs its filename, SHA-256 and source."))
        self.state = "signed"
        return True

    def _account(self, *codes):
        Account = self.env["account.account"]
        for code in codes:
            account = Account.search([("company_id", "=", self.company_id.id), ("code", "=like", code + "%"),
                                      ("deprecated", "=", False)], order="code", limit=1)
            if account:
                return account
        raise UserError(_("No account found for PCN %s.") % " / ".join(codes))

    def action_post_allocation(self):
        """Post the decision: result, legal reserve, dividend payable, withholding and carry forward."""
        self.ensure_one()
        if self.state != "signed":
            raise UserError(_("Post the allocation only once the signed decision is recorded."))
        if any(not holder.partner_id for holder in self.shareholder_ids):
            raise UserError(_("Link every shareholder to a contact before posting the dividend payable."))
        journal = self.env["account.journal"].search([("company_id", "=", self.company_id.id),
                                                      ("type", "=", "general")], limit=1)
        if not journal:
            raise UserError(_("No miscellaneous journal is configured."))
        current = self.env["account.account"].search([("company_id", "=", self.company_id.id),
                                                      ("account_type", "=", "equity_unaffected")], limit=1)
        label = self.name
        lines = []

        def add(account, amount, partner=False, name=label):
            if amount:
                lines.append((0, 0, {"account_id": account.id, "partner_id": partner and partner.id, "name": name,
                                     "debit": max(amount, 0.0), "credit": max(-amount, 0.0)}))

        add(current, self.result)
        add(self._account("1381"), self.from_free_reserves)
        add(self._account("1412", "141"), self.brought_forward - self.carried_forward)
        add(self._account("131"), -self.legal_allocation)
        for holder in self.shareholder_ids:
            add(self._account("4712", "4722"), -holder.net, holder.partner_id, "%s — %s" % (label, holder.name))
        add(self._account("46125"), -self.withholding)
        move = self.env["account.move"].create({"move_type": "entry", "journal_id": journal.id,
                                                "date": self.decision_date, "ref": label, "line_ids": lines})
        move.action_post()
        self.write({"move_id": move.id, "state": "posted"})
        return True

    # ---- French document helpers -------------------------------------------------
    def _fr_date(self, value):
        if not value:
            return ""
        return "%s %s %d" % ("1er" if value.day == 1 else value.day, MONTHS_FR[value.month - 1], value.year)

    def _fr_amount(self, value):
        whole, cents = ("%.2f" % abs(value or 0)).split(".")
        groups = []
        while whole:
            groups.insert(0, whole[-3:])
            whole = whole[:-3]
        return "%s%s,%s EUR" % ("-" if (value or 0) < 0 else "", "\u00a0".join(groups), cents)

    def _terms(self):
        sarl = self.legal_form == "sarl"
        sole = self.decision_form == "sole_shareholder"
        holder = "associé" if sarl else "actionnaire"
        titles = {
            "sole_shareholder": "Décision de l'%s unique" % holder,
            "written_resolutions": "Résolutions écrites des %ss" % holder,
            "general_meeting": "Procès-verbal de l'assemblée générale ordinaire",
        }
        return {
            "title": titles[self.decision_form],
            "form": "société à responsabilité limitée" if sarl else "société anonyme",
            "holder": holder, "holders": holder + "s", "sole": sole,
            "units": "parts sociales" if sarl else "actions",
            "managers": "gérant(s)" if sarl else "administrateurs",
        }

    def _company_address(self):
        partner = self.company_id.partner_id
        return ", ".join(filter(None, [partner.street, partner.street2,
                                       " ".join(filter(None, [partner.zip, partner.city]))]))


class LuProfitAllocationShareholder(models.Model):
    _name = "lu.profit.allocation.shareholder"
    _description = "Shareholder in a profit allocation decision"
    _order = "sequence, id"

    allocation_id = fields.Many2one("lu.profit.allocation", required=True, ondelete="cascade")
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    partner_id = fields.Many2one("res.partner")
    units = fields.Integer(required=True)
    withholding_exempt = fields.Boolean()
    exemption_basis = fields.Char(help="Evidenced basis of the withholding exemption")
    currency_id = fields.Many2one(related="allocation_id.currency_id")
    gross = fields.Monetary(readonly=True, currency_field="currency_id")
    withholding = fields.Monetary(readonly=True, currency_field="currency_id")
    net = fields.Monetary(readonly=True, currency_field="currency_id")
