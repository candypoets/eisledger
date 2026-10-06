"""Resolve account classification against the same effective-year PCN as reports."""
from odoo import models
from ..services.annual_xml import pcn_resolutions


class AccountContext(models.Model):
    _inherit = 'account.account'

    def _lu_pcn_resolution(self, year):
        result = {}
        codes = {account.id: account.lu_pcn_code or account.lu_default_pcn_code or account.code for account in self}
        resolutions = pcn_resolutions(year, set(codes.values()))
        for account in self:
            selected = codes[account.id]
            basis = 'explicit_override' if account.lu_pcn_code else 'native_default' if account.lu_default_pcn_code else 'account_code'
            result[account.id] = {**resolutions[selected], 'basis': basis}
        return result
