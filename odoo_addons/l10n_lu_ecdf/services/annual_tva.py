"""Annual eCDF serialization from authoritative accounting and supplementary inputs.

Compute form totals, never recompute VAT from a taxable base. Full calendar-year
TVA_DECA/TVA_DECAS profiles 2023–2026; authority acceptance is separate.
"""
import xml.etree.ElementTree as ET
import re
from decimal import Decimal
from datetime import date
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import build_envelope, serialize_xml, format_decimal, ECDF_NAMESPACE, validate_official_v2
from odoo.addons.l10n_lu_ecdf_base.services.profiles import load_profile, calculate_fields, validate_fields, money

# Annual core return including sales by activity, deductions and adjustments.
# Annexes are not derived from a trial balance or silently discarded.
CORE = set(f'{i:03}' for i in range(1,106)) | {'152','194','195','196','202','203','226','227','228'} | set(f'{i:03}' for i in range(403, 1000))
CORE -= {'411','412','413','414','415'}  # repeated annex table


def require_tax_amounts(profile, raw):
    """Missing VAT is an input exception, never an invitation to apply a rate."""
    pairs=[(base, pair[0]) for base,pair in profile['rates'].items()]
    pairs += [('033','042'),('416','417'),('451','452')]
    for base,tax in pairs:
        if base in raw and money(raw[base]) and tax not in raw:
            raise ValueError(f'Explicit Odoo or evidenced tax amount {tax} required for base {base}')


def annual_fields(year, raw):
    profile = load_profile('TVA_DECA', year)
    # A flat scalar export cannot represent the repeated supplementary expense table.
    repeated = {'411','412','413'}
    if any(k in repeated and v not in (0, '0', '0.00', '', None) for k,v in raw.items()):
        raise ValueError('Repeated supplementary expense table requires its XML contract: 411–415')
    unknown = set(raw) - set(profile['fields'])
    if unknown:
        raise ValueError('Unknown annual fields: ' + ', '.join(sorted(unknown)))
    if any(profile['fields'][k] not in {'N','I'} for k in raw):
        raise ValueError('Use text_fields for nonnumeric annual fields')
    numeric = {k:money(v) for k,v in raw.items() if k not in repeated}
    formulas = {k:v for k,v in profile['formulas'].items() if k not in repeated}
    # Official stock equations are bidirectional controls. Require one evidenced
    # split and calculate its complement instead of recursively following a cycle.
    for total,left,right in (('163','164','165'),('176','177','178')):
        if left in numeric:
            formulas.pop(left, None)
        else:
            formulas.pop(right, None)
            if any(numeric.get(ref) for _,ref in formulas[total]) and right not in numeric:
                raise ValueError('Stock classification requires field '+left+' or '+right)
    aliases=[('103','076'),('104','102'),('361','414'),('362','415')]
    for left,right in (('366','380'),):
        if left in numeric:
            aliases.append((right,left))
        else:
            aliases.append((left,right))
    # These ratios are printed on the official annex, but not captured by the
    # generic sum-rule compiler. Never guess private kilometres or depreciation.
    if numeric.get('383') or numeric.get('384'):
        if not numeric.get('383') or numeric.get('384',0) > numeric['383'] or numeric.get('384',0)<0:
            raise ValueError('Private vehicle kilometres require 0 <= private <= positive total')
        numeric['385']=money(numeric.get('384',0)/numeric['383']*100)
    vehicle_cost=sum((numeric.get(k,0) for k in ('368','372','374','376','378','380','366')),Decimal(0))
    # 366 and 380 are aliases: count depreciation only once.
    if '366' in numeric and '380' in numeric:
        vehicle_cost-=numeric['366']
    if vehicle_cost:
        if '385' not in numeric:
            raise ValueError('Private-use vehicle percentage or kilometres required')
        numeric['386']=money(vehicle_cost*numeric['385']/100)
    if any(k in numeric for k in ('363','364','365','366','380')):
        numeric['367']=money(numeric.get('363',0)+numeric.get('364',0)-numeric.get('365',0)-numeric.get('366',numeric.get('380',0)))
    if any(numeric.get(k) for k in ('386','388')):
        aliases.append(('010','389'))
    calculation_profile={**profile,'formulas':formulas}
    require_tax_amounts(profile, numeric)
    values,adjustments=calculate_fields(calculation_profile,numeric,aliases=aliases,rates=False)
    values={k:v for k,v in values.items() if k not in repeated}
    check_profile={**profile,'aliases':{k:v for k,v in profile['aliases'].items() if k not in repeated and v not in repeated}}
    errors=validate_fields(check_profile,values)
    for key in ('163','164','165','176','177','178'):
        if values.get(key,0)<0:
            errors.append('Stock split cannot be negative: '+key)
    if errors:
        raise ValueError('; '.join(errors))
    return values,adjustments


def reconcile_periodic(year, annual, periods, regime):
    if regime not in {'annual_only', 'quarterly', 'monthly'}:
        raise ValueError('Unknown annual filing regime')
    expected = set() if regime == 'annual_only' else set(range(1,13 if regime == 'monthly' else 5))
    seen = set()
    totals = {k:Decimal(0) for k in ('103','104','105')}
    for item in periods:
        if type(item['period']) is not int or item['year'] != year or item['period'] not in expected or item['period'] in seen:
            raise ValueError('Periodic reconciliation requires distinct matching-year periods')
        if not re.fullmatch(r'[0-9a-f]{64}',item.get('source_sha256','')):
            raise ValueError('Periodic declaration snapshot SHA-256 required')
        expected_type='TVA_DECM' if regime == 'monthly' else 'TVA_DECT'
        if item.get('type',expected_type) != expected_type:
            raise ValueError('Periodic snapshot form does not match filing regime')
        if money(item['fields']['103'])-money(item['fields']['104']) != money(item['fields']['105']):
            raise ValueError('Periodic snapshot control 105 must equal 103 minus 104')
        seen.add(item['period'])
        for key in totals:
            totals[key] += money(item['fields'][key])
    if seen != expected:
        raise ValueError('Missing periodic declaration snapshots: '+str(sorted(expected-seen)))
    return {k:{'annual':str(annual[k]),'periodic':str(money(totals[k])), 'difference':str(money(annual[k]-totals[k]))} for k in totals}


def rcs_deposit_choice(deposited):
    """2025 TVA_DECA section F: actual completed RCS annual-accounts deposit."""
    if type(deposited) is not bool:
        raise ValueError('Establish whether the annual accounts have already been deposited with the Luxembourg RCS; unknown is not no')
    return {'998': 1, '999': 0} if deposited else {'998': 0, '999': 1}


def annual_numeric_fields(year, fields, expense_rows=()):
    """Native annual arithmetic, independent of filing transport/readiness."""
    fields = dict(fields)
    for key, value in {'233': 1, '234': 1, '235': 31, '236': 12}.items():
        if key in fields and money(fields[key]) != value:
            raise ValueError('Only full calendar-year annual periods are supported')
        fields[key] = value
    if len(expense_rows) > 42:
        raise ValueError('Official annual expense annex permits at most 42 rows')
    rows = []
    for row in expense_rows:
        if set(row) != {'411', '412', '413'} or not isinstance(row['411'], str) or not row['411'].strip():
            raise ValueError('Expense table rows require description 411 and amounts 412/413')
        rows.append({'411': row['411'], '412': str(money(row['412'])), '413': str(money(row['413']))})
    for total, source in (('414', '412'), ('415', '413')):
        amount = money(sum((Decimal(row[source]) for row in rows), Decimal(0)))
        if total in fields and money(fields[total]) != amount:
            raise ValueError('Expense table total mismatch: ' + total)
        fields[total] = amount
    values, adjustments = annual_fields(year, fields)
    return values, adjustments, rows


def simplified_numeric_fields(year, fields):
    profile = load_profile('TVA_DECAS', year)
    raw = dict(fields)
    for key, value in {'233': 1, '234': 1, '235': 31, '236': 12}.items():
        if key in raw and money(raw[key]) != value:
            raise ValueError('Only full calendar-year simplified returns supported')
        raw[key] = value
    require_tax_amounts(profile, raw)
    values, adjustments = calculate_fields(profile, raw, rates=False)
    errors = validate_fields(profile, values)
    if errors:
        raise ValueError('; '.join(errors))
    return values, adjustments


def build_annual_tva_xml(*, file_reference, interface, agent, declarer, year, fields, regime, periodic=(), language='FR', text_fields=None, expense_rows=(), choices=None, as_of=None):
    if language not in {'FR','DE','EN'}:
        raise ValueError('Unsupported language')
    choices=dict(choices or {})
    if choices.get('998',0)+choices.get('999',0) != 1:
        raise ValueError('Establish whether the annual accounts for this year have already been deposited with the Luxembourg RCS (yes or no); use retained evidence before asking for a missing fact')
    choices.setdefault('204',1 if not choices.get('205') else 0)
    choices.setdefault('205',0)
    if choices['204']+choices['205'] != 1:
        raise ValueError('Select exactly one sales/receipts regime 204/205')
    profile=load_profile('TVA_DECA',year)
    for key,value in choices.items():
        if profile['fields'].get(key) != 'C' or type(value) is not int or value not in (0,1):
            raise ValueError('Invalid annual choice '+str(key))
    if date(year,12,31) > (date.fromisoformat(as_of) if as_of else date.today()):
        raise ValueError('Annual period end must not be in the future')
    values, adjustments, rows = annual_numeric_fields(year, fields, expense_rows)
    reconciliation = reconcile_periodic(year, values, periodic, regime)
    root, parent = build_envelope(file_reference=file_reference, interface=interface, agent=agent, declarer=declarer)
    tag = lambda n:f'{{{ECDF_NAMESPACE}}}{n}'
    declaration = ET.SubElement(parent,tag('Declaration'),type='TVA_DECA',model='1',language=language)
    ET.SubElement(declaration,tag('Year')).text=str(year)
    ET.SubElement(declaration,tag('Period')).text='1'
    data=ET.SubElement(declaration,tag('FormData'))
    selected=annual_field_selection(profile,values,text_fields or {})
    for k,v in sorted(values.items()):
        if k in selected:
            ET.SubElement(data,tag('NumericField'),id=k).text=str(int(v)) if profile['fields'][k]=='I' else format_decimal(v)
    profile=load_profile('TVA_DECA',year)
    for key,value in sorted((text_fields or {}).items()):
        if profile['fields'].get(key) != 'A' or key == '411' or not isinstance(value,str):
            raise ValueError('Unknown or unsupported annual text field '+key)
        if any(ord(c)<32 and c not in '\n\r\t' for c in value):
            raise ValueError('Invalid XML text character in '+key)
        ET.SubElement(data,tag('TextField'),id=key).text=value
    # Regime choices describe the supplied accounting results; no cash recalculation.
    for key,value in sorted(choices.items()):
        ET.SubElement(data,tag('Choice'),id=key).text=str(value)
    if rows:
        table=ET.SubElement(data,tag('Table'))
        for number,row in enumerate(rows,1):
            line=ET.SubElement(table,tag('Line'),num=str(number))
            ET.SubElement(line,tag('TextField'),id='411').text=row['411']
            for key in ('412','413'):
                ET.SubElement(line,tag('NumericField'),id=key).text=format_decimal(Decimal(row[key]))
    xml=serialize_xml(root)
    from odoo.addons.l10n_lu_ecdf_base.services.profiles import RESOURCES
    errors=validate_official_v2(xml)
    if errors:
        raise ValueError('; '.join(errors))
    return xml, {'choices':choices, 'fields':{k:str(v) for k,v in values.items()}, 'text_fields':text_fields or {}, 'expense_rows':rows, 'reconciliation':reconciliation,'rounding_adjustments':adjustments, 'profile_sha256':load_profile('TVA_DECA',year)['sha256'], 'validation_scope':'official-public-v2-XSD plus implemented form controls; not authority acceptance'}


def build_simplified_tva_xml(*,file_reference,interface,agent,declarer,year,fields,language='FR',as_of=None):
    profile=load_profile('TVA_DECAS',year)
    if date(year,12,31) > (date.fromisoformat(as_of) if as_of else date.today()):
        raise ValueError('Annual period end must not be in the future')
    values,adjustments=simplified_numeric_fields(year,fields)
    if language not in {'FR','DE','EN'}:
        raise ValueError('Unsupported language')
    root,parent=build_envelope(file_reference=file_reference,interface=interface,agent=agent,declarer=declarer)
    tag=lambda n:f'{{{ECDF_NAMESPACE}}}{n}'
    declaration=ET.SubElement(parent,tag('Declaration'),type='TVA_DECAS',model='1',language=language)
    ET.SubElement(declaration,tag('Year')).text=str(year)
    ET.SubElement(declaration,tag('Period')).text='1'
    data=ET.SubElement(declaration,tag('FormData'))
    for key,value in sorted(values.items()):
        ET.SubElement(data,tag('NumericField'),id=key).text=str(int(value)) if profile['fields'][key]=='I' else format_decimal(value)
    xml=serialize_xml(root)
    from odoo.addons.l10n_lu_ecdf_base.services.profiles import RESOURCES
    errors=validate_official_v2(xml)
    if errors:
        raise ValueError('; '.join(errors))
    return xml,{'type':'TVA_DECAS','year':year,'fields':{k:str(v) for k,v in values.items()},'text_fields':{},'expense_rows':[],'reconciliation':{},'rounding_adjustments':adjustments,'profile_sha256':profile['sha256'],'validation_scope':'official-public-v2-XSD plus implemented form controls; not authority acceptance'}


def annual_field_selection(profile, values, texts):
    selected={k for k,v in values.items() if v} | set(profile['required']) | set(texts)
    changed=True
    while changed:
        old=set(selected)
        for key,refs in profile.get('conditional_required',{}).items():
            if set(refs)&selected:
                selected.add(key)
        changed=selected!=old
    for key in selected:
        if profile['fields'].get(key)=='A' and not texts.get(key):
            raise ValueError('Annual descriptive field required by entered amounts: '+key)
    return selected
