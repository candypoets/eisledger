"""Reuse annual ledger classification without creating or reviewing reports."""
import json
from odoo import models
from ..services.annual_ledger import derive_annual_fields


class VatCompletion(models.AbstractModel):
    _inherit = 'eisledger.accounting.workbench'

    def _completion_providers(self, company, lines):
        providers = super()._completion_providers(company, lines)
        years = sorted(set(lines.mapped('date')))
        years = sorted({day.year for day in years})
        issues = []; observations = []; assumptions = []
        if years and company.l10n_lu_vat_filing_regime == 'unknown':
            issues.append({'code': 'vat_filing_regime_missing', 'model': 'res.company', 'ids': [company.id],
                'field': 'l10n_lu_vat_filing_regime', 'suggested_owner': 'client',
                'message': 'Recorded activity has no evidenced VAT filing regime. Preserve supported work; establish regime from retained authority evidence or request it.'})
        annual = self.env['lu.annual.vat.declaration']
        for year in years:
            known = annual.search([('company_id', '=', company.id), ('year', '=', year)])
            profiles = {(r.form_type, bool(json.loads(r.choice_fields_json or '{}').get('205'))) for r in known}
            assumptions.append({'year': year, 'basis': 'retained_declaration_choices' if profiles else 'default_accrual_profile',
                'meaning': 'Absent declaration choices use standard accrual reporting; this does not establish an evidenced cash-basis election.'})
            profiles = profiles or {('TVA_DECA', False)}
            observations.extend(known.read(['write_date', 'form_type', 'choice_fields_json']))
            for form, cash in sorted(profiles):
                try:
                    entries, gaps = annual._ledger_reporting_inputs(year, form)
                    # The report uses this exact classifier. Native amounts stay
                    # inside Odoo; completion returns only input requirements.
                    _, missing, _ = derive_annual_fields(year, entries, None, form, cash_basis=cash)
                    gaps.extend(missing)
                    observations.append({'year': year, 'form': form, 'cash': cash, 'entries': entries})
                    grouped = {}
                    for gap in gaps:
                        signature = (gap['kind'], gap.get('account_id'), gap.get('field'), gap.get('tag_id'))
                        row = grouped.setdefault(signature, {'code': gap['kind'], 'model': 'account.account' if gap.get('account_id') else 'account.move.line',
                            'ids': [gap['account_id']] if gap.get('account_id') else [], 'line_ids': [],
                            'year': year, 'form': form, 'suggested_owner': 'internal_configuration',
                            'message': 'Native annual reporting input needs evidenced configuration: ' + gap['kind'],
                            'field': 'lu_annual_vat_fields' if gap['kind'] == 'unmapped_account' else 'lu_vat_purchase_category' if gap['kind'] == 'purchase_category_missing' else None})
                        if gap.get('line_id'): row['line_ids'].append(gap['line_id'])
                    for row in grouped.values():
                        if row['model'] == 'account.move.line': row['ids'] = row['line_ids']
                    issues.extend(grouped.values())
                except (ValueError, KeyError, TypeError) as error:
                    issues.append({'code': 'vat_input_profile_unavailable', 'year': year, 'form': form,
                        'suggested_owner': 'internal_configuration', 'message': str(error)})
        providers.append({'capability': 'vat', 'state': 'issues' if issues else 'checked' if years else 'no_recorded_work',
            'issues': issues, 'years': years, 'profile_assumptions': assumptions, 'fingerprint_inputs': observations,
            'limits': 'Checks account/tag classification, profile support and filing regime. Does not establish source tax eligibility or filing readiness.'})
        return providers
