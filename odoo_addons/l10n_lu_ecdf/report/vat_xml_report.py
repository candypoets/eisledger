# -*- coding: utf-8 -*-

import xml.dom.minidom


def format_ecdf_xml(xml_string):
    """Pretty-print an XML string for the eCDF VAT declaration.

    :param xml_string: raw XML string (potentially single-line)
    :return: formatted XML string with indentation
    """
    try:
        parsed = xml.dom.minidom.parseString(xml_string)
        # toprettyxml adds an XML declaration and newline; strip extra whitespace
        pretty = parsed.toprettyxml(indent="  ")
        # Remove empty lines introduced by pretty-printing
        lines = [line for line in pretty.splitlines() if line.strip()]
        return "\n".join(lines)
    except Exception:
        # Fallback: return the original if parsing fails
        return xml_string
