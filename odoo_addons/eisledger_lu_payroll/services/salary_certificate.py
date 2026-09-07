"""Prepare an unsigned employee annual certificate, not an ECSP submission.

Reference: ACD Model 160, tax year 2025, retrieved 2026-09-04:
https://impotsdirects.public.lu/dam-assets/fr/formulaires/fiches_d_impot/2025/160f-2025.pdf

Payload schema is illustrated by tests/test_lu_salary_certificate.py. Every
amount, including zero, must be explicit and supported by evidence_refs.
The renderer reproduces the sections in a readable multi-page layout; it is
not the official blank form. Only 2025 is supported by the pinned reference.
No external PDF dependency is required. Text outside Windows-1252 is rejected
explicitly, never transliterated or silently removed from employee identities.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
import re
import textwrap


DEDUCTIONS = ("FD", "FO", "FFO", "DS", "FDS", "CE", "AC", "LRCP")
EXEMPTIONS = (
    "heures supplémentaires", "suppléments heures supplémentaires",
    "nuit dimanche jours fériés", "prime participative", "revenus impatriés",
    "prime locative", "prime jeune salarié",
)
SOCIAL_EXCLUSIONS = (
    "autres", "prime participative", "revenus impatriés", "prime locative",
    "prime jeune salarié",
)


def generate_salary_certificate(payload: dict) -> bytes:
    """Validate complete explicit facts and return a printable unsigned PDF.

    Missing/unknown facts raise ValueError; callers record these as exceptions
    for this employee while continuing other employees. Amounts are decimal
    strings (EUR, at most two fractional digits). CNS state is yes/no or
    employer_paid_included_in_gross. LRCP is an explicit boolean. evidence_refs
    identifies supporting tenant records; this service cannot verify their
    authenticity. Human review/signature remains necessary before delivery.
    """
    try:
        return _generate(payload)
    except (KeyError, TypeError, InvalidOperation) as exc:
        raise ValueError(f"Missing or invalid certificate fact: {exc}") from exc


def _generate(p):
    if type(p["tax_year"]) is not int or p["tax_year"] != 2025:
        raise ValueError("Only tax year 2025 has a supported Model 160 reference")

    def text(value):
        if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
            raise ValueError("Text facts must be nonempty single-line strings")
        try:
            value.encode("cp1252")
        except UnicodeEncodeError as exc:
            raise ValueError("Certificate font cannot represent supplied text") from exc
        return value

    def amount(value):
        if not isinstance(value, str) or not re.fullmatch(r"\d{1,10}(?:\.\d{1,2})?", value):
            raise ValueError("Amounts require nonnegative decimal strings with at most two decimals")
        return Decimal(value)

    def day(value):
        result = date.fromisoformat(text(value))
        if result.year != 2025:
            raise ValueError("Employment/CNS dates must belong to certificate year")
        return result

    lines = ["Certificat de salaire, de retenue d'impôt", "et de crédits d'impôt bonifiés - 2025",
             "Préparé selon les rubriques du modèle 160 (2025).", "Exemplaire salarié - à vérifier et signer par l'employeur.",
             "Ce document ne remplace pas la transmission électronique ECSP.", ""]
    for section, key, fields in (
        ("Salarié(e)", "employee", ("name", "address", "national_id")),
        ("H) Employeur", "employer", ("name", "address", "tax_file_number")),
        ("I) Contact comptabilité des salaires", "contact", ("name", "address", "email", "phone")),
    ):
        lines.append(section)
        labels = {"name": "Nom", "address": "Adresse", "national_id": "N° d'identification national", "tax_file_number": "N° dossier", "email": "Courriel", "phone": "Téléphone"}
        for field in fields:
            lines.append(f"{labels[field]}: {text(p[key][field])}")
    if not re.fullmatch(r"\d{13}", p["employee"]["national_id"]):
        raise ValueError("Employee national_id must contain 13 digits")
    lines.append("Périodes et classe/taux selon fiche de retenue")
    if not p["periods"]:
        raise ValueError("At least one tax-card period is required")
    previous_end = None
    for period in p["periods"]:
        start, end = day(period["start"]), day(period["end"])
        if start > end or (previous_end is not None and start <= previous_end):
            raise ValueError("Periods must be chronological and nonoverlapping")
        previous_end = end
        tax_class = period["tax_class"]
        if tax_class not in ("1", "1a", "2"):
            raise ValueError("Explicit tax class 1, 1a or 2 required")
        rate = period["tax_rate"]
        if rate is None:
            if period["rate_basis"] != "tax_scale":
                raise ValueError("Absent rate requires explicit tax_scale basis")
            rate_label = "barème"
        else:
            if amount(rate) > 100 or period["rate_basis"] != "fixed_rate":
                raise ValueError("Invalid fixed tax-card rate")
            rate_label = rate + " %"
        lines.append(f"{start} au {end} - classe {tax_class}, {rate_label}")

    def money(label, value):
        lines.append(f"{label}: {value:.2f} EUR")

    lines.append("A) Rémunérations brutes (espèces et nature)")
    gross = Decimal(0)
    if not p["remunerations"]:
        raise ValueError("Explicit remuneration lines required")
    for item in p["remunerations"]:
        if item["nature"] not in ("S", "C", "R", "P"):
            raise ValueError("Remuneration nature must be S, C, R or P")
        value = amount(item["amount"])
        gross += value
        money(item["nature"] + " - " + text(item["description"]), value)
    if gross != amount(p["gross_total"]):
        raise ValueError("Gross total does not match remuneration lines")
    money("Sous-total A", gross)
    lines.append("B) Déductions")
    social = amount(p["social_contributions"])
    money("Cotisations assuré (hors assurance dépendance)", social)
    excluded = Decimal(0)
    for key in SOCIAL_EXCLUSIONS:
        value = amount(p["social_exclusions"][key])
        excluded += value
        money("Cotisations non déductibles - " + key, value)
    if excluded > social:
        raise ValueError("Nondeductible contributions exceed total contributions")
    money("Cotisations sociales déductibles", social - excluded)
    deductions = Decimal(0)
    for key in DEDUCTIONS:
        value = amount(p["deductions"][key])
        deductions += value
        money(key, value)
    lines.append("C) Exemptions (montants nets exonérés)")
    exemptions = Decimal(0)
    for key in EXEMPTIONS:
        value = amount(p["exemptions"][key])
        exemptions += value
        money(key, value)
    if not isinstance(p["other_exemptions"], list):
        raise ValueError("other_exemptions requires an explicit list, possibly empty")
    for item in p["other_exemptions"]:
        value = amount(item["amount"])
        exemptions += value
        money(text(item["description"]), value)
    base = gross - (social - excluded) - deductions - exemptions
    if base < 0 or base != amount(p["taxable_remuneration"]):
        raise ValueError("Taxable remuneration must equal A minus B minus C")
    money("D) Rémunérations servant de base à la retenue", base)
    money("E) Impôt retenu", amount(p["tax_withheld"]))
    for key, label in (("CIS", "F) Crédit d'impôt salariés"), ("CI_CO2", "G) Crédit d'impôt CO2"), ("CIM", "H) Crédit d'impôt monoparental")):
        money(label, amount(p["credits"][key]))
    cns = p["cns"]
    if cns["status"] not in ("yes", "no", "employer_paid_included_in_gross") or not isinstance(cns["periods"], list):
        raise ValueError("Explicit CNS state and periods required")
    if (cns["status"] == "yes") != bool(cns["periods"]):
        raise ValueError("CNS periods required exactly when CNS status is yes")
    lines.append("J) CNS: " + {"yes": "oui", "no": "non", "employer_paid_included_in_gross": "sans objet - indemnités liquidées par employeur, incluses en A"}[cns["status"]])
    for period in cns["periods"]:
        start, end = day(period["start"]), day(period["end"])
        if start > end:
            raise ValueError("Invalid CNS period")
        lines.append(f"CNS: {start} au {end}")
    if type(p["lrcp"]) is not bool:
        raise ValueError("Explicit LRCP boolean required")
    if not p["lrcp"] and amount(p["deductions"]["LRCP"]) != 0:
        raise ValueError("LRCP deduction conflicts with LRCP status")
    lines.append("K) LRCP: " + ("oui" if p["lrcp"] else "non"))
    for key, label in (("taxable_days", "Jours imposables au Luxembourg"), ("nontaxable_days", "Jours non imposables au Luxembourg")):
        if type(p[key]) is not int or not 0 <= p[key] <= 365:
            raise ValueError("Explicit workday counts between 0 and 365 required")
        lines.append(f"L) {label}: {p[key]}")
    if p["taxable_days"] + p["nontaxable_days"] > 365:
        raise ValueError("Combined workday counts exceed calendar year")
    lines.extend(["", "Lieu, date et signature de l'employeur: __________________________", "", "Références des pièces justificatives:"])
    if not isinstance(p["evidence_refs"], list) or not p["evidence_refs"]:
        raise ValueError("Supporting evidence references required")
    lines.extend(text(ref) for ref in p["evidence_refs"])
    return _pdf(lines)


def _pdf(lines):
    """Small paginated PDF with real text, page tree, and byte-accurate xref."""
    wrapped = [part for line in lines for part in (textwrap.wrap(line, 90) or [""])]
    pages = [wrapped[i:i + 48] for i in range(0, len(wrapped), 48)]
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    page_ids = []
    for number, rows in enumerate(pages, 1):
        page_id = len(objects) + 1
        page_ids.append(page_id)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>".encode())
        commands = [b"BT /F1 10 Tf 14 TL 45 790 Td"]
        for line in rows + [f"Page {number}/{len(pages)}"]:
            escaped = line.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            commands.append(b"(" + escaped + b") Tj T*")
        stream = b"\n".join(commands + [b"ET"])
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    objects[1] = ("<< /Type /Pages /Count %d /Kids [%s] >>" % (len(pages), " ".join(f"{i} 0 R" for i in page_ids))).encode()
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(output)
