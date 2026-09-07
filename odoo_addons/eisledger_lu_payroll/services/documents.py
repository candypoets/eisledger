"""Document-specific preparation registry used by the tenant accounting agent.

No transport is provided. The agent chooses applicable generators and supplies
evidence-backed inputs; these services validate representation, not authority
acceptance. Existing DECSAL/salary calculations keep their snapshot workflow.
"""

import calendar
from datetime import date
import hashlib
import json
import re
from pathlib import Path


DOCUMENT_TYPES = ("DECMAL", "DECAFF", "RTS_XML", "ECSP_XML", "SALARY_CERTIFICATE")


def generator_contract(kind):
    """Expose installed contracts to the agent without filesystem access to Odoo."""
    modules = {"DECSAL": "decsal", "DECMAL": "decmal", "DECAFF": "decaff",
               "RTS_XML": "rts", "ECSP_XML": "ecsp", "SALARY_CERTIFICATE": "salary_certificate"}
    if kind not in modules:
        raise ValueError("Unknown generator; choose " + ", ".join(modules))
    directory = Path(__file__).resolve().parent
    source = (directory / (modules[kind] + ".py")).read_text(encoding="utf-8")
    contract = {"kind": kind, "implementation": source,
                "implementation_sha256": hashlib.sha256(source.encode()).hexdigest(),
                "execution": "create eisledger.lu.payroll.export then action_prepare",
                "submission": "human review and external submission are separate"}
    if kind in ("RTS_XML", "ECSP_XML"):
        filename = "ACD_FORM950_FO_2.1.xsd" if kind == "RTS_XML" else "ACD_ECSP_2025_v2.xsd"
        resources = directory.parent / "resources"
        contract["input_documentation"] = (resources / "README.md").read_text(encoding="utf-8")
        contract["xsd"] = (resources / filename).read_text(encoding="utf-8")
    return contract


def evidence(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("document_evidence_json: nonempty list of source references and SHA-256 hashes required")
    for index, item in enumerate(raw):
        if not isinstance(item, dict) or not isinstance(item.get("reference"), str) or not item["reference"].strip():
            raise ValueError(f"evidence[{index}].reference: source reference required")
        if not isinstance(item.get("sha256"), str) or not re.fullmatch("[0-9a-f]{64}", item["sha256"]):
            raise ValueError(f"evidence[{index}].sha256: source content SHA-256 required")
    return raw


def generate_document(kind, payload):
    """Return bytes and format provenance; no side effects or inferred inputs."""
    if not isinstance(payload, dict):
        raise ValueError("document_payload_json: JSON object required")
    if kind == "DECMAL":
        from .decmal import generate_decmal, SOURCE_URL, FORMAT_VERSION
        content = generate_decmal(payload)
        extension, mimetype = "dta", "text/plain"
    elif kind == "DECAFF":
        from .decaff import generate_decaff, SOURCE_URL, FORMAT_VERSION
        content = generate_decaff(payload)
        extension, mimetype = "dta", "text/plain"
    elif kind == "RTS_XML":
        from .rts import generate_rts, SOURCE_URL, FORMAT_VERSION
        content = generate_rts(payload)
        extension, mimetype = "xml", "application/xml"
    elif kind == "ECSP_XML":
        from .ecsp import generate_ecsp, SOURCE_URL, FORMAT_VERSION
        content = generate_ecsp(payload)
        extension, mimetype = "xml", "application/xml"
    elif kind == "SALARY_CERTIFICATE":
        from .salary_certificate import generate_salary_certificate
        SOURCE_URL = "https://impotsdirects.public.lu/dam-assets/fr/formulaires/fiches_d_impot/2025/160f-2025.pdf"
        FORMAT_VERSION = "Model 160 2025"
        content = generate_salary_certificate(payload)
        extension, mimetype = "pdf", "application/pdf"
    else:
        raise ValueError(f"Unknown independent payroll document: {kind}")
    return content, {"format": kind, "version": FORMAT_VERSION,
                     "url": SOURCE_URL, "extension": extension, "mimetype": mimetype}


def check_binding(kind, payload, *, ccss_identifier, authority_identifier, start, end,
                  predecessor_payload=None):
    """Bind generated facts to this export's employer/period, not the sender.

    A SECUline subscriber or ACD depositor can be a mandated accountant and is
    not necessarily the employer. Compare employer/debtor fields instead.
    """
    identifiers = []
    periods = []
    expected = authority_identifier
    if kind in ("DECMAL", "DECAFF"):
        expected = ccss_identifier
        for row in payload["records"]:
            identifiers.append(row["employer_matricule"])
            if kind == "DECMAL":
                year, month = int(row["period"][:4]), int(row["period"][4:])
                periods.append((date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])))
            else:
                value = row["exit_date"] if row["action"] in ("2", "4") else row["entry_date"]
                event = date(int(value[:4]), int(value[4:6]), int(value[6:]))
                periods.append((event, event))
    elif kind == "RTS_XML":
        months = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
        rows = payload["Body"]["Declarations"]["item"]
        for row in rows if isinstance(rows, list) else [rows]:
            taxpayer = row["Contribuable"]
            identifiers.append(taxpayer.get("NumeroDossierPM") or taxpayer.get("NumeroDossierPP"))
            year, period = int(row["Details"]["AnneeFiscale"]), row["Details"]["Periode"]
            if period == "Y":
                first, last = 1, 12
            elif period.startswith("Q"):
                first = (int(period[1]) - 1) * 3 + 1
                last = first + 2
            else:
                first = last = months.index(period) + 1
            periods.append((date(year, first, 1), date(year, last, calendar.monthrange(year, last)[1])))
    elif kind == "ECSP_XML":
        functional = payload["Header"]["Fonctionnel"]
        year = int(functional["AnneeRevenu"])
        periods.append((date(year, 1, 1), date(year, 12, 31)))
        debtor = functional["DebiteurDesRevenus"]
        if payload.get("@type") == "AcdAnnulationMessage":
            if not predecessor_payload:
                raise ValueError("ECSP annulment requires the retained predecessor export")
            original = predecessor_payload["Header"]
            if (payload["Header"]["Technique"]["RefMessageID"] != original["Technique"]["MessageID"]
                    or debtor["RefDebiteurID"] != original["Fonctionnel"]["DebiteurDesRevenus"]["DebiteurID"]):
                raise ValueError("ECSP annulment references do not match retained predecessor")
            identifiers.append(original["Fonctionnel"]["DebiteurDesRevenus"]["Matricule"])
        else:
            identifiers.append(debtor["Matricule"])
    elif kind == "SALARY_CERTIFICATE":
        identifiers.append(payload["employer"]["tax_file_number"])
        year = payload["tax_year"]
        periods.append((date(year, 1, 1), date(year, 12, 31)))
    if not expected or not identifiers or any(identifier != expected for identifier in identifiers):
        raise ValueError("Document employer does not match the export's evidenced employer identifier")
    if not periods or any(first < start or last > end for first, last in periods):
        raise ValueError("Document period falls outside export date range")


def prepare_package(requests):
    """Pure preparation helper: independent failures never hide other outputs.

    Request: {key, kind, payload, evidence}. Returns keyed contents, provenance,
    and precise needs_review exceptions. The Odoo adapter additionally
    persists records, checks company binding and supplies source digests.
    """
    if not isinstance(requests, list) or not requests or len(requests) > 1000:
        raise ValueError("package requires 1..1000 explicit document requests")
    keys = [item.get("key") for item in requests if isinstance(item, dict)]
    if len(keys) != len(requests) or any(not isinstance(key, str) or not key.strip() for key in keys) or len(set(keys)) != len(keys):
        raise ValueError("package requests require unique nonempty keys")
    results = []
    for item in requests:
        try:
            sources = evidence(item.get("evidence"))
            content, metadata = generate_document(item.get("kind"), item.get("payload"))
            results.append({"key": item["key"], "status": "prepared", "content": content,
                            "sha256": hashlib.sha256(content).hexdigest(), "metadata": metadata,
                            "source_sha256": hashlib.sha256(json.dumps(
                                {"payload": item["payload"], "evidence": sources},
                                sort_keys=True, ensure_ascii=False).encode()).hexdigest()})
        except (ValueError, KeyError, TypeError) as exc:
            # Missing client facts vs agent mapping/configuration errors must be
            # classified by the accounting agent, not inferred from an exception.
            results.append({"key": item["key"], "status": "needs_review", "exception": str(exc)})
    return results
