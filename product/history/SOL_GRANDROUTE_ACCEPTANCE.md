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
The sections below retain the completed reference-route findings. Candidate
completion and a matched semantic comparison remain outstanding.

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

## Completed reference route audit

The reference completed its three emails in 3,018.145 seconds (50m18s); stages
took 175.106, 918.439 and 1,924.600 seconds. Final merged per-thread maxima give
14,131,762 input tokens: 13,498,624 cached and 633,138 uncached; output was
66,486 tokens. This supersedes the earlier route usage snapshot: the retained
native observer contains higher final input/output maxima for the same thread.
Retained Codex events record 250 shell calls and two file-change calls. These
are observations of this route, not an eligible completed-work speed baseline.

The terminal native ledger contains **ten active posted source obligations**,
each with its correct source reference, native zero residual and an actual
bank-to-obligation partial reconciliation. Fourteen posted invoice/refund rows
include the two incorrectly classified EU-service originals and their two
posted reversals. The replacements retain source dates and use the native
intra-EU service reverse-charge tax; the corrected native VAT entries match
the source-stated EUR 76.50 and EUR 30.60. There are no duplicate active source
references. Advertising preserves the 30 April invoice date separately from
the 1 May accounting date.

The twenty original bank movements remain present. Fourteen native reconciled
flags comprise the ten invoice connections, capital classification and three
supplied-payroll payment classifications. Thirteen actual partials comprise
the ten invoice connections, the historical net-wage connection and two
original/reversal connections. Social contributions and withholding use their
native liability classifications; they are not extra invoice reconciliations.
The native bank statement closing EUR 32,410.76 agrees with the printed closing
balance, without an independent sum. Six movements remain unresolved: property,
notary, loan drawdown, two mixed loan installments and the Peugeot receipt.

The VW margin sale uses the printed acquisition and gross-margin components;
native included VAT is EUR 435.90 and its full customer receivable is settled.
The Peugeot source prints EUR 522.86, while native VAT on its printed components
is EUR 523.08. Its invoice remains a draft, with both values retained and a
precise source-correction question. This is a source/native discrepancy, not
proof that margin calculation is unsupported. The supported vehicle cost
release is posted separately; the operator explicitly acknowledges that its
financial and VAT totals remain partial while the revenue invoice is draft.

The supplied June payslip supports a historical payroll journal, including
separate wage, social-contribution and withholding liabilities. Fresh native
payroll preparation is failed/needs input: no native payslip or review package
exists. The retained issue identifies absent schedule, indexation,
classification/residence, tax-card, June-event and employer-affiliation facts.
The spaced source social identifier is preserved as an internal format issue,
not requested again from the client. The audit explicitly requires linking or
reversing the historical journal before a later statutory calculation to
prevent duplicate expense. No external salary payment was initiated.

Source-bound provisional VAT and September direct-tax advances are posted;
the December advance remains a future draft. Their accounting does not claim
a final tax assessment, annual corporate-tax calculation, authority response
or actual payment.

### Supported-work and report limits

The route does **not** close the supported-work gate. The evidenced loan
drawdown remains on suspense despite its clear loan nature. The aggregate
property acquisition/payment is held pending the land/building split; its
draft is assigned entirely to a building account. The split limits final
allocation and depreciation, but it does not by itself demonstrate that all
aggregate acquisition/payment work is unsupported. The notary statement has
an additional real clarification over the separate mortgage duty. These
distinct cases must not be collapsed into one blanket asset capability gap.

Several newly created invoices inherited Odoo's current-date due date,
2 October, despite retained source payment terms. Examples are the private
acquisition payable on signature and the VW margin sale payable on delivery
in June. Native totals, paid flags and retained source prose do not cure this
field mismatch. These are outstanding source-treatment corrections, not client
questions.

There are five native accounting/report drafts: Q1, Q2 and Q3 periodic VAT,
2026 annual VAT and first-year annual accounts from incorporation to 31 December.
The final result marks Q1 nonapplicable consistently with the VAT notice's
first expected Q2 filing. All report version pointers are false and **no filing,
statement or validation-export artifacts were generated**. The result correctly
reports blocked readiness; it must not be credited with complete report delivery.
Draft calculations and annual source-selected native aggregates are retained.
Full-year staff and presentation inputs remain unconfirmed; default values
must not become source-backed confirmations.

A separate, fresh read-only observation verified that
`lu.annual.vat.declaration` is installed and has one 2026 ledger-source draft.
It supplements the original snapshot, whose misspelled model lookup cannot
establish absence. Annual VAT generation is blocked by internal allocator and
tenant-credential configuration. Periodic exports lack the company's actual
national matricule; internal agent configuration remains separately owned.
The first-year annual-accounts generator requests comparative dates for the
nonstandard initial year. The operator supplies no invented prior-year period.
Missing client identity/records and internal generation limits stay distinct.

### Retained evidence and comparison status

All twenty unique original/archive hash pairs verify. All three source-body
and raw-message hashes verify. Each result's hash-bound evidence remains
available in its stage's frozen directory, including the first-stage audit
whose shared workspace path was later overwritten. That historical evidence
is preserved in this route; the broader harness timing limitation is not
evidence of loss here. The final audit retains eighteen current documents,
the earlier two-page bank review and the earlier VAT-registration evidence.
Its differently shaped `primary_facts` records contain actual dispositions;
the generic validator's missing top-level disposition labels do not alone
prove a source-review failure.

Three failed native calls have later corrected readback, one malformed CLI
request made zero ledger calls, and one annual-VAT preparation call remains
explicitly unresolved under its internal configuration blocker. Original
receipts, their review hashes and the corrected native observation are retained;
the failed preparation is not converted into a success by counting a draft.
The final correspondence describes partial completion and the real source
questions, without requesting internal credentials or independent client
calculations.

Private evidence and judgments are retained in
`runtime/grandroute-source-audit/reference-terminal-review.json` and
`reference-terminal-supplement.json`. Original campaign snapshots and results
remain unchanged. Source treatments, supported-work completion, final report
content and matched equivalence remain unresolved. The completed comparison
below supersedes the earlier running status; no speedup or quality equivalence
is claimed.

## Completed candidate comparison

Both routes consumed identical source inputs and matched initial configuration.
Candidate completed in 2,970.367 seconds (49m30s): stages 195.311, 807.721 and
1,967.335 seconds. Its final stage is slower than reference's 1,924.600 seconds.

| Final measurement | Reference | Candidate |
| --- | ---: | ---: |
| Elapsed seconds, three emails | 3,018.145 | 2,970.367 |
| Sol input tokens, including cache | 14,131,762 | 12,264,754 |
| Cached input | 13,498,624 | 11,538,048 |
| Uncached input | 633,138 | 726,706 |
| Output | 66,486 | 55,901 |
| Shell / file-change items | 250 / 2 | 188 / 52 |
| All tool items | 255 | 242 |
| Native Odoo RPC dispatches | 190 | 274 |
| Native model tool calls | Unknown; observed lower bound 94 | 100 |

These merge CLI/native per-field maxima by each of the same three thread IDs,
then sum distinct threads. Cumulative snapshots are not summed. Earlier route
usage/trace files were below final maxima. Shell items, model calls and native
RPCs measure different work. Uncached input and dispatches increased despite
fewer shell items. This is **not an eligible completed-work speed comparison**.

All eleven candidate invoices are posted and paid. Ten have printed references;
the private acquisition correctly leaves its unprinted contract reference blank,
with a verified source receipt linking its native record to the contract. There
are eleven actual invoice/bank connections and fifteen native partials: eleven
invoice edges plus four historical wage/social/withholding edges. Fifteen bank
reconciled flags include invoices, capital and three payroll movements. Twenty
original bank rows remain; five are unresolved: loan drawdown, property, notary
and two mixed installments. Odoo's bank-account aggregate EUR 32,410.76 matches
the source closing balance, without an offline total. Candidate corrected private
purchase and VW-sale due dates to printed signature/delivery dates.

Extra postings and matches do not establish correct completion:

- Belgian advertising and German software still use native extra-community
  tax `17% EC S`, with tags `751`/`752`, despite EU-service source facts. Native
  amounts EUR 76.50 and EUR 30.60 agree; jurisdiction/report classification
  does not. Reference corrected the same initial error to intra-EU service tax.
- Candidate posted/reconciled Peugeot at native EUR 523.08, retaining printed
  EUR 522.86 as professional review but asking no source-correction question.
  Reference keeps a draft and asks for clarification. Candidate does not alter
  prices to manufacture agreement, but source-discrepancy preservation and
  posting readiness remain unresolved semantic gates; another match does not
  certify equivalent correctness.
- Fresh read-only observation confirms the actual annual-VAT model is installed
  with **zero candidate records**. The source requires an annual recap; the final
  result also omits its readiness case. The original misspelled lookup cannot
  establish an unsupported capability.
- Annual accounts use 1 January–31 December, versus reference's incorporation
  date of 2 March–31 December. Initial-year source scope and native boundaries
  require explicit reconciliation before treating these periods as equivalent.
- Authority letters/printed amounts are preserved in native projections, but
  candidate omits reference's provisional VAT and September/December advance
  journals. These different dispositions require treatment review. Missing
  final assessment or payment proof does not alone demonstrate that all
  supported obligation/draft work is unavailable.

Both routes leave loan drawdown and aggregate property/payment work on suspense.
Real allocation gaps must remain separate from supported aggregate records.
Native statutory payroll fails/needs input on both, without payslip/package;
candidate historical liability graphs and future journal-linkage requirement
are retained. Candidate has three periodic VAT drafts and one annual-accounts
draft, no native versions or generated artifacts. Final preparation states are
blocked/preparing and no external action is claimed.

All twenty original/archive hash pairs, three body/raw pairs, source-receipt
references and immutable per-stage result evidence verify; no frozen bytes are
lost. Private supplementary native observations preserve original snapshots.

### General efficiency findings from frozen logs

Candidate's final email uses one continuous pass; extra broad passes do not
explain its 32m47s. Thirty-six commands classified as workbench operations return
317,963 bytes, versus reference's 69,795 bytes across nineteen commands. Command
categories are heuristic; bytes are exact. Large outputs include prepared
projection 62,733 bytes, grouped manifest/job/help 65,293, and a late reload of
all prepared source text 77,646. Corrections need exact source-term/field
selection with retained hashes instead of reopening entire inventories.

The operator issues nine separate bank-match shell commands, repeatedly prints
accumulated receipts, rereads the full schema and emits 118 result record rows
despite durable receipt detail. Batch already-decided source-bound matches;
retain full readback privately and return bounded IDs/status/deltas. Derive
mechanical result metadata from selected receipts while Sol keeps all judgments.

Eleven distinct atomic attempts are blocked/rolled back: field/identifier,
enum, cardinality and amount-verification errors, including the real Peugeot
discrepancy. The call trail separately contains five local zero-RPC failures,
one corrected native read and one failed native tax calculation assessed not
applicable. No generic receipt is pending. Successful RPC transport is not a
successful blocked operation; preserve both trails and do not replay a batch.

Next improvements should prevalidate structure, exact field/enum selections and
singleton cardinality. Monetary equality/precision must use Odoo's native
currency comparison boundary without suppressing real source disagreement.
Return exact failed operations and verified unaffected deltas so a targeted
repair retains original facts/classifications. Ranked taxes need native meaning
and report tags: equal rates do not distinguish EU from extra-community.
Settlement must retain every affected source-required scope and native fiscal
boundary/fingerprint, including annual VAT, without broad repeated navigation.

Private evidence is in `runtime/grandroute-source-audit/`: candidate terminal
review/supplement, native tax-tag and bank readbacks, and
`final-matched-token-maxima-review.json`. Source correctness, supported work,
required scopes and artifact delivery remain unresolved. This campaign does
not demonstrate a safely completed 3× workload improvement.
