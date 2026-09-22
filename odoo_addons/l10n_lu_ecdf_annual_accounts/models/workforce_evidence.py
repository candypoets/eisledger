"""Immutable source-stated workforce facts, never inferred payroll averages."""
import math
import re
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class WorkforceEvidence(models.Model):
    _name = 'eisledger.workforce.evidence'
    _description = 'Source-stated workforce evidence'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    metric = fields.Selection([('annual_average', 'Annual accounts average staff'),
                               ('point_headcount', 'Headcount at a date')], required=True)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    value = fields.Float(required=True)
    quoted_value = fields.Char(required=True)
    source_reference = fields.Char(required=True)
    source_sha256 = fields.Char(required=True)
    text_sha256 = fields.Char(required=True)
    start_byte = fields.Integer(required=True)
    end_byte = fields.Integer(required=True)
    evidence_key = fields.Char(required=True)
    selection_json = fields.Text(required=True)
    _sql_constraints = [('evidence_key_unique', 'unique(company_id,evidence_key)', 'Workforce evidence already exists.')]

    @api.constrains('company_id','metric','period_start','period_end','value','quoted_value',
                    'source_sha256','text_sha256','start_byte','end_byte')
    def _check_source(self):
        for row in self:
            if row.company_id != self.env.company:
                raise ValidationError('Select the evidence company first.')
            if row.period_start > row.period_end or (row.metric == 'point_headcount' and row.period_start != row.period_end):
                raise ValidationError('Invalid workforce evidence period.')
            if not math.isfinite(row.value) or row.value < 0:
                raise ValidationError('Nonnegative finite source workforce value required.')
            if not re.fullmatch(r'\d+(?:\.\d+)?', row.quoted_value or '') or float(row.quoted_value) != row.value:
                raise ValidationError('Workforce value must equal the quoted source literal.')
            if any(not re.fullmatch(r'[0-9a-f]{64}', v or '') for v in [row.source_sha256,row.text_sha256]):
                raise ValidationError('Source and text SHA-256 required.')
            if row.start_byte < 0 or row.end_byte <= row.start_byte:
                raise ValidationError('Exact source span required.')

    def write(self, values):
        raise UserError('Workforce evidence is immutable; retain corrected evidence as a new record.')

    def unlink(self):
        raise UserError('Workforce evidence is retained for audit.')
