from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP


ECDF_NAMESPACE = "http://www.ctie.etat.lu/2011/ecdf"
ECDF_FILE_VERSION = "2.0"
# Operator-selected integration identity; NOT evidence of CTIE assignment/activation.
DEFAULT_ECDF_INTERFACE = "ZILFMC"


def resolve_ecdf_interface(configured=None):
    """Preserve an explicit deployment/company override; support existing blanks."""
    return (configured or "").strip() or DEFAULT_ECDF_INTERFACE

DEFAULT_ECDF_FILE_PREFIX = "000000"  # Official developer-test example, never assigned identity.


def resolve_ecdf_file_prefix(configured=None):
    return (configured or "").strip().upper() or DEFAULT_ECDF_FILE_PREFIX


def next_file_reference(prefix, generated_at, previous=None):
    """Monotonic reference within a serialized submitting-prefix allocation stream."""
    sequence = 1
    if previous:
        prior_time = datetime.strptime(previous[7:22], "%Y%m%dT%H%M%S")
        if prior_time >= generated_at.replace(microsecond=0):
            generated_at, sequence = prior_time, int(previous[-2:]) + 1
            if sequence > 99:
                generated_at, sequence = generated_at + timedelta(seconds=1), 1
    return build_file_reference(prefix, generated_at, sequence)


def transport_provenance(xml):
    root = ET.fromstring(xml)
    reference = root.findtext('.//{*}FileReference') or ''
    interface = root.findtext('.//{*}Interface') or ''
    synthetic = reference.startswith(DEFAULT_ECDF_FILE_PREFIX + 'X')
    return {'interface': interface, 'interface_selection': 'operator-selected' if interface == DEFAULT_ECDF_INTERFACE else 'explicit override',
            'ctie_assignment_verified': False, 'ctie_activation_verified': False,
            'file_prefix': reference[:6], 'test_only': synthetic,
            'prefix_provenance': 'synthetic developer-test default' if synthetic else 'explicit configuration; assignment not verified here',
            'mandate_verified': False, 'submission_ready': False}


FILE_REFERENCE_RE = re.compile(
    r"^[0-9A-Z]{6}X\d{8}T\d{6}\d{2}$"
)

ET.register_namespace("", ECDF_NAMESPACE)


def _tag(name: str) -> str:
    return f"{{{ECDF_NAMESPACE}}}{name}"


def format_decimal(value: Decimal | int | float | str) -> str:
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(amount, ".2f").replace(".", ",")


def build_file_reference(prefix: str, generated_at: datetime, sequence: int = 1) -> str:
    normalized_prefix = (prefix or "").strip().upper()
    if not re.fullmatch(r"[0-9A-Z]{6}", normalized_prefix):
        raise ValueError("eCDF file prefix must contain 6 letters or digits")
    if not 1 <= sequence <= 99:
        raise ValueError("eCDF file sequence must be between 1 and 99")
    return f"{normalized_prefix}X{generated_at:%Y%m%dT%H%M%S}{sequence:02d}"


def _identifier(parent: ET.Element, name: str, value: str) -> None:
    element = ET.SubElement(parent, _tag(name))
    element.text = value


def build_envelope(
    *,
    file_reference: str,
    interface: str,
    agent: dict[str, str],
    declarer: dict[str, str],
) -> tuple[ET.Element, ET.Element]:
    if not FILE_REFERENCE_RE.fullmatch(file_reference or ""):
        raise ValueError("invalid eCDF file reference")
    if not interface or len(interface) > 20:
        raise ValueError("invalid eCDF interface identifier")

    for role, identifiers in (("agent", agent), ("declarer", declarer)):
        if not re.fullmatch(r"\d{11}|\d{13}", identifiers.get("MatrNbr", "")):
            raise ValueError(role + " matricule must have 11 or 13 digits")
        if not re.fullmatch(r"NE|[A-Z][0-9]{1,7}", identifiers.get("RCSNbr", "")):
            raise ValueError(role + " RCS identifier invalid")
        if not re.fullmatch(r"NE|[0-9]{8}", identifiers.get("VATNbr", "")):
            raise ValueError(role + " VAT identifier invalid")
    root = ET.Element(_tag("eCDFDeclarations"))
    _identifier(root, "FileReference", file_reference)
    _identifier(root, "eCDFFileVersion", ECDF_FILE_VERSION)
    _identifier(root, "Interface", interface)

    agent_element = ET.SubElement(root, _tag("Agent"))
    for name in ("MatrNbr", "RCSNbr", "VATNbr"):
        _identifier(agent_element, name, agent[name])

    declarations = ET.SubElement(root, _tag("Declarations"))
    declarer_element = ET.SubElement(declarations, _tag("Declarer"))
    for name in ("MatrNbr", "RCSNbr", "VATNbr"):
        _identifier(declarer_element, name, declarer[name])
    return root, declarer_element


def serialize_xml(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return ET.tostring(
        root,
        encoding="UTF-8",
        xml_declaration=True,
        short_empty_elements=False,
    ).decode("UTF-8")


def validate_envelope(xml_content: str, expected_file_reference: str | None = None) -> list[str]:
    errors: list[str] = []
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        return [f"XML parse error: {exc}"]

    if root.tag != _tag("eCDFDeclarations"):
        errors.append("unexpected eCDF root element or namespace")
        return errors

    expected_children = ["FileReference", "eCDFFileVersion", "Interface", "Agent", "Declarations"]
    children = [child.tag.rsplit("}", 1)[-1] for child in root]
    if children != expected_children:
        errors.append("eCDF envelope elements are missing or out of order")

    file_reference = root.findtext(_tag("FileReference"), default="")
    if not FILE_REFERENCE_RE.fullmatch(file_reference):
        errors.append("invalid eCDF FileReference")
    if expected_file_reference and file_reference != expected_file_reference:
        errors.append("FileReference does not match the declaration filename")
    if root.findtext(_tag("eCDFFileVersion")) != ECDF_FILE_VERSION:
        errors.append("unexpected eCDF file version")
    return errors


def validate_xsd(xml_content: str, xsd_content: bytes) -> list[str]:
    try:
        from lxml import etree
    except ImportError:
        return ["lxml is unavailable; XSD validation could not run"]
    try:
        schema = etree.XMLSchema(etree.fromstring(xsd_content))
        document = etree.fromstring(xml_content.encode("UTF-8"))
    except (etree.XMLSchemaParseError, etree.XMLSyntaxError) as exc:
        return [f"XSD validator setup failed: {exc}"]
    if schema.validate(document):
        return []
    return [f"XSD: {entry.message}" for entry in schema.error_log]


def validate_official_v2(xml_content):
    """Validate the unchanged official schema with Unicode-correct XSD engine.

    libxml2 2.14.6 rejects ordinary text for the official [\\P{Cc}]+ pattern.
    Keep source bytes intact; xmlschema applies their intended XSD 1.0 semantics.
    """
    import io
    import xmlschema
    try:
        resource=xmlschema.XMLResource(io.StringIO(xml_content),defuse='always',allow='none')
        return [f'{error.path}: {error.reason}' for error in _official_v2_schema().iter_errors(resource)]
    except (xmlschema.XMLSchemaException, ValueError) as exc:
        return [str(exc)]


from functools import lru_cache

@lru_cache(maxsize=1)
def _official_v2_schema():
    import xmlschema
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'resources/forms/ecdf-v2.xsd'
    return xmlschema.XMLSchema(path,defuse='always',allow='local')
