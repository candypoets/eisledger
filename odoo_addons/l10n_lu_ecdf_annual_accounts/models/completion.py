"""Use the annual report PCN validator on relevant native balances."""
from odoo import models
from ..services.annual_xml import pcn_mapping_issues


class AnnualCompletion(models.AbstractModel):
    _inherit = 'eisledger.accounting.workbench'

    def _completion_providers(self, company, lines):
        providers = super()._completion_providers(company, lines)
        issues = []; observations = []
        periods = {tuple(company.compute_fiscalyear_dates(day)[key] for key in ('date_from', 'date_to')) for day in set(lines.mapped('date'))}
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
            observations.append({'start': start, 'end': end, 'accounts': inputs})
            try:
                for gap in pcn_mapping_issues(start.year, inputs):
                    ids = [row['account_id'] for row in inputs if row['code'] == gap['source_code']]
                    issues.append({'code': 'pcn_mapping_missing', 'model': 'account.account', 'ids': ids,
                        'field': 'lu_pcn_code', 'year': start.year, 'suggested_owner': 'internal_configuration',
                        'message': gap['problem'], 'source_code': gap['source_code']})
            except (ValueError, KeyError) as error:
                issues.append({'code': 'year_end_profile_unavailable', 'year': start.year,
                    'suggested_owner': 'internal_configuration', 'message': str(error)})
        providers.append({'capability': 'year_end', 'state': 'issues' if issues else 'checked' if periods else 'no_recorded_work',
            'issues': issues, 'fingerprint_inputs': observations,
            'limits': 'PCN mappings for native balances; presentation/staff evidence, takeover and closing policies remain explicit report inputs.'})
        return providers
