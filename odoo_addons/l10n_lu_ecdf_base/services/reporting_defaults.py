"""Conservative chart-identity defaults, validated against effective form profiles.

Source: Odoo 17 l10n_lu/data/template/account.account-lu.csv and the pinned
TVA_DECA field lists. These classify already-selected accounts, not documents,
VAT eligibility, recognition, or a custom account that resembles a standard code.
"""
from .profiles import load_profile

# Template identity, original code, native type, annual leaf. General
# subcontracting (6121) is deliberately absent: source purposes vary.
CHART_SOURCE = "https://raw.githubusercontent.com/odoo/odoo/17.0/addons/l10n_lu/data/template/account.account-lu.csv"
CHART_SHA256 = 'c75cb72e2671175c59a19eecfea839d832edcea47268f72f93ca871a6dfb4454'
STANDARD = {'lu_2011_account_61221': ('61221', 'expense', '353'),
 'lu_2020_account_61228': ('61228', 'expense', '353'),
 'lu_2011_account_6132': ('6132', 'expense', '188'),
 'lu_2011_account_61333': ('61333', 'expense', '328'),
 'lu_2011_account_61334': ('61334', 'expense', '328'),
 'lu_2011_account_61336': ('61336', 'expense', '328'),
 'lu_2011_account_61338': ('61338', 'expense', '328'),
 'lu_2011_account_61341': ('61341', 'expense', '188'),
 'lu_2011_account_61342': ('61342', 'expense', '188'),
 'lu_2011_account_61348': ('61348', 'expense', '188'),
 'lu_2011_account_6135': ('6135', 'expense', '188'),
 'lu_2011_account_6146': ('6146', 'expense', '331'),
 'lu_2011_account_61511': ('61511', 'expense', '347'),
 'lu_2011_account_61515': ('61515', 'expense', '347'),
 'lu_2011_account_61518': ('61518', 'expense', '347'),
 'lu_2011_account_61531': ('61531', 'expense', '343'),
 'lu_2011_account_6161': ('6161', 'expense', '343'),
 'lu_2011_account_6162': ('6162', 'expense', '343'),
 'lu_2011_account_6165': ('6165', 'expense', '343'),
 'lu_2011_account_6168': ('6168', 'expense', '343'),
 'lu_2020_account_61843': ('61843', 'expense', '291'),
 'lu_2020_account_61845': ('61845', 'expense', '287'),
 'lu_2020_account_61851': ('61851', 'expense', '332'),
 'lu_2020_account_61853': ('61853', 'expense', '345'),
 'lu_2011_account_6187': ('6187', 'expense', '336'),
 'lu_2011_account_62111': ('62111', 'expense', '114'),
 'lu_2011_account_621121': ('621121', 'expense', '114'),
 'lu_2011_account_621122': ('621122', 'expense', '114'),
 'lu_2011_account_621123': ('621123', 'expense', '114'),
 'lu_2011_account_621128': ('621128', 'expense', '114'),
 'lu_2011_account_62114': ('62114', 'expense', '114'),
 'lu_2011_account_62115': ('62115', 'expense', '114'),
 'lu_2011_account_62116': ('62116', 'expense', '114'),
 'lu_2011_account_62117': ('62117', 'expense', '114'),
 'lu_2011_account_6218': ('6218', 'expense', '114'),
 'lu_2011_account_6222': ('6222', 'expense', '249'),
 'lu_2020_account_7033': ('7033', 'income', '004')}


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

STANDARD_NAMES = {'lu_2011_account_61221': 'Buildings',
 'lu_2020_account_61228': 'Other',
 'lu_2011_account_6132': 'IT services',
 'lu_2011_account_61333': 'Bank account charges and bank commissions (included custody fees on securities)',
 'lu_2011_account_61334': 'Charges for electronic means of payment',
 'lu_2011_account_61336': 'Factoring services',
 'lu_2011_account_61338': 'Other banking and similar services (except interest and similar expenses)',
 'lu_2011_account_61341': 'Legal, litigation and similar fees',
 'lu_2011_account_61342': 'Accounting, tax consulting, auditing and similar fees',
 'lu_2011_account_61348': 'Other professional fees',
 'lu_2011_account_6135': 'Notarial and similar fees',
 'lu_2011_account_6146': 'Third-party insurance',
 'lu_2011_account_61511': 'Press advertising',
 'lu_2011_account_61515': 'Catalogues, printed materials and publications',
 'lu_2011_account_61518': 'Other purchases of advertising services',
 'lu_2011_account_61531': 'Postal charges',
 'lu_2011_account_6161': 'Transportation of purchased goods',
 'lu_2011_account_6162': 'Transportation of sold goods',
 'lu_2011_account_6165': 'Collective staff transportation',
 'lu_2011_account_6168': 'Other transportation',
 'lu_2020_account_61843': 'Gas',
 'lu_2020_account_61845': 'Electricity',
 'lu_2020_account_61851': 'Office supplies',
 'lu_2020_account_61853': 'Work clothes',
 'lu_2011_account_6187': 'Contributions to professional associations',
 'lu_2011_account_62111': 'Base wages',
 'lu_2011_account_621121': 'Sunday',
 'lu_2011_account_621122': 'Public holidays',
 'lu_2011_account_621123': 'Overtime',
 'lu_2011_account_621128': 'Other supplements',
 'lu_2011_account_62114': 'Incentives, bonuses and commissions',
 'lu_2011_account_62115': 'Benefits in kind',
 'lu_2011_account_62116': 'Severance pay',
 'lu_2011_account_62117': "Survivor's pay",
 'lu_2011_account_6218': 'Other benefits',
 'lu_2011_account_6222': 'Casual workers',
 'lu_2020_account_7033': 'Sales of services not mentioned above'}

# A code alone cannot distinguish these official destinations. Leave them
# unmapped unless the operator records a source-backed native override.
AMBIGUOUS = {
    '61112': 'Building rent: VAT-bearing 185 versus exempt 309 requires evidence.',
    '6121': 'Subcontracting 115 versus other third-party work 188 requires purpose.',
    '61411': 'Building insurance does not establish fire insurance (314).',
    '61517': 'Sponsorship may be advertising or a donation; source purpose is required.',
    '61532': 'Telecommunications may include internet rather than telephone (303).',
    '6138': 'Intermediary remuneration may be commissions (258) or other services (188).',
    '61412': 'Rolling stock is not necessarily a car (190); determine insured asset.',
    '6148': 'Other insurance does not identify fire, business assets or liability.',
    '6181': 'Documentation includes books and licences, not only periodicals (337).',
    '61842': 'Liquid fuels may be heating or vehicle fuel; source purpose is required.',
    '61844': 'Water and waste water does not distinguish supply from disposal.',
    '6232': 'Social costs include accident insurance (255) and other employer costs (252).',
}
