"""Read-only reporting configuration for selected accounts and an effective year."""
from .account_reporting import PURCHASE_CATEGORIES, account_defaults
from .profiles import field_context


def reporting_context(year, accounts, *, form='TVA_DECA', search=None, limit=20, after=0):
    result = {'year': year, 'form': form, 'read_only': True,
              'classification_owner': 'operator',
              'scope': 'Installed form metadata, not filing-regime eligibility or source completeness. Mapping review is account-level: stock tax bases and cash recognition need native line context.',
              'contract': {'model': 'account.account', 'annual_fields': 'lu_annual_vat_fields',
                           'purchase_category': 'lu_vat_purchase_category',
                           'purchase_categories': PURCHASE_CATEGORIES,
                           'meaning': 'Configure evidenced classification once on the account; Odoo calculates reports. Defaults describe standard accounts, not source treatment. Missing source facts remain client questions; missing mapping is operator configuration.'},
              'accounts': []}
    configured = sorted({field for account in accounts for field in account.get('effective_annual_fields', (account.get('lu_annual_vat_fields') or '').split())})
    for account in accounts:
        defaults, category = account_defaults(account['code'], account['account_type'])
        mapping = account.get('effective_annual_fields', (account.get('lu_annual_vat_fields') or '').split())
        result['accounts'].append({'id': account['id'],
            'native_standard_defaults': {'annual_fields': defaults.split(), 'purchase_category': category},
            'effective_annual_fields': mapping,
            'annual_mapping_review': (not mapping and account['account_type'] in
                {'income', 'income_other', 'expense', 'expense_direct_cost', 'expense_depreciation'})})
    try:
        # No declaration search/create or current-period substitution.
        result['field_context'] = field_context(form, year, search=search,
            field_ids=None if search is not None else configured or None,
            limit=limit if search is not None or configured else 1, after=after)
        if not search and not configured:
            # Retain profile identity without dumping unrelated form labels.
            result['field_context']['fields'] = []
            result['field_context']['has_more'] = False
            result['field_context']['next_after'] = None
            result['field_context']['selection'] = 'no_configured_fields; select reporting_search for labels'
        result['state'] = 'observed'
    except (ValueError, KeyError, OSError) as error:
        result.update(state='unknown', reason='reporting_profile_or_mapping_unavailable', detail=str(error))
    return result
