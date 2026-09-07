"""Generate year-specific ECSP XML from explicit official-field dictionaries.

Supports initial, extract correction/annulment, debtor correction and whole
message annulment via official ``@type`` and reference fields. Registry identity,
previous submission status and globally unique IDs remain evidence checks for
the operator: this offline generator has no external authority credentials.
"""
from decimal import Decimal

from .acd_xml import render, xml_bytes

SCHEMA = "ACD_ECSP_2025_v2.xsd"
NAMESPACE = "urn:lu:etat:acd:ecsp2025-1"
SOURCE_URL = "https://impotsdirects.public.lu/fr/echanges_electroniques/directive_cooperation.html"
FORMAT_VERSION = "ACD_ECSP_2025_v2"


def generate_ecsp(payload) -> bytes:
    root = render(SCHEMA, "AcdMessage", payload, NAMESPACE)
    ns = {"a": NAMESPACE}
    find = lambda node, path: node.find(path, ns)
    text = lambda node, path: node.findtext(path, namespaces=ns)
    message_id = text(root, "a:Header/a:Technique/a:MessageID")
    for reference in root.findall(".//a:RefMessageID", ns):
        if reference.text == message_id:
            raise ValueError("RefMessageID: a correction or annulment must reference a previous message")
    extracts = find(root, "a:Body/a:ExtraitsComptes")
    if extracts is not None and not len(extracts):
        raise ValueError("ExtraitsComptes: at least one initial, corrective or annulment extract is required")
    ids = [node.text for node in root.findall(".//a:ExtraitID", ns)]
    if len(ids) != len(set(ids)):
        raise ValueError("ExtraitID: identifiers must be unique within a message")
    debtor = find(root, "a:Header/a:Fonctionnel/a:DebiteurDesRevenus")
    matricule = text(debtor, "a:Matricule")
    if matricule:
        physical = find(debtor, "a:Identification/a:PersonnePhysique") is not None
        if len(matricule) != (13 if physical else 11):
            raise ValueError("DebiteurDesRevenus/Matricule: physical persons require 13 digits; legal persons 11")
    for node in root.iter():
        for start_name, end_name in (("Debut", "Fin"), ("DebutPeriode", "FinPeriode")):
            start, end = text(node, f"a:{start_name}"), text(node, f"a:{end_name}")
            if start and end and start > end:
                raise ValueError(f"{start_name}/{end_name}: period starts after it ends")
    for rights in root.findall(".//a:Salaire/a:DroitDImposition", ns):
        partial = text(rights, "a:ImposableAuLuxembourg") == "2"
        for field in ("NombreDeJoursImposableLux", "NombreDeJoursNonImposableLux"):
            present = find(rights, f"a:{field}") is not None
            if present != partial:
                raise ValueError(f"DroitDImposition/{field}: required if and only if partially taxable (2)")
    for salary in root.findall(".//a:Salaire", ns) + root.findall(".//a:Pension", ns):
        gross = sum((Decimal(node.text) for node in salary.findall("a:RemunerationsBrutes/a:Montant", ns)), Decimal(0))
        withheld = text(salary, "a:ImpotRetenu/a:Montant")
        if withheld is not None and Decimal(withheld) > gross * Decimal("0.42"):
            raise ValueError("ImpotRetenu: exceeds 42% of gross remuneration")
        for field, cap in (("CIS", "600"), ("CIP", "600"), ("CICO2", "192"), ("CIM", "3504")):
            amount = text(salary, f"a:CreditsDImpot/a:{field}/a:Montant")
            if amount is not None and Decimal(amount) > Decimal(cap):
                raise ValueError(f"CreditsDImpot/{field}: exceeds 2025 annual maximum {cap}")
        pension = salary.tag == f"{{{NAMESPACE}}}Pension"
        for field, cap in (("FFO", "300" if pension else "540"), ("FDS", "480"), ("AC", "5520"), ("FD", "2574")):
            amount = text(salary, f"a:Deductions/a:{field}/a:Montant")
            if amount is not None and Decimal(amount) > Decimal(cap):
                raise ValueError(f"Deductions/{field}: exceeds 2025 annual maximum {cap}")
    data = xml_bytes(root)
    if len(data) > 7_000_000:
        raise ValueError("ECSP: XML exceeds the 7 MB upload limit; split into separately identified messages")
    return data
