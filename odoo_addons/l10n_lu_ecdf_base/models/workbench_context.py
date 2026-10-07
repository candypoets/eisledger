"""Native account relationships and balances, without choosing source attribution."""
from odoo import fields, models
from odoo.exceptions import UserError


class WorkbenchContext(models.AbstractModel):
    _inherit = 'eisledger.accounting.workbench'

    def _context_date(self, value=None):
        try:
            day = fields.Date.to_date(value) if value else fields.Date.context_today(self)
            if value and str(day) != value:
                raise ValueError()
            return day
        except (ValueError, TypeError):
            raise UserError('accounting_date requires an exact YYYY-MM-DD source date') from None

    def _bank_context(self, company, limit, accounting_date=None):
        day = self._context_date(accounting_date)
        journals = self.env['account.journal'].search([
            ('company_id', '=', company.id), ('type', 'in', ['bank', 'cash'])], order='id', limit=limit + 1)
        selected = journals[:limit]
        defaults = selected.mapped('default_account_id')
        domain = [('company_id', '=', company.id), ('parent_state', '=', 'posted'), ('date', '<=', day),
                  '|', ('account_id.account_type', '=', 'asset_cash'), ('account_id', 'in', defaults.ids)]
        # read_group owns all balance arithmetic. A cash balance outside a
        # journal's default account is a relationship to assess, not proof of error.
        grouped = self.env['account.move.line'].read_group(
            domain, ['account_id', 'balance:sum'], ['account_id'],
            orderby='account_id', limit=limit + 1, lazy=False)
        balances = {row['account_id'][0]: row['balance'] for row in grouped[:limit]}
        rows = []
        for journal in selected:
            account = journal.default_account_id
            rows.append({'journal_id': journal.id, 'name': journal.name, 'type': journal.type,
                         'liquidity_account_id': account.id or False, 'liquidity_account_code': account.code or False,
                         'posted_balance': balances.get(account.id),
                         'balance_observed': account.id in balances,
                         'opening_input': {'model': 'account.move.line', 'field': 'account_id', 'value': account.id or False}})
        return {'as_of': str(day), 'date_basis': 'selected' if accounting_date else 'current_native_date',
                'journals': rows, 'journals_has_more': len(journals) > limit,
                'balances_outside_displayed_journal_accounts': [row for row in grouped[:limit] if row['account_id'][0] not in defaults.ids],
                'balances_has_more': len(grouped) > limit,
                'native_query': {'model': 'account.move.line', 'method': 'read_group', 'domain': domain},
                'meaning': 'Use the source-linked journal liquidity account for its opening/movements. Balances outside displayed journal accounts require attribution, not automatic transfer. If journals_has_more, another journal may own them. No row means no observed balance, not a proven zero. Odoo calculated; no statement ownership inferred.'}


class AccountReportingContext(models.Model):
    _inherit = 'account.account'

    def _lu_pcn_resolution(self, year):
        return {account.id: {'state': 'unknown', 'year': year, 'reason': 'annual_accounts_addon_unavailable'}
                for account in self}

    def _lu_pcn_navigation(self, year, prefix, company, limit):
        return {'state': 'unknown', 'year': year, 'reason': 'annual_accounts_addon_unavailable'}

    def _lu_account_menu(self, year, company):
        return {'state': 'unknown', 'year': year, 'reason': 'annual_accounts_addon_unavailable'}
