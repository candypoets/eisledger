"""Generate ACD RTS MyGuichet prefill XML, never submit it.

``payload`` has official ``Header`` and ``Body`` fields (see resources/README.md).
The fixed eForm envelope is supplied here. Contact ``DonneesContact`` requires
``@type``: ``tel``, ``email`` or ``mail_tel``. Filing frequency, tax-office choice,
tax dossier identifiers and all amounts must be supported by caller evidence.
The published format has no correction or annulment switch.
"""
from .acd_xml import render, xml_bytes

SCHEMA = "ACD_FORM950_FO_2.1.xsd"
SOURCE_URL = "https://impotsdirects.public.lu/fr/echanges_electroniques/Declaration_RTS.html"
FORMAT_VERSION = "ACD_FORM950_FO_2.1"


def generate_rts(payload) -> bytes:
    root = render(SCHEMA, "eForm", {
        "guFile": {"eFormType": "ACD_DECL_RTS"}, "Payload": payload,
    })
    seen = set()
    for item in root.findall("./Payload/Body/Declarations/item"):
        taxpayer = item.find("Contribuable")
        moral = taxpayer.find("Personne/PersonneMorale") is not None
        dossier_name = "NumeroDossierPM" if moral else "NumeroDossierPP"
        dossier = taxpayer.findtext(dossier_name)
        if dossier is None:
            raise ValueError(f"Contribuable/{dossier_name}: tax dossier must match person type")
        key = (dossier, item.findtext("Details/AnneeFiscale"), item.findtext("Details/Periode"))
        if key in seen:
            raise ValueError(f"Declarations: duplicate taxpayer/year/period {key}")
        seen.add(key)
        details = item.find("Details")
        year = int(details.findtext("AnneeFiscale"))
        for field in ("CIE", "CIC"):
            if details.find(field) is not None and year >= 2025:
                raise ValueError(f"Details/{field}: historical credit does not apply from 2025")
    return xml_bytes(root)
