# Pinned ACD payroll declaration formats

Retrieved from ACD on 2026-09-04. XSD content is unchanged except CRLF is
normalized to LF for source control. All generation and schema validation are
offline; these resources do not provide submission credentials or acceptance.

| File | Official download | SHA-256 (repository bytes) |
| --- | --- | --- |
| `ACD_FORM950_FO_2.1.xsd` | https://impotsdirects.public.lu/dam-assets/fr/echanges-electroniques/declaration_rts_950/ACD-DECL-RTS-XSD.zip | `21c5f964c2390236d9afd8eeb1d4a13c2d8505f81e894d2c11155cf3a4926bd2` |
| `ACD_ECSP_2025_v2.xsd` | https://impotsdirects.public.lu/dam-assets/fr/echanges-electroniques/directive_cooperation/acd-ecsp-2025-v2.zip | `52ba623eb08f5f69a3cd10855aa05ce322bce27bc669ba5aa1e428327c2163b4` |

RTS documentation: https://impotsdirects.public.lu/dam-assets/fr/echanges-electroniques/declaration_rts_950/documentationintgrateur-v01-13.pdf

ECSP documentation: https://impotsdirects.public.lu/dam-assets/fr/echanges-electroniques/directive_cooperation/documentationintgrateur-ecsp-2025-v11.pdf

The ECSP landing page describes version 1.1, but its actual current download is
the 2025 V2 schema (January 2026; adds pension AC). This generator uses that
download, with the official `urn:lu:etat:acd:ecsp2025-1` namespace. No 2026 ECSP
schema is published there. A 2026 annual working paper remains possible, but
this generator rejects a claim that it is a 2026 authority-format XML file.

## Generator input contract

`generate_rts(payload)` and `generate_ecsp(payload)` return UTF-8 XML bytes or
raise `ValueError` identifying an invalid or missing official field. Import them
from the addon's `services.rts` and `services.ecsp`. They do not import Odoo.
Both require `lxml`, already part of Odoo's runtime.

Inputs use the exact official field names from the pinned XSD, nested objects
for complex elements and lists for repeated elements. Dictionary order is not
significant: the serializer orders fields from the schema. Scalars are strings,
integers, booleans or Decimal; monetary values should be decimal strings.
Floats, null values, unknown fields, and malformed XSD choices are rejected.
Do not put evidence metadata inside this XML payload: preserve it alongside the
document in the export record. Omitted optional fields are omitted from XML;
they are never implicitly set to zero.

### RTS

Supply the official `Payload` contents: `Header.Deposant` and
`Body.Declarations.item` (1–100 declaration objects). The generator adds the
fixed `eForm/guFile/eFormType=ACD_DECL_RTS` envelope.

Each item requires `Contribuable` (tax dossier identifier, legal/physical
identity and address), `BureauImposition`, and `Details`. The latter contains
`AnneeFiscale`, `Periode` (JAN–DEC, Q1–Q4 or Y), and `ImpotRetenu`, plus only the
applicable declared credit fields. An ACD tax dossier number is not a CCSS
employer registration number. Do not infer the tax office or filing frequency.
`DonneesContact` needs `@type` of `tel`, `email` or `mail_tel` and corresponding
`Telephone` / `E-mail` fields.

RTS is a MyGuichet **prefill** file. The reviewer must confirm, sign and transmit
the resulting démarche. There is no published XML correction/annulment switch;
never invent one. The generator checks person/dossier consistency and duplicate
taxpayer/year/period rows. Historical CIE/CIC credits are rejected from 2025.

### ECSP

Supply the `AcdMessage` contents including `@type`, `Header.Technique` and
`Header.Fonctionnel`; initial messages also contain `Body.ExtraitsComptes`.
The technique requires a durable unique `MessageID` and
`CodeDemarche=ACD_DEPOT_ECSP_2025`. Functional fields include
`AnneeRevenu=2025`, debtor identity and a named sender/contact with address.

The official message types are:

- `AcdInitialMessage`: one or more `ExtraitSalaire`, `ExtraitPension`,
  `ExtraitCorrectif`, or `ExtraitAnnulatif` entries.
- `AcdCorrectionDebiteurMessage`: corrected debtor identity with
  `RefDebiteurID` and prior `RefMessageID` list; no body.
- `AcdAnnulationMessage`: prior `RefMessageID` and `RefDebiteurID`; no body.

An extract correction contains `RefExtraitID`, `RefMessageID` and a complete
replacement `ExtraitSalaire` or `ExtraitPension`. An extract annulment contains
the two references. These references must come from recorded prior deposits.
Never manufacture them or use the current message ID as the reference.

For a salary extract, supply `ExtraitID`, complete `Beneficiaire`, historical
`ClasseDImpot` periods, `Regime` (e.g. evidence-backed RINO), and `Salaire`.
The salary includes `Periode`, `DroitDImposition`, classified
`RemunerationsBrutes`, `ImpotRetenu`, and applicable classified deductions,
exemptions and credits. Gross wage aggregates alone cannot supply all these
facts. Annual extracts cover all remuneration paid in the tax year; separate
extracts are required for each country of residence. Fixtures with fictional
data are in `tests/test_lu_ecsp.py` and `tests/test_lu_rts.py`.

Local semantic checks include unique extract IDs, nonempty messages,
person/matricule lengths, period ordering, conditional partial-taxation day
counts, the 42% withholding ceiling, annual credit maxima, known fixed
deduction ceilings, self-referencing corrections and the 7 MB file limit.
These checks are not exhaustive tax calculations. Evidence-dependent deduction
limits, tax-card entitlements, national-register membership, CACLR address
existence, prior deposited/corrected/annulled status, matching prior extract
kind/year, and ID uniqueness across previous deposits must be checked from
tenant records during preparation/review. No pre-certification is required to
prepare supported work; record precise exceptions when evidence is missing.

2025 ceiling references:

- CIS / CO2: https://impotsdirects.public.lu/fr/az/c/credit-impot-salaries/cis2025.html
- CIM: https://impotsdirects.public.lu/dam-assets/fr/legislation/legi25/lir-154ter-1-du-2622025.pdf
- FFO / FDS: https://impotsdirects.public.lu/fr/az/f/ffo-fds.html
- AC: https://impotsdirects.public.lu/fr/az/d/depens_spe.html
- FD: https://impotsdirects.public.lu/fr/az/f/frais-deplacement-forfaitaires/frais-depl.html
