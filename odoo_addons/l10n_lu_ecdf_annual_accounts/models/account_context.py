"""Resolve account classification against the same effective-year PCN as reports."""
from odoo import models
from ..services.annual_xml import pcn_presentations, pcn_resolutions


class AccountContext(models.Model):
    _inherit = 'account.account'

    def _lu_pcn_resolution(self, year):
        result = {}
        codes = {account.id: account.lu_pcn_code or account.lu_default_pcn_code or account.code for account in self}
        resolutions = pcn_resolutions(year, set(codes.values()))
        opposite = {account.id: self.env['lu.annual.accounts']._opposite_balance_pcn(account) for account in self}
        try:
            presentations = pcn_presentations(year, {r.get('resolved_code') for r in resolutions.values()} | set(filter(None, opposite.values())))
        except (OSError, ValueError, KeyError):
            presentations = None
        for account in self:
            selected = codes[account.id]
            basis = 'explicit_override' if account.lu_pcn_code else 'native_default' if account.lu_default_pcn_code else 'account_code'
            row = {**resolutions[selected], 'basis': basis}
            if presentations is None:
                row['annual_presentation'] = {'state': 'unknown', 'reason': 'pcn_profile_unavailable'}
            elif row.get('resolved_code'):
                # Where balances on this account appear in the abbreviated annual accounts.
                row['annual_presentation'] = {'state': 'resolved', 'lines': presentations.get(row['resolved_code'], [])}
                if opposite[account.id]:
                    row['annual_presentation']['opposite_partner_balances'] = {
                        'pcn_code': opposite[account.id], 'lines': presentations.get(opposite[account.id], []),
                        'meaning': 'Per-partner balances on the opposite side of this account are presented on these lines.'}
            result[account.id] = row
        return result
