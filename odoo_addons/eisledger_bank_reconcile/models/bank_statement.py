from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountBankStatement(models.Model):
    _inherit = "account.bank.statement"

    # Core derives journal and date from movement lines. A source explicitly
    # reporting no movements still has an account and statement period.
    eisledger_empty_source_hash = fields.Char(copy=False)
    eisledger_empty_journal_id = fields.Many2one("account.journal", copy=False)
    eisledger_empty_date_from = fields.Date(copy=False)
    eisledger_empty_date_to = fields.Date(copy=False)

    _sql_constraints = [
        ("empty_source_unique", "unique(eisledger_empty_source_hash, eisledger_empty_journal_id)",
         "This empty source statement is already recorded for this journal."),
    ]

    @api.depends("line_ids.journal_id", "eisledger_empty_journal_id")
    def _compute_journal_id(self):
        super()._compute_journal_id()
        for statement in self.filtered(lambda row: not row.line_ids):
            statement.journal_id = statement.eisledger_empty_journal_id

    @api.depends("line_ids.internal_index", "line_ids.state", "eisledger_empty_date_to")
    def _compute_date_index(self):
        super()._compute_date_index()
        for statement in self.filtered(lambda row: not row.line_ids):
            statement.date = statement.eisledger_empty_date_to

    @api.constrains("eisledger_empty_source_hash", "eisledger_empty_journal_id",
                    "eisledger_empty_date_from", "eisledger_empty_date_to", "line_ids")
    def _check_empty_source(self):
        for statement in self:
            supplied = [statement.eisledger_empty_source_hash, statement.eisledger_empty_journal_id,
                        statement.eisledger_empty_date_from, statement.eisledger_empty_date_to]
            if not any(supplied):
                continue
            if not all(supplied) or statement.line_ids:
                raise ValidationError("Empty statement evidence requires a source, journal, period and no movements.")
            source_hash = statement.eisledger_empty_source_hash
            if len(source_hash) != 64 or any(char not in "0123456789abcdef" for char in source_hash):
                raise ValidationError("Empty statement evidence requires a SHA-256 source identity.")
            if statement.eisledger_empty_date_from > statement.eisledger_empty_date_to:
                raise ValidationError("Empty statement source period is reversed.")
            if statement.eisledger_empty_journal_id.type not in ("bank", "cash"):
                raise ValidationError("Empty statement evidence requires a bank or cash journal.")
