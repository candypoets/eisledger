"""Expose existing native payroll preparation outcomes; never recalculate here."""
from odoo import models


class PayrollCompletion(models.Model):
    _inherit = 'eisledger.lu.payroll.case'

    def _eisledger_completion_inputs(self, company, lines):
        cases = self.env['eisledger.lu.payroll.case'].search([('company_id', '=', company.id)], order='id')
        issues = []; observations = []
        for case in cases:
            observed = case._inspection_payload(); observations.append({'case': observed, 'write_date': case.write_date})
            if not observed['latest_attempt']:
                issues.append({'code': 'payroll_not_prepared', 'model': case._name, 'ids': [case.id],
                    'suggested_owner': 'internal_configuration', 'message': 'Payroll case has no native preparation attempt; complete supported preparation or record its precise exception.'})
            else:
                for issue in observed['latest_attempt']['issues']:
                    issues.append({'code': issue['code'], 'model': case._name, 'ids': [case.id],
                        'suggested_owner': {'client_document': 'client', 'professional_review': 'professional_review'}.get(issue.get('category'), 'internal_configuration'),
                        'message': issue.get('required_fact_or_document') or issue['code'], 'native_issue': issue})
        return {'capability': 'payroll', 'state': 'issues' if issues else 'checked' if cases else 'no_recorded_work',
            'issues': issues, 'fingerprint_inputs': observations,
            'limits': 'Retained native case preparation outcomes; no payroll calculation, approval or salary payment.'}
