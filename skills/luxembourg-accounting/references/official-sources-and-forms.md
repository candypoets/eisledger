# Official sources and forms

Verify changing legal, tax, filing, rate, threshold, deadline, and form-version facts from
official Luxembourg sources before relying on them in a filing-ready result.

## Source hierarchy

1. **Legilux / Journal officiel and applicable EU law** — authoritative legislation and
   case law:
   `https://legilux.public.lu`
   - EUR-Lex: `https://eur-lex.europa.eu`
   - Court of Justice of the European Union: `https://curia.europa.eu`
2. **Responsible administration** — official forms, instructions, schemas, notices, and
   administrative guidance:
   - ACD, direct taxes: `https://impotsdirects.public.lu`
   - AED / indirect-tax portal, TVA: `https://pfi.public.lu`
   - CCSS, social security: `https://ccss.public.lu`
   - LBR / RCS, annual-account publication: `https://www.lbr.lu`
   - eCDF, structured financial data: `https://www.ecdf.lu`
   - VIES VAT-number verification: `https://ec.europa.eu/taxation_customs/vies/`
3. **Guichet.lu** — official procedural explanation and service routing:
   `https://guichet.public.lu`
4. Secondary commentary may help locate an issue but must not be the sole support for a
   filing position when an official source exists.

Legislation and case law control legal meaning; the receiving authority's current schema
and interface rules control technical acceptance. When official sources conflict, cannot be
reconciled by effective date or scope, or imply different legal and technical outcomes,
record `needs_review` and obtain expert direction instead of resolving the conflict
autonomously. Distinguish a legal obligation, authority guidance, a technical filing
specification, and a local workpaper assumption.

## Verification record

For a material rule or filing decision, record in the internal summary or workpaper:

- the question being resolved;
- authority and page or document title;
- direct official URL;
- relevant article, section, field, or form identifier;
- publication, effective, or form year where available;
- retrieval date;
- conclusion and any company facts on which it depends.

Do not cite a search-result page. Do not silently reuse a prior-year deadline, tax form,
schema, threshold, or rate. When no current official source can be verified, prepare a
workpaper, label the point for expert review, and do not present it as filing-ready.

## Forms and schemas

Use the official form, electronic workflow, XML schema, or standardized statement for the
relevant entity type and period. A blank PDF is not necessarily a permitted filing channel;
some company filings must be completed electronically.

Before completing a form or mapping data, verify:

- authority and form identifier;
- taxpayer/entity type and eligibility;
- fiscal or tax year;
- language and filing channel;
- revision date or schema version;
- required annexes, signatures, and validation rules;
- whether the artifact is a preparatory worksheet, uploadable file, or final filing form.

Never use a client-filled form, company-specific prior-year artifact, or historical example
as the master specification. An authority-accepted XML may be retained as a sanitized
regression fixture with its acceptance provenance, but the applicable official schema and
instructions remain the specification. Preserve official blank forms, schemas, guides, and
fixtures in the versioned resource library declared by
`../resources/index.yaml`, including source URL, retrieval date, applicable period,
version, checksum, and permitted use.

Common resource families for the service are:

- eCDF balance sheet, profit-and-loss, and account-balance/PCN structures;
- LBR annual-account filing guides and package requirements;
- periodic and annual TVA declarations and recapitulative statements;
- ACD corporate-tax electronic fields and supporting annexes;
- fixed-asset, depreciation, and applicable investment-credit schedules;
- CCSS employer, employee-entry/exit, and salary-related forms when payroll is in scope.

Prepare reusable company documents such as notes to the accounts, approval resolutions,
management reports, submission manifests, and authority-response letters from reviewed
templates. These are not official forms and must remain distinguishable from them.
