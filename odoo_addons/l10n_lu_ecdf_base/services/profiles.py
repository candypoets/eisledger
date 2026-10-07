"""Offline, year-specific public eCDF form controls, not authority validation."""
import hashlib
import re
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path

RESOURCES = Path(__file__).resolve().parents[1] / 'resources' / 'forms'
CENT = Decimal('0.01')


def money(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('A monetary field requires an explicit finite number')
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError('A monetary field requires a finite number')
        return amount.quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError('Invalid monetary value') from exc


@lru_cache(maxsize=32)
def load_profile(form, year, model='1'):
    if form not in {'TVA_DECT', 'TVA_DECM', 'TVA_DECA', 'TVA_DECAS', 'CA_PLANCOMPTA', 'CA_BILANABR', 'CA_COMPPABR'} or year not in range(2023, 2027) or model != '1':
        raise ValueError(f'Unsupported eCDF profile: {form}/{year}/model-{model}')
    path = RESOURCES / f'{form}-{year}.json'
    profile = json.loads(path.read_text())
    profile['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return profile


OUTLINE = ((re.compile(r'^[A-Z]\.\s'), 0), (re.compile(r'^[0-9]+\.'), 1), (re.compile(r'^[a-z]\)'), 2),
           (re.compile(r'^[0-9]+\)'), 3), (re.compile(r'^dont\b', re.I), 4))


def field_labels(form, year, field_ids):
    """Official label for each annual form field with its outline path.

    The field list is an outline (A. > 1. > a) > 1) > dont). Each label carries
    its ancestors, shortened, e.g. "1. Total des Ventes / Recettes … > b)
    Prestations de services". Labels are text only; no field is selected.
    """
    wanted = set(field_ids)
    if not wanted:
        return {}
    profile = load_profile(form, year)
    raw = (RESOURCES / f'{form}-{year}.fieldlist').read_bytes()
    short = lambda text: text if len(text) <= 60 else text[:59].rstrip() + '…'
    labels, stack = {}, {}
    for line in raw.decode('utf-8-sig').splitlines():
        cells = [cell.strip() for cell in line.split(';')]
        keys = [cell for cell in cells if cell in profile['fields']]
        text = ' '.join(cell for cell in cells if cell and cell not in profile['fields'])
        level = next((depth for pattern, depth in OUTLINE if pattern.match(text)), None)
        if level is not None:
            stack = {depth: value for depth, value in stack.items() if depth < level}
            # "34. a) ..." opens item 34 and its first sub-item; later "b)" lines belong to 34.
            number = re.match(r'^([0-9]+\.)\s*([a-z]\).*)$', text) if level == 1 else None
            stack[level] = number[1] if number else text
            if number:
                stack[2] = number[2]
        path = [short(stack[depth]) for depth in sorted(stack) if level is None or depth < level]
        label = ' > '.join(path + [text]) if text else ' > '.join(path)
        if level == 1 and number:
            label = ' > '.join([short(stack[d]) for d in sorted(stack) if d < 1] + [text])
        elif level == 2 and stack.get(1, '').endswith('.') and len(stack[1]) <= 4:
            label = ' > '.join([short(stack[d]) for d in sorted(stack) if d < 1] + [stack[1] + ' ' + text])
        for key in keys:
            if key in wanted and key not in labels:
                labels[key] = label or key
    return labels


def field_context(form, year, *, search=None, field_ids=None, limit=20, after=0):
    """Bounded exact labels from the installed official profile; no treatment."""
    if type(limit) is not int or not 1 <= limit <= 100 or type(after) is not int or after < 0:
        raise ValueError('Field context requires limit 1..100 and a nonnegative after offset')
    profile = load_profile(form, year)
    if field_ids is not None and (not isinstance(field_ids, list) or not 1 <= len(field_ids) <= 100
            or any(not isinstance(key, str) or key not in profile['fields'] for key in field_ids)
            or len(set(field_ids)) != len(field_ids)):
        raise ValueError('Select distinct actual field IDs from this installed form/year')
    if search is not None and (not isinstance(search, str) or not 1 <= len(search) <= 200):
        raise ValueError('Field context search requires a bounded literal label')
    raw = (RESOURCES / f'{form}-{year}.fieldlist').read_bytes()
    labels = {}
    for index, line in enumerate(raw.decode('utf-8-sig').splitlines(), 1):
        for key in line.split(';')[1:]:
            key = key.strip()
            if key in profile['fields']:
                labels.setdefault(key, []).append({'line': index, 'text': line})
    rows = [{'field': key, 'type': kind, 'official_labels': labels.get(key, []),
             'computed_total': key in profile['formulas'],
             'annual_mapping_allowed': kind in {'N', 'I'} and key not in profile['formulas'],
             'formula_inputs': [operand for _, operand in profile['formulas'].get(key, [])]}
            for key, kind in sorted(profile['fields'].items())
            if (field_ids is None or key in field_ids) and (search is None or
                any(search.casefold() in row['text'].casefold() for row in labels.get(key, [])))]
    page = rows[after:after + limit]
    return {'form': form, 'year': year, 'profile_sha256': profile['sha256'],
            'fieldlist_sha256': hashlib.sha256(raw).hexdigest(), 'fields': page,
            'matched_count': len(rows), 'has_more': after + len(page) < len(rows),
            'next_after': after + len(page), 'classification_owner': 'operator', 'read_only': True}


def calculate_fields(profile, raw, *, aliases=(), rates=False):
    """Compute totals; retain and disclose any supplied total that disagrees."""
    unknown = sorted(set(raw) - set(profile['fields']))
    if unknown:
        raise ValueError('Unknown fields for profile: ' + ', '.join(unknown))
    values = {key: money(value) for key, value in raw.items()}
    for key, kind in profile['fields'].items():
        if kind in {'N', 'I'}:
            values.setdefault(key, Decimal('0.00'))
    adjustments = []
    if rates:
        for base, (tax, rate) in profile['rates'].items():
            if values.get(base):
                computed = money(values[base] * Decimal(rate) / 100)
                if tax in raw and values[tax] != computed:
                    adjustments.append({'field': tax, 'supplied': str(values[tax]), 'computed': str(computed), 'reason': f'{base} at {rate}%'})
                values[tax] = computed
    if rates:
        for base,tax,rate in (("033","042","403"),("416","417","418"),("451","452","453")):
            if values.get(base):
                if rate not in raw:
                    raise ValueError(f'Explicit rate field {rate} required for base {base}')
                computed=money(values[base]*values[rate]/100)
                if tax in raw and values[tax]!=computed:
                    adjustments.append({'field':tax,'supplied':str(values[tax]),'computed':str(computed),'reason':'explicit other rate'})
                values[tax]=computed
    active = set()
    done = set()
    formulas = dict(profile['formulas'])
    formulas.update({key: [['', target]] for key, target in aliases})
    def compute(key):
        if key in done or key not in formulas:
            return values.get(key, Decimal('0.00'))
        if key in active:
            raise ValueError('Circular form formula: ' + key)
        active.add(key)
        result = money(sum(((-1 if sign == '-' else 1) * compute(ref) for sign, ref in formulas[key]), Decimal(0)))
        active.remove(key)
        done.add(key)
        if key in raw and money(raw[key]) != result:
            adjustments.append({'field': key, 'supplied': str(raw[key]), 'computed': str(result), 'reason': 'official arithmetic total'})
        values[key] = result
        return result
    for key in formulas:
        compute(key)
    return values, adjustments


def validate_fields(profile, values):
    errors = []
    for key in set(values) - set(profile['fields']):
        errors.append('Unknown field ' + key)
    for key, bounds in profile['ranges'].items():
        if key not in values:
            continue
        lo, hi = bounds
        value = money(values[key])
        if value < Decimal(lo.replace(',', '.')) or (hi and value > Decimal(hi.replace(',', '.'))):
            errors.append(f'Field {key} outside published range')
    for key in profile['forbidden']:
        if key in values:
            errors.append(f'Field {key} must be absent')
    for key, kind in profile['fields'].items():
        if key in values and kind == 'I' and money(values[key]) != int(money(values[key])):
            errors.append(f'Field {key} must be an integer')
    for key, terms in profile['formulas'].items():
        if key in values:
            expected = money(sum(((-1 if sign == '-' else 1) * money(values.get(ref, 0)) for sign, ref in terms), Decimal(0)))
            if money(values[key]) != expected:
                errors.append(f'Field {key} does not equal published arithmetic total {expected}')
    for key, ref in profile['aliases'].items():
        if key in values and ref in values and money(values[key]) != money(values[ref]):
            errors.append(f'Field {key} must equal field {ref}')
    return errors
