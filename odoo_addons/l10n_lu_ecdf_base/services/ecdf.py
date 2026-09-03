from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP


ECDF_NAMESPACE = "http://www.ctie.etat.lu/2011/ecdf"
ECDF_FILE_VERSION = "2.0"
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
