from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP

from odoo.addons.l10n_lu_ecdf_base.services.ecdf import (
    ECDF_NAMESPACE,
    build_envelope,
    format_decimal,
    serialize_xml,
    validate_envelope,
)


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


def normalize_tva_fields(raw_fields: dict[str, Decimal | int | float | str]) -> dict[str, Decimal]:
    values = {field_id: _decimal(value) for field_id, value in raw_fields.items()}
    for field_id in set(TVA_ALL_NUMERIC_FIELDS).union(*FORMULAS.values()):
        values.setdefault(field_id, Decimal("0.00"))

    # eCDF validates the periodic return using the rounded base and statutory
    # rate. This intentionally corrects invoice-line rounding differences such
    # as 287.56 * 17% = 48.89 rather than the raw Odoo tag total of 48.90.
    for base_field, tax_field, rate in (
        ("741", "742", Decimal("0.17")),
        ("751", "752", Decimal("0.17")),
    ):
        if values[base_field]:
            values[tax_field] = (values[base_field] * rate).quantize(CENT, rounding=ROUND_HALF_UP)

    for result_field in ("436", "462", "463", "464", "765", "766", "409", "410", "461", "076", "093"):
        values[result_field] = _sum(values, FORMULAS[result_field])
    values["102"] = (values["093"] - values["097"]).quantize(CENT, rounding=ROUND_HALF_UP)
    values["103"] = values["076"]
    values["104"] = values["102"]
    values["105"] = (values["103"] - values["104"]).quantize(CENT, rounding=ROUND_HALF_UP)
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
) -> tuple[str, dict[str, Decimal]]:
    if language not in {"FR", "DE", "EN"}:
        raise ValueError("unsupported eCDF language")
    if year < 2000 or year >= 3000:
        raise ValueError("invalid eCDF declaration year")
    if period not in {1, 2, 3, 4}:
        raise ValueError("TVA_DECT model 1 requires a calendar-quarter period")

    normalized = normalize_tva_fields(fields)
    root, declarer_element = build_envelope(
        file_reference=file_reference,
        interface=interface,
        agent=agent,
        declarer=declarer,
    )
    declaration = ET.SubElement(
        declarer_element,
        _tag("Declaration"),
        {"language": language, "type": "TVA_DECT", "model": "1"},
    )
    ET.SubElement(declaration, _tag("Year")).text = str(year)
    ET.SubElement(declaration, _tag("Period")).text = str(period)
    form_data = ET.SubElement(declaration, _tag("FormData"))

    for field_id in TVA_NUMERIC_FIELDS:
        ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = format_decimal(
            normalized[field_id]
        )
    for field_id, value in TVA_CHOICES:
        ET.SubElement(form_data, _tag("Choice"), {"id": field_id}).text = value
    for field_id in TVA_INTEGER_FIELDS:
        value = normalized[field_id]
        if value != value.to_integral_value():
            raise ValueError(f"TVA field {field_id} must be an integer")
        ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = str(int(value))
    for field_id in TVA_FINAL_NUMERIC_FIELDS:
        ET.SubElement(form_data, _tag("NumericField"), {"id": field_id}).text = format_decimal(
            normalized[field_id]
        )
    return serialize_xml(root), normalized


def validate_tva_xml(xml_content: str, expected_file_reference: str | None = None) -> list[str]:
    errors = validate_envelope(xml_content, expected_file_reference)
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError:
        return errors

    declaration = root.find(f".//{_tag('Declaration')}")
    if declaration is None:
        return errors + ["TVA declaration element is missing"]
    if declaration.get("language") not in {"FR", "DE", "EN"}:
        errors.append("unsupported eCDF language")
    if declaration.get("type") != "TVA_DECT" or declaration.get("model") != "1":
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
    if actual_order != expected_order:
        errors.append("TVA fields are missing, duplicated, or out of order")

    decimal_pattern = re.compile(r"^-?\d+,\d{2}$")
    values: dict[str, Decimal] = {}
    for child in form_data:
        field_id = child.get("id") or ""
        kind = child.tag.rsplit("}", 1)[-1]
        text = child.text or ""
        if kind == "Choice":
            if text not in {"0", "1"}:
                errors.append(f"Choice {field_id} must be 0 or 1")
            continue
        if field_id in TVA_INTEGER_FIELDS:
            if not re.fullmatch(r"-?\d+", text):
                errors.append(f"TVA field {field_id} must use integer format")
                continue
        elif not decimal_pattern.fullmatch(text):
            errors.append(f"TVA field {field_id} must use a comma and two decimals")
            continue
        values[field_id] = Decimal(text.replace(",", "."))

    normalized = normalize_tva_fields(values)
    for field_id in ("409", "410", "461", "076", "093", "102", "103", "104", "105"):
        if field_id in values and values[field_id] != normalized[field_id]:
            errors.append(
                f"TVA field {field_id} is {format_decimal(values[field_id])}; "
                f"expected {format_decimal(normalized[field_id])}"
            )
    return errors
