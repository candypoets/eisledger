from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .odoo import OdooCredentials, wait_for_company_context

REQUIRED_ONBOARDING_FIELDS = {
    "legal_name": "legal company name",
    "rcs_number": "RCS registration number",
    "vat_number": "Luxembourg VAT number or confirmation that none exists",
    "registered_address": "registered office address",
    "fiscal_year_end": "fiscal year end",
    "vat_filing_frequency": "VAT filing frequency, if registered",
}


def run_job(job_path: Path) -> dict:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    workspace = Path(os.getenv("EISLEDGER_WORKSPACE", job["workspace"]))
    profile_path = workspace / "company" / "profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    missing = [label for key, label in REQUIRED_ONBOARDING_FIELDS.items() if not profile.get(key)]
    attachments = job["message"].get("attachments", [])
    odoo_context = None
    odoo_secret = os.getenv("EISLEDGER_ODOO_SECRET")
    if odoo_secret:
        credentials = OdooCredentials.from_file(
            Path(odoo_secret),
            expected_tenant_id=job["tenant"]["id"],
            expected_database=job["tenant"]["odoo_database"],
        )
        odoo_context = wait_for_company_context(credentials)

    case_ref = job["id"].split("_", 1)[-1][:8].upper()
    if missing:
        status = "needs_client_input"
        missing_lines = "\n".join(f"- {item}" for item in missing)
        body = (
            f"Hello,\n\n"
            f"I opened Eisledger case EIS-{case_ref} and preserved your message"
            f" with {len(attachments)} attachment(s).\n\n"
            "To configure the Luxembourg accounting workspace, please reply with:\n"
            f"{missing_lines}\n\n"
            "No accounting entry or filing has been submitted. Documents with incomplete "
            "accounting facts will remain under review.\n\nEisledger"
        )
    else:
        status = "bookkeeping_in_progress"
        body = (
            f"Hello,\n\nEisledger case EIS-{case_ref} received your message and "
            f"{len(attachments)} attachment(s). The documents are queued for accounting "
            "classification and reconciliation. No filing has been submitted.\n\nEisledger"
        )

    result = {
        "status": status,
        "reply": {
            "subject": f"Re: [EIS-{case_ref}] {job['message']['subject']}",
            "body": body,
        },
        "summary": {
            "attachment_count": len(attachments),
            "missing_onboarding_fields": missing,
            "odoo_database": job["tenant"]["odoo_database"],
            "odoo_provisioner": job["tenant"]["odoo_provisioner"],
            "odoo_context": odoo_context,
        },
    }
    status_dir = workspace / "reports" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    (status_dir / "latest.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    (status_dir / "latest.md").write_text(
        f"# Eisledger status\n\n- Case: EIS-{case_ref}\n- Status: `{status}`\n"
        f"- Attachments received: {len(attachments)}\n- Filing submitted: no\n",
        encoding="utf-8",
    )
    result_path = job_path.parent / "result.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one Eisledger tenant accounting job")
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    run_job(args.job)


if __name__ == "__main__":
    main()
