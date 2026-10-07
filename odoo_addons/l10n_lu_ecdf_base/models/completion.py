"""Read-only native prerequisites. Providers share downstream input validators."""
from odoo import api, models
from ..services.workbench import digest


class Completion(models.AbstractModel):
    _inherit = 'eisledger.accounting.workbench'

    def _completion_providers(self, company, lines):
        """Addon extension point. Never infer a missing provider passed."""
        review = lines.mapped('account_id').filtered('lu_reporting_review_required')
        providers = [{'capability': 'reporting_classification',
            'state': 'issues' if review else 'checked',
            'issues': [{'code': 'reporting_classification_review', 'model': 'account.account',
                'ids': review.ids, 'field': 'lu_reporting_review_required',
                'suggested_owner': 'internal_configuration',
                'message': 'An account changed purpose or has migrated classification of unknown intent. Reassess retained overrides and evidence before clearing the review flag.'}] if review else []}]
        for capability, model in [('vat', 'lu.annual.vat.declaration'),
                                  ('year_end', 'lu.annual.accounts'),
                                  ('payroll', 'eisledger.lu.payroll.case'), ('assets', 'account.asset')]:
            if model not in self.env:
                providers.append({'capability': capability, 'state': 'not_installed', 'issues': []})
        if 'eisledger.lu.payroll.case' in self.env:
            payroll = self.env['eisledger.lu.payroll.case']
            if hasattr(payroll, '_eisledger_completion_inputs'):
                providers.append(payroll._eisledger_completion_inputs(company, lines))
            else:
                providers.append({'capability': 'payroll', 'state': 'unsupported', 'issues': []})
        if 'account.asset' in self.env:
            assets = self.env['account.asset']
            if hasattr(assets, '_eisledger_completion_inputs'):
                providers.append(assets._eisledger_completion_inputs(company, lines))
            else:
                selected = assets.search([('company_id', '=', company.id)], limit=1) if 'company_id' in assets._fields else assets.browse([])
                missing = [{'code': 'asset_prerequisites_unavailable', 'model': 'account.asset', 'ids': selected.ids,
                    'suggested_owner': 'internal_capability', 'message': 'Recorded asset work has no installed native prerequisite provider; retain its exact preparation limits.'}] if selected else []
                providers.append({'capability': 'assets', 'state': 'unsupported', 'issues': missing,
                    'limit': 'Installed asset model has no native prerequisite provider; no asset completeness claim.'})
        return providers

    @api.model
    def completion_check(self):
        company = self._company()
        lines = self.env['account.move.line'].search([
            ('company_id', '=', company.id), ('parent_state', '=', 'posted')], order='id')
        providers = self._completion_providers(company, lines)
        covered = {provider['capability'] for provider in providers}
        for capability in ('vat', 'year_end', 'payroll', 'assets'):
            if capability not in covered:
                providers.append({'capability': capability, 'state': 'unsupported', 'issues': [],
                    'limit': 'No installed native prerequisite provider; capability not certified.'})
        issues = []
        for provider in providers:
            for issue in provider.get('issues', []):
                # Issue identity is deterministic and independent of display order.
                row = dict(issue, capability=provider['capability'])
                row['key'] = digest(row)[:20]
                issues.append(row)
        accounts = lines.account_id
        # Detect unregistered native writes too. These are native observations,
        # not an application calculation or transaction-content completeness claim.
        observed = {'company': company.read(['write_date', 'l10n_lu_vat_filing_regime', 'country_id'])[0],
            'lines': lines.read(['write_date', 'account_id', 'move_id', 'date', 'parent_state']),
            'accounts': accounts.read(['write_date', 'code', 'account_type', 'lu_annual_vat_fields',
                'lu_pcn_code', 'lu_default_pcn_code', 'lu_vat_purchase_category', 'lu_standard_reporting_defaults',
                'lu_annual_vat_override_set', 'lu_purchase_category_override_set',
                'lu_reporting_review_required', 'lu_reporting_reason', 'lu_reporting_evidence_json']),
            'providers': providers}
        return {'schema_version': 1, 'company_id': company.id, 'fingerprint': digest(observed),
            'state': 'issues' if issues else 'checked', 'issues': issues,
            'providers': [{k: v for k, v in provider.items() if k not in {'issues', 'fingerprint_inputs'}} for provider in providers],
            'scope': 'Installed provider prerequisites for native recorded work. No document completeness, source classification, filing approval or unregistered capability certification.',
            'mutations': False, 'reports_generated': False}

    @api.model
    def completion_validate(self, fingerprint):
        current = self.completion_check()
        return {'current': current['fingerprint'] == fingerprint, 'fingerprint': current['fingerprint'], 'mutations': False}
