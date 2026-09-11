# Pinned public eCDF forms (retrieved 2026-09-08)

`sources.json` records original URLs, retrieval dates, years, models and SHA-256
for every downloaded official resource. PDF and fieldlist bytes are unchanged.
`*-rules.txt` is `pdftotext -layout` output; `*.json` is the reproducible subset
compiled by `scripts/compile_ecdf_profiles.py`. The compiler extracts field
types, arithmetic formulas, aliases, numeric ranges and rate-labelled field pairs.
It is not a complete implementation of every conditional/business rule.

Public selection: https://ecdf.b2g.etat.lu/ecdf/forms
Public mapping: https://ecdf.b2g.etat.lu/ecdf/pcnMappingTables
XML structure: https://ecdf.b2g.etat.lu/ecdf/xmlstructure

The public popup URLs expose the fieldlist and rules for each type/year/model.
The mapping download is the public standard mapping, not client data. The v2 XML
example establishes `DeclarationGroup` plus `MappingTable mapping="standard"`
syntax; it is an example, not a current exhaustive XSD or authority acceptance.

The public official v2 XSD and developer XML documentation were subsequently
located and pinned unchanged (see sources.json). Validate with xmlschema 4.2.0;
libxml2 misvalidates the schema's Unicode category-complement bracket expression.
Independent xmlschema and Java/Xerces checks accept ordinary text and reject control
characters. No derived or patched XSD is shipped. Latest interface-specific test
requirements and authority acceptance remain separate.

Profiles explicitly cover 2023–2026/model 1. Rate-labelled fields retain both
normal and temporary historical rates, because corrections may involve old rates.
Use the rate's matching field and evidenced tax point; changing Year never
converts field 701 (17%) into field 901 (16%). Deductions remain explicit inputs.

TVA_DECM monthly resources were retrieved independently on 2026-09-08 for
2023–2026 using the official January/model-1 popup. Each source identifies its
monthly form version; compiled numeric controls match that year's TVA_DECT
controls. Runtime selection nevertheless uses the monthly JSON and its own hash.
Period validation is separate: exact calendar month and XML period 1–12.
This supports the pinned published year/model profiles, not hypothetical later
form revisions or assurance that every future period is open for submission.

TVA_DECAS 2023–2026 profiles are independently downloaded. The compiler now
captures conditional required-field dependencies. Only rate pairs before section
III are extracted; later stock opening/closing columns are not VAT base/tax pairs.
Annual-specific dates, choices, stock splits and expense-table controls are applied
by the generator. This still does not certify exhaustive statutory/client coverage.
