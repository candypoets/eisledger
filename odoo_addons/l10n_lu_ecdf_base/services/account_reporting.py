"""Shared persistent reporting defaults for standard Luxembourg PCN accounts.

These describe accounting classifications, not invoice facts or tax arithmetic.
Custom accounts/treatments can override them on the native account record.
"""
import re

PURCHASE_CATEGORIES = [('stocks', 'Stocks'), ('fixed_assets', 'Capital expenditure'),
                       ('operating', 'Operating expenditure')]
DEDUCTION_FIELDS = {'458': ('077', '081', '085'), '459': ('078', '082', '086'),
                    '460': ('079', '083', '087'), '461': ('404', '405', '406')}
PURCHASE_BASE_FIELDS = {'0.0': '128', '17.0': '771', '16.0': '971', '14.0': '772',
                        '13.0': '972', '12.0': '774', '8.0': '773', '7.0': '973', '3.0': '775'}


def account_defaults(code, account_type, *, year=None, xmlid=None, form="TVA_DECA"):
    fields, category = '', False
    if account_type == 'asset_fixed':
        category = 'fixed_assets'
    elif account_type in {'expense', 'expense_direct_cost'} and code[:1] == '6':
        category = 'stocks' if code.startswith('60') else 'operating'
    if code.startswith('606') and account_type in {'expense', 'expense_direct_cost'}:
        fields = '155'
    elif code.startswith('706') and account_type == 'income':
        fields = '002'
    if year is not None and xmlid:
        # Identity/name eligibility is checked by the native account model.
        # Never infer these purpose-specific defaults from a code prefix alone.
        from .reporting_defaults import standard_fields
        fields = ' '.join(standard_fields(xmlid, code, account_type, year, form)) or fields
    return fields, category


def default_classification(code, account_type, tag_names):
    """Native default annual fields and purchase category, without overrides."""
    fields, category = account_defaults(code or '', account_type)
    # LU chart account tags also contain three-digit PCN statement IDs.
    # Only explicitly namespaced VAT tags may override VAT defaults.
    tagged = [match[1] for match in (re.match(r'^TVA_DECA:(\d{3})$', name or '') for name in tag_names) if match]
    return ' '.join(tagged) or fields, category


def deduction_field(periodic_field, category):
    categories = [key for key, _ in PURCHASE_CATEGORIES]
    if periodic_field not in DEDUCTION_FIELDS or category not in categories:
        return None
    return DEDUCTION_FIELDS[periodic_field][categories.index(category)]
