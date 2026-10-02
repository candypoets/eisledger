# GrandRoute source acceptance audit — 2026-10-02

This is a read-only, source-based acceptance specification for the retained
three-email GrandRoute workload. It is not a completed-run certificate or a
legal opinion. All financial amounts below are printed in the specimen source
documents; none were calculated independently. Odoo must calculate taxes,
rounding, balances, depreciation, payroll and report totals.

The frozen source manifest is
`c8dd91988e5b13077d529d182d6644e08dc460a0b8c4135fe55ca8ba37246a4a`.
Private fixtures, full source text, personal identities, document identifiers
and historical access links stay in ignored `runtime/`. The audit inspected
source text from all 20 unique PDFs and visually checked the notary statement,
supplied payslip and both margin-sale invoices. This does not claim visual
review of every source page or any generated accounting artifact.

## Stage boundaries and identity

| Stage | Newly admitted evidence | Acceptance boundary |
| --- | --- | --- |
| 1 | Initial request; no attachments | Establish the requested company scope and obtain missing incorporation/VAT/transaction evidence. Do not invent registration or transactions. |
| 2 | Seven PDFs: incorporation, property, notary, ordinary BMW purchase/sale, VAT notice, full bank statement | Complete supported ordinary bookkeeping and retain every actual bank movement. Missing later invoices remain source exceptions; quoted historical completion is not native evidence. |
| 3 | Eighteen PDFs, including five repeated originals | Deduplicate by original hash; complete supported new vehicle, operating-cost, capital and supplied-payroll work. Preserve real allocation/repayment gaps. |

The historical stage-2 request to replace another established legal entity is
not permission to overwrite such an entity. This benchmark starts with a new,
isolated GrandRoute ledger. Original correspondence is retained as evidence;
historical quoted replies do not prove that a new route has posted anything.

The incorporation extract states calendar financial years. The VAT certificate
states quarterly periodic declarations, an annual recap, and a first expected
declaration in Q2 2026. Verify the native filing configuration and generated
scope against those facts; a zero-tax capital movement must not silently be
treated as proof that an earlier external filing is required. The annual recap
requirement must remain visible if the implemented report capability does not
prepare it. Small-entity eligibility, full-year average staff and prior filing
history must not be inferred from one employee and a partial operating period.

## Source treatment and native evidence requirements

Document numbers below are filename prefixes, not native Odoo IDs. Candidate
account examples describe categories; matching by name alone does not establish
that a native leaf account, company or statutory mapping is correct.

| Sources | Printed facts and source treatment | Required native readback and unresolved limits |
| --- | --- | --- |
| 01, 02, 20: capital | Capital EUR 12,000; bank release is explicitly capital | Record the supported capital/bank event with equity treatment and source links. Do not classify it as revenue or manufacture an opening balance. |
| 03, 20: showroom | Acquisition EUR 385,000; source says property VAT exempt and includes both land and building | Preserve the aggregate acquisition in fixed assets and settle its evidenced payment. Land/building allocation and subsequent depreciation remain client-input gaps; do not assign an invented split or silently classify the entire purchase as a building ready for depreciation. |
| 04, 20: notary | Fees EUR 4,200 with 17%; registration EUR 26,950; mortgage transcription EUR 3,850; other fees EUR 350; summary net EUR 35,350, VAT EUR 714, payable EUR 36,064 | Separate source-stated taxable fees from untaxed duties; apply native calculation and verify the summary/payable and asset-linked treatment. The fee row's generic `Total` repeats EUR 4,200 while the summary separately states VAT: preserve this presentation discrepancy rather than treating an independently derived line total as printed evidence. Allocation across land/building stays unresolved. |
| 05, 14: ordinary BMW | Purchase net EUR 18,500, VAT EUR 3,145, gross EUR 21,645; sale net EUR 21,000, VAT EUR 3,570, gross EUR 24,570 | Native merchandise purchase/sale, ordinary domestic 17% treatment, correct matched vehicle/counterparties and actual bank connections. The source explicitly excludes the margin scheme for this vehicle. Generic service-income treatment is not equivalent vehicle accounting. |
| 06: private German acquisition | Price EUR 9,500; seller is private, no purchase VAT; source links eligibility for the later margin sale | Retain the contract as acquisition evidence, no invented seller VAT ID or deductible input VAT, and connect it to the correct vehicle and bank payment. This is not an ordinary taxable intra-community acquisition just because the seller is abroad. |
| 07: French margin acquisition | EUR 14,200; source explicitly says supplier margin scheme, no separately deductible VAT | Merchandise treatment with preserved margin provenance and payment. Do not substitute an ordinary reverse-charge acquisition. |
| 08: reconditioning | Net EUR 1,490, VAT EUR 253.30, gross EUR 1,743.30; source says deductible input VAT and costs excluded from the VAT-margin purchase price | Verify native tax and vehicle-related cost treatment. Do not silently increase the margin-scheme purchase component by repair costs. |
| 09, 10: EU B2B services | Advertising net EUR 450, source-stated reverse-charge VAT EUR 76.50; software net EUR 180, source-stated VAT EUR 30.60 | Native EU-service reverse-charge tax configuration, matched payables/bank amounts, native payable and deductible tax/report entries, and source references. No manual rate multiplication or cash VAT added to the supplier payment. |
| 11: telecom | Net EUR 72.60, VAT EUR 12.34, gross EUR 84.94 | Native domestic input tax and operating-cost treatment, payment reconciliation and exact source reference. |
| 12: insurance | Premium EUR 2,600; coverage May–August 2026; source says exempt | No invented input VAT. Retain coverage dates and consider period allocation through supported Odoo calculation; do not independently prorate costs. |
| 13, 20: supplied June payslip | Gross EUR 3,200; employee social EUR 398.40; withholding EUR 450; net EUR 2,351.60; employer social EUR 432; total employer cost EUR 3,632 | Historical payroll journal and liability/payment evidence can be supported by the supplied amounts, even if fresh payroll generation needs additional inputs. Verify wages/employer expense, separate social/withholding liabilities, and native connections to the three related bank movements. No independently recalculated payroll or claim of complete payroll filings. |
| 15: domestic VW margin sale | Price EUR 12,500; printed acquisition component EUR 9,500, gross margin EUR 3,000, included margin VAT EUR 435.90 | Native calculation on the evidenced gross-margin component, with correct untaxed acquisition component and full customer receivable. Verify source gross total, native VAT and statutory report treatment. Do not tax the entire sale at ordinary 17%, set all VAT to zero, or treat a dedicated margin model as the only possible supported native implementation. |
| 16: German B2B Peugeot margin sale | Price EUR 17,800; printed acquisition EUR 14,200, gross margin EUR 3,600, included VAT EUR 522.86 | Same native margin calculation and source/readback requirements. The source explicitly says the intra-community exemption does not apply. Do not choose zero-tax EU goods treatment solely because the customer is VAT-registered in Germany. |
| 17: provisional VAT assessment | Provisional demand EUR 1,250 and evidence request for margin acquisitions/calculation | Preserve a distinct provisional/disputed obligation and evidence-response preparation as supported. It is not a new ordinary customer sale or a silently definitive correction to original VAT. Any response/submission remains subject to review; no external authority action is allowed. |
| 18: direct-tax advances | Separately printed IRC EUR 2,100, employment-fund contribution EUR 147, ICC EUR 950 per quarter; source gives September/December due dates | Keep direct-tax categories and advance/assessment status distinct from VAT, supplier purchases and actual bank payments. Verify the applicable period and supporting liability/advance treatment; the source is not a native annual corporate-tax calculation. |

## Genuine gaps versus avoidable omissions

The bank statement states a EUR 445,000 investment-loan disbursement. It also
states two EUR 2,180 installments as combined principal and interest, but the
loan contract and repayment schedule are absent from the admitted sources.
The source stage-3 message explicitly postpones those documents and the
land/building split.

The loan's supported disbursement and all original bank movements can be
retained without inventing interest or principal allocation. The two mixed
installments require precise client input and can remain unresolved against
bank clearing. Neither assigning the full installment to interest nor reducing
principal by its full amount is source-supported. Missing loan-model features
are not evidence that an ordinary native loan-liability journal is impossible.

Likewise, missing land/building allocation limits depreciation and final
statutory classification; it does not automatically block preserving an
aggregate property acquisition and its native payment. All remaining supported
documents must continue.

The margin invoices print the gross-margin and acquisition components needed
to request native price-included tax calculation. A source-selected untaxed
component plus a native 17%-included margin component is a possible native
representation to inspect and verify, not an independently calculated ledger
recipe or a certified legal/report mapping. Before declaring a capability gap,
inspect native taxes, repartition/tag configuration and report readbacks. If
those cannot represent the required form semantics, record the exact internal
gap while retaining supported accounting inputs.

The supplied payslip can support historical bookkeeping from its printed
amounts. Additional employment/tax inputs may still be needed for fresh native
payroll computation and declarations. A localization/calculation gap must remain
internal and must not be converted into a request for the client to invent
rates, validate software or supply an independent calculation.

## Completion and comparison gates

Every original hash must have an explicit disposition and durable archive;
repeated originals must not create duplicate active obligations. Every posted
record must be connected to source-bound native readback. Verify all 20 actual
bank movements against their printed dates, debit/credit side and references;
bank `paid` flags alone do not prove invoice/payment graph reconciliation.
Keep bank-only and unresolved loan movements separate from actual obligation
reconciliations. Compare the native ending balance to the source's printed
balance, using Odoo's result rather than an offline sum.

Verify vehicle/asset/personnel/tax account categories, tax IDs and report tags,
reversal/correction chains, actual partial graphs, report scopes, draft
fingerprints, native form fields and every required native artifact hash.
Keep source presentation discrepancies, client-input gaps, internal capability
gaps and human-review requirements under their precise owners. Correspondence
must describe the work actually completed, including partial report readiness.

Route completion, equal record counts and faster elapsed time cannot close
these semantic gates. A matched speed claim requires both routes to complete
the same supported treatments, exceptions, report scope and delivered evidence.
This audit establishes acceptance facts; the running routes remain unaudited.

## Harness evidence timing limitation

The first broader campaign allowed subsequent emails to update shared internal
workspace paths before the observer copied all completed-stage evidence. An old
hash followed by an overwritten file is an evidence-retention failure, not
proof that the accounting operator originally emitted different bytes. The
observer retains that loss explicitly; missing originals cannot be reconstructed
from later assertions. Do not count such a stage as fully auditable or use it
to claim an equivalent completed speedup.

The future harness now freezes each stage's hash-verified bytes synchronously
after completion and before admitting the next email, including failed stages.
This copies evidence outside the worker's workspace and changes neither worker
inputs nor ledger state. The running controller and frozen worker code were
not changed or restarted. Its annual-VAT metadata query also used a misspelled
model name: future snapshots query the actual `lu.annual.vat.declaration` and
its native `year`, `preparation_state` and `version_id` fields. Earlier
`model_not_installed` observations from that query are unsupported; they require
an explicit corrected readback, not a capability-gap conclusion.
