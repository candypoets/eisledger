"""Evidence-preserving annual classification; no guessed activity/deduction split."""
from decimal import Decimal
from odoo.addons.l10n_lu_ecdf_base.services.profiles import load_profile, money
from odoo.addons.l10n_lu_ecdf_base.services.account_reporting import deduction_field, DEDUCTION_FIELDS


def derive_annual_fields(year, entries, mapping=None, form_type="TVA_DECA", *, cash_basis=False):
    profile=load_profile(form_type,year)
    totals={}; exceptions=[]; trace=[]
    automatic = mapping is None
    mapping = mapping or {}
    account_rules=mapping.get('accounts',{})
    tag_rules=mapping.get('tags',{})
    if not isinstance(account_rules,dict) or not isinstance(tag_rules,dict):
        raise ValueError('Annual accounts/tags mappings must be objects')
    # Automatic carry-over is restricted to independently pinned rate pairs.
    periodic=load_profile('TVA_DECT',year)
    shared={k for base,pair in profile['rates'].items() if periodic['rates'].get(base)==pair for k in (base,pair[0])}
    for entry in entries:
        balance=money(entry['balance']); line_id=entry['id']
        if not balance:
            continue
        contributions=[]
        rule=({'fields': entry.get('annual_fields', []), 'sign': -1 if entry['account_type'] in {'income','income_other'} else 1,
               'reason': 'Persistent native account reporting configuration'} if automatic and entry.get('annual_fields')
              else account_rules.get(str(entry['account_id'])))
        if cash_basis and rule is not None and rule.get('fields'):
            exceptions.append({'kind':'cash_account_classification','line_id':line_id,'account_id':entry['account_id'],
                'detail':'Accrual account balances cannot supply cash activity splits; use Odoo recognized tags or evidenced supplementary amounts.'})
            rule={'fields':[], 'reason':'Cash account classification deferred'}
        if rule is not None:
            if not isinstance(rule,dict) or not rule.get('reason'):
                raise ValueError('Each account classification needs an evidenced reason')
            destinations=rule.get('fields',[])
            sign=rule.get('sign')
            if destinations and (type(sign) is not int or sign not in (1,-1)):
                raise ValueError('Account classification sign must be 1 or -1')
            for destination in destinations:
                contributions.append((destination,balance*sign,'account'))
        elif entry['account_type'] in {'income','income_other','expense','expense_direct_cost','expense_depreciation'} and not (automatic and entry.get('stock_purchase_field')):
            exceptions.append({'kind':'unmapped_account','line_id':line_id,'account_id':entry['account_id'],'amount':str(balance)})
        for tag in entry.get('tags',[]):
            key=tag['field']
            if automatic and key in DEDUCTION_FIELDS:
                destination = deduction_field(key, entry.get('purchase_category'))
                if not destination:
                    exceptions.append({'kind':'purchase_category_missing', 'line_id':line_id,
                        'account_id':entry['account_id'], 'field':key,
                        'detail':'Native tax posting has no single evidenced purchase category. Preserve aggregate VAT; mixed-purpose global rounding requires native allocation support, never a report-side split.'})
                    continue
            elif key in tag_rules:
                target=tag_rules[key]
                if not isinstance(target,dict) or not target.get('reason'):
                    raise ValueError('Each tax-tag classification needs an evidenced reason')
                destination=target.get('field')
            elif automatic and form_type == 'TVA_DECA' and key == '423':
                # Both pinned forms explicitly name non-exempt services to an
                # identified EU customer liable for VAT. This is a leaf, not a
                # rate-pair assumption or the broader turnover classification.
                destination = '423'
            elif key in shared:
                destination=key
            else:
                # Odoo turnover and periodic deduction groupings do not determine
                # annual activity/purchase categories; require explicit treatment.
                exceptions.append({'kind':'unmapped_tax_tag','line_id':line_id,'field':key,'amount':str(balance)})
                continue
            if destination:
                amount=balance*tag['sign']*(-1 if entry.get('tax_tag_invert') else 1)
                contributions.append((destination,amount,'tag'))
        if automatic and entry.get('stock_purchase_field') and not cash_basis:
            contributions.append((entry['stock_purchase_field'], balance, 'account'))
        if len({item[0] for item in contributions}) != len(contributions):
            raise ValueError('Duplicate annual field contribution on journal item '+str(line_id))
        for destination,amount,origin in contributions:
            if profile['fields'].get(destination) not in {'N','I'}:
                raise ValueError('Unknown numeric annual mapping destination '+str(destination))
            if destination in profile['formulas']:
                raise ValueError('Map source amounts to annual leaf fields, not computed total '+destination)
            totals[destination]=totals.get(destination,Decimal(0))+amount
            trace.append({'line_id':line_id,'field':destination,'amount':str(amount),'origin':origin})
    return {k:str(money(v)) for k,v in sorted(totals.items())},exceptions,trace
