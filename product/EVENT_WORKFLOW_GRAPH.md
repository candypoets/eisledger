# Event kinds, handlers and execution graph

Snapshot of the working tree on 2026-09-21: **85 event kinds, 57 handler registrations, 47 distinct registered handler functions, 28 terminal kinds**. This describes implementation wiring, not comprehensive accounting coverage or live validation.

Each graph node shows **kind → handler → execution dependencies → work performed**. The inventory below separately explains what the incoming kind means and what its handler does. An outcome-named kind is often the input to the *next* operation: `invoice.extracted`, for example, invokes counterparty resolution.

- **Purple / JEV**: typed semantic decisions through `ctx.ask` / `services.jev.ask`, currently `jev-1.13.0`. All handlers also run JavaScript. “Conditional” means only particular branches call the model.
- **Blue / JS + Odoo**: code calls native Odoo operations without a model decision. Odoo owns all calculations, rates, rounding and totals, including when JEV selects evidence or configuration.
- **Green / JS**: local routing, registry checks or files; no model decision. **Orange / Sol**: final prose via `gpt-5.6-sol`, bypassed for a cached reply or spam suppression. **Grey**: terminal fact with no handler. **Yellow**: runner/coordinator or adapter control, not an event kind.
- **Luna is not wired into these handlers.** There is no JEV-plus-Luna handler. Text/image preparation precedes event dispatch; the documented Luna visual fallback remains unconnected.
- Solid arrows are handler emissions, including conditional branches. Thick arrows are runner/coordinator control or adapter entry points. Dotted arrows illustrate selected wake/data dependencies; they are **not** child-event creation. This is a directed workflow graph, not a tree. Broad immutable wake subscriptions are deliberately not all drawn.
- POS catalog registrations wrap the named functions in `guarded(...)`; the diagram uses the meaningful inner function names. Invoice, credit-note and POS sale stages share implementations. Bank's `received`, `mapped`, `imported` belong specifically to `bank_events.mjs`.

```mermaid
flowchart TB
  %% Snapshot: 2026-09-21. Exactly 85 catalog event nodes.
  intake["Coordinator and JS runner<br/>Register evidence and enqueue intake events"]:::runner
  acct["JS runner: accounting loop<br/>Drain ready work and in-flight notifications"]:::runner
  vault["JS runner: vault loop<br/>Drain work; return to accounting on handoff"]:::runner
  delivery["Outer coordinator<br/>Deliver persisted reply unless suppressed"]:::runner
  adapter["Trusted preparation adapter<br/>Ledger-work handoff entry point<br/>Not emitted by current report handlers"]:::runner
  subgraph g0["Intake"]
    n00["email.received<br/>emailReceived<br/>JEV<br/>Classify intent and spam; emit document work and request gate"]:::jev
    n01["email.routed<br/>No handler<br/>Terminal<br/>Routing decisions persisted"]:::terminal
    n02["email.spam<br/>No handler<br/>Terminal<br/>Confirmed spam retained"]:::terminal
    n03["email.accounting_requested<br/>accountingRequested<br/>JS<br/>Check document outcomes and supported paths; park or flag gaps"]:::js
    n04["email.evidence_import<br/>evidenceImport<br/>JS<br/>Finalize healthy import or fail with manifest diagnostic"]:::js
    n05["tenant.context_verified<br/>No handler<br/>Terminal<br/>Runner records tenant and company context"]:::terminal
    n06["document.received<br/>documentReceived<br/>JEV<br/>Select kind, tenant relationship, completeness and evidenced period"]:::jev
    n07["document.classified<br/>documentClassified<br/>JS + files<br/>Archive source; admit typed accounting case or emit review and dating work"]:::js
    n08["document.archived<br/>No handler<br/>Terminal<br/>Source copy and archive provenance persisted"]:::terminal
    n09["document.review_required<br/>documentReview<br/>JS<br/>Fail with classification diagnostic for internal review"]:::js
    n10["document.period_required<br/>documentPeriod<br/>JS<br/>Read latest classification; park until evidenced dating exists"]:::js
    n11["document.period_resolved<br/>No handler<br/>Terminal<br/>Later classification establishes period"]:::terminal
  end
  subgraph g1["Invoices"]
    n12["invoice.received<br/>invoiceReceived<br/>JEV + Odoo<br/>Select source facts, direction, currency and one-line coverage"]:::jev
    n13["invoice.extracted<br/>invoiceCounterpartyStage<br/>JEV + Odoo<br/>Match counterparty; detect existing identical move and attach source"]:::jev
    n14["invoice.counterparty_resolved<br/>invoiceTreatmentStage<br/>JEV + Odoo<br/>Select installed account and tax using source evidence and account hierarchy"]:::jev
    n15["invoice.treatment_selected<br/>invoiceRecordStage<br/>JS + Odoo + files<br/>Recheck identity; create partner if needed and draft move; verify and attach source"]:::native
    n16["invoice.recorded<br/>invoicePostStage<br/>JEV + Odoo<br/>Resolve internal posting scope; post and verify or retain approved draft"]:::jev
    n17["invoice.posted<br/>No handler<br/>Terminal<br/>Posted move verified"]:::terminal
    n18["invoice.draft_approved<br/>No handler<br/>Terminal<br/>Verified move intentionally remains draft"]:::terminal
    n19["invoice.source_verified<br/>No handler<br/>Terminal<br/>Source verified against existing identical move"]:::terminal
    n20["invoice.reconciliation<br/>invoiceReconciliation<br/>JS + Odoo<br/>Select unique reference, currency and direction match; reconcile in Odoo; park partial balance"]:::native
    n21["invoice.reconciled<br/>No handler<br/>Terminal<br/>Move paid, reversed or fully reconciled"]:::terminal
  end
  subgraph g2["Credit notes"]
    n22["credit_note.received<br/>invoiceReceived<br/>JEV + Odoo<br/>Select source facts, direction, currency and one-line coverage"]:::jev
    n23["credit_note.extracted<br/>invoiceCounterpartyStage<br/>JEV + Odoo<br/>Match counterparty; detect existing identical move and attach source"]:::jev
    n24["credit_note.counterparty_resolved<br/>invoiceTreatmentStage<br/>JEV + Odoo<br/>Select installed account and tax using source evidence and account hierarchy"]:::jev
    n25["credit_note.treatment_selected<br/>invoiceRecordStage<br/>JS + Odoo + files<br/>Recheck identity; create partner if needed and draft move; verify and attach source"]:::native
    n26["credit_note.recorded<br/>invoicePostStage<br/>JEV + Odoo<br/>Resolve internal posting scope; post and verify or retain approved draft"]:::jev
    n27["credit_note.posted<br/>No handler<br/>Terminal<br/>Posted move verified"]:::terminal
    n28["credit_note.draft_approved<br/>No handler<br/>Terminal<br/>Verified move intentionally remains draft"]:::terminal
    n29["credit_note.source_verified<br/>No handler<br/>Terminal<br/>Source verified against existing identical move"]:::terminal
    n30["credit_note.reconciliation<br/>invoiceReconciliation<br/>JS + Odoo<br/>Select unique reference, currency and direction match; reconcile in Odoo; park partial balance"]:::native
    n31["credit_note.reconciled<br/>No handler<br/>Terminal<br/>Move paid, reversed or fully reconciled"]:::terminal
  end
  subgraph g3["POS sales"]
    n32["pos_receipt.received<br/>receiptReceived<br/>JEV + Odoo<br/>Classify sale versus exceptional operation"]:::jev
    n33["pos_receipt.extracted<br/>invoiceCounterpartyStage<br/>JEV + Odoo<br/>Match counterparty; detect existing identical move and attach source"]:::jev
    n34["pos_receipt.counterparty_resolved<br/>invoiceTreatmentStage<br/>JEV + Odoo<br/>Select installed account and tax using source evidence and account hierarchy"]:::jev
    n35["pos_receipt.treatment_selected<br/>invoiceRecordStage<br/>JS + Odoo + files<br/>Recheck identity; create partner if needed and draft move; verify and attach source"]:::native
    n36["pos_receipt.recorded<br/>invoicePostStage<br/>JEV + Odoo<br/>Resolve internal posting scope; post and verify or retain approved draft"]:::jev
    n37["pos_receipt.posted<br/>No handler<br/>Terminal<br/>Posted move verified"]:::terminal
    n38["pos_receipt.draft_approved<br/>No handler<br/>Terminal<br/>Verified move intentionally remains draft"]:::terminal
    n39["pos_receipt.source_verified<br/>No handler<br/>Terminal<br/>Source verified against existing identical move"]:::terminal
    n40["pos_receipt.classified<br/>receiptClassified<br/>JEV + Odoo<br/>Resolve economic origin and tender; extract invoice facts"]:::jev
  end
  subgraph g4["POS exceptions"]
    n41["pos_exception.received<br/>exceptionReceived<br/>JEV + Odoo<br/>Classify supported exception route"]:::jev
    n42["pos_exception.classified<br/>exceptionClassified<br/>JEV + Odoo<br/>Map exact source components and native identities"]:::jev
    n43["pos_exception.mapped<br/>exceptionMapped<br/>JEV + Odoo + files<br/>Execute native exception operation; attach evidence; retain reconciliation requests"]:::jev
    n44["pos_exception.recorded<br/>exceptionRecorded<br/>JS + Odoo<br/>Execute preserved native reconciliation requests"]:::native
    n45["pos_exception.reconciled<br/>exceptionReconciled<br/>JS + Odoo<br/>Verify movements, sale residuals, credit note and retained cash where applicable"]:::native
    n46["pos_exception.completed<br/>No handler<br/>Terminal<br/>Exceptional POS outcome verified"]:::terminal
  end
  subgraph g5["POS settlements"]
    n47["pos_receipt.settlement<br/>settlementReceived<br/>JEV conditional + Odoo<br/>Resume tender if needed; select cash evidence with JEV or card advice by reference"]:::jev
    n48["pos_settlement.sources_selected<br/>settlementSources<br/>JEV + Odoo<br/>Map cash or card source literals, accounts and counterpart identities into checkpoint"]:::jev
    n49["pos_settlement.planned<br/>settlementPlanned<br/>JS + Odoo<br/>Record or reuse native movements and verify read-back"]:::native
    n50["pos_settlement.recorded<br/>settlementRecorded<br/>JS + Odoo<br/>Reconcile counterpart items; verify sale and movement outcomes"]:::native
    n51["pos_settlement.completed<br/>No handler<br/>Terminal<br/>Settlement verified with record provenance"]:::terminal
  end
  subgraph g6["Bank import"]
    n52["bank_statement.received<br/>received<br/>JEV + Odoo<br/>Map statement columns, currency and bank journal identity"]:::jev
    n53["bank_statement.mapped<br/>mapped<br/>JEV + Odoo<br/>Select statement balance literals; import and verify rows; emit payment batch"]:::jev
    n54["bank_statement.imported<br/>imported<br/>JEV conditional + Odoo<br/>Verify native source balances; retry missing statement evidence through bankImport"]:::jev
    n55["bank_statement.completed<br/>No handler<br/>Terminal<br/>Rows and native statement source balances verified"]:::terminal
    n56["payments.updated<br/>No handler<br/>Terminal<br/>Imported payment record IDs available"]:::terminal
  end
  subgraph g7["Payroll"]
    n57["payroll_inputs.received<br/>payrollReceived<br/>JEV + Odoo<br/>Read native schema; extract facts and resolve company and employee"]:::jev
    n58["payroll.identity_resolved<br/>payrollIdentityResolved<br/>JS + Odoo<br/>Create source-backed employee if NEW and verify; otherwise reuse"]:::native
    n59["payroll.employee_recorded<br/>payrollEmployeeRecorded<br/>JEV + Odoo + files<br/>Resolve contract, tax card, structure and calendar; compile source-backed operations; verify archives"]:::jev
    n60["payroll.configuration_resolved<br/>payrollConfigurationResolved<br/>JS<br/>Enqueue first input operation or posting configuration if none"]:::js
    n61["payroll.input_requested<br/>payrollInputRequested<br/>JS + Odoo<br/>Execute and verify one mutation; persist result and enqueue next index"]:::native
    n62["payroll.posting_configuration_requested<br/>payrollPostingConfigurationRequested<br/>JEV + Odoo<br/>Select or create supported accounts and journal; write and verify configuration"]:::jev
    n63["payroll.period_requested<br/>payrollPeriodRequested<br/>JEV conditional + Odoo<br/>Refresh facts if sources changed; validate hours and dates; ensure and inspect native case"]:::jev
    n64["payroll.payslip_requested<br/>payrollPayslipRequested<br/>JS + Odoo<br/>Create or recover payslip; verify source inputs before and after onchange"]:::native
    n65["payroll.preparation_requested<br/>payrollPreparationRequested<br/>JS + Odoo<br/>Call prepare_maximally; verify native attempt identity and calculated outputs"]:::native
    n66["payroll.review_package_requested<br/>payrollReviewPackageRequested<br/>JS + Odoo<br/>Check review readiness; build and verify native review package"]:::native
    n67["payroll.prepared<br/>No handler<br/>Terminal<br/>Native payroll preparation and review package verified"]:::terminal
  end
  subgraph g8["Vault and reporting"]
    n68["accounting.settled<br/>accountingSettled<br/>JS<br/>Enqueue unmatched review and vault plan"]:::js
    n69["vault.unmatched_review<br/>unmatchedReview<br/>JS + Odoo + files<br/>Read all unreconciled bank lines and publish current finding JSON"]:::native
    n70["bank.unmatched_finding<br/>No handler<br/>Terminal<br/>Current unmatched lines and artifact recorded"]:::terminal
    n71["vault.plan<br/>vaultPlan<br/>JS<br/>Select payroll exports and requested, due-policy or prior report scopes"]:::js
    n72["vault.scope_requested<br/>vaultScope<br/>JEV conditional + Odoo<br/>Select evidenced existing period if no trusted ID or values; validate inputs and fingerprint ledger"]:::jev
    n73["vault.scope_resolved<br/>No handler<br/>Terminal<br/>Exact report scope and ledger fingerprint persisted"]:::terminal
    n74["vault.report_requested<br/>reportRequested<br/>JS + Odoo<br/>Recover or create tenant draft; check ledger fingerprint; call action_compute"]:::native
    n75["vault.report_computed<br/>reportComputed<br/>JS + Odoo<br/>Generate native VAT XML/PDF or annual package/PDFs; verify filing version"]:::native
    n76["vault.report_export<br/>reportExport<br/>JS + Odoo + files<br/>Recheck ledger and owner; validate hashes and PDF header; publish immutable files"]:::native
    n77["vault.payroll_export<br/>payrollExport<br/>JS + Odoo + files<br/>Export native payslip and review artifacts"]:::native
    n78["vault.artifact_published<br/>No handler<br/>Terminal<br/>Artifact paths, hashes and native provenance recorded"]:::terminal
    n79["vault.ledger_work_required<br/>ledgerWorkRequired<br/>JS<br/>Validate allowed kind and evidence; enqueue accounting work for runner handoff"]:::js
    n80["vault.settled<br/>No handler<br/>Terminal<br/>Runner established accounting and vault fixed point"]:::terminal
    n81["accounting.configuration_updated<br/>No handler<br/>Terminal<br/>Configuration-change notification contract"]:::terminal
    n82["accounting.ledger_adjusted<br/>No handler<br/>Terminal<br/>Ledger-adjustment notification contract"]:::terminal
  end
  subgraph g9["Correspondence"]
    n83["correspondence.requested<br/>correspondenceRequested<br/>Sol + JS + files<br/>Read durable snapshot; draft via Sol or reuse reply; validate request IDs and persist artifact"]:::sol
    n84["correspondence.drafted<br/>No handler<br/>Terminal<br/>Reply artifact or spam suppression persisted"]:::terminal
  end
  n12 --> n13
  n13 --> n14
  n14 --> n15
  n15 --> n16
  n13 -->|"existing identical move"| n19
  n16 --> n17
  n16 --> n18
  n20 --> n21
  n16 -->|"if posted"| n20
  n13 -->|"if existing move posted"| n20
  n22 --> n23
  n23 --> n24
  n24 --> n25
  n25 --> n26
  n23 -->|"existing identical move"| n29
  n26 --> n27
  n26 --> n28
  n30 --> n31
  n26 -->|"if posted"| n30
  n23 -->|"if existing move posted"| n30
  n32 --> n40
  n40 --> n33
  n32 -->|"exception route"| n42
  n33 --> n34
  n34 --> n35
  n35 --> n36
  n33 -->|"existing identical move"| n39
  n36 --> n37
  n36 --> n38
  n36 -->|"if posted"| n47
  n33 -->|"if existing move posted"| n47
  n41 --> n42
  n42 --> n43
  n43 --> n44
  n44 --> n45
  n45 --> n46
  n47 --> n48
  n48 --> n49
  n49 --> n50
  n50 --> n51
  n52 --> n53
  n53 --> n54
  n54 --> n55
  n53 -->|"when rows exist"| n56
  n57 --> n58
  n58 --> n59
  n59 --> n60
  n60 --> n61
  n61 --> n62
  n62 --> n63
  n63 --> n64
  n64 --> n65
  n65 --> n66
  n66 --> n67
  n60 -->|"empty input plan"| n62
  n61 -->|"next operation"| n61
  n68 --> n69
  n68 --> n71
  n69 --> n70
  n71 -->|"verified payroll"| n77
  n71 -->|"requested or prior scopes"| n72
  n72 --> n73
  n72 --> n74
  n74 --> n75
  n75 --> n76
  n76 --> n78
  n77 --> n78
  n79 -->|"evidenced handoff"| n12
  n79 -->|"evidenced handoff"| n22
  n79 -->|"evidenced handoff"| n41
  n79 -->|"evidenced handoff"| n57
  n83 --> n84
  n00 --> n01
  n00 -->|"confirmed spam"| n02
  n00 -->|"accounting or uncertain intent"| n03
  n00 -->|"non-spam attachments"| n06
  n06 --> n07
  n07 --> n08
  n07 --> n09
  n07 --> n10
  n10 -->|"later evidenced period"| n11
  n07 -->|"admitted source kind"| n12
  n07 -->|"admitted source kind"| n22
  n07 -->|"admitted source kind"| n32
  n07 -->|"admitted source kind"| n41
  n07 -->|"admitted source kind"| n52
  n07 -->|"admitted source kind"| n57
  n56 -.->|"wake existing work"| n20
  n56 -.->|"wake existing work"| n30
  n56 -.->|"wake existing work"| n47
  intake ==>|"runner enqueue"| n00
  intake ==>|"runner enqueue"| n04
  intake ==>|"runner enqueue"| n05
  intake ==> acct
  acct ==>|"genuine fixed point, not all cases successful"| n68
  n68 ==> vault
  vault ==>|"both phases drained"| n80
  adapter ==>|"adapter enqueue contract"| n79
  n79 ==>|"runner resumes accounting"| acct
  n80 ==>|"runner enqueues outside both loops"| n83
  n84 ==> delivery
  n67 -.->|"selected by plan, not parent emission"| n77
  classDef terminal fill:#f1f5f9,stroke:#64748b,color:#0f172a
  classDef jev fill:#ede9fe,stroke:#7c3aed,color:#2e1065
  classDef native fill:#dbeafe,stroke:#2563eb,color:#172554
  classDef js fill:#dcfce7,stroke:#16a34a,color:#14532d
  classDef sol fill:#ffedd5,stroke:#ea580c,color:#431407
  classDef runner fill:#fef9c3,stroke:#a16207,color:#422006
```

The accounting fixed point means no dispatchable accounting work or in-flight notifications remain; parked and failed cases may still exist. Dispatch/handoff limits produce an incomplete run, never settlement. The runner then drains vault work and requests correspondence outside both loops. Terminal outcomes do not execute successors themselves: for example, `invoiceRecordStage` emits `invoice.recorded`, and its posting handler emits both `invoice.posted` and `invoice.reconciliation` when posting succeeds.

`vault.ledger_work_required` is an implemented adapter entry point; the current report handlers do not themselves emit it. `accounting.configuration_updated` and `accounting.ledger_adjusted` are registered terminal notification kinds, without an ordinary production emitter in the handlers inspected. They are intentionally shown without fabricated producer edges.

The topology covers intake, invoices/credit notes, POS, bank import, payroll, VAT/annual report preparation, artifacts and correspondence. It does **not** establish complete accounting coverage: invoice extraction explicitly requires supported one-line coverage; correction requests can fail with `correction_request_requires_dedicated_path`; unsupported source shapes and Odoo capabilities remain exceptions. Bank import does not reconcile, and statement source-balance verification does not prove the ledger opening entry. External filing and salary/payment authorization remain human-reviewed acts outside this graph.

Inventory: every registered kind appears once below. “Terminal” means the runtime finalizes the event without dispatching a handler, not necessarily that the whole business case is complete.

| Kind | Meaning of the incoming event | Handler | Uses | Handler action |
|---|---|---|---|---|
| `email.received` | Inbound message ready for triage | `emailReceived` | JEV | Classify intent and spam; emit document work and request gate |
| `email.routed` | Routing decisions persisted | — | Terminal | No handler |
| `email.spam` | Confirmed spam retained | — | Terminal | No handler; correspondence suppresses delivery |
| `email.accounting_requested` | Accounting intent awaits supported processing | `accountingRequested` | JS | Check document outcomes and supported paths; park or flag gaps |
| `email.evidence_import` | Manifest health recorded by runner | `evidenceImport` | JS | Finalize healthy import or fail with manifest diagnostic |
| `tenant.context_verified` | Runner records tenant and company context | — | Terminal | No handler |
| `document.received` | Source extraction ready for classification | `documentReceived` | JEV | Select kind, tenant relationship, completeness and evidenced period |
| `document.classified` | Classification available | `documentClassified` | JS + files | Archive source; admit typed accounting case or emit review and dating work |
| `document.archived` | Source copy and archive provenance persisted | — | Terminal | No handler |
| `document.review_required` | Classification has an unresolved reason | `documentReview` | JS | Fail with classification diagnostic for internal review |
| `document.period_required` | Source fiscal year or payroll period missing | `documentPeriod` | JS | Read latest classification; park until evidenced dating exists |
| `document.period_resolved` | Later classification establishes period | — | Terminal | No handler |
| `invoice.received` | Source admitted for accounting | `invoiceReceived` | JEV + Odoo | Select source facts, direction, currency and one-line coverage |
| `invoice.extracted` | Exact source facts selected | `invoiceCounterpartyStage` | JEV + Odoo | Match counterparty; detect existing identical move and attach source |
| `invoice.counterparty_resolved` | Partner identity resolved | `invoiceTreatmentStage` | JEV + Odoo | Select installed account and tax using source evidence and account hierarchy |
| `invoice.treatment_selected` | Account and tax selected | `invoiceRecordStage` | JS + Odoo + files | Recheck identity; create partner if needed and draft move; verify and attach source |
| `invoice.recorded` | Draft move recorded and verified | `invoicePostStage` | JEV + Odoo | Resolve internal posting scope; post and verify or retain approved draft |
| `invoice.posted` | Posted move verified | — | Terminal | No handler |
| `invoice.draft_approved` | Verified move intentionally remains draft | — | Terminal | No handler |
| `invoice.source_verified` | Source verified against existing identical move | — | Terminal | No handler |
| `invoice.reconciliation` | Posted move needs payment matching | `invoiceReconciliation` | JS + Odoo | Select unique reference, currency and direction match; reconcile in Odoo; park partial balance |
| `invoice.reconciled` | Move paid, reversed or fully reconciled | — | Terminal | No handler |
| `credit_note.received` | Source admitted for accounting | `invoiceReceived` | JEV + Odoo | Select source facts, direction, currency and one-line coverage |
| `credit_note.extracted` | Exact source facts selected | `invoiceCounterpartyStage` | JEV + Odoo | Match counterparty; detect existing identical move and attach source |
| `credit_note.counterparty_resolved` | Partner identity resolved | `invoiceTreatmentStage` | JEV + Odoo | Select installed account and tax using source evidence and account hierarchy |
| `credit_note.treatment_selected` | Account and tax selected | `invoiceRecordStage` | JS + Odoo + files | Recheck identity; create partner if needed and draft move; verify and attach source |
| `credit_note.recorded` | Draft move recorded and verified | `invoicePostStage` | JEV + Odoo | Resolve internal posting scope; post and verify or retain approved draft |
| `credit_note.posted` | Posted move verified | — | Terminal | No handler |
| `credit_note.draft_approved` | Verified move intentionally remains draft | — | Terminal | No handler |
| `credit_note.source_verified` | Source verified against existing identical move | — | Terminal | No handler |
| `credit_note.reconciliation` | Posted move needs payment matching | `invoiceReconciliation` | JS + Odoo | Select unique reference, currency and direction match; reconcile in Odoo; park partial balance |
| `credit_note.reconciled` | Move paid, reversed or fully reconciled | — | Terminal | No handler |
| `pos_receipt.received` | POS source admitted | `receiptReceived` | JEV + Odoo | Classify sale versus exceptional operation |
| `pos_receipt.extracted` | Exact source facts selected | `invoiceCounterpartyStage` | JEV + Odoo | Match counterparty; detect existing identical move and attach source |
| `pos_receipt.counterparty_resolved` | Partner identity resolved | `invoiceTreatmentStage` | JEV + Odoo | Select installed account and tax using source evidence and account hierarchy |
| `pos_receipt.treatment_selected` | Account and tax selected | `invoiceRecordStage` | JS + Odoo + files | Recheck identity; create partner if needed and draft move; verify and attach source |
| `pos_receipt.recorded` | Draft move recorded and verified | `invoicePostStage` | JEV + Odoo | Resolve internal posting scope; post and verify or retain approved draft |
| `pos_receipt.posted` | Posted move verified | — | Terminal | No handler |
| `pos_receipt.draft_approved` | Verified move intentionally remains draft | — | Terminal | No handler |
| `pos_receipt.source_verified` | Source verified against existing identical move | — | Terminal | No handler |
| `pos_receipt.classified` | POS sale route selected | `receiptClassified` | JEV + Odoo | Resolve economic origin and tender; extract invoice facts |
| `pos_exception.received` | Exceptional POS source admitted | `exceptionReceived` | JEV + Odoo | Classify supported exception route |
| `pos_exception.classified` | Exception route known | `exceptionClassified` | JEV + Odoo | Map exact source components and native identities |
| `pos_exception.mapped` | Source-backed operation inputs mapped | `exceptionMapped` | JEV + Odoo + files | Execute native exception operation; attach evidence; retain reconciliation requests |
| `pos_exception.recorded` | Native exception records available | `exceptionRecorded` | JS + Odoo | Execute preserved native reconciliation requests |
| `pos_exception.reconciled` | Reconciliation calls completed | `exceptionReconciled` | JS + Odoo | Verify movements, sale residuals, credit note and retained cash where applicable |
| `pos_exception.completed` | Exceptional POS outcome verified | — | Terminal | No handler |
| `pos_receipt.settlement` | Posted sale awaits tender settlement | `settlementReceived` | JEV conditional + Odoo | Resume tender if needed; select cash evidence with JEV or card advice by reference |
| `pos_settlement.sources_selected` | Settlement sources selected | `settlementSources` | JEV + Odoo | Map cash or card source literals, accounts and counterpart identities into checkpoint |
| `pos_settlement.planned` | Native settlement plan available | `settlementPlanned` | JS + Odoo | Record or reuse native movements and verify read-back |
| `pos_settlement.recorded` | Settlement movements recorded | `settlementRecorded` | JS + Odoo | Reconcile counterpart items; verify sale and movement outcomes |
| `pos_settlement.completed` | Settlement verified with record provenance | — | Terminal | No handler |
| `bank_statement.received` | Bank source admitted | `received` | JEV + Odoo | Map statement columns, currency and bank journal identity |
| `bank_statement.mapped` | Rows and journal mapped | `mapped` | JEV + Odoo | Select statement balance literals; import and verify rows; emit payment batch |
| `bank_statement.imported` | Import outcomes await statement verification | `imported` | JEV conditional + Odoo | Verify native source balances; retry missing statement evidence through bankImport |
| `bank_statement.completed` | Rows and native statement source balances verified | — | Terminal | No handler; does not assert payment reconciliation |
| `payments.updated` | Imported payment record IDs available | — | Terminal | No handler; wakes subscribed matching work |
| `payroll_inputs.received` | Payroll source and support documents admitted | `payrollReceived` | JEV + Odoo | Read native schema; extract facts and resolve company and employee |
| `payroll.identity_resolved` | Employee identity resolved | `payrollIdentityResolved` | JS + Odoo | Create source-backed employee if NEW and verify; otherwise reuse |
| `payroll.employee_recorded` | Employee ready for payroll setup | `payrollEmployeeRecorded` | JEV + Odoo + files | Resolve contract, tax card, structure and calendar; compile source-backed operations; verify archives |
| `payroll.configuration_resolved` | Payroll input operation plan compiled | `payrollConfigurationResolved` | JS | Enqueue first input operation or posting configuration if none |
| `payroll.input_requested` | One compiled payroll input operation ready | `payrollInputRequested` | JS + Odoo | Execute and verify one mutation; persist result and enqueue next index |
| `payroll.posting_configuration_requested` | Input plan complete; posting setup needed | `payrollPostingConfigurationRequested` | JEV + Odoo | Select or create supported accounts and journal; write and verify configuration |
| `payroll.period_requested` | Posting setup available; payroll period needed | `payrollPeriodRequested` | JEV conditional + Odoo | Refresh facts if sources changed; validate hours and dates; ensure and inspect native case |
| `payroll.payslip_requested` | Native payroll case established | `payrollPayslipRequested` | JS + Odoo | Create or recover payslip; verify source inputs before and after onchange |
| `payroll.preparation_requested` | Payslip inputs verified | `payrollPreparationRequested` | JS + Odoo | Call prepare_maximally; verify native attempt identity and calculated outputs |
| `payroll.review_package_requested` | Native preparation succeeded | `payrollReviewPackageRequested` | JS + Odoo | Check review readiness; build and verify native review package |
| `payroll.prepared` | Native payroll preparation and review package verified | — | Terminal | No handler; files export in vault phase |
| `accounting.settled` | Runner established accounting fixed point | `accountingSettled` | JS | Enqueue unmatched review and vault plan |
| `vault.unmatched_review` | Consolidated unmatched-bank review requested | `unmatchedReview` | JS + Odoo + files | Read all unreconciled bank lines and publish current finding JSON |
| `bank.unmatched_finding` | Current unmatched lines and artifact recorded | — | Terminal | No handler; not a claim that every line lacks an invoice |
| `vault.plan` | Artifacts need planning after accounting drain | `vaultPlan` | JS | Select payroll exports and requested, due-policy or prior report scopes |
| `vault.scope_requested` | Report type needs precise native scope | `vaultScope` | JEV conditional + Odoo | Select evidenced existing period if no trusted ID or values; validate inputs and fingerprint ledger |
| `vault.scope_resolved` | Exact report scope and ledger fingerprint persisted | — | Terminal | No handler |
| `vault.report_requested` | Scoped report preparation requested | `reportRequested` | JS + Odoo | Recover or create tenant draft; check ledger fingerprint; call action_compute |
| `vault.report_computed` | Native report compute completed | `reportComputed` | JS + Odoo | Generate native VAT XML/PDF or annual package/PDFs; verify filing version |
| `vault.report_export` | Native filing version ready for export | `reportExport` | JS + Odoo + files | Recheck ledger and owner; validate hashes and PDF header; publish immutable files |
| `vault.payroll_export` | Verified payroll preparation selected for export | `payrollExport` | JS + Odoo + files | Export native payslip and review artifacts |
| `vault.artifact_published` | Artifact paths, hashes and native provenance recorded | — | Terminal | No handler |
| `vault.ledger_work_required` | Trusted adapter requests evidenced accounting work | `ledgerWorkRequired` | JS | Validate allowed kind and evidence; enqueue accounting work for runner handoff |
| `vault.settled` | Runner established accounting and vault fixed point | — | Terminal | No handler |
| `accounting.configuration_updated` | Configuration-change notification contract | — | Terminal | No handler; no ordinary production emitter found in current handlers |
| `accounting.ledger_adjusted` | Ledger-adjustment notification contract | — | Terminal | No handler; no ordinary production emitter found in current handlers |
| `correspondence.requested` | Both loops drained; reply drafting requested | `correspondenceRequested` | Sol + JS + files | Read durable snapshot; draft via Sol or reuse reply; validate request IDs and persist artifact |
| `correspondence.drafted` | Reply artifact or spam suppression persisted | — | Terminal | No handler; outer coordinator delivers permitted reply |

Source map:

- [Authoritative catalog](../packages/tenant-workflows/event_catalog.mjs), [dispatch contract](../packages/workflow-runtime/events.mjs), [runner and phase boundaries](../packages/tenant-workflows/engine.mjs).
- [Mail handlers](../packages/tenant-workflows/mail_events.mjs), [document handlers](../packages/tenant-workflows/document_events.mjs), [classification](../packages/tenant-workflows/document_intake.mjs).
- [Invoice/credit-note handlers](../packages/tenant-workflows/accounting_events.mjs), [invoice operations](../packages/tenant-workflows/accounting/workflows/invoice.mjs), [POS handlers](../packages/tenant-workflows/pos_events.mjs).
- [Bank handlers](../packages/tenant-workflows/bank_events.mjs), [bank mapping/import](../packages/tenant-workflows/accounting/workflows/bank_rows.mjs), [statement evidence](../packages/tenant-workflows/accounting/workflows/bank_statement.mjs).
- [Payroll handlers](../packages/tenant-workflows/payroll_events.mjs), [payroll execution](../packages/tenant-workflows/payroll_execution.mjs).
- [Vault handlers](../packages/tenant-workflows/vault_events.mjs), [correspondence handler](../packages/tenant-workflows/correspondence_events.mjs).
- [JEV adapter and model](../packages/tenant-workflows/jev.mjs), [production service wiring](../packages/tenant-workflows/run.mjs), [Sol correspondence command](../src/eisledger/tenant_workflow.py).

The standalone [Mermaid source](EVENT_WORKFLOW_GRAPH.mmd) contains the same single graph for Mermaid-compatible editors. The graph and inventory were checked against the loaded catalog for kind coverage, terminal status and named handler registrations; conditional model usage was traced through the handler helpers.
