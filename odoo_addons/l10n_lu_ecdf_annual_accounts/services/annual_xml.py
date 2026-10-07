"""PCN2020 standard mapping, small-entity abbreviated annual XML (2023–2026).

Unclosed trial balances only: account 142 must be zero; result comes from 6/7.
No custom mapping, IFRS, exemption, or guessed mapping of non-leaf balances.
"""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from odoo.addons.l10n_lu_ecdf_base.services.ecdf import build_envelope, serialize_xml, format_decimal, ECDF_NAMESPACE
from odoo.addons.l10n_lu_ecdf_base.services.profiles import RESOURCES, load_profile, calculate_fields, validate_fields, money


def validate_source_evidence(value, *, allow_empty=False):
    """Validate shape before consumers iterate; never guess or rewrite evidence."""
    message = ('Source evidence must be a nonempty JSON array of objects with '
               'a nonempty reference and a 64-character hexadecimal sha256; '
               'use [{"reference":"retained/source.pdf","sha256":"<SHA-256>"}], '
               'not a sources wrapper or a path key.')
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ValueError(message)
    for item in value:
        if (not isinstance(item, dict) or not isinstance(item.get('reference'), str)
                or not item['reference'].strip() or not isinstance(item.get('sha256'), str)
                or not re.fullmatch(r'[a-fA-F0-9]{64}', item['sha256'])):
            raise ValueError(message)
    return value


def _pcn_nodes(year):
    load_profile('CA_PLANCOMPTA', year)
    root = ET.parse(RESOURCES / f'CA_PLANCOMPTA-{year}.fieldlist').getroot()
    nodes = {}
    for line in root.findall('line'):
        code = line.get('num')
        pairs = {f.get('type'):f.get('id') for f in line.findall('field')}
        if code and 'debit' in pairs and 'credit' in pairs:
            nodes[code] = pairs
    return nodes


def _pcn_leaf(nodes, code):
    candidates = [n for n in nodes if code == n or (code.startswith(n) and set(code[len(n):]) == {'0'})]
    if not candidates:
        return None, 'unmapped_code'
    node = max(candidates, key=len)
    if node.startswith('106') or node == '142' or any(n != node and n.startswith(node) for n in nodes):
        return None, 'leaf_allocation_or_unclosed_balance_required'
    return node, None


def pcn_mapping_issues(year, accounts):
    """All mapping blockers in one read; does not choose accounting classifications."""
    nodes = _pcn_nodes(year)
    issues = []
    for item in accounts:
        columns = [column for column in ('current', 'previous') if money(item.get(column, 0))]
        code = str(item.get('pcn_code') or item['code'])
        _, problem = _pcn_leaf(nodes, code)
        if columns and problem:
            issues.append({'source_code': item['code'], 'name': item.get('name', ''),
                           'mapped_code': code, 'columns': columns, 'problem': problem})
    return issues


def pcn_resolutions(year, codes):
    """Metadata only; no balances, mapping choice, or zero-amount shortcut."""
    try:
        nodes = _pcn_nodes(year)
    except (OSError, ValueError, KeyError):
        return {code: {'state': 'unknown', 'year': year, 'selected_code': code, 'reason': 'pcn_profile_unavailable'} for code in codes}
    result = {}
    for code in codes:
        node, problem = _pcn_leaf(nodes, str(code))
        result[code] = {'state': 'missing' if problem else 'resolved', 'year': year,
                        'selected_code': code, 'resolved_code': node, 'reason': problem}
    return result


def pcn_tree(year):
    """Official PCN hierarchy for a year: labels, parents, children and posting role.

    Read from the pinned CA_PLANCOMPTA field list, the same profile reports use.
    A leaf is a valid account classification target; an intermediate node is a
    heading whose balance must be allocated to one of its leaves.
    """
    load_profile('CA_PLANCOMPTA', year)
    root = ET.parse(RESOURCES / f'CA_PLANCOMPTA-{year}.fieldlist').getroot()
    nodes = {}
    for line in root.findall('line'):
        code = line.get('num')
        if not code or not code.isdigit():
            continue
        nodes[code] = {'code': code, 'level': int(line.get('level') or 0),
                       'label': {lang: ' '.join((line.findtext(f'label/{lang}') or '').split()) for lang in ('EN', 'FR')},
                       'parent': None, 'children': []}
    for code, node in nodes.items():
        parents = [other for other in nodes if other != code and code.startswith(other)]
        if parents:
            node['parent'] = max(parents, key=len)
            nodes[node['parent']]['children'].append(code)
    for node in nodes.values():
        node['children'].sort()
        _, problem = _pcn_leaf({k: {} for k in nodes}, node['code'])
        node['postable'] = problem is None
    return nodes


def pcn_presentations(year, nodes_wanted):
    """Official statement lines each resolved PCN leaf feeds; labels only, no amounts.

    A leaf feeds every mapped row that lists it or one of its ancestors; a heading
    covers the rows of its descendants. A debit balance adds to those rows and a
    credit balance subtracts from them.
    """
    nodes = _pcn_nodes(year)
    by_id = {}
    for code, pair in nodes.items():
        by_id[pair['debit']] = code
    mapping = ET.parse(RESOURCES / f'PCN-mapping-{year}.xml').getroot()
    rows = {}
    for target in mapping:
        form = target.get('type')
        if form not in ('CA_BILANABR', 'CA_COMPPABR'):
            continue
        labels, stack = {}, {}
        for line in ET.parse(RESOURCES / f'{form}-{year}.fieldlist').getroot().findall('line'):
            level = int(line.get('level') or 0)
            stack = {k: v for k, v in stack.items() if k < level}
            stack[level] = ' '.join((line.get('num', '') + ' ' + ' '.join((line.findtext('label/EN') or '').split())).split())
            # Full section path, e.g. Current assets > Debtors > within one year.
            path = ' > '.join(stack[k] for k in sorted(stack)
                              if k == level or not stack[k].upper().startswith('TOTAL'))
            for field in line.findall('field'):
                labels[field.get('id')] = path
        for row in target.findall('Mapping'):
            for pair in row:
                code = by_id.get(pair.get('debitId'))
                if code:
                    rows.setdefault(code, []).append({'form': form, 'field': row.get('fieldId'),
                                                      'label': labels.get(row.get('fieldId'), '')})
    result = {}
    for node in nodes_wanted:
        if not node:
            continue
        # A leaf feeds rows mapped at it or an ancestor; a heading also covers its descendants.
        lines = [line for code, items in rows.items() if node.startswith(code) or code.startswith(node) for line in items]
        result[node] = sorted({(l['form'], l['field']): l for l in lines}.values(), key=lambda l: (l['form'], l['field']))
    return result


def pcn_values(year, accounts, column, *, provisional=False):
    nodes = _pcn_nodes(year)
    balances = {code:Decimal(0) for code in nodes}
    for item in accounts:
        value = money(item.get(column, 0))
        if not value:
            continue
        code = str(item.get('pcn_code') or item['code'])
        node, problem = _pcn_leaf(nodes, code)
        if problem == 'unmapped_code':
            raise ValueError(f'Unmapped PCN account {code} ({column}: {value})')
        if problem:
            raise ValueError(f'PCN account {code} needs leaf allocation or unclosed trial balance ({column})')
        balances[node] += value
    values = {}
    for node, pair in nodes.items():
        net = money(sum((v for code,v in balances.items() if code.startswith(node)), Decimal(0)))
        values[pair['debit']] = max(net,Decimal(0))
        values[pair['credit']] = max(-net,Decimal(0))
    values.pop('2955',None)
    values['2956'] = Decimal(0)
    profile = load_profile('CA_PLANCOMPTA',year)
    values, adjustments = calculate_fields(profile,values)
    # Forbidden field is not emitted, including as an implicit zero.
    values.pop('2955',None)
    if not provisional and values['2957'] != values['2958']:
        raise ValueError(f'Unbalanced {column} PCN: debit {values["2957"]}, credit {values["2958"]}')
    return values


def statement_values(year, pcn, form, *, provisional=False):
    mapping = ET.parse(RESOURCES/f'PCN-mapping-{year}.xml').getroot()
    target = next(t for t in mapping if t.get('type') == form)
    raw = {}
    for row in target.findall('Mapping'):
        key = row.get('fieldId')
        net = sum((pcn.get(p.get('debitId'),Decimal(0))-pcn.get(p.get('creditId'),Decimal(0)) for p in row),Decimal(0))
        raw[key] = money(net if form=='CA_BILANABR' and int(key)<300 else -net)
    if form == 'CA_BILANABR':
        raw['321'] = pcn['0161']
    profile = load_profile(form,year)
    values, _ = calculate_fields(profile,raw)
    # Comparatives are populated from their independently calculated PCN, not zeroed here.
    values = {k:v for k,v in values.items() if int(k)%2 == 1 and profile['fields'].get(k)=='N'}
    errors = validate_fields(profile, values)
    if errors and not provisional:
        raise ValueError(form+': '+'; '.join(errors))
    return values


def annual_snapshot(*, year, period_start, period_end, accounts, average_staff, small_entity_confirmed, source_evidence, as_of, provisional=False):
    load_profile('CA_PLANCOMPTA',year)
    start,end,today = (date.fromisoformat(v) for v in (period_start,period_end,as_of))
    if start.year != year or start > end or (end > today and not provisional):
        raise ValueError('Financial-year dates must start in the form year and end on/before as_of')
    if (end-start).days > 730:
        raise ValueError('Financial years longer than two years are outside this profile')
    if small_entity_confirmed is not True and not provisional:
        raise ValueError('Evidenced small-entity abbreviated presentation is required')
    staff = money(average_staff) if average_staff is not None else None
    if staff is not None and staff < 0:
        raise ValueError('Average staff cannot be negative')
    validate_source_evidence(source_evidence)
    issues = []
    if provisional:
        if end > today: issues.append({'kind': 'financial_period_open'})
        if small_entity_confirmed is not True: issues.append({'kind': 'presentation_eligibility_unconfirmed'})
        if staff is None: issues.append({'kind': 'average_staff_unconfirmed'})
        opposite = [item for item in accounts if item.get('source_account_id') and item.get('pcn_code') in ('4015', '44113', '44123')
                    and (money(item.get('current', 0)) or money(item.get('previous', 0)))]
        if opposite:
            # Correctly presented, but often unapplied payments or unposted invoices/bills.
            issues.append({'kind': 'opposite_partner_balances_presented',
                           'rows': [{'pcn_code': item['pcn_code'], 'source_code': item['code'],
                                     'current': item.get('current', '0'), 'previous': item.get('previous', '0')} for item in opposite],
                           'meaning': 'Customer credit or supplier debit balances are presented separately; confirm unapplied payments and unposted documents.'})
        gaps = pcn_mapping_issues(year, accounts)
        issues.extend({'kind': 'pcn_classification_missing', **gap} for gap in gaps)
        missing = {gap['source_code'] for gap in gaps}
        classified = [item for item in accounts if item['code'] not in missing]
    else:
        if staff is None: raise ValueError('Evidenced average staff value must be confirmed')
        classified = accounts
    current = pcn_values(year,classified,'current',provisional=provisional)
    previous = pcn_values(year,classified,'previous',provisional=provisional)
    if staff is not None:
        current['2939'] = staff
    else:
        current.pop('2939', None)
    if provisional:
        for name, values in [('current', current), ('previous', previous)]:
            if values['2957'] != values['2958']:
                issues.append({'kind': 'classified_pcn_unbalanced', 'column': name})
    statements = {}
    for form in ('CA_BILANABR','CA_COMPPABR'):
        values=statement_values(year,current,form,provisional=provisional)
        values.update({str(int(k)+1):v for k,v in statement_values(year,previous,form,provisional=provisional).items()})
        statements[form]=values
    for suffix in ('','previous'):
        b=statements['CA_BILANABR'];p=statements['CA_COMPPABR'];offset=1 if suffix else 0
        if b[str(201+offset)] != b[str(405+offset)] or b[str(321+offset)] != p[str(669+offset)]:
            if not provisional: raise ValueError('Cross-statement balance/result controls failed: '+(suffix or 'current'))
            issues.append({'kind': 'cross_statement_control_failed', 'column': suffix or 'current'})
    payload = dict(year=year,period_start=period_start,period_end=period_end,currency='EUR',
                   source_evidence=source_evidence,accounts=accounts,
                   provisional=provisional, issues=issues,
                   field_labels={form:{field.get('id'):((line.get('num','')+' '+(line.findtext('label/EN') or '')).strip()+' '+field.get('type',''))
                       for line in ET.parse(RESOURCES/f'{form}-{year}.fieldlist').getroot().findall('line')
                       for field in line.findall('field')} for form in ('CA_PLANCOMPTA','CA_BILANABR','CA_COMPPABR')},
                   forms={'CA_PLANCOMPTA':current,**statements},
                   mapping_sha256=hashlib.sha256((RESOURCES/f'PCN-mapping-{year}.xml').read_bytes()).hexdigest(),
                   profile_sha256={f:load_profile(f,year)['sha256'] for f in ('CA_PLANCOMPTA','CA_BILANABR','CA_COMPPABR')})
    return json.loads(json.dumps(payload,default=str))


def build_annual_accounts_xml(*, snapshot, file_reference, interface, agent, declarer, language='FR'):
    if snapshot.get('provisional'):
        raise ValueError('A provisional calculation is not a filing package')
    if language not in {'FR','DE','EN'}:
        raise ValueError('Unsupported language')
    if set(snapshot['forms']) != {'CA_PLANCOMPTA','CA_BILANABR','CA_COMPPABR'}:
        raise ValueError('Annual package requires exactly PCN, abbreviated balance and P&L')
    for form,values in snapshot['forms'].items():
        profile=load_profile(form,snapshot['year'])
        unknown=set(values)-set(profile['fields'])
        if unknown:
            raise ValueError('Unknown annual fields: '+', '.join(sorted(unknown)))
        errors=validate_fields(profile,values)
        if errors:
            raise ValueError(form+': '+'; '.join(errors))
    b=snapshot['forms']['CA_BILANABR'];p=snapshot['forms']['CA_COMPPABR']
    for offset in (0,1):
        if money(b[str(201+offset)])!=money(b[str(405+offset)]) or money(b[str(321+offset)])!=money(p[str(669+offset)]):
            raise ValueError('Cross-statement controls failed')
    root,parent=build_envelope(file_reference=file_reference,interface=interface,agent=agent,declarer=declarer)
    tag=lambda n:f'{{{ECDF_NAMESPACE}}}{n}'
    group=ET.SubElement(parent,tag('DeclarationGroup'))
    for form in ('CA_PLANCOMPTA','CA_BILANABR','CA_COMPPABR'):
        values=snapshot['forms'][form]
        declaration=ET.SubElement(group,tag('Declaration'),type=form,model='1',language=language)
        ET.SubElement(declaration,tag('Year')).text=str(snapshot['year'])
        ET.SubElement(declaration,tag('Period')).text='1'
        data=ET.SubElement(declaration,tag('FormData'))
        for key,value in [('01',date.fromisoformat(snapshot['period_start']).strftime('%d/%m/%Y')),('02',date.fromisoformat(snapshot['period_end']).strftime('%d/%m/%Y')),('03','EUR')]:
            ET.SubElement(data,tag('TextField'),id=key).text=value
        profile=load_profile(form,snapshot['year'])
        for key,value in sorted(values.items()):
            if profile['fields'].get(key) not in {'N','I'} or key in profile['forbidden']:
                continue
            # Do not populate optional zero fields: PCN pair exclusivity uses presence.
            if money(value) or key in profile['required']:
                ET.SubElement(data,tag('NumericField'),id=key).text=format_decimal(value)
        if form=='CA_PLANCOMPTA':
            for key in ('2947','2948','2949'):
                ET.SubElement(data,tag('Choice'),id=key).text='1'
    ET.SubElement(group,tag('MappingTable'),mapping='standard')
    return serialize_xml(root)
