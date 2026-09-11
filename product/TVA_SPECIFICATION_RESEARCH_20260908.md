# TVA specification research — 8 September 2026

Bounded official-source research for filing-generator owners. No addon edits, client records, credentials, authority contact or submissions. Findings distinguish document-generation capability from statutory calculation and external acceptance.

## Decision supported by the evidence

**Support an explicitly evidenced cash-regime return as a preparation path, even while automatic cash-ledger extraction remains incomplete.** The agent may calculate and document the return from supplied records and official references, then provide the generator with explicit fields, choices and annex rows. This is not permission to relabel accrual totals as cash totals. Human review precedes external submission, not calculation or preparation.

Require a retained case workpaper identifying the company's evidenced regime and effective period, sources/calculations for the amounts, payment and transition reconciliation, exceptional operations, and unresolved items. A reference alone is not proof that the amounts reconcile. A missing client fact blocks only its affected treatment/output. Missing automatic extraction is an agent implementation/work item, not automatically a request for the client to obtain professional certification.

## Historical statutory sources

Read the AED-published coordinated VAT laws at these exact URLs. These are official administration publications of coordinated legislation, not an independent audit of every amending Journal officiel act or every intra-year change.

| Effective snapshot | Official PDF | SHA-256 of retrieved bytes |
| --- | --- | --- |
| 1 January 2023 | [2023 law](https://pfi.public.lu/dam-assets/pdf/legislation/tva/loi/loi-tva-2023-01-01.pdf) | `5614918d7d58048d77033d49d475bb5184171d73fbbe7b455cc1c0781e8dc7d2` |
| 1 January 2024 | [2024 law](https://pfi.public.lu/dam-assets/pdf/legislation/tva/loi/loi-tva-2024-01-01.pdf) | `4ba8d987689e2f46af767e0cc88d4823d4dd596fe722ff5f46d06f3e0fe4d092` |
| 1 January 2025 | [2025 law](https://pfi.public.lu/dam-assets/pdf/tva/loi-tva-2025-01-01.pdf) | `289138138854c184ef405c2f30edf38dc3b84f2eddf56ff73c9aa96c56a3f71f` |
| 1 January 2026 | [2026 law](https://pfi.public.lu/dam-assets/pdf/legislation/tva/loi/loi-tva-2026-01-01.pdf) | `5d46ccc12c488c63cad3718a129952ee402457c4b45dba5b6f440d51df24b356` |

The [2025 publication page](https://pfi.public.lu/fr/publications/textes-de-loi/010125.html) was updated 2 January 2025; its effective snapshot is 1 January. The 2025 PDF lives under a different directory from the other years; the guessed `/legislation/tva/loi/` URL returns 404.

### Cash regime: articles 25, 48(2), 53(3)

Verified in all four snapshots:

- Article 25(1): previous calendar-year turnover excluding VAT **has not exceeded EUR 500,000**. This is an inclusive threshold, not `< 500000`. Application to the administration is required; turnover alone does not establish client regime.
- Article 25(2): use presumed current annual turnover where prior-year turnover is absent or not meaningful. Its turnover-definition cross-reference is article 57(3) in 2023/2024 and article 57 point 2 in 2025/2026. Do not treat the EUR 500,000 test as an unqualified sum of ledger revenue.
- Article 25(3): on changing into cash taxation, entry is the first day of the calendar year following the application year. Previously chargeable output VAT still uncollected at entry requires adjustment.
- Article 25(4): regime ends on the last day of the calendar year in which eligibility conditions cease. Cessation of business/regime brings unpaid cash-regime operations into chargeability under articles 21/24(1), subject to article 33 adjustments.
- Article 25(5): minimum five consecutive calendar years, except loss of eligibility; notify the administration when leaving voluntarily.
- Article 48(2): deduction for a cash-regime taxpayer is deferred until supplier VAT is paid. Payment evidence does not replace the invoice/document conditions of article 48(3), business-use restrictions or other deduction limits.
- Article 53(3): entry requires adjustment of previously arising deductions for unpaid supplier VAT; exit to sales taxation permits adjustment of deferred VAT under article 48(1)(a).

These mechanics were read in the dated statutes, not inferred from the eCDF checkbox. Compare the shorter [Guichet explanation](https://guichet.public.lu/fr/entreprises/fiscalite/impots-benefices/tva/notions/tva.html), which uses a strict “below” threshold and describes principally final-consumer domestic activity. Prefer article 25's precise threshold. Do not implement a mandatory sector/B2C eligibility gate solely from that summary: the additional regulatory basis was not established in this bounded research.

### Exceptions and transitions requiring separate calculations

- Article 25 derogates from articles 21 and 24(1), first subparagraph. It does not replace every VAT tax point. Articles 23 (advances), 23bis (specified deemed-supplier operations), 24(2) (specified intra-EU supplies), 26 (intra-EU acquisitions) and 27 (imports) contain separate rules. Therefore a global payment-date filter is insufficient. This is a scope inference from the express statutory derogations; individual transactions still require classification.
- Input deduction cannot be implemented as “all VAT only when bank-paid”: distinguish article 48(1) categories, required evidence and the specific transition reference to 48(1)(a). The treatment of each exceptional acquisition/reverse-charge case needs an explicit workpaper rather than a default.
- The 2025/2026 article 57bis(7) explicitly addresses changing from normal/cash taxation into domestic franchise, taking effect next calendar year after the request, with cessation-style declaration and specified output/input adjustments. Do not confuse this with changing from cash to sales taxation or a normal turnover threshold check.
- The 2023/2024 article 57 has the earlier EUR 35,000 franchise framework. The 2025 reform uses a new article structure. [AED SME guidance](https://pfi.public.lu/fr/professionnel/tva/sme.html) and its [FAQ](https://pfi.public.lu/dam-assets/pdf/tva/sme/faq-fr.pdf) explain the reform effective 1 January 2025, including domestic EUR 50,000 threshold and 10% tolerance. Franchise is separate from article 25 cash taxation and from return frequency.

## DECAS notice/profile mismatch

Live public selectors checked for every year 2023–2026:

- [2023 description](https://ecdf.b2g.etat.lu/ecdf/forms/popup/TVA_DECAS_TYPE/2023/fr/1/descr)
- [2024 description](https://ecdf.b2g.etat.lu/ecdf/forms/popup/TVA_DECAS_TYPE/2024/fr/1/descr)
- [2025 description](https://ecdf.b2g.etat.lu/ecdf/forms/popup/TVA_DECAS_TYPE/2025/fr/1/descr)
- [2026 description](https://ecdf.b2g.etat.lu/ecdf/forms/popup/TVA_DECAS_TYPE/2026/fr/1/descr)

All currently link fieldlists and rules with year-specific `M1V002`. Replace `/descr` with `/rules` or `/preview` for the published selector links. Preserve the actual version of each resource independently.

**2025 preview mismatch is real, but not evidence of a known field incompatibility:**

- [Published V001 preview](https://ecdf.b2g.etat.lu/ecdf/formdocs/2025/TVA_DECAS/2025M1V001/TVA_DECAS_FORMSTATIC_FR_2025_2025M1V001.pdf) returns 200; SHA-256 `2ba95f0ed3998fbdc8aa1e15833a76f58f2cd0ce7d7882620885f10074dfab17`.
- [V002 fieldlist](https://ecdf.b2g.etat.lu/ecdf/formdocs/2025/TVA_DECAS/2025M1V002/TVA_DECAS_LINK_10_DOC_FR_2025M1V002.fieldlist) returns 200; SHA-256 `de1806e29d2a4939a674c1cb85a878fe9b743ff4be1a528d6a0a842509f92865`.
- [V002 rules](https://ecdf.b2g.etat.lu/ecdf/formdocs/2025/TVA_DECAS/2025M1V002/TVA_DECAS_RULESDOC_FR_2025M1V002.pdf) returns 200; SHA-256 `f4e2c4105c33d6e1ed11f2d313926e7547c56db3eba1e0a542d7bf2d72f7467d`.
- The corresponding guessed V002 static-preview URL returns 404. Do not manufacture or claim that version exists.
- Both the actual V001 preview and V002 fieldlist show 481 national franchise (57bis), 482 transfrontier franchise (57quater), and total 012. V002 rules specify 012 = 481 + 482 and mandatory 012. This resolves those fields' meaning; it does **not** establish whole-profile equivalence or explain the version-number difference.

**Stale notice:** the [notice linked under the 2026 profile](https://ecdf.b2g.etat.lu/ecdf/formdocs/2026/TVA_DECAS/2026M1V002/TVA_DECAS_LINK_00_DOC_FR_2026M1V002.pdf) explicitly states law effective 1 January 2019. Its older A.1 explanation cannot override the new 481/482 labels or the 2025 statute. Use the current dated form/rules plus the applicable legislation. The notice remains useful only where its proposition is independently verified for the requested period.

DECAS is not a cash version of DECA and not a generic “small company” choice. Its form includes franchise, agricultural/forestry flat-rate, intra-EU acquisition, import and recipient-liable operations. Record evidenced form eligibility separately from cash/sales basis; do not derive either from company size alone.

## Manual evidenced return versus automatic ledger support

| Capability | Evidence required / recommendation |
| --- | --- |
| Render an explicitly evidenced cash DECA | Allow preparation from typed amounts, explicit 204/205 choices and annex rows, with current profile validation and workpaper provenance. Record what was manually/agent calculated; do not label it automatic ledger derivation. |
| Calculate a supported ordinary cash case | Agent can use invoice/payment evidence and statutory references to prepare a reconciliation; no pre-certified ruleset required. Determine regime and effective dates from records, not the checkbox. |
| Automatically derive arbitrary cash returns from Odoo | Still requires correct settlement allocation, gross/net VAT split, multiple rates, partial receipts/payments, credit notes, refunds, opening receivables/payables, transition adjustments and exceptional tax points. This report does not validate that implementation. |
| Case with unresolved transition or tax treatment | Retain unaffected preparation; record exact amounts/treatment requiring work or missing evidence. Do not silently convert accrual totals or infer a zero adjustment. |
| External filing | Exact-package human review, applicable mandate/access and separately evidenced submission. A generated XML or successful XSD check is not a filing receipt. |

## Precise cannot-verify items and scope limits

1. No exhaustive amending-act or intra-year history audit for 2023–2026; conclusions cover the four dated AED snapshots. Dates after 8 September 2026 are not researched future guarantees.
2. Did not establish every implementing regulation under article 25(6), administrative application/withdrawal procedure, first-ever startup commencement timing, or voluntary-exit effective timing beyond the statute's express provisions. Do not invent these from normal-entry timing.
3. Did not establish a universally applicable allocation rule for mixed-rate part-payments, set-off, factoring, defaults, refunds, currency differences or all reverse-charge/import deduction timing combinations. These are explicit calculation cases, not blanket reasons to block all evidenced cash returns.
4. Did not establish exact annual-form box mappings for every article 25/53/57bis transition adjustment. A workpaper must explain selected fields; a regime choice does not calculate adjustments.
5. No official erratum/release note explaining DECAS 2025 preview V001 versus rules V002 was found. Partial checked alignment is not complete equivalence. No updated 2025/2026 explanatory notice replacing the linked 2019 notice was located.
6. No client regime, election, authorization, payment history or prior return was inspected or inferred.
7. No runtime addon audit or assertion of CTIE acceptance. Owners should keep document-generation, semantic validation, automatic extraction coverage and interface activation as separate capabilities.

Confidence: high for retrieved document identities, explicit article 25/48/53 mechanics in the dated snapshots and the observed DECAS mismatch; bounded/conditional for full historical applicability and exceptional calculations. Recommended next owner action: implement evidenced cash-input preparation without conflating it with automatic cash-ledger support, retain the above scoped exceptions, and use year-specific DECAS labels/rules rather than the stale notice.

## Independent validator investigation — 8 September 2026

**Result: validator discrepancy, not evidence of a published escaping typo.** Re-fetched the official v2.0 XSD; SHA-256 remains `4e82a3e1e34b885bd829bfe09f16405d8bcc77fe3168745369b5dc758c72e466`. Its parsed TTextField pattern is `[\P{Cc}]+`, with exactly ONE backslash. UTF-8 hex is `5b5c507b43637d5d2b`. Python repr escaping must not be mistaken for extra raw bytes.

[W3C XML Schema Part 2, Appendix F](https://www.w3.org/TR/xmlschema-2/#regexs) specifies negative Unicode-property escapes and character classes. The intended non-control-character class is consistent with the official documentation's ordinary text/date/EUR examples. The shorter `\P{Cc}+` expresses the same character-class intent without the enclosing brackets.

Independent reproducer results (temporary research files only):

| Validator | Original `[\P{Cc}]+` | Alternative `\P{Cc}+` |
| --- | --- | --- |
| OpenJDK 17.0.18, built-in Xerces `com.sun.org.apache.xerces.internal.jaxp.validation.XMLSchemaFactory` | EUR, 01/01/2026, Frais généraux, abc and 123 PASS; empty, tab, embedded tab and U+007F FAIL | Same results |
| lxml 6.1.3 / libxml2 2.14.6 | EUR, date and ordinary text FAIL | EUR, date and ordinary text PASS; empty and embedded tab FAIL |

Also validated complete existing example documents against the **unchanged full official XSD** using Java SchemaFactory. All three passed:

- `product/examples/ecdf/annual-accounts-2024.xml`, SHA-256 `53fa719de1633213609587c94bc91b1aab2dea3d8cfbd2af0fb475ccf77f9c36`.
- `product/examples/ecdf/annual-tva-2024.xml`, SHA-256 `b31301636627ece4923aba8eb92edf1127e6475079cac4fedd543eae7b879c9b`.
- `product/examples/ecdf/odoo/annual-tva/xml_content.xml`, SHA-256 `b72ce5588fda365a09214a0588421b8dbcc43282471db297410f64893df25fde`.

System xmllint uses libxml2 **2.9.14** and rejected the same annual-accounts file at its date/EUR TextFields; both annual-TVA examples passed that invocation. Thus this is not proven to be a regression introduced in libxml2 2.14.6: it reproduces in an older installed release too. Annual examples may not exercise every field type; the minimal reproducer isolates the text issue directly.

Recommendation: prefer unchanged-official-schema validation with a documented conforming independent validator where practical. If retaining lxml, define a separately named derived profile replacing ONLY the exact TTextField pattern `[\P{Cc}]+` with `\P{Cc}+`; preserve maxLength 1800 and every other constraint. Guard derivation by the original schema digest and exact one-node match, record derived bytes/digest and the workaround rationale. Never overwrite the official resource or call the alternative an official corrected XSD. Add ordinary Unicode text, empty, control, overlength and complete-document checks for both engines.

Report outcomes per engine/profile: e.g. `official_xsd/xerces: pass`, `official_xsd/libxml2: fail` with actual error evidence, and `derived_compatibility/libxml2: pass` only when actually checked. An undifferentiated `official_validation_failed` would hide the independent official-XSD pass; an undifferentiated pass would hide the libxml2 discrepancy. Neither means CTIE acceptance, business-rule completeness or submission.

Not established: CTIE acknowledgement, the production authority engine/version, upstream libxml2 bug ID/fix or release introducing the behavior, and exhaustive Unicode equivalence testing across validators. No official schema or addon file was modified. Temporary Java reproducers: `/tmp/EisXsdProbe.java`, `/tmp/EisFullXsdProbe.java`; original research schema: `/tmp/eis-original-v2.xsd`.
