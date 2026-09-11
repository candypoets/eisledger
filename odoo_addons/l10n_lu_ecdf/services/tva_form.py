from __future__ import annotations

import re
import calendar
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP

from odoo.addons.l10n_lu_ecdf_base.services.ecdf import (
    ECDF_NAMESPACE,
    build_envelope,
    format_decimal,
    serialize_xml,
    validate_envelope,
)


from odoo.addons.l10n_lu_ecdf_base.services.profiles import load_profile, calculate_fields, validate_fields

CENT = Decimal("0.01")

# Relative order is part of the tested TVA_DECT model 1 profile. Zero-value fields
# are deliberately present because the eCDF form requires this profile for the
# controlled 2024-2026 regression cases retained by Eisledger.
TVA_NUMERIC_FIELDS = (
    "012", "021", "457", "014", "018", "423", "419", "022", "037", "033",
    "046", "051", "056", "152", "065", "407", "409", "436", "463", "765",
    "410", "462", "464", "766", "741", "742", "751", "752", "951", "952",
    "753", "754", "953", "954", "755", "756", "955", "956", "441", "442",
    "445", "767", "768", "076", "458", "459", "460", "090", "461", "092",
    "228", "093", "097", "102", "103", "104", "105",
)
TVA_CHOICES = (("204", "1"), ("205", "0"))
TVA_INTEGER_FIELDS = ("403", "418", "453")
TVA_FINAL_NUMERIC_FIELDS = ("042", "416", "417", "451", "452")
TVA_ALL_NUMERIC_FIELDS = TVA_NUMERIC_FIELDS + TVA_INTEGER_FIELDS + TVA_FINAL_NUMERIC_FIELDS

FORMULAS = {
    "436": ("741", "941", "743", "943", "745", "945", "431"),
    "462": ("742", "942", "744", "944", "746", "946", "432"),
    "463": ("751", "951", "753", "953", "755", "955", "441", "445"),
    "464": ("752", "952", "754", "954", "756", "956", "442"),
    "765": ("761", "961"),
    "766": ("762", "962"),
    "409": ("436", "435", "463", "765"),
    "410": ("462", "464", "766"),
    "461": ("462", "464", "766"),
    "076": ("046", "056", "407", "410", "768", "227"),
    "093": ("458", "459", "460", "090", "461", "092", "228"),
}


def _decimal(value: Decimal | int | float | str | None) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _sum(values: dict[str, Decimal], field_ids: tuple[str, ...]) -> Decimal:
    return sum((values.get(field_id, Decimal("0.00")) for field_id in field_ids), Decimal("0.00")).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def periodic_profile(form_type, year, model='1'):
    if form_type not in {'TVA_DECT', 'TVA_DECM'}:
        raise ValueError('Unsupported periodic TVA form: ' + str(form_type))
    return load_profile(form_type, year, model)


def validate_period_number(form_type, period):
    limit = 12 if form_type == 'TVA_DECM' else 4
    if type(period) is not int or not 1 <= period <= limit:
        kind = 'calendar-month' if form_type == 'TVA_DECM' else 'calendar-quarter'
        raise ValueError(f'{form_type} model 1 requires a {kind} period (1–{limit})')


def calendar_month_number(start, end):
    if (not start or not end or start.year != end.year or start.month != end.month
            or start.day != 1 or end.day != calendar.monthrange(start.year, start.month)[1]):
        raise ValueError('TVA_DECM model 1 requires exact calendar-month dates')
    return start.month


def normalize_tva_fields(raw_fields, year=2026, form_type='TVA_DECT'):
    profile = periodic_profile(form_type, year)
    require_periodic_tax_amounts(profile, raw_fields)
    values, _adjustments = calculate_fields(profile, raw_fields, aliases=(("103", "076"), ("104", "102")), rates=False)
    return values


def require_periodic_tax_amounts(profile, raw):
    """Missing tax is missing evidence, not permission to apply a rate."""
    pairs = [(base, pair[0]) for base, pair in profile['rates'].items()]
    pairs += [('033', '042'), ('416', '417'), ('451', '452')]
    required = set()
    for base, tax in pairs:
        if base in raw and _decimal(raw[base]) and tax not in raw:
            raise ValueError(f'Explicit Odoo or evidenced tax amount {tax} required for base {base}')
        if base in raw and _decimal(raw[base]):
            required.add(tax)
    for base, rate in [('033', '403'), ('416', '418'), ('451', '453')]:
        if base in raw and _decimal(raw[base]) and rate not in raw:
            raise ValueError(f'Explicit rate field {rate} required for base {base}; tax is supplied separately')
    return required


def regime_choices(accounting_regime):
    if accounting_regime not in {'accrual', 'cash'}:
        raise ValueError('Explicit accounting regime must be accrual or cash')
    return {'204': '1' if accounting_regime == 'accrual' else '0',
            '205': '1' if accounting_regime == 'cash' else '0'}


def evaluate_report_definitions(definitions, direct_values, manual_values):
    """Strict adapter for the explicit LU tag/sum/editable expression subset.

    This is not the full Odoo report engine. Validate every definition even if a
    supplied override could otherwise hide an unsupported expression.
    """
    reference = r'LUTAX_\d{3}\.balance'
    expression = re.compile(rf'[+-]?\s*{reference}(?:\s*[+-]\s*{reference})*')
    term = re.compile(r'([+-]?)\s*LUTAX_(\d{3})\.balance')
    parsed = {}
    for field, (engine, formula, subformula) in definitions.items():
        formula = (formula or '').strip()
        subformula = subformula or ''
        if engine == 'tax_tags' and re.fullmatch(r'\d{3}', formula) and not subformula:
            parsed[field] = ('tag', formula)
        elif engine == 'external' and formula == 'sum' and subformula == 'editable':
            parsed[field] = ('manual', field)
        elif engine == 'aggregation' and subformula in {'', 'cross_report'} and expression.fullmatch(formula):
            terms = term.findall(formula)
            for _, key in terms:
                if key not in definitions:
                    raise ValueError(f'Unknown Luxembourg report reference {key} in field {field}')
            parsed[field] = ('sum', terms)
        else:
            raise ValueError(f'Unsupported Luxembourg report definition {field}: {engine}/{formula}/{subformula}')
    values = {key: _decimal(value) for key, value in direct_values.items()}
    values.update({key: _decimal(value) for key, value in manual_values.items()})
    active, done = set(), set()
    def evaluate(key):
        if key in done or key in manual_values:
            return values[key]
        if key in active:
            raise ValueError('Circular Luxembourg tax-report formula at field ' + key)
        kind, source = parsed[key]
        active.add(key)
        if kind == 'tag':
            value = _decimal(direct_values.get(source, 0))
        elif kind == 'manual':
            # These two stock LU editable placeholders have no native ledger
            # calculation. Explicit declaration facts are handled above.
            value = _decimal(direct_values.get(key, 0))
        else:
            value = sum(((-1 if sign == '-' else 1) * evaluate(ref)
                         for sign, ref in source), Decimal(0))
        active.remove(key)
        done.add(key)
        values[key] = _decimal(value)
        return values[key]
    for key in definitions:
        evaluate(key)
    return values


def _tag(name: str) -> str:
    return f"{{{ECDF_NAMESPACE}}}{name}"


def build_tva_xml(
    *,
    file_reference: str,
    interface: str,
    agent: dict[str, str],
    declarer: dict[str, str],
    year: int,
    period: int,
    fields: dict[str, Decimal | int | float | str],
    language: str = "FR",
    field_selection=None,
    form_type="TVA_DECT",
    accounting_regime="accrual",
) -> tuple[str, dict[str, Decimal]]:
    if language not in {"FR", "DE", "EN"}:
        raise ValueError("unsupported eCDF language")
    profile = periodic_profile(form_type, year)
    validate_period_number(form_type, period)

    normalized = normalize_tva_fields(fields, year, form_type)
    required_tax_fields = require_periodic_tax_amounts(profile, fields)
    errors = validate_fields(profile, normalized)
    if errors:
        raise ValueError("; ".join(errors))
    root, declarer_element = build_envelope(
        file_reference=file_reference,
        interface=interface,
        agent=agent,
        declarer=declarer,
    )
    declaration = ET.SubElement(
        declarer_element,
        _tag("Declaration"),
        {"language": language, "type": form_type, "model": profile["model"]},
    )
    ET.SubElement(declaration, _tag("Year")).text = str(year)
    ET.SubElement(declaration, _tag("Period")).text = str(period)
    form_data = ET.SubElement(declaration, _tag("FormData"))

    for field_id in TVA_NUMERIC_FIELDS:
        ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = format_decimal(
            normalized[field_id]
        )
    for field_id, value in regime_choices(accounting_regime).items():
        ET.SubElement(form_data, _tag("Choice"), {"id": field_id}).text = value
    for field_id in TVA_INTEGER_FIELDS:
        value = normalized[field_id]
        ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = str(int(value)) if value == value.to_integral_value() else format_decimal(value)
    for field_id in TVA_FINAL_NUMERIC_FIELDS:
        ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = format_decimal(
            normalized[field_id]
        )
    for field_id in sorted(set(normalized) - set(TVA_ALL_NUMERIC_FIELDS)):
        if normalized[field_id] or field_id in profile["required"] or field_id in required_tax_fields:
            ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = format_decimal(normalized[field_id])
    if field_selection is not None:
        selection=set(field_selection)
        if selection - set(profile['fields']):
            raise ValueError('Unknown selected fields')
        if required_tax_fields - selection:
            raise ValueError('Explicit tax fields cannot be omitted: ' + ', '.join(sorted(required_tax_fields - selection)))
        omitted=[k for k,v in normalized.items() if v and k not in selection]
        if omitted:
            raise ValueError('Nonzero fields cannot be omitted: '+', '.join(sorted(omitted)))
        for child in list(form_data):
            if child.tag == _tag('NumericField'):
                form_data.remove(child)
        for key in sorted(selection):
            if profile['fields'][key] not in {'N','I'}:
                raise ValueError('Selected field is not numeric: '+key)
            ET.SubElement(form_data,_tag('NumericField'),id=key).text=format_decimal(normalized[key])
    return serialize_xml(root), normalized


def validate_tva_xml(xml_content: str, expected_file_reference: str | None = None, form_type="TVA_DECT", accounting_regime=None) -> list[str]:
    errors = validate_envelope(xml_content, expected_file_reference)
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError:
        return errors

    if len(root.findall(f".//{_tag('Declaration')}")) != 1:
        errors.append("Exactly one periodic TVA declaration is required")
    declaration = root.find(f".//{_tag('Declaration')}")
    if declaration is None:
        return errors + ["TVA declaration element is missing"]
    if declaration.get("language") not in {"FR", "DE", "EN"}:
        errors.append("unsupported eCDF language")
    if declaration.get("type") != form_type or declaration.get("model") != "1":
        errors.append("unexpected TVA declaration type or model")
    if set(declaration.attrib) != {"language", "type", "model"}:
        errors.append("unexpected TVA declaration attributes")

    form_data = declaration.find(_tag("FormData"))
    if form_data is None:
        return errors + ["TVA FormData is missing"]

    expected_order = (
        [("NumericField", field_id) for field_id in TVA_NUMERIC_FIELDS]
        + [("Choice", field_id) for field_id, _value in TVA_CHOICES]
        + [("NumericField", field_id) for field_id in TVA_INTEGER_FIELDS]
        + [("NumericField", field_id) for field_id in TVA_FINAL_NUMERIC_FIELDS]
    )
    actual_order = [(child.tag.rsplit("}", 1)[-1], child.get("id")) for child in form_data]
    if len(actual_order) != len(set(actual_order)):
        errors.append("TVA fields are duplicated")
    try:
        year = int(declaration.findtext(_tag("Year"), ""))
        profile = periodic_profile(form_type, year, declaration.get("model"))
        period_text = declaration.findtext(_tag("Period"), "")
        period = int(period_text)
        validate_period_number(form_type, period)
        if str(period) != period_text:
            errors.append("TVA period must use canonical integer format")
    except (ValueError, TypeError) as exc:
        return errors + [str(exc)]

    decimal_pattern = re.compile(r"^-?\d+,\d{2}$")
    values: dict[str, Decimal] = {}
    choices = {}
    for child in form_data:
        field_id = child.get("id") or ""
        kind = child.tag.rsplit("}", 1)[-1]
        text = child.text or ""
        if kind == "Choice":
            choices[field_id]=text
            if text not in {"0", "1"}:
                errors.append(f"Choice {field_id} must be 0 or 1")
            continue
        if field_id in TVA_INTEGER_FIELDS:
            if not re.fullmatch(r"-?\d+(?:,\d{2})?", text):
                errors.append(f"TVA field {field_id} must use integer format")
                continue
        elif not decimal_pattern.fullmatch(text):
            errors.append(f"TVA field {field_id} must use a comma and two decimals")
            continue
        values[field_id] = Decimal(text.replace(",", "."))

    if choices not in (regime_choices('accrual'), regime_choices('cash')):
        errors.append("Select exactly one explicit accrual/cash regime (204/205)")
    if accounting_regime is not None and choices != regime_choices(accounting_regime):
        errors.append("XML accounting regime differs from the declaration")
    if not {"103","104","105"}.issubset(values):
        errors.append("TVA control fields 103, 104 and 105 are required")
    try:
        normalized = normalize_tva_fields(values, year, form_type)
    except ValueError as exc:
        return errors + [str(exc)]
    errors.extend(validate_fields(profile, values))
    for field_id in ("409", "410", "461", "076", "093", "102", "103", "104", "105"):
        if field_id in values and values[field_id] != normalized[field_id]:
            errors.append(
                f"TVA field {field_id} is {format_decimal(values[field_id])}; "
                f"expected {format_decimal(normalized[field_id])}"
            )
    return errors


def build_monthly_tva_xml(**kwargs):
    """TVA_DECM serializer uses its own pinned profile, never quarterly fallback."""
    return build_tva_xml(form_type='TVA_DECM', **kwargs)


def validate_monthly_tva_xml(xml_content, expected_file_reference=None):
    return validate_tva_xml(xml_content, expected_file_reference, form_type='TVA_DECM')
