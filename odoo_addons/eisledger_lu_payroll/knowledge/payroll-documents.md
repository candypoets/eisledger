# Payroll document preparation

The accounting agent chooses documents case by case and supplies source facts from
tenant records. Generators are independent functions inside the tenant Odoo add-on,
exposed through `eisledger.lu.payroll.export`; they are not a privileged filing service.
Each prepared export retains its input JSON, evidence references/hashes, version,
attachment, output SHA-256 and official format provenance. Preparation does not sign,
submit, approve or pay anything.

## Choose from the case, not from a fixed bundle

| Export type | Use | Inputs beyond ordinary salary amounts |
| --- | --- | --- |
| `DECSAL` | Monthly CCSS salary declaration | Existing immutable finalized payslips; employer/subscriber identifiers and evidenced salary buckets |
| `DECSAL_REVIEW` | Current-month preview | Existing workflow; never present as submission-eligible |
| `DECMAL` | Reportable periods of incapacity | Monthly continuous absence periods, CCSS incapacity type, actual whole hours, create/delete intent |
| `DECAFF` | Entry, exit, date correction or entry cancellation | Actual event, RNPP country code, address, CITP, weekly hours, contract/workplace/status facts; old dates for corrections |
| `RTS_XML` | Wage withholding declaration at evidenced frequency | ACD tax dossier, tax office, employer/depositor contact, period, withholding and applicable credits |
| `ECSP_XML` | Annual ACD salary statement, correction or annulment | National employer identifier, complete employee identity/residence and annual declaration facts, unique message/extract references |
| `SALARY_CERTIFICATE` | Annual certificate for the employee | Complete Model 160 sections, tax-card periods, social exclusions, deductions, exemptions, credits, CNS/LRCP facts |

Continue generating the existing `RTS_REVIEW` and `ECSP_PREPARATION` workpapers when
the case workflow requests them. They are not the XML submission files or the employee
certificate. Payslips use the existing `hr.payslip` PDF report. CCSS account statements
and recaps come from CCSS; archive them rather than manufacture an authority statement.

## Populate and prepare

For an independent document, create `eisledger.lu.payroll.export` with `export_type`,
`company_id`, `date_from`, `date_to`, `document_payload_json` (a JSON object encoded as
text), and `document_evidence_json` (JSON list of `{reference, sha256}` source objects).
Use the real archive document or immutable source-record digest, not an invented digest.
The evidence is retained for traceability, not a requirement for separately certified rules.
Set `ccss_employer_matricule` for CCSS outputs or `authority_employer_identifier` for
ACD/certificates. An ACD RTS tax dossier is distinct from CCSS registration and may
differ from the national debtor identifier used by ECSP: source the right value for each.
`payslip_ids` can link supporting finalized slips but are not required for an affiliation.

Payload contracts are installed with the Odoo add-on:

Read them through tenant RPC (no shared filesystem or Docker access needed):
`eisledger-odoo call eisledger.lu.payroll.export describe_document_generator --args-json '["RTS_XML"]'`.
This returns the installed implementation and, for XML, its official schema and input
documentation. Replace the type with the required generator; never invent input keys.

- `services/decmal.py` and `services/decaff.py` describe the CCSS keys and field validation.
- `resources/README.md` describes official-field RTS/ECSP dictionaries and pinned XSDs.
- `services/salary_certificate.py` describes Model 160 fields/constants. Complete example
  payloads live in repository tests `test_lu_ccss_documents.py`, `test_lu_rts.py`,
  `test_lu_ecsp.py`, and `test_lu_salary_certificate.py`; use them only as shape examples,
  never as tenant facts. Read the service contracts on the installed add-on as needed.

Call `action_prepare` on the export and read back state, exceptions, attachment and hash.
For independent documents across cases, `prepare_document_package` accepts a list of
`{key, values}` requests. `key` combines the preserved inbound Message-ID and document
identity; `values` are the creation fields above. Identical retries reuse the result;
changed inputs require a new request key or an explicit new version. Each failed document
is reported separately; supported documents remain prepared. Example RPC shape:

```text
eisledger-odoo call eisledger.lu.payroll.export prepare_document_package --args-json '[[{"key":"<message-id>:employee:period:document","values":{"export_type":"DECMAL","company_id":1,"date_from":"2026-08-01","date_to":"2026-08-31","document_payload_json":"...actual JSON...","document_evidence_json":"...actual evidence JSON..."}}]]'
```

For the existing payslip PDF, copy its verified stored bytes with the actual payslip
ID (not an attachment or case ID); create the parent directory first:

```sh
eisledger-odoo export-payslip PAYSLIP_ID reports/payroll_social/2025/2025-01/payslip-v1.pdf
```

The command verifies attachment ownership, PDF signature and the payslip's stored
SHA-256, refuses overwrites, and returns path/hash metadata. It never generates or
calculates payroll. For other payroll exports, fetch the attachment bytes through
ordinary tenant Odoo access, verify SHA-256, and retain the output using the
application's canonical evidence-archive path convention.
Use `DECSAL.dta`, `DECMAL.dta` and `DECAFF.dta` as transfer names when staging CCSS
files; Odoo attachment names include version/hash for auditability. Do not overwrite
older evidence. Include output references and exact outstanding exceptions in the
review handoff. A prepared export can be corrected with `action_new_version`; never
edit the old bytes or treat versioning as an authority correction on its own.

## Rules that change document selection

- DECMAL: split absences by calendar month without inventing hours. Type 2 deletes the
  whole employer/employee/month. A correction must contain the deletion followed by
  **all** retained periods for that month; explicitly confirm `complete_month_replacement`.
  Current/future months remain draft evidence until the collection window opens.
- DECAFF: type 3/4 corrects an erroneous entry/exit date, not an arbitrary contract edit.
  Type 5 must reproduce the original entry facts for someone who never started. A change
  of applicable social law requires its actual evidence. Do not default monthly hours
  into weekly hours, infer an RNPP country code from ISO letters, or invent matricules.
- RTS XML pre-fills MyGuichet; a person still reviews the form and completes submission.
  The published XML has no correction switch. Resolve correction treatment from the
  actual case and ACD instructions, not an invented XML field.
- ECSP XML currently pins the published **2025** schema. Initial, extract correction,
  extract annulment, debtor correction and whole-message annulment are supported.
  References must identify actual earlier filings, not just an internal predecessor.
  Whole-message annulment also requires the retained predecessor export (`supersedes_id`).
  Do not label a 2026 workpaper as schema-valid 2026 XML; retain the completed workpaper
  and identify the unavailable official format as an agent follow-up, not a client fact.
- The employee salary certificate pins Model 160 **2025**, is unsigned, and is separate
  from ECSP. Unsupported template years remain explicit preparation exceptions. Its
  current PDF font supports Windows-1252; do not transliterate an unsupported identity.
- Missing/ambiguous facts: finish unaffected documents, retain the precise exception,
  determine whether it needs agent work or client input, and request only genuinely
  missing client evidence in the next client email. Formatting validation is not proof
  of external acceptance, payment, filing, or complete coverage of every employee.

Official formats: [CCSS DECMAL](https://ccss.public.lu/fr/seculine/paiement-salaires-maladie/decmal.html),
[CCSS DECAFF](https://ccss.public.lu/fr/seculine/engagement-salarie/decaff.html),
[ACD RTS](https://impotsdirects.public.lu/fr/echanges_electroniques/Declaration_RTS.html),
[ACD ECSP and annual certificates](https://impotsdirects.public.lu/fr/echanges_electroniques/directive_cooperation.html).
