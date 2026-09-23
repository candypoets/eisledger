# Seven-scenario reinforcement — in progress

Goal: all seven frozen eight-email scenarios through production event handlers,
with native isolated Odoo, dependency replay, current vault projections and
verified downloadable documents/correspondence. Stop progression on defects,
fix, and restart all seven. No real delivery or production ledger writes.

## Integration and provisioning

- Checkpoint `53be121` preserves prior report/workforce implementation.
- Merge `c372002` integrates FX branch `5bd244d` (implementation `aa592fb`).
  Catalog conflict resolved by retaining both workforce and currency-rate kinds.
- Dedicated environment `/srv/eisledger-event-tests/reinforcement-20260922`,
  localhost port 18092, pinned addon/image fingerprint in environment.json.
- One NEW synthetic unused database is prepared as a template. Existing ready,
  acquired or client databases cannot be promoted. Native Odoo duplication
  regenerates UUID, copies the filestore; tenant bindings, agent credentials and
  admin credentials are replaced before a clone becomes ready. Failed clones
  remain quarantined. The template never receives fixture evidence.
- Cold template install: 45.44s; fresh clones: 3.37–3.57s each. Initial image,
  server, template and seven ready tenants: 79.23s. Warm reruns reuse the template.
- Native checks: seven distinct ledger UUIDs, correct tenant/database bindings,
  template agent credentials rejected in all seven clones. Evidence:
  `clone-isolation-verification.json`.
- Per-email health verification now checks its own tenant instead of scanning
  every historical scenario database.

## Campaign evidence

Each campaign is under `campaigns/batch-NN`; accounts/results are under
`runs/batch-NN-SCENARIO`. Earlier failures remain retained, never relabelled passes.

Batch 01: stopped after onboarding. Company supporting sources failed because
transaction role/archive folder confidence was incorrectly required. A lender
identity declaration generated action blockers from uncertainty between fact,
header and reference roles. Final replies existed privately but were absent from
vault downloads. Originals were available.

Batch 02: those fixes verified. All current replies/originals available in vault.
Stopped after onboarding because a NONE staff selection with confidence 0.87/0.88
became an internal failure, and payroll ignored separate company-profile evidence.

Batch 03: six onboarding accounts without failed handlers; payroll established
employees but attempted period configuration from contracts alone. Fixed by
parking until period inputs exist. Clarified source-backed comparative-year scope.

Batch 04: lender tenant-relationship uncertainty. Added a focused scope decision,
without lowering thresholds. A focused production extractor probe also exposed
split formatted numbers (50,000.00 and 1.750,00). Whole source spans and strict
lexical transport normalization now preserve those values and their byte evidence.

Batch 05: concurrent controller doctors collided on doctor.tmp before one job
started. Durable JSON publication now uses exclusive unique temporary files and
atomic replacement, with a seven-thread regression. Added opening-balance routing
because confirmations had previously only been archived.

Batch 06: all seven passed onboarding and advanced to email two. All fourteen
email jobs produced reply drafts. Every stage passed production vault HTTP
content reads, original-file coverage, current correspondence coverage, native
posted-line projection counts, and prior-envelope immutability checks. Session
authentication is simulated; documents and production HTTP download handlers are
real. No mail is sent.

Stopped at email two. Four accounts exhausted the fixed 300-call lab budget;
other exposed failures included CSV intake rejection, ordinary bookkeeping
misrouted as corrections, supporting-contract classification uncertainty,
opening-balance selection ambiguity, multiple simultaneous partial payments,
and monthly payroll employee decomposition. No third email was released.

Post-batch fixes (offline-verified, not yet live revalidated):
- Strict bounded UTF-8 CSV/text intake, with originals unchanged and no OCR.
- Focused uncertain mail correction intent; clearer supporting-contract labels.
- Inclusive floating-point boundary for the existing 0.01 probability-sum
  tolerance. Rounded provider responses at 0.99/1.01 no longer fail spuriously.
- Lab budget scales with attachments, capped at 3,000 calls / 10 reserved dollars;
  estimates are not billed spend. Production job limits are unchanged.
- Distinct instalments already present can be applied one at a time, using native
  Odoo residuals. Ambiguous relationships make no mutation.
- Opening extraction separates source facts from native account selection;
  candidate labels no longer confuse nearby context with the selected literal.
  Source occurrences remain recorded. This prompt change still needs live proof.
- Invoice read-back compares supported numeric representations without rounding.
- A complete paginated native snapshot and stage-scoped private record comparison
  now accompany campaign results; missing/duplicate/mismatching records stop the
  campaign. Private expectations stay in the coordinator, never model context.

A read-only comparison of batch-06 email-two databases gave:

| Scenario | Matched invoice/bank records | Missing | Mismatch |
| --- | ---: | ---: | ---: |
| consulting | 25 | 0 | 0 |
| retail | 0 | 57 | 0 |
| construction | 0 | 30 | 6 |
| payroll | 20 | 5 | 5 |
| takeover | 23 | 1 | 0 |
| international | 0 | 43 | 0 |
| lending | 24 | 2 | 0 |

These are record comparisons, not full accounting passes. Opening journals,
payroll correctness, bank allocation, cutoff and other semantic assertions are
explicitly outside that comparison. The authoring OPEN bank row is excluded;
it must not be fabricated as an imported transaction.

After batch six, a focused live decision returned HTTP 402 using the same lab
TypeSafe key. Live revalidation is currently blocked by that provider response;
no replacement provider, new account or purchased credits were used.

## Validation so far

- FX merged baseline: 171 JS tests passed.
- First round fixes: 174 JS tests passed.
- Second round fixes: 175 JS tests passed; additional separate-company payroll
  regression tracked in `/tmp/payroll-profile-regression.log`.
- Relevant Python controller/FX/workflow/report/vault suite: 244 passed (quiet
  output; 72+72+72+28 dots), with a Starlette/httpx deprecation warning.
- Vault publication and real HTTP download paths passed against retained batch-02
  retail results; production gateway reads the actual workspace files.

- Round-seven focused extraction: 10 Python tests passed.
- Round-seven controller/FX/workflow/vault/extraction Python selection: 64 passed.
- Stage evaluator / existing record and bank-identity comparisons: 10 passed.
- Round-seven expanded JS suite: **237 passed, 0 failed**, recorded at
  `/tmp/reinforcement-round7-all-js.log`. Its first broad run found one legacy
  test expecting comma decimals to be rejected; that expectation was updated
  alongside a retained ambiguous-three-digit rejection test.
- Historical tests with mocked Jev/Odoo prove handler mechanics, not live model
  interpretation or native payroll calculation for these seven scenarios.

## Completion is not yet established

No campaign has passed all eight emails. A reply or zero failed events alone does
not prove all required accounting is complete. The evaluator-only fixture checks
include opening balances, partial settlements, cutoff, depreciation, payroll,
loans, FX and duplicate recovery; these require native-state assertions beyond
simple event completion. Existing generic golden record comparison explicitly
leaves semantic assertions unscored. Do not claim those as passes.


## Follow-up after provider failure

The next goal turn rechecked the same lab key: HTTP 402 persisted. No campaign
was restarted against an unavailable decision provider.

Read-only payroll source/native audit confirmed additional outstanding work:
- Monthly registers name EMP-A / EMP-B; contracts provide the corresponding
  names/matricules. The current adapter treats a register as a single employee
  identity document instead of decomposing it and linking retained contracts.
- Registers state a month, normal schedule and effective-dated exceptions; they
  do not provide explicit full period dates or paid/theoretical hour totals.
- Multiple tax cards still require employee/effective-period scoping.
- These are adapter/source-mapping gaps, not evidence that native payroll ran.

One bounded ownership fix was completed: absent theoretical hours can remain
unset when the installed field explicitly delegates derivation to the company's
full-time calendar. Explicit hours remain source-owned, and missing paid hours
still block. No hours are computed in JavaScript. The dedicated isolated Odoo
instance confirms this field contract; read-only evidence is
`runs/batch-06-payroll/native-hours-contract.json`. Focused payroll suite: 8 passed. Expanded JS suite: 238 passed, 0 failed
(`/tmp/reinforcement-round8-all-js.log`).

The mandatory next integration step remains another complete seven-account
campaign. Live interpretation, opening-balance posting and the new simultaneous
instalment route have not yet been revalidated after the fixes.

## Resumed after Jev credit top-up: batches 07–08

Jev credit is available again. Batch 07 passed onboarding for all seven accounts,
then stopped after email two. All fourteen jobs produced replies and passed
vault original/current-correspondence download checks. It is not a clean campaign.
The larger trusted lab budget exposed defects previously hidden by the 300-call
limit rather than proving completion.

Email-two Jev dispatches / byte-identical repeated initial packets:

| Scenario | Dispatches | Repeated initial packets |
| --- | ---: | ---: |
| consulting | 272 | 49 |
| retail | 1040 | 393 |
| construction | 520 | 145 |
| payroll | 407 | 139 |
| takeover | 257 | 48 |
| international | 719 | 260 |
| lending | 271 | 51 |

Profiles are persisted per stage as `jev-request-profile.json`, including nodes,
handler attribution where available, retries, bytes and reserved estimates (not
billed spend). Invoice/POS context selection dominates the repeated packets.
Caching is not yet implemented; packet equality alone does not justify reuse
across tenants or changed evidence/native context.

Fixes exposed by these runs:

- Plain-text extraction now declares zero visual pages. The Python-to-JavaScript
  manifest handoff previously rejected CSV despite successful text extraction.
- New document classification uses `supporting` for operating records/contracts;
  the overlapping `operating_records` choice remains readable historically.
  Focused completeness resolution distinguishes supporting registers/contracts
  from incomplete invoice bundles. Live probes: 13/13 general cases and 8/8
  actual agreement/cross-border evidence cases. These use frozen extracted text
  and stub original verification, not the email engine or Odoo.
- Opening amounts group identical literal values without choosing a misleading
  debit/credit occurrence. Original occurrences remain in the outcome evidence.
- Report input selection scans all evidence in bounded UTF-8 windows. Retail's
  original approximately 95 KB packet failed before evaluation with provider
  `max_tokens_exceeded`; the production selector now processed all 43 sources in
  14 calls (seven annual, seven filing) without that error. Missing inputs remain
  explicit; this does not certify that the resulting reports are filing-ready.
- POS card selection uses the explicit remittance identifier, not shared words
  across statements. Live production selector: 9/9 formerly failing receipts
  selected their correct monthly statement.
- Imported POS allocation updates the posted suspense item in place instead of
  trying to delete it. In the dedicated batch-07 retail database, three real cash
  settlements completed and rerunning their recording step recovered the same
  movement IDs. These diagnostic native writes are retained separately under
  `probes/cash-recovery-round9`; batch-07 results remain historical failures.
- Cashbook import and POS settlement now share a source-identified cash journal;
  the previous importer incorrectly used a bank journal for the cashbook.

Batch 08 stopped after onboarding: all seven produced replies and downloadable
originals, but international VAT scope selection confused overall annual coverage
with individual monthly returns. Payroll's filing selector treated a counterparty
VAT number as a competing tenant identifier across batches. Revised questions
separate coverage from filing frequency and company identity from other persons.
A focused ownership decision resolves cross-batch candidates while preserving
actual conflicting company facts. Three live repetitions of both repaired report
selectors passed: twelve monthly scopes; correct tenant VAT/RCS values with
missing eCDF transport settings still explicit.

The coordinator-only evaluator now accepts the frozen POS flag's native
`out_receipt` representation, still rejects duplicate sales and wrong-direction
receipts, and binds bank/cash account identities from actually released extracted
statement headers. Cash journal type is checked, so an incorrectly created bank
journal cannot pass merely because its name matches.

Latest completed verification before the next batch: 303 JavaScript tests
(`/tmp/reinforcement-round10-all-js.log`), 12 targeted Python extraction/profiling
tests, and five evaluator tests. The final two report/identity prompt changes
also have focused live checks; the next full campaign is still required.

Remaining substantial work: payroll register-to-employee decomposition and source
normalization, complete semantic assertions (including payroll calculations),
all later emails, report availability beyond the scoped probes, and safe measured
Jev/context reuse. No seven-by-eight clean result is claimed.

## Batch 09 and focused round 11 recovery

All seven onboarding emails passed. At email two, construction and lending passed
handler/native record checks; the campaign stopped on the other accounts. The
remaining failures were headerless bank-export ownership (consulting/takeover),
monthly payroll registers treated as employee identity documents, international
opening/account selection, and retail card allocation. Cash settlement passed.

Round 11 changes and evidence:

- Card allocation writes the complete posted journal move in one native RPC,
  preserving Odoo balance validation. Nine actual card settlements completed in
  the isolated batch-09 retail database and repeated recording recovered the same
  IDs (`probes/card-recovery-round11`). A committed-write/lost-response regression
  verifies exact native allocation before recovery; no blind mutation retry.
- Headerless exports now map once, park for source-identified statement evidence,
  then verify every row and native account before emitting corroboration. No bank
  import or reconciliation is repeated. Actual handlers plus live Jev/native
  read-only RPC corroborated all three exports in each of consulting and takeover
  (`probes/bank-context-round11/*/verified-results.json`). Those probes seed the
  historical failed exports; the next campaign must verify intake routing too.
- Payroll registers route into independently scheduled employee-period events.
  Retained contract aliases and explicit calendar months scope the work; unknown
  employees remain pending while known employee children persist. The routing
  regression caught that parked parents discard ordinary staged children; those
  explicitly independent children now use durable enqueue. Cross-run replay,
  child deduplication and immutable original provenance are tested. This does not
  claim that missing payroll source/configuration inputs have been resolved.
- Invoice selection can leave an unsuitable chart leaf without repeating tax
  selection or forcing an arbitrary account. All three failed international
  treatment handlers finalized with live Jev and read-only native Odoo
  (`probes/invoice-round11/international`, 49 calls).
- Opening questions distinguish source assertions from certification and internal
  account matching from external IBAN authentication. The international opening
  handler finalized in two live calls with native readback
  (`probes/opening-round11/international`). Diagnostic ledger changes remain in
  isolated historical databases; the next campaign starts from fresh clones.

New kind paths: `bank_statement.context_requested -> context_mapped ->
corroborated`; `payroll_inputs.received -> payroll.employee_period_requested ->`
existing configuration/input/period/preparation stages, with terminal
`payroll.register_routed` and `payroll.employee_evidence_recorded` distinguishing
routing/identity evidence from actual payroll completion. Subscriptions are fixed
at event creation; parking never changes them.

The pre-routing-regression full JS suite passed 311 tests. The added routing
regression passes separately; the complete suite is rerun before batch 10.
Provisioning seven fresh clones took 3.31–3.90 seconds each. No client email was
sent. Final optimization of Jev calls and complete seven-by-eight validation
remain outstanding.

## Batch 10, request reuse, and a proven fixture defect

Batch 10 finished in 691.6 seconds. All seven onboarding emails passed. All
fourteen emails produced replies and downloadable originals. At email two,
consulting, construction, takeover, international and lending passed the current
handler/native record checks. Retail had one anonymous-customer selection failure;
payroll had five employee-period failures caused by both employees' tax cards being
included together. Payroll calculations remain outside the evaluator's scored
coverage, so those record checks are not a complete payroll pass.

Email-two provider dispatches / identical initial repeats before reuse:
consulting 306/55; retail 1221/420; construction 552/160; payroll 518/224;
takeover 302/57; international 843/331; lending 269/50. Only four provider retries
occurred across these emails. Repeated source-context decisions dominate.

The next checkpoint adds a bounded, per-job cache for exact packets at only
`retrieve_invoice_context` and `pos_context_roles`. Different sources, company
context, nodes or jobs cannot reuse an entry. Failures are evicted; returned
answers are detached; independent requests remain concurrent. Reuse writes an
auditable packet-hash reference and makes no additional budget reservation.
Every handler still persists its own decision request/answer. Measured campaign
savings are pending the next rerun; no billed-cost saving is asserted.

Other corrections: tax-card questions explicitly identify their source and target
employee (six focused live checks selected correctly); employee-period cases have
separate mutation recovery bookkeeping; an empty scoped partner query can use the
already extracted exact designation without asking Jev to choose from no records.
No buyer legal/VAT identity is inferred from an anonymous retail designation.
The read-only payroll probe still reports missing native-required source inputs
and unsupported normalization; those were not invented to make the fixture pass.

Vault assertions now compare all projected ledger values with current native
posted rows, including multiplicity, and verify every published generated artifact
by path and hash. Focused publication/download checks passed for all seven batch-10
accounts (`probes/vault-round12`), including 40 distinct generated artifacts and
current reply drafts. These use production projection/download routes with a
simulated authenticated session, native Odoo and real persisted files.

Retail also had three missing bank-row assertions unrelated to its handler error.
The supplied monthly PDFs omitted `Settlement STOCK-MM-6`; frozen authoring data
contains dates such as `2025-01-8`. The original pack and failed-run evidence remain
unchanged. A separate pack now lives at
`/srv/eisledger-test-library/accounting/full-year-20260922-statement-repair`.
The reusable coordinator-only repair script normalizes complete calendar dates,
imports the original transaction values into a fresh controller-owned Odoo
account, and renders 15 statements using Odoo's `balance_end` and `running_balance`.
All 109 native transaction rows were verified in extracted PDF text; all 56 stage
manifests verify. The repair provenance is `retail-statement-repair.json`.
The first repair attempt stopped at an empty statement without a native journal;
its partial pack/database are retained separately. The successful repair handles
empty periods without inventing transactions. No hidden expectations enter the
tenant runtime; the explicitly selected test pack releases only the current
email's documents. The original fixture defect is not counted as a handler pass.

Verification before the next campaign: 318 JS tests, five targeted Python tests,
seven strengthened native vault checks, and the repaired-PDF/source-manifest checks.
Remaining audit finding: optional archive dates are often omitted from classification
packets to fit the budget, while `document.period_required` only waits for a later
classification. That backlog needs an actual resolution path. All later emails,
complete semantic/payroll assertions, and the final handler/kind audit remain open.

## Batch 11 and verified opening-bank context

Batch 11 used the explicitly repaired pack and finished in 744.2 seconds. All 14
emails produced replies and passed strengthened vault checks. Six accounts passed
email-two handler/record checks; retail matched all 57 expected records with no
missing/duplicate/mismatched records. Payroll's six employee-period events now
park on remaining inputs rather than failing on mixed employee cards. Its opening
handler was the sole failure: bank selection confidence was 0.61 even though the
correct January statement was supplied after February/March in input order.

Email-two dispatches / audited context reuse hits:
consulting 251/42; retail 832/394; construction 394/140; payroll 422/92;
takeover 248/42; international 556/267; lending 244/46.
Total provider dispatches fell from 4,011 to 2,947 (26.5% observed reduction), with
1,023 decisions reused. This comparison includes the other handler/fixture fixes;
it is not a controlled cache-only benchmark or a billed-cost measurement. Overall
elapsed time did not improve in this batch. Remaining identical initial repeats
are concentrated in payroll extraction and vault input selection.

A bank-only prompt initially passed three live checks at 0.93–0.94, but the actual
native handler probe still abstained at 0.89. That failed diagnostic is preserved
at `probes/opening-round13-native`; it is not counted as a pass. The final change
adds the immutable completed-statement event IDs, verified account bindings,
source-backed opening literals and native opening balances to the focused decision.
It validates source hashes/byte spans and calendar dates before consuming them.
If evidence is not verified yet, uncertainty parks on the already-declared bank
completion subscription. Confidence remains at least 0.90, and all native create,
post, exact readback and crash-recovery checks remain in place. Outcome provenance
now includes the actual completed-statement evidence used.

Three focused live checks with those verified facts returned 0.99. The production
opening handler then finalized against the isolated batch-11 payroll ledger in
three Jev calls (`probes/opening-round13-native-b`). This is a diagnostic mutation
after the campaign, not a retroactive campaign pass. Regression tests cover waiting
for verification, later wake-up, unchanged subscriptions/tags, unresolved focused
choices causing zero writes, and existing mutation recovery. Full JS suite: 321
passing (`/tmp/reinforcement-round13-all-js.log`). The next campaign must verify
this change from fresh accounts and progress beyond email two.

### Batch 12, third-email findings and round 14 work

All seven accounts passed the first two email stages on fresh clones of the repaired fixture pack. The campaign stopped after the third email, not a clean seven-scenario pass. Retail and international exhausted the 1,024 accounting dispatch budget (963 and 945 parked dispositions respectively), correctly withholding vault/final correspondence. The vault verifier then dereferenced a null reply and obscured that incomplete-run diagnosis; null reply handling is fixed.

Runtime selection previously ordered all work by original creation time, allowing old broad subscribers to repeatedly jump ahead of fresh evidence. New evidence now gets priority; replay work uses ready-transition time. Dependencies, envelopes and notification watermarks are unchanged. A production runtime regression with 40 facts and 20 already-parked subscribers verifies exactly 20 replay attempts and completion within a 100-dispatch bound. Runtime suite: 34 passed; full JS suite at this point: 324 passed (including the two still-unwired bank-review helper tests).

Third-email invoice extraction also produced provider HTTP 400 errors with approximately 80 KB packets, including 43 KB of supporting documents for facts required to be printed on the primary invoice. `invoice_source_inputs` now receives primary evidence only; interpretation stages retain supporting evidence. Five decision-packet tests passed. A live replay of construction request 135 through the production packet builder succeeded in one Jev call (`probes/invoice-packet-round14`), with no Odoo mutations. This verifies packet acceptance, not the entire downstream invoice.

Still open: customer batch payments explicitly naming S-04 and M-04 exceed the single-invoice reconciliation path; payroll hit the lab's own request budget; administrative-letter interpretation/classification failures; full third-email and subsequent scenario validation. Batch 12 is retained unchanged as campaign evidence. No production accounting or mail delivery occurred.

Round 14 additionally adds invoice-driven combined-payment selection with fixed `invoice.posted`/`credit_note.posted` subscriptions on newly created matching events. Exact reference anchors, unique native invoice identities, posted open items, currency/direction and explicit batch interpretation are required. The Odoo adapter accepts the selected items together; Odoo computes allocation. Lost-response recovery requires native links to every selected item. Five selection tests, two actual recovery-service tests, 17 existing accounting/recovery tests and six flow tests passed. A fresh native probe on the new addon fingerprint (`98387d7f6fcf7446e479…`, isolated root `reinforcement-20260922-batch-payments`, port 18093) reconciled two synthetic invoices with one statement row, verified both native residuals zero, and verified idempotent repeat. The old environment is unchanged.

Payroll third-email profiling counted 1,080 dispatches and 718 identical initial repeats. The per-job exact-packet reuse whitelist now includes pure payroll source-input selection groups and their bounded question partitions, gated by the source-selection task type. Changed evidence, native matching and accounting decisions remain uncached. Four reuse tests passed. This is not yet a measured fresh-campaign reduction.

Private customer notes can lack a formal addressee despite naming the tenant in their heading. Uncertain correspondence relationship now receives one focused interpretation that separates company relationship from sender authentication. Eight actual correspondence handler tests passed. No lowering of the relationship confidence threshold.

### Batch 13 semantic stop; round 15 request and review corrections

All fourteen onboarding/Q1 jobs completed with replies, no failed handlers, no record mismatches and verified current vault downloads. This was **not accepted as a clean campaign**: construction and takeover silently omitted VAT preparation despite the explicit onboarding request. Routing returned an unresolved VAT intent; planning treated that as absence. The controller was paused before next-stage admission, both remaining email subprocesses drained, then the controller was terminated. No handler was interrupted. Supplementary retained checks are `reinforcement-20260922-batch-payments/campaigns/batch-13/semantic-stop-review.json`; the ordinary summary is absent because of this controlled stop.

Q1 provider dispatches / audited reuse hits: consulting 251/42, retail 807/391, construction 358/144, payroll 328/191, takeover 224/42, international 538/268, lending 239/44. Payroll exact repeats fell to 36 in this run; no controlled causal or billed-spend claim is made. Lower report counts in construction/takeover are a defect, not a performance improvement.

Request recognition now distinguishes conditional applicability from an explicit request to prepare for review. Unresolved report intent is visible through the accounting gate. A focused live production-helper check recognized the actual construction request; an actual mail-to-vault test verifies it reaches `vault.scope_requested`. The seven-scenario harness now asserts that both explicitly requested VAT and year-end scope kinds were created. `OUT/STOP` drains active emails and prevents the next stage, avoiding signal-based stopping in future campaigns.

The lender's actual June note previously failed document completeness because an interest schedule was promised later. The classifier now distinguishes an incomplete file from a complete letter reporting missing business evidence. A live run of the production classifier returned correspondence/single/tenant with no review reason, preserving source hashes and using two calls. Both live checks are retained in `probes/round15-intent-classification` in the original environment.

Consolidated unmatched-bank review now checks retained supporting sources and exact-reference invoice sources before asking the client for documents. It records nature, source references and internal-versus-client responsibility without reconciling, selecting accounting treatment or claiming ledger completion. Explicit fees and supplied support remain internal accounting follow-up. Uncertain absence remains internal review. Current-run-only finding selection remains intact; failed refresh cannot reuse a stale client request. Production vault/final-snapshot tests cover fee handling and stale finding behavior.

Validation after integration: 339 JS tests passed; six targeted Python tests passed. Native batch allocation proof from round 14 remains valid (no subsequent addon change). The catalog audit contains 104 kinds, 68 dispatched handlers, 64 observed creation edges and 190 observed subscription edges through batch 12 email three (`probes/handler-audit-round14.json`). This is an observed graph, not a claim of complete semantic coverage. Full seven-by-eight completion, payroll completeness, non-invoice economic allocation paths and the document-period backlog remain open.

### Batch 14 and round 16 intent refinement

All seven onboarding stages passed the new requested-report assertion. Construction and takeover now published four VAT review artifacts at onboarding and five generated artifacts by Q1, alongside their downloadable correspondence. The batch drained via `STOP` after Q1 because the new report-intent gate over-rejected ordinary bookkeeping follow-ups: all seven had `email.accounting_requested / report_request_intent_unresolved`, despite no record mismatches or other failed handlers. All fourteen replies and vault checks completed; this remains a failed campaign (731.5 seconds).

The focused intent prompt was too generic: “preparation” could be read as preparing the books, and attachment names added irrelevant context. It now names each requested deliverable, reads only email text/subject, and explicitly distinguishes recording evidence from producing statements. Annual accounts and financial reports already share the same supported vault kind; an uncertain overlapping label no longer blocks a definite request for that kind. Genuinely unresolved new report intent remains visible. Confidence thresholds are unchanged.

Four live checks against the actual onboarding and Q1 email texts returned VAT/year-end preparation for onboarding and no report request for the ordinary Q1 update. The separate financial-report label remained uncertain on the annual-accounts request; the tested shared-kind rule covers that overlap. Evidence: `reinforcement-20260922-batch-payments/probes/mail-intent-round16`. Targeted actual-mail, flow and phase tests were rerun before restarting.

### Batch 15 and round 17: cross-email context, empty statements, request reuse

All seven first and second emails passed the current campaign checks, including explicit VAT/year-end scope creation. The batch stopped after the third email. All third-email accounting/vault loops drained without the earlier dispatch-budget exhaustion. Twenty of 21 original jobs produced replies; international final drafting timed out at 300 seconds. The independently retried final handler then produced a reply in approximately 67 seconds: non-correspondence attempt count stayed exactly 1,119, and no Jev evaluator was initialized. This does not retroactively pass the original campaign. Evidence: `reinforcement-20260922-batch-payments/probes/final-retry-round17/verification.json`; original failed drafting logs were retained before retry.

Observed third-email request counts: retail 1,075 provider dispatches / 845 exact-context reuse hits; payroll 522 / 471, compared with payroll's prior 1,080-call stop. These are observed workload measurements, not a controlled causal or billed-cost estimate. Payroll calculation completeness remains unproven. Repeated exact report-input selections accounted for 104 of retail's filing-input repeats and 26 annual-input repeats. These two pure source-selection nodes now use the existing bounded, job-local exact-packet cache; changed evidence/native inputs still cause fresh evaluation. Native reads, accounting decisions and mutations are not cached.

Fixes and focused evidence:

- A simultaneous combined-payment consumer could read an unpaid invoice, then find no candidates after its peer committed settlement and incorrectly park. The production matching handler now rereads native invoice state before parking on an empty candidate set. The concurrent regression verifies one combined native write and both handlers finalized.
- Posting used the coordinator's optional `previous_correspondence`, empty in the fixture jobs, despite earlier engagement emails being persisted. The handler now reads immutable received-email history from the account registry, including subsequent restrictions. The question names the primary source and distinguishes internal invoice posting from return review, filing and payment. Five actual failed source cases (consulting, retail, construction, payroll, lending) resolved through the production posting function with live Jev and simulated native readbacks/posting. This is prompt/handler evidence, not native posting proof. `probes/posting-scope-round17` retains inputs and responses.
- Retail B-04 treatment was diverted toward rent/service charges by unrelated supporting context. Account questions now name the primary source and line explicitly. A read-only native Odoo + live Jev run of the production treatment helper selected native account 613480, Other professional fees, and purchase tax 17% G in ten requests. No account or tax computation was fabricated; the fresh campaign still must check actual recording. Evidence: `probes/treatment-round17`.
- The handover letter now remains correspondence even when discussing balances/corrections; a journal export is supporting accounting evidence, not its underlying invoices. Construction's private customer note reached interpretation. The unlabelled journal still needs company relationship evidence: new `document.relationship_required` parks on fixed broad subscriptions and emits a new immutable `document.classified` only with source-identified companion evidence. Original classification, dependencies and run tags remain unchanged. The focused live handler resolved the actual takeover export using a companion invoice (`probes/relationship-round17b`). This establishes context ownership, not import or verification of every ledger row. Evaluating companions independently avoids splitting confidence across multiple equally valid choices in one choice question.
- Explicit no-movement statements now use the existing bank event stages with empty rows and separate source-period facts. The native addon retains source hash, journal and period, because core Odoo derives journal/date from lines and dropped them on an empty statement. It rejects duplicate source/journal, incomplete/reversed periods and attaching a movement. Odoo calculates the closing balance; mismatch prevents completion. No zero-value transaction, rate application or `payments.updated` is invented. The native row-based `is_complete` flag remains false; this is source verification, not proof of ledger opening/continuity or counterpart allocation. Lost create response recovery requires exact owned native input readback.

Empty-statement native validation uses isolated root `reinforcement-20260922-empty-statements-v2`, port 18095, addon fingerprint `688755b04ff95bc77f8d…`. The initial new-root probe exposed that a parent constraint did not reject separately created child lines; the corrected child constraint was rebuilt in v2 and passed. Both earlier environments and their evidence remain intact. Warm clones still took roughly 3.4–4.0 seconds.

Actual PDF subset checks on the dedicated `empty-fixture-probe` tenant:

- `bank-USD-2025-05.pdf` and `bank-USD-2025-06.pdf` were initially selected and proved to be ordinary movement statements, not the failing empty fixtures. They completed with a reply (`empty-fixture-round17b`); this is not counted as empty-statement coverage.
- The correct failing sources, `bank-SAVINGS-2025-05.pdf` and `bank-SAVINGS-2025-06.pdf`, completed through actual email-job intake, extraction/classification, bank stages, native statement readback, vault and live final Codex, with 14 Jev requests and peak two concurrent Jev calls (`empty-fixture-round17c`). Original PDFs were real frozen fixtures; Jev, native Odoo and Codex were live in an isolated test account. No SMTP delivery occurred. These are two-document subset runs, not complete third-email or full-scenario passes.

Verification before restart: **350 JS tests passed** (`/tmp/reinforcement-round17b-all-js.log`), **six targeted Python tests passed** (`/tmp/reinforcement-round17-python.log`), plus native empty-header/constraint checks in `probes/empty-native-round17/result.json`. Two initial full-suite failures were stale assertions for the removed empty-statement gap and focused identity packet shape; the corrected suite passed. The dedicated native checks are controller-owned integration probes; ordinary tests use temporary workspaces and mocked RPCs.

Graph addition: `document.classified -> document.relationship_required --[document.archived | invoice.extracted | credit_note.extracted | administrative_correspondence.interpreted]--> document.classified`. Resolution emits new provenance referencing actual companion evidence, not the notification alone. Empty bank statements retain `bank_statement.received -> mapped -> imported -> completed`, without payment notification for zero movements. Accounting fixed point, vault fixed point and independent final correspondence retain the same JS runner.

The seven-by-eight goal remains incomplete. Payroll's unsupported/missing inputs, economic allocation beyond invoices/POS, annual average-staff evidence, document-period backlog and late-correction paths remain important unproven areas. Subset success or native record-count equality must not be reported as full accounting correctness.

### Batch 16 stop and rounds 18–19: uncertain treatment is not completion

Batch 16 in `reinforcement-20260922-empty-statements-v2/campaigns/batch-16` stopped after all seven tenants completed email two (704.2 seconds). All fourteen replies, original/artifact downloads and current native projection checks completed. This is **not a clean campaign**: consulting B-01/B-02, payroll B-03, lending B-01 and takeover B-02 failed account/tax treatment; takeover's March bank CSV also reached uncertain classification. No third email was admitted. Retail Q1 dispatched 773 Jev requests with 428 exact reuse hits and zero identical initial-request repeats. Counts and projection agreement are not semantic accounting correctness.

The round-17 retail treatment selection reported above was not adequate evidence of a fix. Inspection found account confidence 0.37 / selected probability 0.39, and tax confidence 0.61 / probability 0.66. The former handler accepted any valid candidate ID. Production treatment now requires confidence at least 0.8 and selected probability at least 0.9, including recovery choices; weak or missing metadata remains `needs_review` with diagnostic answers. These are acceptance guards, not calibrated proof of correctness. Generic account names now include native chart ancestry, so “Other” under rents cannot masquerade as an unrestricted expense category. Uncertain hierarchy narrowing stops at the broader group, within the existing bounded candidate limit.

Live read-only production-helper probes under the batch-payments root retained contradictory/weak alternatives (`treatment-round18-path`, `treatment-round18-hierarchy`, `treatment-assessment-round18`). None is counted as resolved accounting. An independent read-only Codex gpt-5.6-sol interpretation (`treatment-codex-round19`) also returned no account because “Office support services” does not establish whether this is subcontracting, professional advice, external staffing or another service. Its tax suggestion is diagnostic, not an approved ledger decision. No Codex accounting fallback was added, no source fixture was altered, and no accounting writes occurred in these interpretation probes.

Broad account recovery exposed a separate provider failure. Replaying the exact retained request through the TypeSafe SDK returned HTTP 400 with `max_tokens_exceeded` (`packet-round19/error.json`). Treatment packets now omit operational paths/intake IDs/classifier probability tables, retain source text and hashes, and ask account and tax selection separately with their own native metadata. Account candidates no longer appear twice in state and question criteria. This does not claim universal large-document support or discard immutable source evidence.

Invoice-context retrieval no longer promotes supporting documents to primary. It preserves document kinds and asks for specific company/counterparty/contract/use/correction context, excluding unrelated transactions that only share tenant/date/party; payment matching remains separate. A focused live context probe reduced the actual invoice's context from thirteen supporting documents to two, but did not resolve its accounting ambiguity. The takeover bank CSV classifier now recognizes transaction-table form independently from tenant ownership, preserving the existing companion-context route when ownership is unclear.

Round 18: 355 JS tests passed (`/tmp/reinforcement-round18-all-js.log`). Round 19 adds actual treatment guard, broad-chart packet and source-role regressions; subsequent results are recorded below. The seven-by-eight goal remains unfinished; ambiguous fixture treatment must not be converted into invented accounting merely to make the campaign green.

Round-19 packet reproduction: `batch-payments/probes/treatment-round19-segmented-b` uses the three recorded hierarchy answers to deterministically reach the same broad group, live read-only native candidate queries, and eight live Jev requests for screening/account/tax. Both final decisions were accepted by the provider (17,681 and 16,267 input tokens); the handler correctly returned `needs_review` for the weak choices. This proves the reproduced packet overflow is fixed, not that the accounting ambiguity is resolved. The first segmented probe exposed undefined optional source fields rejected by the JSON validator before provider dispatch; the projection now omits absent fields. Nine targeted tests pass. Seven warm isolated tenants were prepared in 3.36–3.51 seconds each, retaining previous campaign databases and evidence.

Expanded validation: 196 production/runtime JS tests passed; the wider `packages + experiments/jev` command passed 434 tests and failed one historical mapping test file because its ignored private gold fixture was missing. The original missing gold and twelve frozen packets were located in the Jev worktree; existing fixture/metadata bytes matched exactly before restoring those controller-only files locally. The recovered suite then passed 9/10 tests: its exact frozen-packet comparison still expects `payroll-source-input/v1` while current code emits v2 and removes January-specific prompt wording. Original frozen evidence was not rewritten to hide that mismatch. These are historical lab assertions, not seven-scenario passes; they are not exposed to tenant runtime inputs. The context assertion in the historical wrapper was updated to expect the intentionally preserved document kind.

### Batch 17 and round 20: native tax-template context

Batch 17 drained after email two in 549.7 seconds. All fourteen jobs reached both fixed points and produced persisted replies; their download/projection checks completed. It is a failed accounting campaign: 79 invoice treatment uncertainty failures, twelve broad-account candidate-limit failures, and five unresolved account groups. These increased findings follow the new acceptance guard; fewer downstream operations must not be presented as an efficiency gain. No email three was admitted. Evidence is retained in `empty-statements-v2/campaigns/batch-17/summary.json`.

Actual consulting sales service invoices usually selected native 703300 correctly but were uncertain between configured taxes. Software-support purchases selected IT services with probability around 0.85, below the current 0.9 acceptance threshold; office-support invoices remained much weaker. Additional focused account tests (absolute-support questions, smaller packets, explicit buyer/seller role) did not establish a broadly reliable replacement. They remain diagnostic artifacts, not integrated acceptance bypasses or evidence of source completeness.

A verified tax-metadata defect was fixed: installed Luxembourg taxes expose abbreviated names such as `17% G` and `17% S`, with no `tax_scope` or explanatory description. Read-only `ir.model.data` queries tied these records to the company-specific Odoo localization templates. [Odoo's naming explanation](https://www.odoo.com/forum/help-1/tax-codes-in-luxemburg-186098) identifies goods/services; the [official 18.0 template](https://github.com/odoo/odoo/blob/18.0/addons/l10n_lu/data/template/account.tax-lu.csv) preserves the corresponding identities. Production now adds candidate-context explanations for positively identified domestic templates only. It requires matching company, module/template identity, usage, percent amount, exact name and noncontradictory explicit scope; custom, modified, foreign, duplicate or unproven bindings get no inferred meaning. No tax is renamed, no ledger field is mutated, and native repartitions/fiscal positions still govern selection.

Three focused live tax decisions through the new production helper selected service tax for actual S-01, T-02 and B-01, with confidence/probability respectively 0.97/0.97, 0.92/0.93 and 0.93/0.94 (`probes/tax-context-round20-production`). The full actual `invoiceTreatment` helper for S-01 then selected native 703300 and service tax in eight live Jev calls plus read-only isolated Odoo queries (`probes/treatment-sale-round20`). This is meaningful treatment-stage validation, not posting proof. B-01's account ambiguity and the software-support account threshold remain unresolved.

Provider diagnostics now retain the allowlisted `max_tokens_exceeded` code while discarding provider message text and unknown error strings. Targeted tests cover error sanitization/no retry, tax provenance/configuration drift, and treatment guards. **449 JS tests passed** in the expanded production/runtime/lab command excluding the separately documented historical v1/v2 mapping mismatch (`/tmp/reinforcement-round20-js.log`); 23 targeted checks passed. No production accounting, SMTP delivery, deployment or merge occurred.

Read-only audits while the batch ran:

- All seven closing-policy PDFs lack an explicit annual staff statistic; a literal scan of 722 PDFs found no average-staff/headcount wording (`probes/workforce-source-audit-round19`). This is not an exhaustive semantic audit of all evidence, and absence of payroll is not zero annual staff.
- Payroll's employer source explicitly describes resident adult non-pensioners and the standard scheme, but the extractor restricts these employee/contract fields to contract-role sources. Structure matching also gates on a documentary chart phrase although native structures are queried. Open-ended tax-card evidence does not satisfy the native required end date, and AAA/MDE inputs remain absent; these are distinct issues, not one missing document.
- A retained payroll identity checkpoint was 1,049,606 JSON bytes, including 410,604 bytes of model trace and 511,973 bytes of handoff diagnostics. These are an identified bookkeeping-placement optimization; no diagnostic evidence has been discarded.

The observed batch-17 graph has **105 registered kinds, 69 dispatched handlers, 54 observed creation edges and 149 observed immutable subscription edges** (`probes/handler-audit-round20.json`). Round 20 changes no event kinds. This partial-run graph is not complete branch coverage. The seven-by-eight goal, reliable account treatment, payroll completion, non-invoice allocations and fully exportable annual packages remain open.

### Batch 18 and round 21: bounded account interpretation fallback

Batch 18 completed onboarding for all seven tenants, then drained after email two (647.1 seconds). All fourteen replies were persisted. Remaining failed treatment stages were 62 uncertain selections, six broad candidate-limit failures, six unresolved groups and one empty supported-tax set. The tax-context fix did not make account selection reliable. Focused hierarchy hints, smaller packets, explicit buyer/seller roles, absolute-support questions and residual-account wording did not establish a sufficiently reliable Jev-only replacement. These diagnostic attempts were not promoted into production acceptance rules or counted as scenario passes.

The earlier “office support requires more client detail” conclusion was too strong. A second read-only Codex comparison using ordinary bookkeeping judgment selected the native broad residual category without inventing a narrower service. Production now has an optional provider-neutral `interpretAccount` service in the existing treatment handler. The application wrapper and live scenario harness supply a read-only Codex gpt-5.6-sol adapter for uncertain account choices. It is one bounded interpretation request per candidate scope, with at most one broader chart lookup, not an Odoo operator or another workflow scheduler. Ordinary accounting handlers still own all writes, verification and recovery; final correspondence remains a separate invocation after both loops.

The adapter accepts only a supplied native candidate and exact source quotations, including the primary invoice. Company ownership is rechecked before interpretation. It cannot choose taxes, compute amounts, call Odoo or send mail. Unresolved/invalid/provider-failed interpretation remains unresolved. The Jev account/tax thresholds and Odoo mutation recovery guards were not loosened. Model selection with valid citations is not independent proof of accounting correctness; the seven-scenario run must still verify the result.

Operational controls: two concurrent interpretation requests per job by default, configurable dispatch limit (default 128), a 120-second subprocess timeout with termination/drain, and unique attempt namespaces across process retries. No cross-tenant singleton or shared model budget. Requested/validated outputs and provider diagnostics are private bookkeeping linked from the event attempt; treatment successors now carry native account/tax IDs and actual supporting quotations instead of model decision distributions/reasons. Original events are unchanged. The lab records Codex call counts and reported token usage separately from Jev; these are not billed-cost measurements.

Live isolated, read-only treatment proofs:

- Consulting B-01: the production helper selected native 618800, Other miscellaneous external charges, plus the native service tax. Source citations quote the actual invoice. The initial full-chart fallback sent 230,638 JSON bytes and the CLI reported 112,445 input tokens (73,088 cached), 777 output tokens. This was too much repeated context.
- The scoped candidate lookup resolved the same invoice with 22,993 input JSON bytes and 19,840 reported input tokens (zero cached), 346 output tokens. It may broaden once when the correct family is outside the retrieved scope; an identical candidate set is not asked again. Evidence: `empty-statements-v2/probes/treatment-fallback-scoped-round21`.
- Actual T-02 software support also resolved to native 613200, IT services, and the service tax, with eleven live Jev requests and one live Codex interpretation. The latter reported 19,832 input tokens and 214 output tokens; no Odoo write occurred (`probes/treatment-fallback-software-round21`).

Verification: **463 JS tests passed** in the expanded command excluding the separately documented historical mapping mismatch (`/tmp/reinforcement-round21-all-js-b.log`), and **21 targeted Python tests passed** (`/tmp/reinforcement-round21-python.log`). Subsequent provider namespace/concurrency checks passed 13 tests. The actual email-to-accounting handler regression pauses interpretation and proves there is no ledger creation, accounting settlement or reply until it finishes; after completion, reopening/retrying repeats neither interpretation nor ledger creation. Other tests reject foreign accounts, invented IDs/quotes, missing primary evidence and invalid unresolved outputs, and verify bounded broader retrieval and separate job budgets.

This introduces no event kind and does not change immutable dependencies. It adds a read-only interpretation adapter at the existing `invoice.counterparty_resolved`/credit-note/POS treatment boundary. Full native email-batch verification is still required; the seven-by-eight goal is not complete.

## Round 22: batch 19, citation recovery and native tax context

Batch 19 drained after email two in all seven scenarios, in 869.2 seconds. All 14 emails produced final reply artifacts and downloadable vault publications with verified ledger projections. Consulting's email two matched all 25 expected native records with no failed handler. The remaining email-two failures were 21 uncertain treatment decisions and eight execution errors; those runs are not passes. Native comparison reported no duplicates or mismatched records but 29 missing records across the affected scenarios. The complete batch used 2,631 Jev dispatches and 69 Codex account interpretations (59 selected, two unresolved, eight failed). This remains two of eight emails per scenario, not full-year coverage.

Citation validation now reconstructs the original source quotation when the only difference is whitespace layout and there is a unique normalized match. It never repairs words or punctuation, changes raw model outputs, or invents offsets. Exact quotations remain valid even if printed twice. Output schemas restrict citation document IDs to actual supplied documents; native chart/tax metadata belongs in rationale, not fabricated documents called `accounts`. Revalidating all 69 retained batch-19 outputs without another model call accepted 64, including two repaired layout quotations, and still rejected five absent/invalid source citations (`probes/citation-replay-round22/result.json`). This is diagnostic replay, not an accounting retry or retroactive batch pass.

The POS failure exposed a concrete native configuration gap in candidate retrieval: Odoo's installed domestic goods-sale tax `account.1_lu_2015_tax_VB-PA-17` is archived by the upstream localization. The old default active-only search omitted it and could retain only `17% ATN`. Read-only inspection confirmed both the isolated ledger and the [Odoo 18 template](https://github.com/odoo/odoo/blob/18.0/addons/l10n_lu/data/template/account.tax-lu.csv). Candidate retrieval now includes installed archived taxes without activating them or altering configuration. Selection still requires the source-dated treatment; Odoo calculates and the existing recording/posting stages verify source totals.

Numeric report tags also hid the purpose of taxes. Treatment now reads the installed country-specific `account.report`, line hierarchy and tax-tag expressions and supplies their exact native labels alongside candidate criteria. Queries are bounded; missing models, truncated results, foreign reports and invalid ancestry do not manufacture meanings. For example, the installed path for tag 456 describes non-business use/free supplies. See also [Odoo's report translations](https://github.com/odoo/odoo/blob/18.0/addons/l10n_lu/i18n/fr.po). No hardcoded rate calculation or new tax rule was added.

Jev still confused the POS candidates after that context was provided, so its financial confidence guard remains unchanged. The same bounded read-only Codex adapter now provides an optional tax interpretation fallback, with source quotations, native candidate/company validation and one bounded expansion to the complete company-tax list if screening omitted the appropriate treatment. Account and tax interpretation share a job-local budget and semaphore; `byKind` separates their usage in the legacy `accountInterpretations` metrics field. No new event kind or scheduler was added. Tax evidence is successor content, while rationale/attempt diagnostics remain operational logs. Treatment handler version is seven.

The actual POS-03-4 production treatment probe selected native account 706100 and the archived ordinary `17% G` tax with ten live Jev calls and two live Codex interpretations. It used read-only native Odoo data and performed no ledger mutation (`probes/treatment-pos-interpretation-round22b`). Earlier probe failures and insufficient two-call probe budgets remain retained; they are not counted as successes. Further native email testing must prove actual record/post behavior with these candidates.

Validation: 484 expanded JS tests passed (`/tmp/reinforcement-round22-all-js.log`), excluding the already documented frozen mapping incompatibility. After the final quotation/diagnostic changes, 65 targeted tests passed (`/tmp/reinforcement-round22-targeted-final.log`). These cover actual account and tax handlers remaining in flight until interpretation finishes, final-loop ordering, no repeated interpretation or ledger creation after retry, rejected invented/foreign candidates, bounded broader-tax recovery, shared model budgets, and source-preserving citation validation. Seven fresh isolated tenants were prepared; the last clones took 3.38–3.46 seconds. Full seven-by-eight semantic completion and request-count optimization remain unfinished.

## Round 23: six clean quarter-one comparisons; one archived-tax refusal

Batch 20 completed onboarding and quarter one for all seven accounts in 913.6 seconds. All 14 replies and vault publications passed their availability/projection checks. Consulting, construction, lending, payroll, takeover and international had no failed handlers and no missing/duplicate/mismatched expected invoice or bank records. Retail matched 56 records with one missing receipt, POS-03-18; it was held before creation, not posted with a substitute tax. The interpreter correctly identified native goods tax 177 but refused it solely because it was archived. The other POS receipts proved that explicit use of this archived native tax works through actual recording and posting.

The interpretation instruction now explicitly states that supplied archived tax IDs are selectable and do not require activation. A focused live Codex retest of the exact retained failing input selected tax 177 with source quotations (`probes/tax-archived-round23`); this is one read-only interpretation, not a replayed accounting effect. Treatment handler version is eight. Financial confidence and source-to-Odoo verification guards remain unchanged.

The earlier international SAAS-03 production treatment probe also selected native 613200 and `17% IC S`, using 34 live Jev calls and two live Codex interpretations against read-only Odoo (`probes/treatment-saas-interpretation-round22`). Codex reported 328,699 input tokens, including 256,384 cached tokens; these are usage counts, not billed cost. Batch 20 subsequently completed its native international invoice/bank record comparison cleanly.

The controller now verifies each current-run finalized invoice/credit-note reconciliation claim against the captured native journal items: the selected invoice item must belong to the claimed move and share a native partial-reconcile ID with the selected bank movement. Historical outcomes are not rejudged after later reversals, and outcomes without applied links are explicitly unscored. Applying this verifier to batch 20 checked 93 links across all 14 snapshots, including six reported partial-payment steps, without ledger calculations or mutations (`probes/batch-20-native-link-audit`). This does not certify all unmatched allocations, POS settlement semantics or payroll calculations.

Cost remains a limitation: batch 20 used 4,209 Jev dispatches and 95 Codex interpretations (69 account, 26 tax), versus batch 19's 2,631 Jev dispatches. Including archived tax candidates increased screening. The batch-19 audit found 443 evidence-retrieval calls, 408 tax-screening calls and 305 chart-navigation calls, plus 27 identical initial payroll packets. A read-only projection audit reduced the 443 retrieval packets from 9,487,677 to 5,945,507 bytes by removing classification diagnostics and file bookkeeping while retaining source text, kind, IDs and hashes. That optimization has not yet been shipped; full fixture validation must precede claims of savings.

Checks after the prompt clarification: **46 targeted JS tests passed** (`/tmp/reinforcement-round23-targeted.log`), and **19 Python tests passed** covering the native-link verifier and isolated Odoo controller (`/tmp/reinforcement-round23-python.log`). The verifier was also run against all 14 retained native snapshots. Seven fresh tenants are ready for the next complete campaign restart. The seven-by-eight goal remains unfinished, and payroll/semantic expectations remain outside the basic record-count comparison.

## Round 24: first clean quarter-one cohort; email-three defects

Batch 21 passed onboarding and quarter one for all seven accounts, then reached all seven third emails. It stopped before email four. Retail completed email three with 114 matched expected records, no duplicate/mismatch/missing record and no failed handler; its missing settlement advice remains pending. Six third-email harness checks failed because the new native-link verifier incorrectly required every item in a combined payment to belong to one invoice. This was a verifier defect, not proof of six accounting failures. Original campaign failures remain retained.

The corrected verifier requires the primary claimed invoice among selected items, explicit bank-reference anchors for additional invoices, and native partial-reconcile links for every selected item. It reports native recovery responses without selected IDs as unverified. Read-only rechecking all 21 batch-21 snapshots verified 179 links, with five outcomes explicitly unverified (`probes/batch-21-native-link-audit-round24/result.json`). This does not retroactively pass the campaign.

Production fixes at the existing handler boundaries:

- Standalone account-ownership and own-account-transfer declarations are supporting evidence. The actual international `foreign-bank-ownership.pdf` extraction now passes the production classifier with live Jev. Thresholds were not lowered.
- Letter interpretation preserves soft-wrapped continuation text and distinguishes a promise of future documents or a no-invention evidence constraint from a requested action. The actual takeover handover extraction produces no spurious action in a live Jev check. Actual negative accounting instructions remain actions.
- Invoice reconciliation re-reads tenant-scoped native invoice state when a peer consumes open items between reads. Tests exercise races at candidate lookup, initial item lookup and combined-item lookup, with one native write and both events finalized. Unpaid/draft/foreign records cannot satisfy recovery.
- Tax interpretation distinguishes missing source evidence from ambiguity/configuration/conflict. A source-backed missing-input request parks the current treatment; it does not fail or force a tax. Explicit dated evidence gaps override generic descriptions. A cross-email production-handler test supplies the missing evidence in a later email, preserves the old immutable envelope, records once, and tags the successor with the new run and actual cited evidence. The independent fixture oracle now expects the international Q2 EU invoices to wait for `eu-evidence.pdf`, and requires actual current-run resolution evidence when it arrives.
- The read-only interpretation provider selects source passage IDs instead of freely transcribing quotes. Runtime validation reconstructs exact original bytes/offsets and rejects unknown or cross-document passages. The retained SAAS-05 input that previously fabricated a quotation now selects native tax 43 with four valid passages in one live Codex call (`probes/saas-source-passages-round24`). No Odoo mutation was involved.

Focused document probes use the actual production handlers and live Jev with retained extracted source text; original-file verification is stubbed for these isolated probes, and no Odoo is involved (`probes/document-handlers-round24`). Full native campaign tests still verify originals normally. The first probe invocation failed locally because its output directory was absent; it made no provider call. That failed log is not a successful test.

Validation so far: 495 expanded JavaScript tests passed (`/tmp/reinforcement-round24-all-js.log`, same documented historical mapping exclusion); 23 targeted Python tests passed (`/tmp/reinforcement-round24-python.log`). Seven fresh isolated tenants are ready; clone times remain approximately 3–4 seconds. No new event kind, mutable subscription, scheduler or production accounting change was introduced. The seven-by-eight goal, complete payroll/semantic scoring, and final request-count optimization remain unfinished.

The retained EU-04 input also passed a focused live interpretation check: it returned `missing_source` with a request for the Q2 customer-status evidence applicable to the invoice date, using two source passages (`probes/eu-missing-source-round24`, one call, 18,667 input tokens and 312 output tokens). After the final source-priority instruction, 28 targeted treatment/recovery tests passed (`/tmp/reinforcement-round24-final-targeted.log`). These are narrow interpretation/regression proofs, not the pending complete native batch.

Batch 22 was deliberately stopped after onboarding when a preflight audit found the temporal verifier reading `detail` from the reply snapshot, which deliberately omits diagnostic bookkeeping. All seven onboarding jobs drained without failed handlers. The verifier now reads only the relevant durable bucket details through a read-only SQLite connection and leaves snapshot events untouched; four stage/hold tests pass, including this exact boundary. This is a harness correction and a stopped batch, not seven completed scenarios.

## Round 25: authentication demand mistaken for missing bookkeeping facts

Batch 23 drained after email two in 1,074.9 seconds. All 14 replies and vault publications were available and verified. Six quarter-one native comparisons were clean (retail 57, international 43, construction 36, payroll 30, lending 26, takeover 24 matched invoice/bank records). Consulting matched 24 with one missing invoice, T-01: tax interpretation demanded external proof of VAT registration despite the company declaration's stated ordinary regime. No incorrect tax or duplicate record was posted. This is a stopped campaign, and payroll calculation remains outside the record comparator.

The interpretation instruction now distinguishes preparing internal books from externally authenticating source identities. A synthetic/unverified-identifier disclaimer alone does not erase an otherwise explicit regime/business-use representation; genuinely outstanding transaction-period evidence still blocks. Two read-only live Codex tests of retained inputs proved both sides: T-01 selected tax 51; EU-04 remained `missing_source` and requested the explicitly outstanding Q2 status evidence (`probes/tax-source-priority-round25`). No native mutation was involved. The implemented instruction passed 39 targeted interpreter/treatment tests (`/tmp/reinforcement-round25-targeted.log`). Treatment version is ten.

Batch 23 used 4,245 Jev calls and 139 bounded Codex interpretations. Some narrower account/tax candidate sets correctly returned unresolved and recovered after broader native candidate retrieval. Those intermediate outputs are not failed accounting events. A complete retained batch-21 audit found 21 replies, 8,966 Jev calls and 192 interpretations; tax screening alone accounted for 3,643 calls and evidence retrieval for 1,195. Cost optimization remains required.

Read-only payroll audits confirm fourteen parked employee-period events and no prepared payroll outcome after batch-21 email three. Concrete code gaps include role-restricted extraction ignoring employer-wide employee facts, exact wording requirements in the older operation-plan builder, a required tax-card end date absent from the supplied open-ended source, and mandatory printed paid hours despite a native no-absence WORK100 derivation path. The employer fixture also explicitly omits accident/mutuality inputs; those must not be fabricated. Small live Jev probes found that intact source paragraphs improve scheme/classification recognition, while other selections remain uncertain (`probes/payroll-population-facts-round25`, `probes/payroll-population-paragraphs-round25`). These are diagnostics, not implemented payroll fixes or payroll passes.

The catalog contains 105 kinds; the first three emails of batch 21 exercised 66. Observed creation edges and unobserved kinds are retained in `probes/kind-coverage-round24/result.json`; this is creation ancestry, not a mutable wake-up graph. Seven-by-eight completion, payroll/semantic assertions and final optimization remain unfinished.

## Round 26: interpretation process lifetime and input paging

Batch 24 drained after email two in 1,072.6 seconds with all 14 replies and verified vault publications. Consulting T-01 passed. Five quarter-one native comparisons were clean; international SAAS-02 and retail STOCK-02-20 each failed interpretation before recording, leaving one expected invoice missing in each account and no duplicate/mismatched records. The batch used 4,216 Jev calls and 119 Codex interpretations.

Both failed calls retained final outputs that validate offline against their native candidates and source passages. Their CLI process histories extended beyond the adapter's 120-second timeout. The old timeout killed only the launcher, while descendant processes continued to hold pipes and eventually wrote responses; the adapter then rejected the calls. Earlier failure logs lacked a precise process cause. The new process wrapper owns an isolated process group, terminates descendants on timeout, waits for closure and process-log persistence, and records sanitized launch/exit/timeout diagnostics. It does not accept late answers. A real subprocess regression launches a descendant ignoring SIGTERM and proves bounded termination, no live descendant, no accepted late output, and zero in-flight work. A launch-error regression caught and fixed premature completion before diagnostic persistence.

The 60 KB inline cutoff also made ordinary full-chart inputs trigger repeated model shell reads. Native context now uses the existing lossless column/row representation, while source documents/passages retain their original bytes; canonical and model inputs are both retained. Inputs up to 160 KB are delivered inline, with larger inputs preserved completely in the paged file. The installed Codex model metadata reports a 272,000-token context for the configured model; the new byte cutoff remains bounded below it. No candidate pruning, source truncation or timeout increase was introduced.

Read-only live probes completed retained SAAS-02 account interpretation, STOCK-02-20 account interpretation and SAAS-05 tax interpretation in approximately 14, 63 and 20 seconds, respectively (`probes/inline-interpretation-round26`). The first inline probe selected software licences for SaaS instead of IT services, so speed alone was not accepted as success. The account instruction now distinguishes explicitly described hosted/cloud services from separately evidenced licensing rights. A paired live test selected native IT-services account 377 for the actual retained SaaS source and software-licence account 484 for a clearly labelled synthetic licence-grant counterexample (`probes/service-account-round26`). This is a source-interpretation check, not general accounting certification.

Validation: 28 targeted adapter/process tests and **500 expanded JavaScript tests passed** (`/tmp/reinforcement-round26-targeted.log`, `/tmp/reinforcement-round26-all-js.log`), with the same separately documented historical mapping exclusion. Treatment version is eleven. Seven fresh ledgers are ready for another full restart.

An unshipped cost probe combined three six-tax requests into one 18-tax request without dropping native context. The first actual T-01 probe preserved every choice; five further actual-source probes preserved the relevant native candidate's answer, with two unrelated candidate-choice changes. Existing wrong exclusions for POS and reverse-charge candidates persisted in both packet sizes, so batching alone does not solve interpretation quality (`probes/tax-batch-sizing-round25`, `probes/tax-batch-matrix-round25`). Production still uses six-tax screening while the current fixes are validated.

## Round 27 — bounded read-only recovery and inventory-use retrieval

Batch 25 stopped after all seven tenants completed two emails (14 reply artifacts), in 1023.7 seconds. International SAAS-01 genuinely timed out without a model answer; process cleanup terminated it at 120 seconds. Retail STOCK-01-6 remained unresolved because retrieval excluded its shop register, which explicitly connects the purchased SKU to stock deliveries and POS sales. The other five quarter-one record comparisons passed. No full-scenario accounting pass is claimed.

The interpretation provider now retries a genuine timeout once, using the same job-wide call budget and separate persisted attempt diagnostics. Invalid citations, substantive uncertainty and other failures do not trigger retries. Production context selection now explicitly considers item-linked stock/operating records without treating general company activity as proof of item use. Treatment handler version is 12.

Validation: 505 JavaScript tests passed in `/tmp/reinforcement-round27-all-js.log`, plus two context tests in `/tmp/reinforcement-round27-context.log`. Focused production retrieval and interpretation against retained actual STOCK-01-6/shop-register evidence used live Jev and Codex, no Odoo writes: the register was included and native account 342 (Purchases of merchandise) selected with exact source citations. Artifacts: `probes/retail-context-round27`. The seven fresh isolated database clones took approximately 3–5 seconds each.

## Round 28 — native timeout/locking, import uniqueness, multiannual tax cards

Batch 26 completed 14 emails/reply artifacts in 802.2 seconds, with 4,254 Jev calls and 112 interpretation calls. Retail quarter one passed after the stock-register retrieval fix. International M-02 and EU-01 failed in native recording: the Python bridge's default 15-second timeout expired while Odoo completed writes after approximately 19 seconds. FX acquisition held a company-row FOR UPDATE lock during a source download allowed 20 seconds, blocking unrelated foreign-key writes. Other quarter-one record comparisons passed; payroll calculations remain unscored/incomplete.

The bridge now uses an explicit bounded 60-second timeout (configurable up to 300), without write retries. FX fetch/validation occurs before company locking; native writes use FOR NO KEY UPDATE and recheck the immutable acquisition receipt after lock acquisition. Native recovery guards remain intact.

Native test startup exposed a separate missing database guard: the import uniqueness constraint referenced inherited journal_id, which is absent from account_bank_statement_line. PostgreSQL confirmed no constraint existed. A stored related eisledger_import_journal_id now supports actual per-journal uniqueness. Native tests prove duplicate rejection, distinct-journal acceptance and ordinary unkeyed-line support. No existing client database was altered.

Multiannual tax cards now allow an absent end date in Odoo while retaining employee/company, source coverage, overlap, supersession and historical-selection checks. JavaScript permits this only with a confidently absent source expiry and an optional native field; ambiguous/weak extraction remains unresolved. Stored payroll work refreshes changed native schema before evidence extraction. The chart-reference question now recognizes stated chart names/acronyms instead of asking implicitly for individual payroll-account configuration. A live Jev probe selected the actual Standard PCN source at 0.98 support. Employee-population retrieval, wording-dependent normalization and genuine absent employer configuration still require work; this is not a complete payroll fix.

Validation: 512 JavaScript tests passed (`/tmp/reinforcement-round28-final-js.log`); 47 targeted Python tests passed (`/tmp/reinforcement-round28-final-python.log`). A separate owned native database ran 27 Odoo tests, zero failures/errors (`/tmp/combined-native-round28.log`), covering statutory payroll/reversals, open-ended cards, FX lock ordering/idempotent receipts and actual import uniqueness. The FX download in that native unit test used synthetic XML; the campaign used real native Odoo and live source acquisition. Historical mapping snapshot exclusion remains as previously documented.

Next campaign environment: `/srv/eisledger-event-tests/reinforcement-20260922-recovery-v3`, port 18096, addon fingerprint af3ba4b1bd376972fd26f8a09eabde19bb551326029e7fc92c897c2d89a0eded. Image build 12.81 seconds, fresh template plus seven clones 73.57 seconds. Docker automatic subnets were exhausted; after checking host routes and existing networks, the controller-owned network was assigned unused 10.250.0.0/24. Existing labs/evidence were retained.

## Round 29 — verify lost partner-create replies without repeating writes

A live recovery probe against the retained batch-26 international ledger recovered M-02's committed draft/attachment and posted original move 28 without duplication. EU-01 correctly remained blocked by the prior-mutation guard: partner-create recovery was not implemented. The guard now recovers only minimal `{name, company_id}` creates with one exact, active, tenant-owned native match. Missing, duplicate, foreign and archived matches remain blocked; no unconfirmed create is retried. Invoice recording handler version is 4.

The production-handler regression first reproduced the failure, then all five recovery/negative cases passed. Expanded JavaScript validation: **517 passed**, zero failures/skips (`/tmp/reinforcement-round29-all-js.log`). Native probe v2 verified M-02 remains posted as move 28, EU-01 is posted as move 47, partner count remains 10, and account-move attachments grow from 19 to 20 only for EU-01's completed invoice. Both old event envelopes remain immutable. Probe artifacts are under the v2 environment's `probes/batch26-committed-write-recovery` and `...-v2`. This targeted probe is separate from scenario results; its generic body-only retry instruction also exposed the existing instruction-mapping gap and is not counted as a clean scenario pass.

Batch 27 was deliberately drained after seven successful onboarding emails when this recovery gap was found, before admitting quarter one. All seven had no failed handlers. Seven new v3 clones are ready for batch 28.


## Round 30 — immutable archive recovery and complete tax candidates

Batch 28 completed 21 emails and reply artifacts across seven tenants in 1579.1 seconds. All seven quarter-one record comparisons passed. Email three exposed two failures: takeover reclassification conflicted with an already pinned archive intent; retail POS-05-4 returned a selected tax disposition with no tax ID. International's three expected missing-source holds passed. Payroll and broader accounting semantics remain unscored; this is not a full scenario pass.

Archive publication now verifies and reuses the immutable original publication path when later evidence changes logical classification. It checks source identity and archive bytes, never moves or duplicates the original. The vault projects the latest finalized classification from immutable events while preserving download handles. A real retained takeover plan recovered its byte-identical CSV without modifying its intent; production-handler regression exercises relationship replay and reclassification.

Interpretation schema now separates selected and unresolved dispositions structurally. Tax fallback receives the complete company/direction catalog on its first call. A schema-only narrow-candidate live probe still selected the wrong tax 198, demonstrating that schema validity alone is insufficient. The actual retained POS-05-4 production treatment probe with live Jev/Codex and read-only native Odoo selected domestic goods tax 177 using 11 Jev calls and one tax interpretation. Its account selection (588, finished-goods sales) is not independently validated by this probe. No native mutation or mail was performed.

Validation: 522 JavaScript tests passed (`/tmp/reinforcement-round30-final-js.log`); 146 Python vault tests passed (`/tmp/reinforcement-round30-all-vault.log`), with a Starlette/httpx deprecation warning. The two metadata tests passed again after facet validation was tightened. Artifacts are under v3 `probes/archive-plan-round30`, `probes/tax-resolution-schema-round30`, and `probes/pos-treatment-round30`. Catalog remains 105 kinds. Seven fresh clones are ready for batch 29.


## Round 31 — native journal rollback and concurrent payroll configuration

Batch 29 stopped during quarter one after payroll bank-journal creation failed. The installed Odoo log records a serialization retry immediately before `account_journal_default_account_id_fkey`. Core journal creation mutates its argument dictionary with a generated liquidity-account ID; that ID survives in the reused RPC arguments after the database transaction rolls back. A native regression reproduced the contaminated arguments before the fix. The bank addon now copies creation arguments before entering core, preserving Odoo's own transaction retry and calculations. The regression then creates a valid replacement after rollback and proves one surviving journal.

Parallel payroll period handlers also raced during posting configuration: two rejected the matching PAY journal another handler had just created. Configuration now holds the shared company-scoped lock through retrieval, selection, mutation and verification. An exact existing Payroll/PAY/general journal can be verified and reused; a conflicting identity cannot. Production execution-helper tests reproduced duplicate creation and the false conflict before the change, then passed.

The durable mutation guard now recovers an uncertain journal create only against all original supplied fields. Bank/cash recovery additionally verifies the native liquidity account's identity, tenant company, type and active status. Actual bank-handler tests cover lost replies, immutable event provenance, no repeated create, and absent/duplicate/changed/foreign-account refusal. No uncertain write is blindly retried.

Validation: **530 expanded JavaScript tests passed** (`/tmp/reinforcement-round31-final-js.log`), retaining the documented historical mapping exclusion. **28 native Odoo tests passed with zero failures/errors** (`/tmp/combined-native-round31.log`), including rollback recovery, import uniqueness, FX acquisition and statutory payroll regressions. These use an owned disposable regression ledger, mocked native FX source responses and temporary transactional records; no client database or email. Bank addon version is 17.0.1.3.2; bank received version six and payroll posting-configuration version two.

Offline profiling of batch 28 found 9,029 Jev dispatches: 3,663 tax-applicability calls, 1,195 invoice-context retrieval calls and 500 filing-input calls. Only ten were retries; 177 identical initial packets and 4,739 context-reuse hits were recorded. These are dispatch/reservation metrics, not billed spend. Artifact: v3 `probes/jev-profile-round30/result.json`. Candidate changes must preserve evidence/native-state boundaries and be validated by another full restart.

Batch 29 drained with all 14 reply artifacts in 829.4 seconds, using 4,265 Jev calls and 107 account/tax interpretations. Six quarter-one record comparisons passed; payroll had six missing bank rows from the failed import and the two posting-configuration failures above. This is not full payroll or seven-by-eight acceptance. The fresh v4 image built in 12.49 seconds; warmed tenant clones took approximately 3.5 seconds each. Batch 30 restarts all seven scenarios using v4 at port 18097.


## Round 32 — source-backed document periods and vault facets

Batch 30 completed all seven quarter-one comparisons without missing, duplicate or mismatched records and with no failed handlers: 14 replies in 771.5 seconds, 4,240 Jev calls and 98 account/tax interpretations. It was deliberately stopped after that cohort to fix a confirmed archive-period replay gap. Payroll calculation remains incomplete/unscored, so this is not seven-by-eight accounting acceptance.

The enlarged classification prompt exceeded the old optional-dating 12 KB threshold for ordinary fixtures. Date candidates were removed, but the prompt still asked date questions with only NONE/AMBIGUOUS. Those empty questions are now omitted. The separate period handler previously reread only classification metadata, leaving dated invoices and bank statements pending forever. It now consumes already accepted primary-source dates from invoice/POS extraction, bank mapping, payroll registers/contract evidence and new opening-balance outcomes. Source document identity, byte spans, source/text hashes and normalized literals must match. Native fiscal boundaries or a confirmed calendar-year configuration determine fiscal labels; multiple periods are retained without inventing one assignment. No new model request or accounting calculation is introduced.

New period events declare all relevant broad kinds at creation. Existing envelopes, subscriptions and tags are unchanged. Legacy subscriptions can still wake on a subsequent archive/classification notification and reassess retained evidence; explicit operator replay is also supported. Reference-only documents no longer receive an unnecessary mandatory-period task. Vault metadata consumes finalized period outcomes tied to the current immutable classification; reclassification cannot silently inherit an old period outcome. Original bytes, archive paths and download handles remain fixed.

Read-only-source probes copied all seven batch-28 registries, explicitly replayed only period handlers on the copies, and resolved **316 of 323** prior pending period events with **zero Jev or Odoo calls**. All original event content/dependencies/tags remained byte-identical. Seven old opening-balance outcomes lack their selected date; new outcomes now include it. This probe does not claim those seven historical gaps were repaired. Artifacts: v3 `probes/period-replay-round32`.

A further probe copied the actual fixture archives and exercised the production vault document projection before/after those outcomes: **266 documents gained year facets (previously zero)**; all **381 download handles and paths stayed unchanged**. Artifacts: v3 `probes/period-vault-round32`. This validates copied fixture data and local vault projection, not deployed browser authentication.

Validation: **533 expanded JavaScript tests passed** (`/tmp/reinforcement-round32-final-js.log`), plus the three period tests repeated after narrowing the SQL query (`/tmp/reinforcement-round32-scoped-query.log`). **146 Python vault tests passed** (`/tmp/reinforcement-round32-vault.log`); only the existing Starlette/httpx deprecation warning remains. Tests cover actual email invoice/bank handlers, settlement ordering, legacy cross-run wake/no-spin, malformed evidence rejection, unchanged subscriptions/provenance, irregular fiscal boundaries and stable vault downloads. The two former expectations of permanently pending invoice-period events now require resolution. No new event kind: catalog remains 105 kinds. Seven fresh v4 clones are ready for batch 31.

## Round 33 — source-backed POS treatment assertions

Native record totals alone missed a semantic defect: batch 28 posted nine retail POS receipts with tax 198 (`17% ATN`, private-use treatment), rather than the ordinary goods tax 177 (`17% G`). The retail stock register identifies purchased accessories resold through those receipts. The private evaluator now checks the company-owned merchandise revenue account (PCN 706100) and native tax-template binding (`lu_2015_tax_VB-PA-17`), independently of numeric IDs and matching totals. Missing metadata is unscored and prevents a clean campaign result. This is a fixture-specific evaluator oracle, not a production routing shortcut.

Read-only native audits: batch 28 email three has 14 verified receipts, nine treatment mismatches and one missing/unscored receipt; batches 29, 30 and 31 each have all 12 quarter-one receipts verified. Thus the round-30 production tax-context fix survives the new check, while the earlier claim of matching quarter-one records must not be read as a semantic accounting pass. Native snapshot capture now retains account and tax-binding metadata, and the stage evaluator stops automatically on treatment failures. Five focused Python tests passed (`/tmp/reinforcement-round34-python.log`). Artifacts: v3/v4 `probes/retail-treatment-round33-batch-*/result.json`.

A production routing probe exercised all classification choices using temporary workspaces and supplied classifications, without models or Odoo calls: 105 catalog kinds, 18 choices (17 concrete plus NONE). It confirmed an outstanding gap: `expense_receipt` is archived without an accounting route. Company/reference documents have downstream context consumers; correspondence has an interpretation route. This routing probe is not a live classification quality test. Artifact: v4 `probes/classification-routing-round33/result.json`.

## Round 34 — retained ECB history and bounded acquisition retry

Batch 31 completed 14 emails/reply artifacts in 766.6 seconds, using 4,235 Jev calls and 102 account/tax interpretation calls. No handler failed, but the native record evaluator correctly stopped the campaign: international payments PAY-US-02 and PAY-US-03 were missing because FX downloads returned URLError, leaving their imports pending. The other six quarter-one record comparisons passed; payroll calculations remain incomplete/unscored. No full seven-scenario pass is claimed.

The international ledger already retained an 8,182,850-byte ECB history snapshot covering both required dates (2025-02-24 and 2025-03-24). Native acquisition was needlessly downloading the full history for each new request. It now verifies the retained raw bytes against their immutable hash and reuses covered publication dates. Genuinely missing history uses the fixed ECB endpoint with at most two download attempts before returning a retryable diagnostic. Company locking still follows network I/O; native provider application, rate conflict checks and idempotent receipt recovery are unchanged. Explicit frozen-source input remains explicit and bypasses retained-source selection.

New acquisition events subscribe to `currency_rates.updated` at creation, allowing another successful acquisition to wake them. Existing envelopes and subscriptions are unchanged; no new kind was introduced. The regression verifies cross-run provenance and no subscription mutation. The native before-fix run reproduced two failures out of three tests; after the fix all three passed. Combined native payroll, FX and bank tests: **30 passed**, zero failures/errors (`/tmp/combined-native-round34.log`), using an owned isolated database and synthetic ECB responses. The retained campaign snapshot inspection was read-only against actual test Odoo.

Expanded JavaScript validation: **534 passed**, no failures/skips (`/tmp/reinforcement-round34-js.log`). Next environment: `/srv/eisledger-event-tests/reinforcement-20260922-fx-cache-v5`, port 18098, image fingerprint prefix 54ce5205a3a2145e9a73. Seven fresh database clones took 3.38–3.68 seconds each. Prior environments and evidence are retained.

## Round 35 — live provider interruption; reduce repeated decisions and checkpoints

Batch 32 used the same seven prepared actual email scenarios (construction, consulting, international, lending, payroll, retail and takeover), three emails each. Native isolated Odoo, live Jev, live account/tax interpretation and live final correspondence ran through the production event engine. Mailbox transport and sending were excluded; vault tests used the local application projection/download paths. It completed 21 reply artifacts in 1220.2 seconds, with 8,012 Jev dispatches and 164 interpretation calls.

All seven onboarding and quarter-one record comparisons passed. Quarter one verified 93 native reconciliation links and six partial-payment steps, with zero unverified reconciliation outcomes; retail's 12 POS treatments passed the new account/tax oracle. Both previously missing USD payment dates resolved using retained ECB snapshot 1. The quarter-two cohort then encountered simultaneous Jev HTTP 402 Payment Required responses. The stop file prevented email four, while current work drained and final correspondence completed. These are external provider failures, not the lab's call/spend guard. Quarter two is **not a pass**; emails four through eight did not run.

Even after the interruption, all seven last-email vault checks verified current Odoo projection values, no missing originals, correspondence availability and existing generated-artifact downloads. A read-only review found no Jev/API/stack-trace details in the seven reply bodies. Accounting remained explicitly in progress. This does not validate the unfinished accounting or the intended missing-information/recovery scenarios beyond quarter one.

The external interruption prevents the required full live rerun. Independently testable optimizations were completed while that rerun is blocked:

- Tax screening now batches 18 candidates instead of six, preserving every candidate, source context, uncertainty rules and complete-catalog interpretation fallback. A production-handler regression reduces 19 candidates from four calls to two. Earlier read-only live sizing probes are retained, but the optimized full scenarios still require live validation.
- Filing identifiers update the current company independently of the consuming report period. Their selection now uses a common current-company task, preserving all sources and current native values, so the existing per-job cache can share equivalent requests. Changed evidence/native values still require fresh selection; annual staff/eligibility questions retain exact period context. A retained-packet audit found 207 prior filing requests with 57 distinct packets after removing report scope; this is a reuse opportunity, not a measured post-change billing reduction.
- Payroll successors reference their finalized immutable checkpoint owner instead of repeating the entire checkpoint. Missing/unfinished/wrong-kind/cross-case/cross-document/hash-conflicting references are rejected before RPC. Existing embedded-checkpoint events remain supported. An actual retained fixture checkpoint through the production dispatch boundary produced an **809-byte successor instead of copying 1,265,071 bytes**, with zero model/native calls and an unchanged parent. Full synthetic payroll handler replay, native mutation recovery and cross-run provenance tests pass with references.
- The campaign now also checks immutable timestamps across emails and treats unverified native reconciliation outcomes as failures rather than only reporting them.

Validation: **537 expanded JavaScript tests passed**, no failures/skips (`/tmp/reinforcement-round35-js.log`); **18 focused Python evaluator/vault tests passed** (`/tmp/reinforcement-round35-python.log`). The FX/native changes were already verified by 30 native Odoo tests in round 34; no further native addon change was made. Probe artifacts: v5 `probes/payroll-checkpoint-round35/result.json`, `probes/event-payload-round35/during-email3.json`; v4 `probes/filing-repetition-round35/result.json`. Model request totals remain dispatch counts, not billed cost.

Seven fresh v5 database clones are ready for the next batch. Refilling during heavy accounting took 16–25 seconds per clone versus 3.38–3.68 seconds when idle; future refills should happen between batches. Production packages are not deployed and no real email was sent. The principal graph in `packages/tenant-workflows/README.md` is updated; catalog remains **105 kinds**, with no mutable subscription mechanism or second scheduler added.

Remaining limits: Jev must accept requests before batch 33 can run; the full 7×8 goal and post-optimization live validation are unfinished. Payroll calculations and correction semantics remain incomplete/unscored, including wording-sensitive source mapping and genuinely missing authority inputs. Average-staff evidence is absent from the prepared fixtures, so annual filing packages remain blocked while supported review artifacts are available. Expense receipts still lack accounting admission. Whole-ledger/source report fingerprints can cause overly broad refreshes. The historical mapping suite exclusion documented earlier remains an exclusion, not a pass.

## Round 37 — resume after credit restoration; correct harness envelope source

Batch 33 admitted all seven onboarding emails after Jev credit was restored. Jev returned successful responses without payment errors. The added timestamp assertion exposed a harness defect: reporting snapshots omit timestamps, so the harness raised KeyError after each successful handler run. No accounting handler failed; later email rounds were not admitted. This is a test-controller failure, not a successful campaign.

The harness now reads complete immutable envelopes directly from the account SQLite registry in read-only mode. It compares timestamp, ID, kind, content, dependencies and tags across emails, independently of the reporting projection and operational bookkeeping. A regression creates records through the actual JS Registry, checks bookkeeping changes are ignored and every immutable-field discrepancy is rejected. Five focused Python tests passed with the supported Node 24 runtime (`EISLEDGER_NODE` override; `/tmp/reinforcement-round37-harness.log`). Read-only checks also passed on all seven actual batch-33 account registries (`probes/envelope-check-round37/result.json`).

The user deferred further optimization. The unfinished context-payload change is removed from the working tree and preserved in `/tmp/deferred-context-optimization-round36.patch`; it is not included in the campaign. Seven fresh clones were prepared between batches at approximately 3.3–3.7 seconds each. Batch 34 will restart the complete sequence with the corrected controller and previously committed production handlers.

## Round 38 — continue validated scenarios without repeating earlier emails

The user requested later-round continuation, with one final fresh full regression after reaching round eight. The low-level isolated runner already accepts a specific zero-based stage and retains account state, but the campaign controller previously allocated seven new accounts unconditionally.

The controller now accepts `--resume-from PRIOR_CAMPAIGN --start-email 5` (the latter is one-based and optional when inferred). It reuses the seven original manifests/workspaces/databases and prior result history. Before admission it requires contiguous successful prior rounds, the same fixture pack/environment/account, no later or unfinished email artifacts, no ready/failed/claimed events, unchanged event contents and unchanged complete native Odoo snapshot. It never treats a requested round number as permission to skip evidence. New rounds retain full envelope snapshots including timestamps for later verification; legacy reporting projections are compared against durable envelopes for their available immutable fields.

Eleven focused controller tests pass (`/tmp/campaign-resume-round38.log`), covering round-five continuation and rejection of failures, missing rounds, future evidence, native/event drift, manifest mismatch and active work. These use temporary workspaces and supplied native snapshots; actual native continuation remains to be exercised after a clean checkpoint exists. Batch 34 remains active with the previously committed production handlers. A controller stop is scheduled after every scenario has admitted round four, so a clean four-round checkpoint can be validated and continued through rounds five to eight without redoing its earlier emails.

This continuation feature does not roll back a database that already received a bad later round. Such a rewind requires a paired Odoo/database-filestore and workspace snapshot or verified event-level recovery. Earlier September 21 failed round-four states are not accepted as clean checkpoints.

## Round 39 — Luna policy and retained-account continuation

- Non-final Codex interpretation now defaults to `gpt-5.6-luna`; final correspondence remains `gpt-5.6-sol`. Shared provider applies to production and live scenarios. All 31 interpreter tests passed with mocked model responses; this is not live Luna quality validation.
- Batch 34 stopped after round two: all seven native stage comparisons passed, but consulting final correspondence timed out. Its independent retry produced a reply with zero Jev and zero interpretation calls; native snapshots and accounting/vault attempts stayed unchanged.
- Retry harness mistake: moving the job manifest without its trusted extraction root created an `email.evidence_import` failure. Re-running with the original job path produced the successful immutable import state. Both attempts remain in history. No ledger rollback, event deletion or envelope rewrite was used.
- Campaign gates now distinguish historical import errors from active errors only when a later same-case import is finalized with `error: null`. Other failures, later renewed failures and unfinished work still block continuation. This matches the production correspondence projection. Twelve resume/failure tests passed.
- Recovered consulting validation: 25 matched records, zero missing/duplicate/mismatch; 33 downloads, five generated artifacts, current ledger values verified, no missing originals, reply available.
- Checkpoint: `/srv/eisledger-event-tests/reinforcement-20260922-fx-cache-v5/campaigns/batch-34-recovered`. Original campaign and failed attempt are retained. Batch 35 resumes the same seven accounts from email three through four; no re-provisioning or repeat of emails one/two. Results pending at launch.

## Round 40 — correspondence passage failures in resumed email three

Batch 35 admitted all seven third emails on retained accounts. The failure watcher blocked round four when takeover and construction produced uncertain letter actions. Takeover split an accounting observation before its wrapped `EUR` amount; construction treated uncertainty about the subject heading as uncertainty about an action.

- Preserve currency-prefixed soft-wrap continuations as exact source spans. Clarify focused action interpretation: headings identify topics, and historical observations are distinct from explicit posting requests. Explicit requests, deadlines and posting prohibitions retain their guards.
- Uncertain action handlers can now reassess against verified original evidence. Only a confident no-action result finalizes and publishes a source-bound immutable interpretation referencing the old event. Genuine or uncertain actions still fail visibly. No new event kind or accounting mutation is introduced.
- Actual production interpretation and reassessment handlers tested with live Jev on the retained `treatment-query.pdf` and `handover.pdf`, in separate isolated registries, no Odoo: both finalized, three Jev requests each. Evidence: `probes/letter-round40-construction-T1he1Q` and `probes/letter-round40-takeover-YzqtsS` under the v5 lab root. This does not yet mean the retained failed events have been repaired.
- 12 focused correspondence tests passed, including immutable provenance on reassessment and refusal to clear a possible action. Expanded JavaScript suite: **540 passed**, 92 files, zero failures, `/tmp/reinforcement-round40-js.log`; obsolete `experiments/jev/mapping` suite remains excluded as previously documented.

## Rounds 41–42 — live Luna treatment failures and retained-source replay

- Batch 35 reached and drained all seven third emails; fourth email remains blocked. Original third-email native comparisons: consulting 48 matched, construction 66, payroll 62, takeover 49, international 84, lending 52; each had zero missing/duplicate/mismatch. Retail: 113 matched, one missing POS receipt and two incorrect revenue accounts (the aggregate semantic mismatch count includes the missing receipt). These are not clean scenario passes.
- Consulting's final Sol invocation timed out again at 300 seconds. Reply-only recovery succeeded with unchanged native state, no Jev calls and 517 prior immutable envelopes verified (`email-03-quarter_2_incomplete-repair-1`).
- Shared-payment reconciliation assertion now accepts an already-reconciled invoice only when another outcome has a verified native invoice/bank link to that exact move and its posted native residual is zero. Three tests pass; retained lending data now verifies 11 links and zero unverified outcomes. No accounting mutation was needed.
- Luna wrongly reported the goods tax absent despite archived candidate 177 being supplied. An explicit complete tax candidate index fixed the exact live request. A separate account index binds each native ID to its full meaning; prior POS classification context is now passed to the fallback (previously only Jev received it), explicitly distinguished from documentary evidence.
- Live rechecks of the two wrong POS account selections (original calls 25 and 27) both selected 605 / code 706100 with the actual retained classification context. Probe: `probes/luna-pos-account-round41-GqbeHi`. Previously posted wrong native accounts remain to be corrected through a verified recovery path; successful read-only rechecks do not fix ledger state.
- Targeted treatment/provider tests: 48 passed. Expanded JS check before the subsequent retained-extraction fix: 540 passed (`/tmp/reinforcement-round41-js.log`).
- First repair-controller selection mistakenly used the registry list API's default 100-item page, finding no late failed events. This was corrected to query all failed/replayable IDs, retaining failed attempts and all previous replies. Repair 2 actually replayed the selected failures. Retail's missing receipt then posted; its before/after native state changed as expected, and 1,230 original envelopes remained immutable. Fresh native comparison still needed.
- Letter repair exposed a production replay bug: current case extraction associations replace earlier ones, while immutable events still reference older extraction IDs. Administrative interpretation/action and document-relationship handlers now resolve those exact retained extraction records. Original source/document/hash checks remain. Thirteen focused correspondence/relationship tests pass, including reassessment after replacing the current extraction association (`/tmp/evidence-replay-round42.log`). The latest retained-source fix has not yet been replayed on the two actual accounts.
- Remaining: validate/apply retained-source repair, safely correct two posted retail account selections, refresh all third-email checkpoint comparisons/vault evidence, resume email four then five–eight, and finally a fresh full seven-scenario regression. No deployment, merge, production accounting or real email delivery.

## Round 44 — GPT-6 Luna source context and native candidate meaning

The previous POS classification, extraction replay, shared-payment and consulting-reply fixes were already present. The new issue was model treatment quality: two receipts were posted to the wrong native revenue accounts, and an initial GPT-6 Luna control chose a domestic purchase-services VAT tax (ID 51) for an Irish supplier where native reverse-charge tax ID 43 applied.

- Switched the shared non-final account/tax interpreter from `gpt-5.6-luna` to `gpt-6-luna`; final email drafting remains on Sol. Official OpenAI documentation confirms the exact model ID.
- Passed the same extracted `sourceInputs` and prior POS classification to the fallback that Jev receives. Prior classification is marked as interpretation; source documents remain the only cited evidence.
- Made the account prompt compare each native ID to its actual code, account name and chart path. Made the tax prompt explain verified Luxembourg template identity, archived candidates, invoice repartition and the *candidate's own* native report paths. A candidate's report paths cannot be borrowed from an adjacent tax ID. Odoo still owns every calculation.
- Live, read-only GPT-6 Luna probes of the retained requests selected native tax 177 and account 605 for both retail POS failures. Three independent controls selected the previously validated consulting account 377, international intra-community reverse-charge tax 43 and payroll scenario account 601. Probe folders `probes/luna6-retail-I3Aq5t` and the latest `probes/luna6-control-*` under the v5 lab root. An earlier control incorrectly selected tax 51; the tax-index correction was specifically rerun and selected 43. These are six focused selections, not a complete seven-scenario result.
- Tested the native posted-line account-write capability on a fresh isolated Odoo tenant, never a client database. Added `pos_receipt.account_reclassification_requested` and terminal `pos_receipt.account_reclassified` for source-backed correction of a posted POS revenue line, with native company/source/line/tax guards, readback and lost-response recovery. Two production-handler tests passed, including simulated commit followed by a lost response.
- Corrected the two retained retail native lines through those production events. The only journal-item differences were account IDs 588→605 on line 261 and 606→605 on line 267; amounts, tax IDs and other captured native values were unchanged. Both correction events and their outcome events finalized with immutable provenance. Retail third-email comparison now has **114 matched, zero missing, zero duplicate, zero mismatch**.
- Expanded JS suite after these changes: **542 passed** in 93 files, zero failures (`/tmp/luna6-round43-js.log`). Retained construction/takeover letter replay and current vault/reply refresh remain under test; round four is still blocked until their checkpoint is clean.

## Round 45 — clean third-email checkpoint and fourth-email admission

- The retained construction and takeover action/relationship events replayed successfully against their original immutable extraction IDs. Both new runs drafted replies without changing native Odoo records. Retail's corrected POS accounts were retained; its final correspondence retried independently after a lab Python-path error, without redoing accounting or changing native Odoo. The lab retry initially created a superseded failed evidence-import event because its copied job manifest pointed outside the extraction root; restoring the original manifest path produced the successful import state and reply. No earlier envelopes were edited.
- All seven third-email checkpoints now pass: consulting **48**, retail **114**, construction **66**, payroll **62**, takeover **49**, international **84**, lending **52** matched fixture assertions, with zero missing, duplicate or mismatch in each. Current failed-handler sets are empty. Native settlement links have zero unverified outcomes; HTTP vault originals, generated artifacts, ledger projections and correspondence are downloadable. The retained checkpoint is `campaigns/batch-35-repaired` under the v5 lab root. The strict resume controller accepted all seven for email four.
- The read-only shared-payment verifier now accepts an `already_reconciled` event when the invoice's posted zero-residual native receivable has a partial-reconciliation link to a bank line whose reference anchors that invoice. This checks the native link even if the event that made it was from an earlier run; the prior same-run-only check falsely marked those cases unverified. Four focused Python tests pass.
- Tax interpretation indexes refund report paths from each candidate's `refund_repartition_line_ids` for credit notes; invoice/receipt paths still use invoice repartitions. The focused model tests pass, including that refund paths are not borrowed from the original invoice. The scoped JS suites pass **305 tests**, zero failures (`/tmp/round44-js.log`).
- The first email-four controller attempts stopped before JS execution because the OCR-root PATH prefix selected system Node 22. The lab entry point now pins the Node executable it found before applying OCR tools to PATH. Failed pre-run directories remain preserved; a new controller batch (38) has started all seven email-four runners with Node 24. No production accounting or mail delivery was involved.

## Round 46 — fourth-email recovery and fifth-email checkpoint

Fourth-email repairs on the seven retained isolated Odoo accounts reached a strict checkpoint (`campaigns/batch-38-repaired`): consulting 49, retail 114, construction 66, payroll 62, takeover 49, international 87 and lending 52 fixture records matched, with zero missing/duplicate/mismatch. Every account had a reply, verified vault downloads, no active failed handler and no unverified native reconciliation link. GPT-6 Luna's read-only probe of the later EU status confirmation selected native tax ID 186; the repaired international invoice events posted with that tax and immutable current-run evidence provenance. A narrow comparative-open-item handler posted and reconciled the takeover's source-stated 2024 correction in isolated Odoo; replay did not duplicate that move.

Email five ran in parallel across the same seven accounts. Its first pass exposed two Jev provider failures before invoice posting in lending, two before treatment in construction, repeated-byte attachments that collided with already immutable economic-event envelopes in every account, an anonymous retail POS credit note held for partner selection, and a prior extraction that vanished from a case's current evidence association. The repairs retain every earlier envelope and native record: repeated bytes archive their new occurrence without replacing the existing economic event; old events read the exact retained extraction by ID; source-bound retail credit notes accept the printed walk-in designation; Luna's prompt uses the broad renovation project-materials family when the source says project materials; and the old note/letter action can be resolved by a later corrected classification. A read-only Luna probe chose account ID 355 for the construction material invoice after the prompt correction. Payroll's EMP-B amendment now links to the retained verified employee and parks on the absent base contract instead of falsely reporting an unknown employee. This does not prepare payroll: the account still has no native contracts or payslips, and contract/card prerequisites remain unresolved.

Strict fifth-email checkpoint (`campaigns/batch-39-repaired`) results: consulting **76**, retail **173**, construction **108**, payroll **94**, takeover **76**, international **129**, lending **77** matched fixture records. Each has zero missing/duplicate/mismatch, zero active failed handlers, zero unverified native settlement outcomes, download-verified current vault originals/artifacts/ledger values, an available reply, and no missing requested VAT/year-end artifact kinds. The checks are recorded in `/tmp/build-round5-checkpoint.log`. The full tenant-workflow/event-runtime JS suite passed **313 tests** (`/tmp/round5-full-js.log`); focused Python controller checks passed 9 tests. All later-round work and the final fresh seven-scenario regression remain outstanding. Jev request counts in the first fifth-email pass ranged from 318 to 1,167 per account; context retrieval and paged tax choices dominate invoice-heavy jobs. These are dispatch counts and reserved-budget estimates, not billed cost. No production tenant or real mailbox was touched.

## Rounds six through eight — retained-account completion

The same seven isolated native Odoo accounts were resumed from the preceding strict checkpoint, one email round at a time. Round six exposed a source-labelled surplus payment beside a separate invoice settlement, a domestic insurance VAT interpretation gap, bounded Jev errors, and an archive/re-extraction race. The invoice handler now selects a source-labelled settlement without silently allocating the surplus; GPT-6 Luna receives the installed native tax meanings and 2025 Luxembourg insurance exemption context; transient source unavailability parks on the immutable `document.archived` dependency. The lab's bounded Jev retries increased from one to three. The corrected sixth-email checkpoint is `campaigns/batch-40-repaired`, with matched records by scenario **103/229/146/127/100/170/101** (consulting/retail/construction/payroll/takeover/international/lending), zero missing/duplicate/mismatch, no active failed handlers, verified native settlement links, vault downloads and replies. The evidence is `/tmp/build-round6-checkpoint.log`.

Round seven's closing mail exposed report-intent confidence cutoffs and a final correspondence timeout on a 28 MB snapshot. A known annual request can now establish the mail's supported route despite an overlapping uncertain label, and mapped accounting attachments no longer fail solely because report wording is unclear. The final model reads a 0.3–0.6 MB faithful current-run event/attempt working set first, with the full snapshot retained; its outer timeouts now exceed the provider timeout, and an identical previously completed valid draft can be recovered after a provider/adapter interruption. Complete source statements with an explicitly empty transaction table are accepted as zero-movement source evidence even when Jev's confidence is low; native readback still verifies the empty statement and emits no payment batch. The seventh-email checkpoint `campaigns/batch-41-repaired` matched **106/230/148/128/101/171/103** records respectively, with the same strict checks and no active failures (`/tmp/build-round7-checkpoint.log`).

Round eight introduced late corrections. New `accounting.correction_requested` and `accounting.correction_context_recorded` kinds make supported credit/replacement work explicit and source-linked. A correction note that names a posted credit is finalized; independent stock, payroll, opening-classification and loan-maturity changes park as internal accounting gaps and are never represented as completed ledger adjustments. The loan amendment is now retained as supporting evidence, the payroll bonus correction reaches payroll and parks at its period-recovery boundary, and a corrected opening memo supersedes an older mistaken letter-action interpretation without altering either event envelope. Annual staff retrieval now examines workforce-relevant evidence rather than every invoice and bank number; absent evidence parks for the client instead of creating ambiguous internal failures. The eighth-email checkpoint `campaigns/batch-42-repaired` matched **107/231/151/129/102/174/104** records respectively, with zero active failed handlers and verified vault downloads, native links and replies (`/tmp/build-round8-checkpoint.log`). Pending correction and payroll gaps remain and must be described as such; fixture record equality alone is not semantic completion of those adjustments. The full JS suite passed **324 tests** and focused Python tests **38** at this point. The earlier Round 39 model label is historical; current read-only accounting interpretation uses `gpt-6-luna`, while final correspondence remains on Sol.
