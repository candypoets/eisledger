"""Offline, schema-ordered serialization of explicit ACD field dictionaries.

Field names are the official XSD names; repeated elements are lists and
``@type`` supplies an xsi:type for abstract complex types. No accounting
values or identifiers are inferred. Dictionary insertion order is irrelevant.
"""
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

from lxml import etree

XSD = "http://www.w3.org/2001/XMLSchema"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
RESOURCES = Path(__file__).resolve().parents[1] / "resources"


def render(schema_name, root_name, payload, namespace=None):
    if not isinstance(payload, Mapping):
        raise ValueError(f"{root_name}: expected an object of official ACD fields")
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    definition = etree.parse(str(RESOURCES / schema_name), parser)
    types = {node.get("name"): node for node in definition.getroot()
             if node.tag == f"{{{XSD}}}complexType"}
    element = definition.find(f"{{{XSD}}}element[@name='{root_name}']")
    nsmap = {"xsi": XSI}
    if namespace:
        nsmap.update({None: namespace, "acd": namespace})

    def fields(node):
        result = {}
        for child in node:
            if child.tag == f"{{{XSD}}}element":
                result.setdefault(child.get("name"), child)
            elif child.tag in {f"{{{XSD}}}{tag}" for tag in
                               ("sequence", "choice", "complexContent", "extension")}:
                result.update(fields(child))
        return result

    def fill(target, spec, value, path):
        type_name = spec.get("type", "")
        complex_type = spec.find(f"{{{XSD}}}complexType")
        if complex_type is None:
            complex_type = types.get(type_name)
        if isinstance(value, Mapping) and "@type" in value:
            selected = value["@type"]
            if not isinstance(selected, str) or selected not in types:
                raise ValueError(f"{path}/@type: unknown ACD type")
            complex_type = types[selected]
            target.set(f"{{{XSI}}}type", f"acd:{selected}" if namespace else selected)
        if complex_type is not None:
            if not isinstance(value, Mapping):
                raise ValueError(f"{path}: expected an object")
            allowed = fields(complex_type)
            unknown = set(value) - set(allowed) - {"@type"}
            if unknown:
                raise ValueError(f"{path}: unknown field(s): {', '.join(sorted(unknown))}")
            for name, child_spec in allowed.items():
                if name not in value:
                    continue  # XSD reports required fields and choice constraints.
                items = value[name] if isinstance(value[name], list) else [value[name]]
                if not items:
                    raise ValueError(f"{path}/{name}: empty list; omit optional fields")
                for index, item in enumerate(items):
                    child = etree.SubElement(target, f"{{{namespace}}}{name}" if namespace else name)
                    fill(child, child_spec, item, f"{path}/{name}[{index + 1}]")
        else:
            if value is None or isinstance(value, (Mapping, list, float)):
                raise ValueError(f"{path}: provide an explicit scalar; monetary values must use decimal strings")
            if isinstance(value, bool):
                target.text = "true" if value else "false"
            elif isinstance(value, Decimal):
                target.text = format(value, "f")
            elif isinstance(value, (str, int)):
                target.text = str(value)
            else:
                raise ValueError(f"{path}: unsupported scalar type")
    root = etree.Element(f"{{{namespace}}}{root_name}" if namespace else root_name, nsmap=nsmap)
    fill(root, element, payload, root_name)
    schema = etree.XMLSchema(definition)
    if not schema.validate(root):
        error = schema.error_log.last_error
        raise ValueError(f"{schema_name}: {error.path}: {error.message}")
    return root


def xml_bytes(root):
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True, pretty_print=True)
