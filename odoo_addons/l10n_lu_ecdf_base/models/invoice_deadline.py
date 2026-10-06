"""Source-backed deadlines, separate from Odoo's required technical due date."""
import json
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class InvoiceDeadline(models.Model):
    _inherit = 'account.move'

    lu_source_due_date = fields.Date(copy=False)
    lu_source_payment_term_id = fields.Many2one('account.payment.term', copy=False)
    lu_term_due_date_snapshot = fields.Date(copy=False, readonly=True)
    lu_due_date_sources_json = fields.Text(default='[]', copy=False)
    lu_due_date_basis = fields.Selection([
        ('unknown', 'Contractual deadline unknown'), ('date', 'Source-stated deadline'),
        ('payment_term', 'Source-stated payment term')],
        compute='_compute_lu_verified_deadline', store=True)
    lu_verified_due_date = fields.Date(compute='_compute_lu_verified_deadline', store=True,
        help='Use for evidenced deadlines. Empty when the native due date is only a technical fallback.')

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        for move, values in zip(moves, vals_list):
            if values.get('lu_source_payment_term_id'):
                super(InvoiceDeadline, move).write({'lu_term_due_date_snapshot': move.invoice_date_due})
        return moves

    def write(self, values):
        result = super().write(values)
        if 'lu_source_payment_term_id' in values:
            for move in self:
                super(InvoiceDeadline, move).write({'lu_term_due_date_snapshot':
                    move.invoice_date_due if values['lu_source_payment_term_id'] else False})
        return result

    def _lu_deadline_sources(self):
        self.ensure_one()
        try:
            sources = json.loads(self.lu_due_date_sources_json or '[]')
        except (ValueError, TypeError):
            raise ValidationError('Deadline evidence must be a retained source-reference array.')
        if not isinstance(sources, list) or any(
                not isinstance(s, dict) or set(s) != {'reference', 'sha256'}
                or not isinstance(s['reference'], str) or not s['reference']
                or not isinstance(s['sha256'], str) or not re.fullmatch('[0-9a-f]{64}', s['sha256'])
                for s in sources):
            raise ValidationError('Deadline evidence needs exact source paths and SHA-256 hashes.')
        return sources

    @api.constrains('lu_source_due_date', 'lu_source_payment_term_id', 'lu_due_date_sources_json')
    def _check_lu_deadline_sources(self):
        for move in self:
            sources = move._lu_deadline_sources()
            if move.lu_source_due_date and move.lu_source_payment_term_id:
                raise ValidationError('Select a source deadline or payment term, not both.')
            if (move.lu_source_due_date or move.lu_source_payment_term_id) and not sources:
                raise ValidationError('A verified deadline requires retained source evidence.')

    @api.depends('invoice_date_due', 'invoice_payment_term_id', 'lu_source_due_date',
                 'lu_source_payment_term_id', 'lu_due_date_sources_json', 'lu_term_due_date_snapshot')
    def _compute_lu_verified_deadline(self):
        for move in self:
            basis = 'unknown'
            if move._lu_deadline_sources():
                if move.lu_source_due_date and move.lu_source_due_date == move.invoice_date_due:
                    basis = 'date'
                elif (move.lu_source_payment_term_id and move.lu_source_payment_term_id == move.invoice_payment_term_id
                      and move.lu_term_due_date_snapshot and move.lu_term_due_date_snapshot == move.invoice_date_due):
                    basis = 'payment_term'
            move.lu_due_date_basis = basis
            move.lu_verified_due_date = move.invoice_date_due if basis != 'unknown' else False
