"""Conservative chart-identity defaults, validated against effective form profiles.

Source: Odoo 17 l10n_lu/data/template/account.account-lu.csv and the pinned
TVA_DECA field lists. These classify already-selected accounts, not documents,
VAT eligibility, recognition, or a custom account that resembles a standard code.
"""
from .profiles import load_profile

# Template identity, original code, native type, annual leaf. General
# subcontracting (6121) is deliberately absent: source purposes vary.
STANDARD = {
    'lu_2020_account_7033': ('7033', 'income', '004'),
    'lu_2011_account_6132': ('6132', 'expense', '188'),
    'lu_2011_account_61338': ('61338', 'expense', '328'),
}


def standard_fields(xmlid, code, account_type, year, form='TVA_DECA'):
    if form != 'TVA_DECA':
        return []
    for name, (original, kind, field) in STANDARD.items():
        if not xmlid.endswith('_' + name) or not xmlid.startswith('account.'):
            continue
        if code != original and not (code.startswith(original) and set(code[len(original):]) == {'0'}):
            return []
        if account_type != kind:
            return []
        profile = load_profile(form, year)
        if profile['fields'].get(field) not in {'N', 'I'} or field in profile['formulas']:
            raise ValueError('Standard reporting destination absent from effective native form')
        return [field]
    return []

STANDARD_NAMES = {
    'lu_2020_account_7033': 'Sales of services not mentioned above',
    'lu_2011_account_6132': 'IT services',
    'lu_2011_account_61338': 'Other banking and similar services (except interest and similar expenses)',
}
