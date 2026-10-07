"""Use the annual report PCN validator on relevant native balances."""
from odoo import models
from odoo.exceptions import UserError
from ..services.annual_xml import pcn_mapping_issues


class AnnualCompletion(models.AbstractModel):
    _inherit = 'eisledger.accounting.workbench'

    def _completion_providers(self, company, lines):
        providers = super()._completion_providers(company, lines)
        issues = []; observations = []
        periods = {tuple(company.compute_fiscalyear_dates(day)[key] for key in ('date_from', 'date_to')) for day in set(lines.mapped('date'))}
        existing = self.env['lu.annual.accounts'].search([('company_id', '=', company.id)])
        periods.update((report.period_start, report.period_end) for report in existing)
        for start, end in sorted(periods):
            balances = self.env['account.move.line'].read_group([
                ('company_id', '=', company.id), ('parent_state', '=', 'posted'), ('date', '<=', end)],
                ['account_id', 'balance:sum'], ['account_id'], lazy=False)
            accounts = self.env['account.account'].browse([row['account_id'][0] for row in balances])
            by_id = {account.id: account for account in accounts}
            inputs = [{'code': by_id[row['account_id'][0]].code,
                'name': by_id[row['account_id'][0]].name, 'account_id': row['account_id'][0],
                'pcn_code': by_id[row['account_id'][0]].lu_pcn_code or by_id[row['account_id'][0]].lu_default_pcn_code,
                'current': row['balance']} for row in balances]
            try:
                reports = self.env['lu.annual.accounts'].search([
                    ('company_id', '=', company.id), ('period_start', '=', start), ('period_end', '=', end)])
                selections = []
                for report in reports:
                    source, _, _ = report._profile_inputs()
                    selections.append((report.id, report._classified_accounts(source)))
                if not selections:
                    selections = [(None, inputs)]
                for report_id, resolved in selections:
                    observations.append({'start': start, 'end': end, 'report_id': report_id, 'accounts': resolved})
                    for gap in pcn_mapping_issues(start.year, resolved):
                        ids = [row['account_id'] for row in resolved if row.get('account_id') and row['code'] == gap['source_code']]
                        issues.append({'code': 'pcn_mapping_missing', 'model': 'account.account' if ids else 'lu.annual.accounts', 'ids': ids or ([report_id] if report_id else []),
                        'field': 'lu_pcn_code' if ids else 'pcn_account_mapping_json', 'year': start.year, 'suggested_owner': 'internal_configuration',
                        'message': gap['problem'], 'source_code': gap['source_code'], 'report_id': report_id})
            except (UserError, ValueError, KeyError, TypeError) as error:
                issues.append({'code': 'year_end_profile_unavailable', 'year': start.year,
                    'suggested_owner': 'internal_configuration', 'message': str(error)})
        issues.extend(self._custom_account_mapping_gaps(company, lines, periods, issues))
        providers.append({'capability': 'year_end', 'state': 'issues' if issues else 'checked' if periods else 'no_recorded_work',
            'issues': issues, 'fingerprint_inputs': observations,
            'limits': 'PCN mappings use existing report source profiles and report-scoped comparative mappings, or native balances when no report exists. Presentation/staff evidence and closing policies remain explicit report inputs.'})
        return providers

    def _custom_account_mapping_gaps(self, company, lines, periods, issues):
        """Used non-template accounts that resolve to no PCN leaf, whatever their balance.

        The balance check above only sees accounts with a non-zero balance, so a
        created clearing account that nets to zero would pass until it carries a
        balance. Standard localization accounts keep the balance-based check.
        """
        used = lines.mapped('account_id')
        if not used or not periods:
            return []
        template = set(self.env['ir.model.data'].search([('model', '=', 'account.account'),
                                                         ('res_id', 'in', used.ids)]).mapped('res_id'))
        custom = used.filtered(lambda account: account.id not in template)
        if not custom:
            return []
        year = max(start.year for start, _ in periods)
        reported = {account_id for issue in issues if issue.get('model') == 'account.account' for account_id in issue.get('ids', [])}
        resolution = custom._lu_pcn_resolution(year)
        gaps = []
        for account in custom.sorted('code'):
            row = resolution[account.id]
            if row.get('resolved_code') or account.id in reported:
                continue
            gaps.append({'code': 'pcn_mapping_missing', 'model': 'account.account', 'ids': [account.id],
                'field': 'lu_pcn_code', 'year': year, 'suggested_owner': 'internal_configuration',
                'source_code': account.code, 'reason': row.get('reason'), 'custom_account': True,
                'message': 'Custom account ' + (account.code or '') + ' ' + (account.name or '') + ' has posted lines '
                           'but resolves to no PCN leaf (' + str(row.get('reason')) + '). The annual accounts cannot '
                           'present it once it carries a balance; classify it with lu_pcn_code or a resolving code.'})
        return gaps
