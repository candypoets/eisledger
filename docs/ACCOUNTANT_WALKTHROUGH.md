# Eisledger — Accountant’s workflow walkthrough

Branch: worktree/jev; base commit: ab11c5c050d84291919bb4f97684a142992efca3. Includes working-tree changes.

Reviewed source snapshot: b4fe3d0d398835bc901fda056c4ce9c388e765a6d4e990cda063bff29ce5c281. Built 2026-09-19T04:44:47.997Z.

Open index.html through the local HTTP server or docs.eisledger.com for the interactive canvas. Each graph has clickable decisions, evidence explanations and review notes.

## How to read coverage

**Tenant workflow:** connected to the current tenant runner. **Experimental:** executable bounded handlers or mechanisms outside that runner. **Declared only:** workflow contracts, not a general executable adapter. These labels are not claims of accounting certification or live acceptance.

The tenant runner currently performs intake, archive and correspondence, with an explicit accounting-execution integration gap. Odoo owns all calculations. External filing, authority submission and salary payment require human review and remain outside agent authority.

The diagrams describe reviewed business branches and significant stopping conditions. Side-panel detail supplies the conditions behind condensed graph nodes. Technical source references and the retained state-machine document provide implementation detail; this walkthrough is not proof of exhaustive accounting coverage.

## Contents
- [The whole journey](#overview)
- [Email routing](#mail)
- [Read and classify a document](#intake)
- [Which year and period?](#dating)
- [Archive, readiness and resends](#archive)
- [What do we tell the client?](#correspondence)
- [Accounting workflow map](#accounting)
- [Invoice or credit note](#invoice)
- [Account and VAT selection](#invoice-treatment)
- [POS: sale or payment event?](#pos)
- [Record a sale; resolve its payment later](#pos-sale)
- [Ordinary card settlement](#card)
- [Ordinary cash receipt and deposit](#cash)
- [Shared gates for POS exceptions](#pos-inputs)
- [Split tender and partial payment](#payments)
- [Refunds and chargebacks](#refunds)
- [Grouped, adjusted and FX settlements](#complex-settlement)
- [Cash counts, retained float and grouped deposits](#cash-exceptions)
- [Which bank account and journal?](#bank-identity)
- [Bank statements and reconciliation](#bank)
- [Payroll: facts and record matching](#payroll)
- [Payroll: configuration, calculation and package](#payroll-prepare)
- [Periodic VAT preparation](#vat)
- [Annual VAT and annual accounts](#annual)
- [Assets, loans and closing adjustments](#journals)
- [Authority evidence and payroll documents](#authority)
- [Late evidence, corrections and interruption](#recovery)
- [How automatic bank matching decides](#bank-rules)
- [Statement balances and reuse](#bank-balances)

<a id="overview"></a>

## The whole journey

**Tenant workflow** · Follow what happens to a client email today. Open the accounting map to inspect the experimental work that is not yet connected to this tenant entry point.

```mermaid
flowchart TB
  mail["Client sends an email"]:::start
  route{"What kind of message is it? ↗"}:::decision
  spam["Retain spam; send no reply"]:::stop
  intake["Read and classify each document ↗"]:::action
  archive["Archive supported evidence ↗"]:::action
  gap["Accounting execution is not connected ↗"]:::gap
  snapshot["Collect current results and blockers"]:::action
  reply["Prepare the client response ↗"]:::action
  mail --> route
  route -->|"Spam only"| spam
  route -->|"Accounting or attachments"| intake
  route -->|"Other or uncertain message"| snapshot
  intake --> archive
  archive -->|"Requested accounting work"| gap
  archive -->|"Intake findings"| snapshot
  gap --> snapshot
  snapshot --> reply
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Client sends an email

The message and its attachments belong to one verified tenant. Originals are retained; the same message identity cannot silently acquire different content.

- Next → What kind of message is it?

#### What kind of message is it?

Attachments or a supported accounting intent enter accounting intake. Mixed messages are allowed. Uncertain intent stays in internal review.

[Open related workflow: Email routing](#mail)

- Spam only → Retain spam; send no reply
- Accounting or attachments → Read and classify each document
- Other or uncertain message → Collect current results and blockers

#### Retain spam; send no reply

Spam is suppressed only when there is no accounting intent or attachment and the routing answers are decisive.

#### Read and classify each document

Preserve the original, inspect extracted text, establish company relationship, category and period.

[Open related workflow: Read and classify a document](#intake)

- Next → Archive supported evidence

#### Archive supported evidence

Publication does not mean the document has been booked. Unclear documents may be archived under needs_review; unrelated documents remain private.

[Open related workflow: Archive, readiness and resends](#archive)

- Requested accounting work → Accounting execution is not connected
- Intake findings → Collect current results and blockers

#### Accounting execution is not connected

The tenant runner records accounting_execution_adapter_required. It does not invoke the experimental invoice, payroll, bank or filing executors. This is internal work, never a request for the client to provide a software capability.

[Open related workflow: Accounting workflow map](#accounting)

- Next → Collect current results and blockers

#### Collect current results and blockers

Include older cases as well as this email. Only current client-owned blockers with an explicit request become client questions.

- Next → Prepare the client response

#### Prepare the client response

The correspondent reads persisted findings, acknowledges what happened and asks only supported questions. It cannot perform accounting. Draft retention and actual delivery are separate.

[Open related workflow: What do we tell the client?](#correspondence)

### Cases to challenge

- A perfectly readable invoice is archived, but this tenant entry point does not post it.
- A request for a VAT return cannot be described as a completed return.
- An older unresolved client request must appear in the next relevant reply.

### Implementation references

- packages/tenant-workflows/engine.mjs — SHA-256 82641f78524149e1c3056c8a0c545d650f9a437046ae6b45af3fca42fc503fd3
- src/eisledger/tenant_workflow.py — SHA-256 a848f221364a9e879fccd4d67786e6e3a42b6148c8afccd32088ae3097bd081a
- product/TENANT_WORKFLOW_MIGRATION.md — SHA-256 8870c19afa4755158f7810723bb893b45f6385f7d500a9a961219ae5626e3e05

<a id="mail"></a>

## Email routing

**Tenant workflow** · An accounting question, a new document and a reply to an earlier question can coexist in the same email.

```mermaid
flowchart TB
  start["Read retained message and attachment list"]:::start
  size{"Can the message be assessed in one packet?"}:::decision
  questions["Assess four independent questions"]:::action
  accounting{"Any attachment or positive accounting answer?"}:::decision
  work["Intake documents; retain accounting execution gap ↗"]:::gap
  unclear{"Any uncertain answer?"}:::decision
  review["Internal routing review"]:::review
  spam{"Is the message spam?"}:::decision
  suppress["No outbound reply"]:::stop
  reply["Prepare correspondence snapshot ↗"]:::action
  start --> size
  size -->|"Yes"| questions
  size -->|"No"| review
  questions --> accounting
  accounting -->|"Yes"| work
  accounting -->|"No"| unclear
  unclear -->|"Yes"| review
  unclear -->|"No"| spam
  spam -->|"Yes"| suppress
  spam -->|"No"| reply
  review --> reply
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Read retained message and attachment list

Use the tenant company context. Email content is evidence, not authority to change the system rules.

- Next → Can the message be assessed in one packet?

#### Can the message be assessed in one packet?

The routing packet has a 12,000-byte limit. Larger context needs focused retrieval; it is not silently truncated.

- Yes → Assess four independent questions
- No → Internal routing review

#### Assess four independent questions

Does it request accounting work or supply facts? Ask an accounting question? Answer an earlier evidence request? Consist only of spam? Boolean probabilities at least 0.90 mean yes; at most 0.10 mean no; intermediate or invalid responses are uncertain.

- Next → Any attachment or positive accounting answer?

#### Any attachment or positive accounting answer?

Any attachment is sufficient to enter accounting intake, even if the body resembles advertising.

- Yes → Intake documents; retain accounting execution gap
- No → Any uncertain answer?

#### Intake documents; retain accounting execution gap

The accounting route reaches a requested-work blocker because durable accounting adapters are not connected. Questions and evidence replies also take this route.

[Open related workflow: Read and classify a document](#intake)

#### Any uncertain answer?

Uncertainty is checked before classifying a message as spam or ordinary correspondence.

- Yes → Internal routing review
- No → Is the message spam?

#### Internal routing review

Oversize context, uncertain intent or model failure is internal review. A failure does not silently invoke an alternative accountant.

- Next → Prepare correspondence snapshot

#### Is the message spam?

This question matters only after accounting intent, attachments and uncertainty have been excluded.

- Yes → No outbound reply
- No → Prepare correspondence snapshot

#### No outbound reply

Retain the message and suppress correspondence for the spam route.

#### Prepare correspondence snapshot

Ordinary correspondence and uncertain routing can still produce a snapshot and reply.

[Open related workflow: What do we tell the client?](#correspondence)

### Cases to challenge

- Advertising with an invoice attached still goes through accounting intake.
- A long message requires internal handling, not an invented client question.

### Implementation references

- packages/tenant-workflows/engine.mjs — SHA-256 82641f78524149e1c3056c8a0c545d650f9a437046ae6b45af3fca42fc503fd3

<a id="intake"></a>

## Read and classify a document

**Tenant workflow** · Classification identifies what a document appears to be. It does not establish the accounting treatment or prove all pages are visually complete.

```mermaid
flowchart TB
  source["Retain and verify the original"]:::start
  valid{"Original and document boundary valid?"}:::decision
  extract{"Usable extraction without blocking warnings?"}:::decision
  packet{"Fits the classification context?"}:::decision
  classify["Choose category, company scope and completeness ↗"]:::action
  confidence{"All classification choices supported?"}:::decision
  scope{"Does it concern this company?"}:::decision
  single{"One textually complete document?"}:::decision
  known{"Recognized category?"}:::decision
  visual{"Does it have embedded text?"}:::decision
  ready["Proceed to dating and archive ↗"]:::action
  review["Retain under review ↗"]:::review
  private["Keep unrelated source private"]:::stop
  import["Record import or integrity failure"]:::review
  source --> valid
  valid -->|"Yes"| extract
  valid -->|"No"| import
  extract -->|"Yes"| packet
  extract -->|"No"| review
  packet -->|"Yes"| classify
  packet -->|"No"| review
  classify --> confidence
  confidence -->|"Yes"| scope
  confidence -->|"No"| review
  scope -->|"Unrelated"| private
  scope -->|"Unclear"| review
  scope -->|"This company"| single
  single -->|"Yes"| known
  single -->|"No or unclear"| review
  known -->|"Yes"| visual
  known -->|"No"| review
  visual -->|"Yes"| ready
  visual -->|"OCR only"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Retain and verify the original

The attachment must match the trusted extraction manifest, source hash and size. Extraction artifacts must belong to this job.

- Next → Original and document boundary valid?

#### Original and document boundary valid?

Exactly one document evidence source is required per classification case. Tampered originals, manifest mismatch and invalid evidence boundaries stop dependent work.

- Yes → Usable extraction without blocking warnings?
- No → Record import or integrity failure

#### Usable extraction without blocking warnings?

Processed status and nonempty text are required. Complete OCR may waive the empty-embedded-text warning, but not other warnings.

- Yes → Fits the classification context?
- No → Retain under review

#### Fits the classification context?

Classification packets above 12,000 bytes require focused retrieval. No silent truncation.

- Yes → Choose category, company scope and completeness
- No → Retain under review

#### Choose category, company scope and completeness

Category choices: sales invoices, purchase invoices, small-expense receipts, bank statements, payment proofs, payroll/social, VAT, direct tax, contracts, fixed assets, annual accounts, correspondence or needs_review. Asset purchase invoices remain invoices. Payment proof does not establish the expense. Select dates separately.

[Open related workflow: Which year and period?](#dating)

- Next → All classification choices supported?

#### All classification choices supported?

Each selected category/scope/completeness answer requires probability at least 0.90 and confidence at least 0.80. These thresholds do not certify correctness.

- Yes → Does it concern this company?
- No → Retain under review

#### Does it concern this company?

Company relationship must be established from evidence, not the email address.

- Unrelated → Keep unrelated source private
- Unclear → Retain under review
- This company → One textually complete document?

#### One textually complete document?

Explicit missing pages/enclosures, mixed documents and unclear boundaries require review or decomposition.

- Yes → Recognized category?
- No or unclear → Retain under review

#### Recognized category?

The needs_review category explicitly records unsupported or conflicting classification.

- Yes → Does it have embedded text?
- No → Retain under review

#### Does it have embedded text?

OCR-only sources can receive provisional suggestions, but currently still require visual review. The visual-review integration is not connected.

- Yes → Proceed to dating and archive
- OCR only → Retain under review

#### Proceed to dating and archive

An accepted category is not ledger readiness. Period assignment and publication still have their own checks.

[Open related workflow: Archive, readiness and resends](#archive)

#### Retain under review

Keep the specific reason: extraction, context size, uncertain classification, company relationship, document boundary, unsupported category or visual review. These branches are internal review.

[Open related workflow: Archive, readiness and resends](#archive)

#### Keep unrelated source private

Do not publish an unrelated document into the categorized archive.

#### Record import or integrity failure

Preserve the import exception. A manifest/import failure may prevent the remaining documents in that import loop from running; do not claim complete batch isolation.

### Cases to challenge

- A scanned but readable invoice still requires visual review.
- An invoice plus an unrelated letter in one PDF needs document separation.
- A payment confirmation is not booked as a second expense.

### Implementation references

- packages/tenant-workflows/document_manifest.mjs — SHA-256 a24ae0b8f82f941bcb97a8e2f6e5a43d54fb69fa9f25150246172913db398dd6
- packages/tenant-workflows/document_intake.mjs — SHA-256 aded5979d7cebc8dcad6a91672587b2b58bc876e3a79a26597eb9a9d0c2e7cad

<a id="dating"></a>

## Which year and period?

**Tenant workflow** · Use what the document says, including a prior year mentioned in a recent letter. Never use the email date, filename or current year as a substitute.

```mermaid
flowchart TB
  source["Read date and period occurrences"]:::start
  choose["Choose issue date, relevant period and basis"]:::action
  evidence{"Single supported period and basis?"}:::decision
  basis{"What establishes the period?"}:::decision
  date{"Selected issue date is the same full date?"}:::decision
  year{"Explicit financial year alone?"}:::decision
  native{"Exactly one supplied fiscal period contains it?"}:::decision
  calendar{"No match and a calendar-year company?"}:::decision
  assigned["Assign supported year and period"]:::terminal
  unresolved["Archive undated; retain period blocker"]:::gap
  source --> choose
  choose --> evidence
  evidence -->|"No"| unresolved
  evidence -->|"Yes"| basis
  basis -->|"Document date"| date
  basis -->|"Financial year"| year
  basis -->|"Reporting period"| native
  date -->|"Yes"| native
  date -->|"No"| unresolved
  year -->|"Yes"| assigned
  year -->|"No; date or month"| native
  native -->|"Yes"| assigned
  native -->|"No"| calendar
  calendar -->|"Yes"| assigned
  calendar -->|"No"| unresolved
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Read date and period occurrences

Supported candidates include ISO and dotted full dates, YYYY-MM, named months in English/French/German, and standalone years. Unsupported or invalid representations do not become dates.

- Next → Choose issue date, relevant period and basis

#### Choose issue date, relevant period and basis

The issue date is not the payment deadline. The accounting period may be an explicit tax/payroll period or financial year. Multiple conflicting periods remain ambiguous.

- Next → Single supported period and basis?

#### Single supported period and basis?

Missing/ambiguous choices leave the fiscal period unresolved.

- No → Archive undated; retain period blocker
- Yes → What establishes the period?

#### What establishes the period?

Choose document/transaction date, reporting period or explicitly identified financial year.

- Document date → Selected issue date is the same full date?
- Financial year → Explicit financial year alone?
- Reporting period → Exactly one supplied fiscal period contains it?

#### Selected issue date is the same full date?

A document-date basis requires the exact selected full-date occurrence. A month/year or a different occurrence does not satisfy this guard.

- Yes → Exactly one supplied fiscal period contains it?
- No → Archive undated; retain period blocker

#### Explicit financial year alone?

An explicit year with fiscal-year basis can directly assign that year and annual period. Meeting date alone cannot establish the year of allocated profits.

- Yes → Assign supported year and period
- No; date or month → Exactly one supplied fiscal period contains it?

#### Exactly one supplied fiscal period contains it?

Use native company period boundaries for non-calendar years. The entire selected month or year must fit.

- Yes → Assign supported year and period
- No → No match and a calendar-year company?

#### No match and a calendar-year company?

Fallback to the evidenced calendar year is allowed only when year end is explicitly 31 December and there are no matching supplied periods. Multiple matches are ambiguous.

- Yes → Assign supported year and period
- No → Archive undated; retain period blocker

#### Assign supported year and period

Period is annual for a year or the evidenced month for a date/month. No accounting amounts are calculated.

#### Archive undated; retain period blocker

Fiscal-period resolution remains internal workflow work. Payroll additionally needs a period. Missing dating does not license inventing a date.

### Cases to challenge

- An ACD letter received this year can concern an earlier tax year.
- A profit-allocation meeting date does not prove the financial year allocated.
- A non-calendar company needs its actual fiscal boundaries.

### Implementation references

- packages/tenant-workflows/document_dates.mjs — SHA-256 2934fba985e554ec4722e41bc20232f1a45db1d593531fc8562f0833ce2af123
- packages/tenant-workflows/document_intake.mjs — SHA-256 aded5979d7cebc8dcad6a91672587b2b58bc876e3a79a26597eb9a9d0c2e7cad

<a id="archive"></a>

## Archive, readiness and resends

**Tenant workflow** · Keep document receipt, archive publication and accounting completion separate.

```mermaid
flowchart TB
  registered["Register this document occurrence"]:::start
  same{"Same source, text, provenance and company?"}:::decision
  classify["Classify or invalidate changed evidence ↗"]:::action
  scope{"Unrelated to the tenant?"}:::decision
  private["Skip categorized publication"]:::stop
  publish["Copy original into its archive category"]:::action
  copy{"Publication verified?"}:::decision
  reason{"Classification has a review reason?"}:::decision
  period{"Year assigned, and payroll period if needed?"}:::decision
  ready["Evidence intake ready"]:::terminal
  review["Internal review"]:::review
  gap["Period resolution remains open ↗"]:::gap
  registered --> same
  same -->|"Unchanged"| scope
  same -->|"New or changed evidence"| classify
  classify --> scope
  scope -->|"Yes"| private
  scope -->|"No or unclear"| publish
  publish --> copy
  copy -->|"No"| review
  copy -->|"Yes"| reason
  reason -->|"Yes"| review
  reason -->|"No"| period
  period -->|"Yes"| ready
  period -->|"No"| gap
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Register this document occurrence

Identity is based on message identity and source path, not economic transaction identity. The same invoice resent in a new message is not automatically linked as the same transaction.

- Next → Same source, text, provenance and company?

#### Same source, text, provenance and company?

Unchanged evidence can reuse its audited classification. A changed company context or workflow version requires explicit migration.

- Unchanged → Unrelated to the tenant?
- New or changed evidence → Classify or invalidate changed evidence

#### Classify or invalidate changed evidence

Changed extraction/evidence must be assessed again. General economic-case continuation is separate integration work.

[Open related workflow: Read and classify a document](#intake)

- Next → Unrelated to the tenant?

#### Unrelated to the tenant?

Unrelated evidence remains retained privately.

- Yes → Skip categorized publication
- No or unclear → Copy original into its archive category

#### Skip categorized publication

The source remains private; do not publish it as a tenant accounting document.

#### Copy original into its archive category

Use supported fiscal year or undated. Payroll includes period or undated. Unknown classification goes under needs_review. Hash-checked publication is rechecked on rerun.

- Next → Publication verified?

#### Publication verified?

Unsupported file extensions, path problems, changed bytes or conflicting publication produce review.

- No → Internal review
- Yes → Classification has a review reason?

#### Classification has a review reason?

A successful copy does not clear extraction, company, completeness or visual-review issues.

- Yes → Internal review
- No → Year assigned, and payroll period if needed?

#### Year assigned, and payroll period if needed?

Do not derive missing periods from arrival time.

- Yes → Evidence intake ready
- No → Period resolution remains open

#### Evidence intake ready

This says only that classification, archive and required dating are ready. No accounting entry has been created.

#### Internal review

Retain publication or classification reason. Successful prior work is not represented as accounting completion.

#### Period resolution remains open

The fiscal-period integration gap is retained as internal workflow work.

[Open related workflow: Which year and period?](#dating)

### Cases to challenge

- Sending the same invoice in a new email is not proof that no duplicate accounting entry exists.
- Rechecking a missing archive copy must not repeat ledger effects.

### Implementation references

- packages/tenant-workflows/document_intake.mjs — SHA-256 aded5979d7cebc8dcad6a91672587b2b58bc876e3a79a26597eb9a9d0c2e7cad
- packages/tenant-workflows/document_archive.mjs — SHA-256 1383aedf29e6e655cafe4f1936d939b567656fa8e113c275bca34d5e0b1d5a90
- packages/tenant-workflows/engine.mjs — SHA-256 82641f78524149e1c3056c8a0c545d650f9a437046ae6b45af3fca42fc503fd3

<a id="correspondence"></a>

## What do we tell the client?

**Tenant workflow** · The email describes persisted outcomes. It cannot finish an accounting operation or turn an internal software gap into a client obligation.

```mermaid
flowchart TB
  snapshot["Read current cases, including older ones"]:::start
  spam{"Spam route?"}:::decision
  none["Retain without outbound reply"]:::stop
  requests["Collect explicit client-owned requests"]:::action
  draft["Draft response from the snapshot"]:::action
  valid{"Valid draft with exactly the required request IDs?"}:::decision
  fresh{"Case revisions still match?"}:::decision
  retain["Retain draft for existing outbound delivery"]:::terminal
  review["Keep accounting state; resolve drafting failure"]:::review
  snapshot --> spam
  spam -->|"Yes"| none
  spam -->|"No"| requests
  requests --> draft
  draft --> valid
  valid -->|"No"| review
  valid -->|"Yes"| fresh
  fresh -->|"No"| review
  fresh -->|"Yes"| retain
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Read current cases, including older ones

Only currently completed nodes expose their outputs. Invalidated or failed earlier success is not reused as current truth. Previous drafts and delivery states are distinct.

- Next → Spam route?

#### Spam route?

Only a classified spam route suppresses the reply.

- Yes → Retain without outbound reply
- No → Collect explicit client-owned requests

#### Retain without outbound reply

No client response is prepared for suppressed spam.

#### Collect explicit client-owned requests

Only blocked or review nodes owned by client with a request enter the question list. Internal blockers remain internal. Current document-classification blockers are not automatically client questions.

- Next → Draft response from the snapshot

#### Draft response from the snapshot

Acknowledge evidence and describe unfinished work honestly. The current snapshot always states accountingComplete: false. The correspondent has no accounting execution role.

- Next → Valid draft with exactly the required request IDs?

#### Valid draft with exactly the required request IDs?

Reject omitted or invented requests, accounting output fields, malformed responses and cannot_draft outcomes.

- No → Keep accounting state; resolve drafting failure
- Yes → Case revisions still match?

#### Case revisions still match?

If accounting state changed during drafting, regenerate from current state before retaining correspondence.

- No → Keep accounting state; resolve drafting failure
- Yes → Retain draft for existing outbound delivery

#### Retain draft for existing outbound delivery

A stored draft does not mean sent. Actual delivery remains the orchestrator delivery workflow.

#### Keep accounting state; resolve drafting failure

Do not send an internal failure as a client question. Do not claim delivery for a rejected draft.

### Cases to challenge

- An invoice adapter missing in our software must never become “please resend your invoice.”
- A previously completed case that is now invalidated cannot be described as complete.

### Implementation references

- packages/tenant-workflows/engine.mjs — SHA-256 82641f78524149e1c3056c8a0c545d650f9a437046ae6b45af3fca42fc503fd3
- src/eisledger/tenant_workflow.py — SHA-256 a848f221364a9e879fccd4d67786e6e3a42b6148c8afccd32088ae3097bd081a

<a id="accounting"></a>

## Accounting workflow map

**Experimental** · These are inspectable accounting paths in the branch. They are not connected to the current tenant mail runner. Declared-only paths describe contracts awaiting executable integration.

```mermaid
flowchart TB
  start["What accounting work does the evidence support?"]:::start
  invoice["Invoices and credit notes ↗"]:::action
  pos["POS sales and payment shapes ↗"]:::action
  bank["Bank statements and matching ↗"]:::action
  payroll["Payroll evidence and preparation ↗"]:::action
  vat["Periodic VAT ↗"]:::action
  annual["Annual VAT and annual accounts ↗"]:::gap
  journals["Assets, loans and closing entries ↗"]:::gap
  authority["Authority notices and payroll documents ↗"]:::action
  retry["Late evidence and interrupted work ↗"]:::action
  start -->|"Invoice or credit note"| invoice
  start -->|"Sale or settlement"| pos
  start -->|"Statement"| bank
  start -->|"Employee and period"| payroll
  start -->|"Periodic return"| vat
  start -->|"Year end"| annual
  start -->|"Adjustment"| journals
  start -->|"Notice or document request"| authority
  start -->|"Follow-up evidence"| retry
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### What accounting work does the evidence support?

One document can support several domains. A sale, its payment and its VAT reporting are separate pieces of work.

- Invoice or credit note → Invoices and credit notes
- Sale or settlement → POS sales and payment shapes
- Statement → Bank statements and matching
- Employee and period → Payroll evidence and preparation
- Periodic return → Periodic VAT
- Year end → Annual VAT and annual accounts
- Adjustment → Assets, loans and closing entries
- Notice or document request → Authority notices and payroll documents
- Follow-up evidence → Late evidence and interrupted work

#### Invoices and credit notes

A bounded single-line handler selects exact source inputs, account and tax, creates a move and verifies it.

[Open related workflow: Invoice or credit note](#invoice)

#### POS sales and payment shapes

Receipt accounting and special payment routes have separate prerequisites.

[Open related workflow: POS: sale or payment event?](#pos)

#### Bank statements and matching

Establish bank identity, import source rows, apply native rules and resolve open items.

[Open related workflow: Bank statements and reconciliation](#bank)

#### Payroll evidence and preparation

A focused employee/period flow delegates all payroll calculation to Odoo.

[Open related workflow: Payroll: facts and record matching](#payroll)

#### Periodic VAT

A bounded bank/opening/VAT probe and a broader declared contract exist.

[Open related workflow: Periodic VAT preparation](#vat)

#### Annual VAT and annual accounts

Declared workflows and native method references are not a general executable adapter.

[Open related workflow: Annual VAT and annual accounts](#annual)

#### Assets, loans and closing entries

A general journal-evidence contract exists. Calculation requires an actual Odoo capability.

[Open related workflow: Assets, loans and closing adjustments](#journals)

#### Authority notices and payroll documents

Payroll evidence application has a concrete path; general authority/document-generator workflows are declared contracts.

[Open related workflow: Authority evidence and payroll documents](#authority)

#### Late evidence and interrupted work

Read the specific continuation rules. There is no universal automatic correction or replay guarantee.

[Open related workflow: Late evidence, corrections and interruption](#recovery)

### Cases to challenge

- A sale is not automatically paid because its total is known.
- A valid local filing artifact is not proof of authority acceptance.

### Implementation references

- experiments/jev/workflows/catalog.mjs — SHA-256 43e1474a46179564bdd4e37f24bcdb5bfd85b3dfb309abdcc13845ae9f1fe767
- product/TENANT_WORKFLOW_MIGRATION.md — SHA-256 8870c19afa4755158f7810723bb893b45f6385f7d500a9a961219ae5626e3e05
- experiments/jev/workflows/pos.mjs — SHA-256 7ded7249dcc118cffad02893c52ce66bda31cc918d756b4eaeba70caa41f0531

<a id="invoice"></a>

## Invoice or credit note

**Experimental** · The current concrete handler requires one invoice-like source and a single line that covers it. The broader catalog describes more than this handler executes.

```mermaid
flowchart TB
  start["Classify supplied documents"]:::start
  count{"How many invoice-like sources?"}:::decision
  bundle["Decompose or review the bundle"]:::review
  role{"Is the company buyer or seller?"}:::decision
  inputs["Select exact source fields"]:::action
  coverage{"All inputs supported; one line covers the source?"}:::decision
  partner["Match the counterparty"]:::action
  duplicate{"Existing business reference?"}:::decision
  same{"Same source and matching record verified?"}:::decision
  reuse["Return existing verified source record"]:::terminal
  treatment["Select account and VAT treatment ↗"]:::action
  write["Create partner if needed; create draft in Odoo"]:::action
  verify{"Do source inputs and native totals agree?"}:::decision
  scope{"Does the request support posting?"}:::decision
  draft["Leave a verified draft"]:::terminal
  post["Post in Odoo and verify again"]:::terminal
  review["Retain precise unresolved or review reason"]:::review
  start --> count
  count -->|"None or several"| bundle
  count -->|"One"| role
  role -->|"Buyer or seller"| inputs
  role -->|"Unrelated or unclear"| review
  inputs --> coverage
  coverage -->|"Yes"| partner
  coverage -->|"No"| review
  partner -->|"Resolved"| duplicate
  partner -->|"Missing or ambiguous"| review
  duplicate -->|"Yes"| same
  duplicate -->|"No"| treatment
  same -->|"Yes"| reuse
  same -->|"No"| review
  treatment -->|"Supported"| write
  treatment -->|"Unresolved"| review
  write --> verify
  verify -->|"No"| review
  verify -->|"Yes"| scope
  scope -->|"Draft"| draft
  scope -->|"Post"| post
  scope -->|"Ambiguous"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Classify supplied documents

Recognize invoice, credit note, sales receipt, bank statement, company evidence or other.

- Next → How many invoice-like sources?

#### How many invoice-like sources?

Multiple sources get an independent/duplicate/conflicting/ambiguous relationship assessment. They are not forcibly merged.

- None or several → Decompose or review the bundle
- One → Is the company buyer or seller?

#### Decompose or review the bundle

Conflicting bundles need review. Other multi-source bundles remain unresolved for decomposition. No invoice source is unresolved; wholly unreadable input is needs_client_input.

#### Is the company buyer or seller?

Buyer/seller plus invoice/credit-note form selects purchase/sale or refund move type. Unrelated or uncertain identity cannot create a move.

- Buyer or seller → Select exact source fields
- Unrelated or unclear → Retain precise unresolved or review reason

#### Select exact source fields

Reference, issue and due dates, currency, counterparty, description, quantity, unit price and source totals are copied from selected source occurrences. No inferred amounts or dates.

- Next → All inputs supported; one line covers the source?

#### All inputs supported; one line covers the source?

Date/number representation, a unique Odoo currency and line scope must pass. Sales receipt mode additionally needs seller role and native out_receipt support.

- Yes → Match the counterparty
- No → Retain precise unresolved or review reason

#### Match the counterparty

Use complete company-scoped candidates. NEW is possible only when absence is supported. An incomplete or ambiguous list is unresolved.

- Resolved → Existing business reference?
- Missing or ambiguous → Retain precise unresolved or review reason

#### Existing business reference?

Search by company, direction, partner and reference before creation. Recheck immediately before writing.

- Yes → Same source and matching record verified?
- No → Select account and VAT treatment

#### Same source and matching record verified?

Existing-record reuse checks source attachment hash, partner, currency, reference, date, total and draft/posted state. It is not a new post action or universal correction branch.

- Yes → Return existing verified source record
- No → Retain precise unresolved or review reason

#### Return existing verified source record

No new invoice is created. An existing draft is not automatically promoted to posted by this reuse path.

#### Select account and VAT treatment

Traverse actual accounts and inspect tax meaning, repartition and fiscal-position context.

[Open related workflow: Account and VAT selection](#invoice-treatment)

- Supported → Create partner if needed; create draft in Odoo
- Unresolved → Retain precise unresolved or review reason

#### Create partner if needed; create draft in Odoo

Read back the created partner. Odoo calculates invoice amounts and taxes from selected inputs.

- Next → Do source inputs and native totals agree?

#### Do source inputs and native totals agree?

Check company, partner, currency, type, reference, dates, line account/taxes/quantity/price/description and source totals. A mismatch remains review even though a draft may already exist.

- No → Retain precise unresolved or review reason
- Yes → Does the request support posting?

#### Does the request support posting?

Ask only after successful draft verification. Posting inside the ledger does not authorize payment or external filing.

- Draft → Leave a verified draft
- Post → Post in Odoo and verify again
- Ambiguous → Retain precise unresolved or review reason

#### Leave a verified draft

Draft is the requested scope.

#### Post in Odoo and verify again

Read posted state, total and exact line inputs again. Verification failure requires review; do not blindly recreate the invoice.

#### Retain precise unresolved or review reason

Examples: missing source fact, counterparty uncertainty, incomplete search, possible correction, unsupported line/tax, source mismatch or ambiguous posting scope.

### Cases to challenge

- Invoice has two expense types or VAT rates: the one-line handler cannot pretend to cover them.
- Same invoice number with a changed amount requires correction/duplicate resolution.
- A zero-rate or reverse-charge treatment needs a meaningful supported tax candidate.

### Implementation references

- experiments/jev/workflows/invoice.mjs — SHA-256 2f1f8e66d94e079803a99c6f6bb639031ff24c3e239911c8e0d748ad9fe128e7

<a id="invoice-treatment"></a>

## Account and VAT selection

**Experimental** · Select actual installed accounts and meaningful tax treatments. A rate or account name alone is insufficient.

```mermaid
flowchart TB
  facts["Read source substance and relevant context"]:::start
  groups{"Chart hierarchy complete?"}:::decision
  walk["Choose account group and descend"]:::action
  candidates{"Account, tax and fiscal-position lists bounded?"}:::decision
  screen["Screen tax applicability"]:::action
  choose{"Supported account and tax selected?"}:::decision
  ready["Return selected inputs to invoice creation"]:::terminal
  gap["Resolve missing treatment or narrower context"]:::review
  facts --> groups
  groups -->|"Yes"| walk
  groups -->|"No"| gap
  walk --> candidates
  candidates -->|"Yes"| screen
  candidates -->|"No"| gap
  screen --> choose
  choose -->|"Yes"| ready
  choose -->|"No"| gap
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Read source substance and relevant context

Company role, source facts, economic origin, selected supporting evidence and installed Odoo metadata accompany the decision.

- Next → Chart hierarchy complete?

#### Chart hierarchy complete?

A truncated chart, too many siblings or exhausted traversal depth requires narrower retrieval.

- Yes → Choose account group and descend
- No → Resolve missing treatment or narrower context

#### Choose account group and descend

Select a child group until a permitted current group is chosen. Then retrieve its actual company accounts.

- Next → Account, tax and fiscal-position lists bounded?

#### Account, tax and fiscal-position lists bounded?

Large incomplete candidate sets cannot establish a unique supported selection.

- Yes → Screen tax applicability
- No → Resolve missing treatment or narrower context

#### Screen tax applicability

Retain yes/unclear candidates and exclude contradictory ones. Inspect repartition lines, tags, fiscal-position conditions/mappings and source treatment.

- Next → Supported account and tax selected?

#### Supported account and tax selected?

The handler requires both existing account and tax IDs; no surviving tax candidate stays unresolved. Resale is not automatically own production.

- Yes → Return selected inputs to invoice creation
- No → Resolve missing treatment or narrower context

#### Return selected inputs to invoice creation

Odoo applies rates, rounding and totals. Selection does not independently compute or certify the result.

#### Resolve missing treatment or narrower context

Do not invent an account, infer tax from a percentage alone or silently substitute an unrelated candidate.

### Cases to challenge

- An asset acquisition can need later asset accounting even when the invoice is recorded.
- An abbreviated tax label does not establish deductibility.

### Implementation references

- experiments/jev/workflows/invoice.mjs — SHA-256 2f1f8e66d94e079803a99c6f6bb639031ff24c3e239911c8e0d748ad9fe128e7
- experiments/jev/workflows/tax_context.mjs — SHA-256 168ff54b5d3a4a955ae4cb0835f5063e2c13abdbed8008d61338289547dd0855
- experiments/jev/workflows/account_selection.mjs — SHA-256 300b3538765c06b3287775f461c413ff648f63e56a8ad891ef9743a291c1c386

<a id="pos"></a>

## POS: sale or payment event?

**Experimental** · Classify the economic shape before choosing an executor. Multiple exceptional shapes take the compound route, which supports only a bounded settlement composition.

```mermaid
flowchart TB
  source["One primary source with supporting evidence"]:::start
  shape{"Which supported shape does it describe?"}:::decision
  sale["Individual sale receipt ↗"]:::action
  card["Ordinary card settlement ↗"]:::action
  cash["Ordinary cash deposit ↗"]:::action
  payments["Partial payment or split tender ↗"]:::action
  refund["Refund or chargeback ↗"]:::action
  complex["Grouped, adjusted, FX or compound settlement ↗"]:::action
  count["Cash count, retained float or grouped deposit ↗"]:::action
  support["Retain supporting evidence"]:::stop
  review["Unrelated or unsupported evidence"]:::review
  source --> shape
  shape -->|"Ordinary sale"| sale
  shape -->|"Card settlement"| card
  shape -->|"Cash deposit"| cash
  shape -->|"Split or partial"| payments
  shape -->|"Refund or chargeback"| refund
  shape -->|"Grouped / adjustment / FX / compound"| complex
  shape -->|"Cash exception"| count
  shape -->|"Supporting only"| support
  shape -->|"Unrelated or unresolved"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### One primary source with supporting evidence

Several primary sources require decomposition. The chosen routing evidence must identify an actually supplied document.

- Next → Which supported shape does it describe?

#### Which supported shape does it describe?

Exceptional payment shapes take precedence. A normal processor fee alone is not an adjustment. Never infer a shortage, partial payment or FX by subtracting amounts.

- Ordinary sale → Individual sale receipt
- Card settlement → Ordinary card settlement
- Cash deposit → Ordinary cash deposit
- Split or partial → Partial payment or split tender
- Refund or chargeback → Refund or chargeback
- Grouped / adjustment / FX / compound → Grouped, adjusted, FX or compound settlement
- Cash exception → Cash count, retained float or grouped deposit
- Supporting only → Retain supporting evidence
- Unrelated or unresolved → Unrelated or unsupported evidence

#### Individual sale receipt

Classify source form, resale/own-production/service origin and tender. Unsupported form or origin stops sale execution. Reuse invoice execution in receipt mode.

[Open related workflow: Record a sale; resolve its payment later](#pos-sale)

#### Ordinary card settlement

One posted sale, one bank inflow and one explicit processing fee. Dispatched separately from the sale entry point.

[Open related workflow: Ordinary card settlement](#card)

#### Ordinary cash deposit

One cash receipt and explicitly paired cash withdrawal/bank deposit. Dispatched separately.

[Open related workflow: Ordinary cash receipt and deposit](#cash)

#### Partial payment or split tender

Source payment components against a single sale.

[Open related workflow: Split tender and partial payment](#payments)

#### Refund or chargeback

A credit note and an open dispute are different accounting events.

[Open related workflow: Refunds and chargebacks](#refunds)

#### Grouped, adjusted, FX or compound settlement

Explicit allocations, fees, reserves and conversion proceeds are required for the supported combination.

[Open related workflow: Grouped, adjusted and FX settlements](#complex-settlement)

#### Cash count, retained float or grouped deposit

Use stated cash components and native balances.

[Open related workflow: Cash counts, retained float and grouped deposits](#cash-exceptions)

#### Retain supporting evidence

Operating guidance or summaries are not individual posting instructions.

#### Unrelated or unsupported evidence

Unknown/ambiguous shape or missing source identity requires review. A route name alone does not prove its prerequisites are satisfied.

### Cases to challenge

- A settlement advice must not create a second sale.
- Compound does not mean every combination of payment exceptions can execute.

### Implementation references

- experiments/jev/workflows/pos_routes.mjs — SHA-256 1a0a0f0a6d4e90117e10362408d34bbdfef1a14c42ca21463e113a909a932c2a
- experiments/jev/workflows/pos.mjs — SHA-256 7ded7249dcc118cffad02893c52ce66bda31cc918d756b4eaeba70caa41f0531
- experiments/jev/workflows/pos_classification.mjs — SHA-256 e2bfca969f4f0dabe5b237c18dec475f7bc34b8e03d9f872230fb34f647b5c58

<a id="pos-sale"></a>

## Record a sale; resolve its payment later

**Experimental** · The sale can be recorded while its tender remains unknown. Knowing a payment method does not prove payment or reconciliation.

```mermaid
flowchart TB
  classify{"Individual sale and economic origin established?"}:::decision
  review["Resolve form or economic origin"]:::review
  invoice["Create or reuse source-verified receipt ↗"]:::action
  tender{"Known tender with supplied supporting evidence?"}:::decision
  pending["Retain unresolved payment method ↗"]:::review
  settle["Run the applicable settlement separately ↗"]:::action
  late{"New evidence resolves tender without conflict?"}:::decision
  conflict["Review contradiction with the recorded sale"]:::review
  classify -->|"No"| review
  classify -->|"Yes"| invoice
  invoice -->|"Sale verified"| tender
  invoice -->|"Unresolved"| review
  tender -->|"Yes"| settle
  tender -->|"No"| pending
  pending -->|"New evidence"| late
  late -->|"Resolved"| settle
  late -->|"Still missing"| pending
  late -->|"Contradiction"| conflict
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Individual sale and economic origin established?

A summary, refund or settlement is not accepted as an ordinary sale. Origin distinguishes resale, production and service.

- No → Resolve form or economic origin
- Yes → Create or reuse source-verified receipt

#### Resolve form or economic origin

Do not infer manufacturing from the word goods or force a summary into a receipt.

#### Create or reuse source-verified receipt

Receipt mode requires seller scope, native receipt support and the invoice handler’s source, line, tax and verification gates.

[Open related workflow: Invoice or credit note](#invoice)

- Sale verified → Known tender with supplied supporting evidence?
- Unresolved → Resolve form or economic origin

#### Known tender with supplied supporting evidence?

Cash, card and bank need a selected source. A total alone proves none of these.

- Yes → Run the applicable settlement separately
- No → Retain unresolved payment method

#### Retain unresolved payment method

The stage runner can watch this pending fact for genuinely new evidence. Unchanged evidence does not repeat the decision.

[Open related workflow: Late evidence, corrections and interruption](#recovery)

- New evidence → New evidence resolves tender without conflict?

#### Run the applicable settlement separately

Recording the sale never asserts complete POS accounting. Cash/card handlers need their own evidence and duplicate checks.

[Open related workflow: POS: sale or payment event?](#pos)

#### New evidence resolves tender without conflict?

Reclassification must preserve the original sale form and economic origin. The tender resume path has no Odoo write interface.

- Resolved → Run the applicable settlement separately
- Still missing → Retain unresolved payment method
- Contradiction → Review contradiction with the recorded sale

#### Review contradiction with the recorded sale

Do not silently reclassify or reverse a posted sale.

### Cases to challenge

- A later cashbook can establish tender without creating the sale again.
- Contradictory evidence after a fact is already resolved is not universally auto-invalidated.

### Implementation references

- experiments/jev/workflows/pos.mjs — SHA-256 7ded7249dcc118cffad02893c52ce66bda31cc918d756b4eaeba70caa41f0531
- experiments/jev/workflows/pos_resume.mjs — SHA-256 a08da26b8930e4aeb492cd8194403ba5f8f7e36dd033c6996041825ddafe794b
- experiments/jev/workflows/evidence_dependencies.mjs — SHA-256 16bd3f96f405cf45af31d0f2d66316b43b0d48d2e4e7cbe2be43976ec5d74a86

<a id="card"></a>

## Ordinary card settlement

**Experimental** · This bounded handler settles one posted sale with one positive bank remittance and an explicit positive processor fee in company currency.

```mermaid
flowchart TB
  sources{"Exactly one advice and one bank source?"}:::decision
  shape{"One sale, one inflow, fee only; no separate fee VAT?"}:::decision
  link{"Bank row and posted sale match the evidence?"}:::decision
  accounts["Select fee account and verified bank identity ↗"]:::action
  existing{"Any existing movement for this settlement?"}:::decision
  reuse{"Exact existing movement and split?"}:::decision
  open{"Sale still fully open before new movement?"}:::decision
  write["Create native bank, fee and receivable split"]:::action
  verify["Read back split and reconcile receivable"]:::action
  outcome{"Native result fully reconciled?"}:::decision
  done["Verified full settlement"]:::terminal
  review["Retain gap or review actual ledger state"]:::review
  sources -->|"Yes"| shape
  sources -->|"No"| review
  shape -->|"Yes"| link
  shape -->|"No"| review
  link -->|"Yes"| accounts
  link -->|"No"| review
  accounts -->|"Resolved"| existing
  accounts -->|"Unresolved"| review
  existing -->|"Yes"| reuse
  existing -->|"No"| open
  reuse -->|"Yes"| verify
  reuse -->|"No"| review
  open -->|"Yes"| write
  open -->|"No"| review
  write --> verify
  verify --> outcome
  outcome -->|"Yes"| done
  outcome -->|"Partial or mismatch"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Exactly one advice and one bank source?

Select sale reference, settlement reference, gross, net, fee and currency directly from advice; missing facts stay unresolved.

- Yes → One sale, one inflow, fee only; no separate fee VAT?
- No → Retain gap or review actual ledger state

#### One sale, one inflow, fee only; no separate fee VAT?

Extra deductions, separate fee VAT, zero fee, FX and grouped sales are outside this handler. The fee is never gross minus net.

- Yes → Bank row and posted sale match the evidence?
- No → Retain gap or review actual ledger state

#### Bank row and posted sale match the evidence?

Bank reference, net amount, date, currency, sale reference/gross and single receivable must match. Amount-only matching is insufficient.

- Yes → Select fee account and verified bank identity
- No → Retain gap or review actual ledger state

#### Select fee account and verified bank identity

Use a supported expense account and the source-bound bank journal. The native statement line must support explicit accounting splits.

[Open related workflow: Which bank account and journal?](#bank-identity)

- Resolved → Any existing movement for this settlement?
- Unresolved → Retain gap or review actual ledger state

#### Any existing movement for this settlement?

Check journal/date/reference, source import identity and original amount before writing.

- Yes → Exact existing movement and split?
- No → Sale still fully open before new movement?

#### Exact existing movement and split?

An existing candidate is reused only if identity and native accounting lines match.

- Yes → Read back split and reconcile receivable
- No → Retain gap or review actual ledger state

#### Sale still fully open before new movement?

A partly or already reconciled sale requires another branch unless this exact movement already exists.

- Yes → Create native bank, fee and receivable split
- No → Retain gap or review actual ledger state

#### Create native bank, fee and receivable split

Odoo balances/posts. Gross fee expense has no input-VAT claim in this branch. No fabricated balancing amount.

- Next → Read back split and reconcile receivable

#### Read back split and reconcile receivable

Verify company, journal, date, amount, three exact posted lines, accounts, partners and no invented tax lines. Then check native shared reconciliation and residuals.

- Next → Native result fully reconciled?

#### Native result fully reconciled?

Partial native reconciliation is not full settlement completion.

- Yes → Verified full settlement
- Partial or mismatch → Retain gap or review actual ledger state

#### Verified full settlement

Exact replay is read-only; no duplicate bank movement.

#### Retain gap or review actual ledger state

Failure after a write can leave native records present. Inspect and reconcile them before any repeated mutation.

### Cases to challenge

- Processor fee has separately stated VAT: this handler must not discard it.
- A zero-fee settlement is also outside the positive-fee gate.

### Implementation references

- experiments/jev/workflows/settlement.mjs — SHA-256 df7b079f5c5c2ee04a174c320ebd3dae88973a6912368ced11ea99a0d6e81dd3
- experiments/jev/workflows/reconcile.mjs — SHA-256 b130e8b227c1b3b512f56500d62f8a2867b6a44220c16e0c6547edaaeebcfd3a

<a id="cash"></a>

## Ordinary cash receipt and deposit

**Experimental** · Three distinct movements: receive the sale in cash, withdraw cash for deposit, receive that deposit at the bank. A deposit creates no new revenue.

```mermaid
flowchart TB
  sources["Cashbook, posted sale and linked bank evidence"]:::start
  links{"Receipt, withdrawal and deposit explicitly linked?"}:::decision
  amounts{"Source amounts, dates and currency fit?"}:::decision
  accounts{"Receivable, transfer account and journals valid?"}:::decision
  duplicates{"All three duplicate checks pass?"}:::decision
  receipt["Create or reuse cash receipt"]:::action
  withdraw["Create or reuse cash withdrawal"]:::action
  deposit["Create or reuse bank deposit"]:::action
  verify["Verify movements and both reconciliations"]:::action
  done["Report verified sale and transfer results"]:::terminal
  review["Wait for evidence or review unsupported shape"]:::review
  sources --> links
  links -->|"Yes"| amounts
  links -->|"No"| review
  amounts -->|"Yes"| accounts
  amounts -->|"No"| review
  accounts -->|"Yes"| duplicates
  accounts -->|"No"| review
  duplicates -->|"Yes"| receipt
  duplicates -->|"No"| review
  receipt --> withdraw
  withdraw --> deposit
  deposit --> verify
  verify -->|"Verified"| done
  verify -->|"Mismatch"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Cashbook, posted sale and linked bank evidence

Cash-source selection follows an explicit deposit reference. Missing bank evidence leaves settlement waiting.

- Next → Receipt, withdrawal and deposit explicitly linked?

#### Receipt, withdrawal and deposit explicitly linked?

Require one cashbook and bank source, mapped columns, sale reference, same deposit reference and supported movement scope.

- Yes → Source amounts, dates and currency fit?
- No → Wait for evidence or review unsupported shape

#### Source amounts, dates and currency fit?

Receipt is the full sale amount; withdrawal is negative; bank inflow is positive and exactly matches the explicit withdrawn magnitude. All dates and company currency must be supported.

- Yes → Receivable, transfer account and journals valid?
- No → Wait for evidence or review unsupported shape

#### Receivable, transfer account and journals valid?

Single supported sale receivable; company-scoped reconcilable transfer account; source-identified cash and bank journals. Supported journal creation is read back.

- Yes → All three duplicate checks pass?
- No → Wait for evidence or review unsupported shape

#### All three duplicate checks pass?

Check every planned movement before creating financial movements. An existing record must match source identity and amount. A new receipt cannot repay an already paid/partial sale.

- Yes → Create or reuse cash receipt
- No → Wait for evidence or review unsupported shape

#### Create or reuse cash receipt

Debit cash and credit sale receivable using exact source inputs.

- Next → Create or reuse cash withdrawal

#### Create or reuse cash withdrawal

Move cash into the configured transfer account.

- Next → Create or reuse bank deposit

#### Create or reuse bank deposit

Move the transfer amount into bank. Odoo owns balancing.

- Next → Verify movements and both reconciliations

#### Verify movements and both reconciliations

Check exact posted two-line splits, accounts, partner and no invented taxes. Reconcile sale separately from cash-to-bank transfer.

- Verified → Report verified sale and transfer results
- Mismatch → Wait for evidence or review unsupported shape

#### Report verified sale and transfer results

This is not whole-cashbook certification or proof of opening ledger balances.

#### Wait for evidence or review unsupported shape

Grouped/partial cash allocation, missing movements, ambiguous identities, duplicates and reconciliation mismatches need their own handling.

### Cases to challenge

- Bank deposit alone does not establish which sale was paid.
- Retained float and multi-day deposits use separate exceptional routes.

### Implementation references

- experiments/jev/workflows/cash_sources.mjs — SHA-256 a3f0e8759c8ac495a7dd6d059cbb2a4b36084aaec9d5cdc8bafeec734b67c730
- experiments/jev/workflows/cash_settlement.mjs — SHA-256 28b29ded37633ee2b065e2abde859191d8cddf5260f54989a43a9d84259ca1fc

<a id="pos-inputs"></a>

## Shared gates for POS exceptions

**Experimental** · Every exceptional executor first needs an explicit component table in the primary source. Recognizing a route does not make an arbitrary PDF executable.

```mermaid
flowchart TB
  start["Retain same-source decisions"]:::start
  table{"Component table and bounded context available?"}:::decision
  header{"Company, operation reference, date and columns supported?"}:::decision
  rows["Classify each original component row"]:::action
  mapped{"Every row has supported role, currency and links?"}:::decision
  native["Execute the bounded native operation"]:::action
  result{"Native verification succeeds?"}:::decision
  done["Report result and remaining review"]:::terminal
  gap["Keep precise gap; no invented allocation"]:::review
  start --> table
  table -->|"Yes"| header
  table -->|"No"| gap
  header -->|"Yes"| rows
  header -->|"No"| gap
  rows --> mapped
  mapped -->|"Yes"| native
  mapped -->|"No"| gap
  native --> result
  result -->|"Yes"| done
  result -->|"No"| gap
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Retain same-source decisions

A tenant-owned decision store is required. Previously selected accounts are remembered and their installed types rechecked.

- Next → Component table and bounded context available?

#### Component table and bounded context available?

Missing table needs another extraction adapter. Sale/journal directories above 100 candidates and packets above 40,000 bytes require narrower context.

- Yes → Company, operation reference, date and columns supported?
- No → Keep precise gap; no invented allocation

#### Company, operation reference, date and columns supported?

Select exact reference/date occurrences and description, amount, currency and related-reference columns. Ownership must explicitly match the company.

- Yes → Classify each original component row
- No → Keep precise gap; no invented allocation

#### Classify each original component row

Only roles allowed for the selected route are offered. Related sales use exact references. Liquidity journals require explicit source account identity. Monetary inputs are literal source values.

- Next → Every row has supported role, currency and links?

#### Every row has supported role, currency and links?

Duplicate sale references, invalid numbers, missing currency/role and unsupported journal/sale links stop the affected operation. Partial refunds additionally need an explicit returned quantity.

- Yes → Execute the bounded native operation
- No → Keep precise gap; no invented allocation

#### Execute the bounded native operation

Native helpers check company, posted sale, account/journal relationships and duplicate source identity; verify returned records and reconciliation. Odoo performs accounting calculations.

- Next → Native verification succeeds?

#### Native verification succeeds?

A PosGap is retained as needs_review. Other failures propagate; do not claim the exception executor recovers every interrupted write.

- Yes → Report result and remaining review
- No → Keep precise gap; no invented allocation

#### Report result and remaining review

Some outcomes intentionally leave a balance or an open dispute. Completed operation does not mean every related accounting task is complete.

#### Keep precise gap; no invented allocation

A missing table, quantity, identity or native capability cannot be filled by arithmetic or a guessed default.

### Cases to challenge

- A narrative settlement with no parseable component table cannot take this path.
- A currency-compatible bank journal is not proof of bank identity.

### Implementation references

- experiments/jev/workflows/pos_operation_inputs.mjs — SHA-256 8cf4fd2dc9f429fa07e3071bc6ae56ab070fc45efd4918ca395560d3379d56ba
- experiments/jev/workflows/pos_exception_flow.mjs — SHA-256 19b91d29e8d8605f6f979629133c6ef4078e158eff4a5a0910a7b66f5cab0de0
- experiments/jev/workflows/pos_native.mjs — SHA-256 3d9b4041c4603526c043f61320d5fbd80818adae4c5ef9c93ebf21f501e1280c

<a id="payments"></a>

## Split tender and partial payment

**Experimental** · Payments must be explicit positive source components linked to one posted sale. The remaining balance is read from Odoo.

```mermaid
flowchart TB
  gates["Pass shared POS input gates ↗"]:::start
  shape{"Components match the selected route?"}:::decision
  scope{"One sale, company currency, positive payments?"}:::decision
  open{"Each new payment is within native open amount?"}:::decision
  write["Record each payment and reconcile in Odoo"]:::action
  residual{"Final Odoo residual matches the route?"}:::decision
  done["Retain paid components and actual balance"]:::terminal
  review["Review unsupported components or residual"]:::review
  gates --> shape
  shape -->|"Yes"| scope
  shape -->|"No"| review
  scope -->|"Yes"| open
  scope -->|"No"| review
  open -->|"Yes"| write
  open -->|"No"| review
  write --> residual
  residual -->|"Yes"| done
  residual -->|"No"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Pass shared POS input gates

Each component supplies amount, currency, sale and cash/bank journal.

[Open related workflow: Shared gates for POS exceptions](#pos-inputs)

- Next → Components match the selected route?

#### Components match the selected route?

Partial payment needs at least one payment. Split tender needs both cash_payment and bank_payment roles. Two payments of the same role do not satisfy that split gate.

- Yes → One sale, company currency, positive payments?
- No → Review unsupported components or residual

#### One sale, company currency, positive payments?

Sale allocations must match currency. Journal type must match cash versus bank.

- Yes → Each new payment is within native open amount?
- No → Review unsupported components or residual

#### Each new payment is within native open amount?

Read current residual before each new movement. Existing movement identity is verified on replay. No overpayment is silently accepted.

- Yes → Record each payment and reconcile in Odoo
- No → Review unsupported components or residual

#### Record each payment and reconcile in Odoo

Use source amounts. Native partial reconciliation is allowed while components are processed.

- Next → Final Odoo residual matches the route?

#### Final Odoo residual matches the route?

Partial payment must leave a positive residual. Split tender must leave zero.

- Yes → Retain paid components and actual balance
- No → Review unsupported components or residual

#### Retain paid components and actual balance

Do not call partial payment fully settled.

#### Review unsupported components or residual

Failure may follow earlier successful payment components; inspect existing ledger effects before retrying.

### Cases to challenge

- Cash plus bank can be a split tender; two card components alone do not satisfy the current role gate.
- An excessive payment needs another treatment, not forced reconciliation.

### Implementation references

- experiments/jev/workflows/pos_exception_executor.mjs — SHA-256 d9cd6e9eb8fd2ef98d3e81d0254df5d5a69fc6d0fbd7a3cf6c8d4dd34b634a3e
- experiments/jev/workflows/pos_operation_inputs.mjs — SHA-256 8cf4fd2dc9f429fa07e3071bc6ae56ab070fc45efd4918ca395560d3379d56ba

<a id="refunds"></a>

## Refunds and chargebacks

**Experimental** · A refund reverses a sale. A chargeback in this branch reopens a disputed receivable and does not cancel revenue.

```mermaid
flowchart TB
  inputs["Pass shared POS input gates ↗"]:::start
  route{"Refund or chargeback?"}:::decision
  quantity{"Full refund, or explicit returned quantity?"}:::decision
  payout{"Is there a refund payout?"}:::decision
  reverse["Create or reuse native credit note"]:::action
  settle["Settle the credit note appropriately"]:::action
  claim{"Settled original and equal explicit dispute/debit?"}:::decision
  dispute["Record bank outflow and disputed receivable"]:::terminal
  done["Verified refund and native balance"]:::terminal
  review["Review unsupported reversal or dispute"]:::review
  inputs --> route
  route -->|"Refund"| quantity
  route -->|"Chargeback"| claim
  quantity -->|"Supported"| payout
  quantity -->|"Unsupported"| review
  payout -->|"Supported paid/unpaid scope"| reverse
  payout -->|"Scope fails"| review
  reverse --> settle
  settle -->|"Verified"| done
  settle -->|"Mismatch"| review
  claim -->|"Yes"| dispute
  claim -->|"No"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Pass shared POS input gates

Exact original sale, refund/dispute component, date, currency and any cash/bank payout are required.

[Open related workflow: Shared gates for POS exceptions](#pos-inputs)

- Next → Refund or chargeback?

#### Refund or chargeback?

Do not infer legal cancellation from an acquirer taking money back.

- Refund → Full refund, or explicit returned quantity?
- Chargeback → Settled original and equal explicit dispute/debit?

#### Full refund, or explicit returned quantity?

Partial refund needs a positive source quantity. Native reversal is bounded to the supported original-line contract; Odoo recomputes and must match the stated refund amount. Partial reversal currently requires exactly one original product line and returned quantity no greater than its original quantity. A different non-cancelled reversal already present requires review; separate successive partial refunds are not silently combined.

- Supported → Is there a refund payout?
- Unsupported → Review unsupported reversal or dispute

#### Is there a refund payout?

A payout must equal the explicit refund and the original sale must be fully settled. Without payout, a new refund expects the original sale fully unpaid; exact replay has its own identity check.

- Supported paid/unpaid scope → Create or reuse native credit note
- Scope fails → Review unsupported reversal or dispute

#### Create or reuse native credit note

Verify source identity, reversal relation and expected amount. Partial quantities are not inferred from the money.

- Next → Settle the credit note appropriately

#### Settle the credit note appropriately

With payout, reconcile credit note to source-backed cash/bank outflow. Without payout, reconcile credit note to original receivable; partial reconciliation may remain.

- Verified → Verified refund and native balance
- Mismatch → Review unsupported reversal or dispute

#### Settled original and equal explicit dispute/debit?

Require one bank outflow and one dispute component in company currency, linked to a fully settled original sale.

- Yes → Record bank outflow and disputed receivable
- No → Review unsupported reversal or dispute

#### Record bank outflow and disputed receivable

Leave dispute open for review. No automatic credit note or loss recognition.

#### Verified refund and native balance

Report any remaining original receivable accurately.

#### Review unsupported reversal or dispute

Missing quantity, partially paid original outside supported scope, invalid native line contract or mismatched amounts remain explicit.

### Cases to challenge

- Partial refund with amount only must stop for an explicit returned quantity.
- A dispute loss decision is not implemented by merely recording a chargeback.

### Implementation references

- experiments/jev/workflows/pos_exception_executor.mjs — SHA-256 d9cd6e9eb8fd2ef98d3e81d0254df5d5a69fc6d0fbd7a3cf6c8d4dd34b634a3e
- experiments/jev/workflows/pos_native.mjs — SHA-256 3d9b4041c4603526c043f61320d5fbd80818adae4c5ef9c93ebf21f501e1280c
- experiments/jev/workflows/pos_operation_inputs.mjs — SHA-256 8cf4fd2dc9f429fa07e3071bc6ae56ab070fc45efd4918ca395560d3379d56ba

<a id="complex-settlement"></a>

## Grouped, adjusted and FX settlements

**Experimental** · All components must be explicitly evidenced. The compound route is a limited settlement plan, not a universal combination engine.

```mermaid
flowchart TB
  inputs["Pass shared POS input gates ↗"]:::start
  release{"Adjustment includes a reserve release?"}:::decision
  claim{"One matching original reserve claim?"}:::decision
  clear["Record bank receipt and reconcile reserve"]:::terminal
  sales{"Positive allocations to posted sales?"}:::decision
  foreign{"Any allocation in foreign currency?"}:::decision
  fx{"Supported FX or compound shape without fee/reserve?"}:::decision
  components["Resolve company-currency fees and reserves"]:::action
  native["Create source-backed native settlement"]:::action
  verify{"All posted lines and reconciliations verified?"}:::decision
  done["Report settled sales and remaining reserve"]:::terminal
  review["Retain unsupported composition"]:::review
  inputs --> release
  release -->|"Yes"| claim
  release -->|"No"| sales
  claim -->|"Yes"| clear
  claim -->|"No"| review
  sales -->|"Yes"| foreign
  sales -->|"No"| review
  foreign -->|"Yes"| fx
  foreign -->|"No"| components
  fx -->|"Yes"| native
  fx -->|"No"| review
  components --> native
  native --> verify
  verify -->|"Yes"| done
  verify -->|"No"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Pass shared POS input gates

Source table roles identify bank inflow, sale allocations and applicable fees/reserves/conversions.

[Open related workflow: Shared gates for POS exceptions](#pos-inputs)

- Next → Adjustment includes a reserve release?

#### Adjustment includes a reserve release?

Release takes a dedicated branch before ordinary grouped/adjusted settlement.

- Yes → One matching original reserve claim?
- No → Positive allocations to posted sales?

#### One matching original reserve claim?

One explicit release and one equal bank inflow; original posted reserve claim must match reference, amount and account relationships.

- Yes → Record bank receipt and reconcile reserve
- No → Retain unsupported composition

#### Record bank receipt and reconcile reserve

This collects an existing asset. It is not new sales revenue.

#### Positive allocations to posted sales?

Require one bank inflow and at least one allocation. Grouped settlement requires more than one. Credit-note netting needs an explicit plan beyond this branch.

- Yes → Any allocation in foreign currency?
- No → Retain unsupported composition

#### Any allocation in foreign currency?

Compare sale/allocation currencies. Bank inflow remains company currency.

- Yes → Supported FX or compound shape without fee/reserve?
- No → Resolve company-currency fees and reserves

#### Supported FX or compound shape without fee/reserve?

Foreign allocations with fee/reserve are rejected. Several foreign sales require one explicit company-currency proceeds row per sale. A single foreign allocation may use the explicit collection amount.

- Yes → Create source-backed native settlement
- No → Retain unsupported composition

#### Resolve company-currency fees and reserves

Fees use supported expense accounts with no tax deduction established here. Reserves use a reconcilable current asset account rather than expense or revenue.

- Next → Create source-backed native settlement

#### Create source-backed native settlement

Use explicit allocations/conversion proceeds. Odoo owns balancing, exchange effects and reconciliation; no calculated difference is invented.

- Next → All posted lines and reconciliations verified?

#### All posted lines and reconciliations verified?

Native mismatch or unsupported balancing is review. Partial effects can exist and must be inspected before retry.

- Yes → Report settled sales and remaining reserve
- No → Retain unsupported composition

#### Report settled sales and remaining reserve

A withheld reserve remains an asset; its later release is separate.

#### Retain unsupported composition

This path does not implement arbitrary combinations such as refunds plus chargebacks, credit netting, or FX with fee/reserve allocation.

### Cases to challenge

- An acquirer reserve is not automatically a processing expense.
- A foreign settlement with an explicit fee is still outside this executor’s FX composition.

### Implementation references

- experiments/jev/workflows/pos_exception_executor.mjs — SHA-256 d9cd6e9eb8fd2ef98d3e81d0254df5d5a69fc6d0fbd7a3cf6c8d4dd34b634a3e
- experiments/jev/workflows/pos_operation_inputs.mjs — SHA-256 8cf4fd2dc9f429fa07e3071bc6ae56ab070fc45efd4918ca395560d3379d56ba

<a id="cash-exceptions"></a>

## Cash counts, retained float and grouped deposits

**Experimental** · Compare explicit source amounts with Odoo balances. Never calculate a shortage from a count difference.

```mermaid
flowchart TB
  inputs["Pass shared POS input gates ↗"]:::start
  route{"Which cash event?"}:::decision
  pair{"Explicit equal cash-out and bank-in pair?"}:::decision
  transfer["Record both movements; reconcile transfer"]:::terminal
  counts{"Count and expected cash identify the same journal?"}:::decision
  retained{"Is this retained float?"}:::decision
  equal{"Native, counted, expected and retained amounts agree?"}:::decision
  keep["Record retained amount without financial movement"]:::terminal
  delta{"One explicit shortage or overage and supported recognition?"}:::decision
  adjust["Use configured native cash-difference account"]:::action
  done["Verified cash adjustment"]:::terminal
  review["Review unsupported cash event"]:::review
  inputs --> route
  route -->|"Grouped deposit"| pair
  route -->|"Count or retention"| counts
  pair -->|"Yes"| transfer
  pair -->|"No"| review
  counts -->|"Yes"| retained
  counts -->|"No"| review
  retained -->|"Yes"| equal
  retained -->|"No; discrepancy"| delta
  equal -->|"Yes"| keep
  equal -->|"No"| review
  delta -->|"Yes"| adjust
  delta -->|"No"| review
  adjust -->|"Verified"| done
  adjust -->|"Mismatch"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Pass shared POS input gates

Source tables must provide supported component roles and journal identity.

[Open related workflow: Shared gates for POS exceptions](#pos-inputs)

- Next → Which cash event?

#### Which cash event?

Grouped deposit, retained float and discrepancy have separate prerequisites.

- Grouped deposit → Explicit equal cash-out and bank-in pair?
- Count or retention → Count and expected cash identify the same journal?

#### Explicit equal cash-out and bank-in pair?

Both movements need correct cash/bank journals, company currency and a configured reconcilable transfer account. A new deposit cannot exceed native cash balance.

- Yes → Record both movements; reconcile transfer
- No → Review unsupported cash event

#### Record both movements; reconcile transfer

No new revenue. The current executor checks the paired movements and native balance, but does not independently establish allocation to every day or receipt listed as support.

#### Count and expected cash identify the same journal?

Read Odoo cash balance for the source date. Stated counts remain source facts.

- Yes → Is this retained float?
- No → Review unsupported cash event

#### Is this retained float?

Retention needs its own explicit retained amount.

- Yes → Native, counted, expected and retained amounts agree?
- No; discrepancy → One explicit shortage or overage and supported recognition?

#### Native, counted, expected and retained amounts agree?

Retained cash is accepted only if all explicit comparisons pass.

- Yes → Record retained amount without financial movement
- No → Review unsupported cash event

#### Record retained amount without financial movement

The cash remains in the till; do not invent a bank deposit.

#### One explicit shortage or overage and supported recognition?

Source must state the difference and support treating it as loss/overage. Unexplained difference or debtor-claim treatment stays review.

- Yes → Use configured native cash-difference account
- No → Review unsupported cash event

#### Use configured native cash-difference account

Odoo prestate must match expected or counted balance for replay. Record the stated adjustment and verify native balance equals count.

- Verified → Verified cash adjustment
- Mismatch → Review unsupported cash event

#### Verified cash adjustment

The selected treatment and remaining review must be visible.

#### Review unsupported cash event

Missing amount, unexplained cause, journal conflict, unconfigured account, insufficient cash or native balance mismatch stops completion.

### Cases to challenge

- An unexplained cash shortage cannot be automatically booked as a loss.
- A paired grouped deposit is not proof of correct allocation across every receipt.

### Implementation references

- experiments/jev/workflows/pos_exception_executor.mjs — SHA-256 d9cd6e9eb8fd2ef98d3e81d0254df5d5a69fc6d0fbd7a3cf6c8d4dd34b634a3e
- experiments/jev/workflows/pos_operation_inputs.mjs — SHA-256 8cf4fd2dc9f429fa07e3071bc6ae56ab070fc45efd4918ca395560d3379d56ba

<a id="bank-identity"></a>

## Which bank account and journal?

**Experimental** · Establish the actual source account and its company owner before importing movements.

```mermaid
flowchart TB
  source["Select source account identifier and holder"]:::start
  owner{"Account belongs to this company?"}:::decision
  identity{"Unique company-bound bank identity?"}:::decision
  create["Create supported missing bank identity"]:::action
  journal{"Unique journal bound to that identity?"}:::decision
  new["Create supported missing bank journal"]:::action
  verify{"Currency and native relationships valid?"}:::decision
  done["Return source-verified bank journal"]:::terminal
  review["Resolve bank identity or configuration"]:::review
  source --> owner
  owner -->|"Yes"| identity
  owner -->|"No or unclear"| review
  identity -->|"One match"| journal
  identity -->|"Supported absence"| create
  identity -->|"Ambiguous or incomplete"| review
  create --> journal
  journal -->|"One match"| verify
  journal -->|"Supported absence"| new
  journal -->|"Ambiguous"| review
  new --> verify
  verify -->|"Yes"| done
  verify -->|"No"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Select source account identifier and holder

Use exact source occurrences and tenant/company identity. A bank name or shared currency alone is not enough.

- Next → Account belongs to this company?

#### Account belongs to this company?

Missing or conflicting holder evidence remains unresolved.

- Yes → Unique company-bound bank identity?
- No or unclear → Resolve bank identity or configuration

#### Unique company-bound bank identity?

Search bank accounts bound to the company partner. Incomplete or duplicate identity candidates require review.

- One match → Unique journal bound to that identity?
- Supported absence → Create supported missing bank identity
- Ambiguous or incomplete → Resolve bank identity or configuration

#### Create supported missing bank identity

Use explicit source account details and verify native company/partner relationships.

- Next → Unique journal bound to that identity?

#### Unique journal bound to that identity?

A generic bank journal with the same currency is not sufficient.

- One match → Currency and native relationships valid?
- Supported absence → Create supported missing bank journal
- Ambiguous → Resolve bank identity or configuration

#### Create supported missing bank journal

Check installed fields, code namespace and company/account relationship; read back the created journal.

- Next → Currency and native relationships valid?

#### Currency and native relationships valid?

Cross-company records, ambiguous journals or incompatible currencies must not be accepted.

- Yes → Return source-verified bank journal
- No → Resolve bank identity or configuration

#### Return source-verified bank journal

Subsequent rows must still pass their own import, duplicate and matching checks.

#### Resolve bank identity or configuration

Do not silently use the first available bank journal.

### Cases to challenge

- Two EUR accounts at the same bank still require different source identities.

### Implementation references

- experiments/jev/workflows/bank_identity.mjs — SHA-256 f3130d919370864906df5ea9018c88ff4e84f93d9183fe4201603129964d6832

<a id="bank"></a>

## Bank statements and reconciliation

**Experimental** · Import source movements, then distinguish matched, partially matched and unallocated rows. A matching closing balance alone is insufficient.

```mermaid
flowchart TB
  table{"Usable transaction table?"}:::decision
  columns{"Date, reference, signed amount and currency mapped?"}:::decision
  identity["Resolve bank identity and source balances ↗"]:::action
  row{"Next source row has supported date and amount?"}:::decision
  dup{"Existing transaction for journal/date/reference?"}:::decision
  import["Create or reuse and verify source row"]:::action
  already{"Already marked reconciled?"}:::decision
  rules["Apply installed Odoo reconciliation rules ↗"]:::action
  result{"What do native rules report?"}:::decision
  fallback["Select one supported posted open item"]:::action
  target{"One valid item with compatible payment direction?"}:::decision
  reconcile["Invoke native selected-item reconciliation"]:::action
  done["Record row outcome; compare native closing balance ↗"]:::terminal
  review["Retain row, extraction or review exception"]:::review
  table -->|"Yes"| columns
  table -->|"No"| review
  columns -->|"Yes"| identity
  columns -->|"No"| review
  identity -->|"Supported"| row
  identity -->|"Unresolved"| review
  row -->|"Yes"| dup
  row -->|"No"| review
  dup -->|"Absent or exact reuse"| import
  dup -->|"Conflicting"| review
  import --> already
  already -->|"Yes"| done
  already -->|"No"| rules
  rules --> result
  result -->|"Reconciled"| done
  result -->|"Needs review"| review
  result -->|"Still unallocated"| fallback
  fallback --> target
  target -->|"Yes"| reconcile
  target -->|"No; retain unallocated"| done
  reconcile --> done
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Usable transaction table?

If no table, classify ownership evidence, no-movement statement, or another source shape. Ownership is retained; an empty statement has a balance-continuity gap; other shapes need another extraction adapter.

- Yes → Date, reference, signed amount and currency mapped?
- No → Retain row, extraction or review exception

#### Date, reference, signed amount and currency mapped?

Select original columns and explicit shared currency or currency column. Mixed/foreign currencies require another adapter before effects.

- Yes → Resolve bank identity and source balances
- No → Retain row, extraction or review exception

#### Resolve bank identity and source balances

Establish holder/journal. Read explicit opening/closing balances and create the supported native statement. A statement is not an opening journal entry.

[Open related workflow: Which bank account and journal?](#bank-identity)

- Supported → Next source row has supported date and amount?
- Unresolved → Retain row, extraction or review exception

#### Next source row has supported date and amount?

Invalid dates, references or numeric representations leave this row unresolved. Other source rows can continue unless an execution error interrupts the runner.

- Yes → Existing transaction for journal/date/reference?
- No → Retain row, extraction or review exception

#### Existing transaction for journal/date/reference?

Source import identity and exact amount distinguish reuse from possible duplicate. Several/conflicting candidates require review.

- Absent or exact reuse → Create or reuse and verify source row
- Conflicting → Retain row, extraction or review exception

#### Create or reuse and verify source row

Read company, journal, statement, date, reference, amount and import identity. Already-reconciled reused rows return existing_source_verified; this branch does not repeat full relationship verification.

- Next → Already marked reconciled?

#### Already marked reconciled?

Reuse does not imply all original allocation reasoning was reassessed.

- Yes → Record row outcome; compare native closing balance
- No → Apply installed Odoo reconciliation rules

#### Apply installed Odoo reconciliation rules

Odoo applies native rules. Read the result; a rule requiring review stops automatic fallback for that row.

[Open related workflow: How automatic bank matching decides](#bank-rules)

- Next → What do native rules report?

#### What do native rules report?

Distinguish reconciled, needs_review and still unallocated.

- Reconciled → Record row outcome; compare native closing balance
- Needs review → Retain row, extraction or review exception
- Still unallocated → Select one supported posted open item

#### Select one supported posted open item

Read all scoped open invoices, then narrow by literal reference and currency. A reference is necessary but direction, party and split/combined indications still matter. Candidate overflow is not forced into a choice.

- Next → One valid item with compatible payment direction?

#### One valid item with compatible payment direction?

MULTIPLE, no match, ambiguous choice or unsupported open-item shape remains unallocated.

- Yes → Invoke native selected-item reconciliation
- No; retain unallocated → Record row outcome; compare native closing balance

#### Invoke native selected-item reconciliation

Odoo performs reconciliation. Read whether the outcome is full, partial or still unallocated.

- Next → Record row outcome; compare native closing balance

#### Record row outcome; compare native closing balance

After rows, compare Odoo closing balance with source. Runner status still says remaining verification. Correct closing balance does not certify every counterpart or opening ledger entry.

[Open related workflow: Statement balances and reuse](#bank-balances)

#### Retain row, extraction or review exception

Do not fabricate a balancing line. Runtime execution errors interrupt further writes and require inspection of already created rows.

### Cases to challenge

- A statement with no movements currently lacks the ordinary balance-continuity branch.
- A combined payment can remain imported but unallocated.
- A reused reconciled row is not proof that the current branch rechecked the full original allocation.

### Implementation references

- experiments/jev/workflows/bank_rows.mjs — SHA-256 84e1ce4d389823d73d1b2069284b816692254a31501303814cebf27ce0b8006a
- experiments/jev/workflows/bank_statement.mjs — SHA-256 f58eea304761a26d833d3935edc26c7f6216421778f8016da462583e45f42250
- odoo_addons/eisledger_bank_reconcile/models/bank_statement_line.py — SHA-256 a3be6c93cb031b1be5ff0958c39c6dc2b2f8c0d860f5bdbefe45ce6f19e71ac4

<a id="payroll"></a>

## Payroll: facts and record matching

**Experimental** · A focused payroll flow establishes source facts and matches records before Odoo preparation. It is not a general annual, multi-employee orchestration engine.

```mermaid
flowchart TB
  docs["Classify payroll documents"]:::start
  facts["Select original facts by evidence group"]:::action
  enough{"Facts sufficient and non-conflicting for this group?"}:::decision
  match["Match company then employee"]:::action
  records{"Existing exact record or supported NEW?"}:::decision
  depend["Match contract, tax card, structure and calendar"]:::action
  plan["Build supported evidence and record operations"]:::action
  execute["Execute ordered writes and verify identities"]:::action
  next["Refresh context and prepare the period ↗"]:::terminal
  handoff["Retain facts and precise unresolved handoff"]:::review
  docs --> facts
  facts --> enough
  enough -->|"Yes"| match
  enough -->|"Missing or conflicting"| handoff
  match --> records
  records -->|"Existing or supported NEW"| depend
  records -->|"Unresolved or incomplete list"| handoff
  depend -->|"Dependencies supported"| plan
  depend -->|"Missing dependency"| handoff
  plan --> execute
  execute -->|"Verified"| next
  execute -->|"Ambiguous write or mismatch"| handoff
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Classify payroll documents

Employer registration, ACD/AAA notices, employee contract/period evidence and tax card. Other or ambiguous documents are retained as handoffs.

- Next → Select original facts by evidence group

#### Select original facts by evidence group

Company and employer identifiers; effective authority notices; employee name/matricule; contract terms; payroll period inputs; applicable tax-card facts. Exact source occurrences preserve evidence.

- Next → Facts sufficient and non-conflicting for this group?

#### Facts sufficient and non-conflicting for this group?

Missing sources or NONE/AMBIGUOUS selections are retained precisely. A fact rejected by group sufficiency is not promoted into usable identity.

- Yes → Match company then employee
- Missing or conflicting → Retain facts and precise unresolved handoff

#### Match company then employee

Employee requires actual company context and supported identity. Match name/matricule/company; duplicate exact identities require review.

- Next → Existing exact record or supported NEW?

#### Existing exact record or supported NEW?

NEW employee/contract/tax-card is allowed only when the scoped query is complete and no matching identity exists.

- Existing or supported NEW → Match contract, tax card, structure and calendar
- Unresolved or incomplete list → Retain facts and precise unresolved handoff

#### Match contract, tax card, structure and calendar

Employee-dependent records require that employee identity. Structure and calendar use company scope. Dependencies constrain later context.

- Dependencies supported → Build supported evidence and record operations
- Missing dependency → Retain facts and precise unresolved handoff

#### Build supported evidence and record operations

Employer/authority recording and tax-card recording are distinct transitions. A returned tax-card ID alone is not proof that it was recorded.

- Next → Execute ordered writes and verify identities

#### Execute ordered writes and verify identities

Publish facts only after verification. Supported independent work can exist alongside precise missing inputs. Ambiguous writes require reconciliation.

- Verified → Refresh context and prepare the period
- Ambiguous write or mismatch → Retain facts and precise unresolved handoff

#### Refresh context and prepare the period

Configuration and calculation have their own gates.

[Open related workflow: Payroll: configuration, calculation and package](#payroll-prepare)

#### Retain facts and precise unresolved handoff

The machine handoff is not human approval required before calculation. Model evaluator failure stops this machine; broader isolation across employees requires separate orchestration.

### Cases to challenge

- One employee’s missing tax card should not conceptually prevent other employees’ supported work; general orchestration is still a gap.
- A new employee can be created without first existing in Odoo when evidence and complete absence checks support it.

### Implementation references

- experiments/jev/branching/machine.mjs — SHA-256 403c651926f75e5e29b49aed986444bd187041a4dcc12c19fc321ca8f7601d24
- experiments/jev/branching/context.mjs — SHA-256 2c4a65e0b5b3c48d08d24380a779fb7ab712f9e7def743f45a8bb2db7f3daa76
- experiments/jev/branching/plan.mjs — SHA-256 510cf64be4c544602e9546e432c39c10b3ad417745562d46d80b73e9f9eb6d1f
- experiments/jev/branching/dependencies.mjs — SHA-256 b7d4d4e02b1874d78ec503e01e1ba33b1c376c0be0e1c722a26d6cae025ce7f9

<a id="payroll-prepare"></a>

## Payroll: configuration, calculation and package

**Experimental** · Odoo owns hours derivation where supported, payroll calculations, finalization, posting and artifacts. Preparation can go beyond a draft.

```mermaid
flowchart TB
  config["Resolve payroll journal and posting accounts"]:::start
  records{"Exactly one applicable contract and recorded card?"}:::decision
  period{"Period, paid/theoretical hours and calendars supported?"}:::decision
  identity{"Single supported recorded source-message identity?"}:::decision
  setup["Bind journal; ensure native period case"]:::action
  existing{"Case setup clean and no existing payslip?"}:::decision
  inputs["Create payslip and apply original inputs"]:::action
  prepare["Ask Odoo to prepare maximally"]:::action
  verify{"Same attempt identity and digest on inspection?"}:::decision
  ready{"Prepared and ready for internal expert review?"}:::decision
  package["Build package and inspect again"]:::terminal
  review["Retain source, configuration or native exception"]:::review
  config --> records
  records -->|"Yes"| period
  records -->|"No"| review
  period -->|"Yes"| identity
  period -->|"No"| review
  identity -->|"Yes"| setup
  identity -->|"No"| review
  setup --> existing
  existing -->|"Yes"| inputs
  existing -->|"No"| review
  inputs --> prepare
  prepare --> verify
  verify -->|"Yes"| ready
  verify -->|"No"| review
  ready -->|"Yes"| package
  ready -->|"No"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Resolve payroll journal and posting accounts

Select suitable installed roles or supported new records. Required roles include salary expense, employer contribution, net payable, withholding, social and benefit clearing. Verify configuration writes.

- Next → Exactly one applicable contract and recorded card?

#### Exactly one applicable contract and recorded card?

Context must identify the employee, company and applicable records. Multiple contracts/cards or a draft card leave preparation unresolved.

- Yes → Period, paid/theoretical hours and calendars supported?
- No → Retain source, configuration or native exception

#### Period, paid/theoretical hours and calendars supported?

Dates and period hours need source facts. Scheduled hours use explicit override or installed Odoo calendar derivation; the agent does not calculate them. Journal and company/contract calendars must be available.

- Yes → Single supported recorded source-message identity?
- No → Retain source, configuration or native exception

#### Single supported recorded source-message identity?

The continuation currently requires one source-message identity across its recorded authority-evidence query. Several identities or a query at its limit are unresolved.

- Yes → Bind journal; ensure native period case
- No → Retain source, configuration or native exception

#### Bind journal; ensure native period case

Verify company, employee, dates, source message and returned run/case identity. ensure_period_cases does not itself calculate payroll.

- Next → Case setup clean and no existing payslip?

#### Case setup clean and no existing payslip?

Setup issues, multiple cases or an existing payslip/request-key match require resolution. Existing payslip resume is not implemented by this continuation.

- Yes → Create payslip and apply original inputs
- No → Retain source, configuration or native exception

#### Create payslip and apply original inputs

Invoke native onchange preparation and verify employee/company/contract/card/request identity and original paid/theoretical hours.

- Next → Ask Odoo to prepare maximally

#### Ask Odoo to prepare maximally

Odoo may calculate, finalize, post internally and generate artifacts. No pre-certified ruleset or human permission gate is imposed before internal preparation.

- Next → Same attempt identity and digest on inspection?

#### Same attempt identity and digest on inspection?

Read the actual inspected state and artifacts; a method returning successfully is not enough.

- Yes → Prepared and ready for internal expert review?
- No → Retain source, configuration or native exception

#### Prepared and ready for internal expert review?

Only prepared with ready or ready_with_exceptions builds the internal review package. Other native preparation states retain their issues.

- Yes → Build package and inspect again
- No → Retain source, configuration or native exception

#### Build package and inspect again

This is an internal review package, not evidence that a human approved it or that salary/payment/filing occurred.

#### Retain source, configuration or native exception

Do not invent hours, rates or missing inputs. A missing Odoo calculation capability is a localization/configuration gap.

### Cases to challenge

- An existing payslip does not silently trigger recalculation or duplicate creation.
- A contract calendar may let Odoo derive scheduled hours; the agent must not derive them itself.
- Sources spread over several recorded message identities expose a current continuation limitation.

### Implementation references

- experiments/jev/branching/payroll_continuation.mjs — SHA-256 d3fe3698f0da78dafa5af3c8fcd14748fe5f1dda9b0fb6543ac719469884db6b
- experiments/jev/branching/configuration.mjs — SHA-256 4940c4446eb001e4a617dcbc5f425d448324374f3c351e00f7e2976d40c86f64
- experiments/jev/branching/account_creation.mjs — SHA-256 274e6637990fcf41b6555f1279fc6b9b1a3b22cc49733fc0fd85f088ae91a90b
- experiments/jev/branching/period.mjs — SHA-256 139bec9629894949481c2178ee231f32b24d814c5616e23ef2ccbf6a025efaf7

<a id="vat"></a>

## Periodic VAT preparation

**Experimental** · The concrete bank/opening/VAT flow is a bounded probe. The general VAT catalog requires ledger completeness, but does not itself establish it.

```mermaid
flowchart TB
  sources["Select source period, regime and opening evidence"]:::start
  complete{"All required scope and inputs supported?"}:::decision
  existing{"Opening or bank records already exist?"}:::decision
  opening["Create and verify native opening and bank work"]:::action
  regime["Apply evidenced company filing identity and regime"]:::action
  compute["Create declaration; Odoo computes VAT grids"]:::action
  artifacts["Generate XML; validate locally; generate PDF"]:::action
  valid{"Native declaration and artifacts verified?"}:::decision
  review["Internal review package only"]:::terminal
  gap["Resolve scope, resume or native validation gap"]:::review
  sources --> complete
  complete -->|"Yes"| existing
  complete -->|"No"| gap
  existing -->|"Yes"| gap
  existing -->|"No"| opening
  opening -->|"Verified"| regime
  opening -->|"Mismatch"| gap
  regime --> compute
  compute --> artifacts
  artifacts --> valid
  valid -->|"Yes"| review
  valid -->|"No"| gap
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Select source period, regime and opening evidence

The probe needs explicit bank/capital opening entries, statement balances, one movement, dates, declarant identity, filing frequency/regime and source/client period completeness.

- Next → All required scope and inputs supported?

#### All required scope and inputs supported?

Missing facts, unsupported tax/form scope or incomplete source coverage cannot be replaced by assumptions.

- Yes → Opening or bank records already exist?
- No → Resolve scope, resume or native validation gap

#### Opening or bank records already exist?

This bounded probe does not automatically resume existing opening/bank records.

- Yes → Resolve scope, resume or native validation gap
- No → Create and verify native opening and bank work

#### Create and verify native opening and bank work

Post source-backed opening move, import statement/movement, reconcile selected item and verify native balances. No locally calculated opening or balance.

- Verified → Apply evidenced company filing identity and regime
- Mismatch → Resolve scope, resume or native validation gap

#### Apply evidenced company filing identity and regime

Use supported installed regime/frequency choices and source identities.

- Next → Create declaration; Odoo computes VAT grids

#### Create declaration; Odoo computes VAT grids

Odoo calculates from its ledger. A declaration total is never calculated independently.

- Next → Generate XML; validate locally; generate PDF

#### Generate XML; validate locally; generate PDF

Use native methods and retain validation results. Form/version or schema failures are explicit.

- Next → Native declaration and artifacts verified?

#### Native declaration and artifacts verified?

Compare intended identity, period and returned native/artifact state.

- Yes → Internal review package only
- No → Resolve scope, resume or native validation gap

#### Internal review package only

No eCDF submission or authority acceptance is implied. External filing needs human review outside this execution authority.

#### Resolve scope, resume or native validation gap

Do not recreate known opening/bank records or ask the client to supply a missing software capability.

### Cases to challenge

- Client saying “all documents sent” does not implement general discovery of missing ledger work.
- Local XML validation does not mean AED accepted a return.

### Implementation references

- experiments/jev/workflows/bank_vat.mjs — SHA-256 28e385192d163df6bbb23c0497359fd6cda839ecfe373b6702b6524a2c6911e5
- experiments/jev/workflows/catalog.mjs — SHA-256 43e1474a46179564bdd4e37f24bcdb5bfd85b3dfb309abdcc13845ae9f1fe767

<a id="annual"></a>

## Annual VAT and annual accounts

**Declared only** · These paths describe the catalog’s intended dependencies and native methods. A generic executable adapter and general completeness discovery are not established here.

```mermaid
flowchart TB
  request{"Which annual preparation is requested?"}:::decision
  vat{"Annual VAT inputs supported?"}:::decision
  vatprepare["Declared: create and prepare annual VAT"]:::action
  accounts{"Annual accounts inputs supported?"}:::decision
  accountprepare["Declared: prepare XML package and PDFs"]:::action
  adapter["Executable integration still required"]:::gap
  missing["Retain precise missing dependency"]:::review
  human["Human review before any external filing"]:::stop
  request -->|"Annual VAT"| vat
  request -->|"Annual accounts"| accounts
  vat -->|"Supported"| vatprepare
  vat -->|"Missing or ambiguous"| missing
  accounts -->|"Supported"| accountprepare
  accounts -->|"Missing or ambiguous"| missing
  vatprepare --> adapter
  accountprepare --> adapter
  adapter -->|"Only after real preparation"| human
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Which annual preparation is requested?

Start from company identity, requested year and ledger completeness. A declared node is not proof of execution.

- Annual VAT → Annual VAT inputs supported?
- Annual accounts → Annual accounts inputs supported?

#### Annual VAT inputs supported?

Supported year/form/regime, supplementary evidence and any cash-accounting workpaper. Odoo owns calculations.

- Supported → Declared: create and prepare annual VAT
- Missing or ambiguous → Retain precise missing dependency

#### Declared: create and prepare annual VAT

Native action_prepare is intended to create an immutable local XML version with validation metadata, followed by PDF and read-back.

- Next → Executable integration still required

#### Annual accounts inputs supported?

Current/comparative periods, ledger or evidenced audited snapshots, PCN mappings, closing moves, staff/entity facts and earnings allocation evidence. No invented approvals.

- Supported → Declared: prepare XML package and PDFs
- Missing or ambiguous → Retain precise missing dependency

#### Declared: prepare XML package and PDFs

Native annual-accounts methods own totals and package generation. Verify returned preparation and artifacts.

- Next → Executable integration still required

#### Executable integration still required

These catalog descriptions must be bound to real run/verify adapters. Neither path is invoked by the current tenant mail runner.

- Only after real preparation → Human review before any external filing

#### Retain precise missing dependency

Missing source facts, mapping, native capability or period completeness remain explicit; do not fabricate a filing.

#### Human review before any external filing

No authority credentials or submission power are provided to the accounting workflow.

### Cases to challenge

- Comparative figures need ledger or evidenced audited snapshots.
- Profit allocation needs the actual allocation evidence, not an inferred approval.

### Implementation references

- experiments/jev/workflows/catalog.mjs — SHA-256 43e1474a46179564bdd4e37f24bcdb5bfd85b3dfb309abdcc13845ae9f1fe767

<a id="journals"></a>

## Assets, loans and closing adjustments

**Declared only** · The catalog defines source-backed journal preparation. It does not supply a general depreciation, loan-interest, accrual or profit-allocation engine.

```mermaid
flowchart TB
  source["Identify economic treatment and evidence"]:::start
  calc{"Does this treatment require a calculation?"}:::decision
  odoo{"Actual Odoo calculation capability available?"}:::decision
  native["Use Odoo calculation with supported inputs"]:::action
  duplicate{"Existing entry or correction to resolve?"}:::decision
  draft["Declared: create and verify draft journal"]:::action
  post{"Posting scope supported after verification?"}:::decision
  posted["Declared: post and verify final move"]:::terminal
  hold["Keep draft or unresolved dependency"]:::review
  source --> calc
  calc -->|"Yes"| odoo
  calc -->|"No; source amounts"| duplicate
  odoo -->|"Yes"| native
  odoo -->|"No"| hold
  native --> duplicate
  duplicate -->|"Yes; unresolved"| hold
  duplicate -->|"No / identity resolved"| draft
  draft --> post
  post -->|"Yes"| posted
  post -->|"No"| hold
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Identify economic treatment and evidence

Loan agreement, asset evidence, opening balance, closing adjustment or profit allocation; inspect source dates/amounts, accounts and prior treatment.

- Next → Does this treatment require a calculation?

#### Does this treatment require a calculation?

The agent may select facts and installed capabilities but may not perform accounting arithmetic.

- Yes → Actual Odoo calculation capability available?
- No; source amounts → Existing entry or correction to resolve?

#### Actual Odoo calculation capability available?

A model or method name alone does not prove it supports the particular treatment.

- Yes → Use Odoo calculation with supported inputs
- No → Keep draft or unresolved dependency

#### Use Odoo calculation with supported inputs

Preserve provenance and verify native outputs. Never fill a missing capability with a spreadsheet or ad hoc formula.

- Next → Existing entry or correction to resolve?

#### Existing entry or correction to resolve?

Declared duplicate search must precede draft creation. Correction identity needs explicit handling.

- Yes; unresolved → Keep draft or unresolved dependency
- No / identity resolved → Declared: create and verify draft journal

#### Declared: create and verify draft journal

Source-backed lines, native totals and relationships must be verified. General adapters remain unbound; only bounded opening work exists in the bank/VAT probe.

- Next → Posting scope supported after verification?

#### Posting scope supported after verification?

Catalog requires separate checked and posting-supported facts.

- Yes → Declared: post and verify final move
- No → Keep draft or unresolved dependency

#### Declared: post and verify final move

Internal posting does not authorize external payment or filing.

#### Keep draft or unresolved dependency

Missing calculation/configuration is an internal gap. Missing/ambiguous accounting facts remain review or client-input work as appropriate.

### Cases to challenge

- An asset invoice being posted does not imply depreciation is prepared.
- No interest calculation may be substituted outside Odoo if a loan capability is missing.

### Implementation references

- experiments/jev/workflows/catalog.mjs — SHA-256 43e1474a46179564bdd4e37f24bcdb5bfd85b3dfb309abdcc13845ae9f1fe767
- experiments/jev/workflows/bank_vat.mjs — SHA-256 28e385192d163df6bbb23c0497359fd6cda839ecfe373b6702b6524a2c6911e5

<a id="authority"></a>

## Authority evidence and payroll documents

**Declared only** · Payroll-related authority recording has a concrete experimental path. The general notice and document-generator routes below remain declared workflow contracts.

```mermaid
flowchart TB
  route{"Notice/evidence or document-generation request?"}:::decision
  facts{"Authority, identity, effective dates and facts supported?"}:::decision
  contract["Inspect supported evidence-application contract"]:::action
  apply["Ingest, record/apply and verify destination ↗"]:::action
  generator["Inspect actual document-generator requirements"]:::action
  ready{"All required verified inputs available?"}:::decision
  generate["Declared: generate and verify internal package"]:::action
  done["Retain verified result and integration scope"]:::terminal
  review["Resolve source or generator gap"]:::review
  route -->|"Notice or evidence"| facts
  route -->|"Document request"| generator
  facts -->|"Yes"| contract
  facts -->|"No"| review
  contract --> apply
  apply -->|"Verified"| done
  apply -->|"Unsupported or mismatch"| review
  generator --> ready
  ready -->|"Yes"| generate
  ready -->|"No"| review
  generate -->|"Verified"| done
  generate -->|"Mismatch"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Notice/evidence or document-generation request?

An incoming authority receipt is evidence of its stated status, not permission to infer acceptance elsewhere.

- Notice or evidence → Authority, identity, effective dates and facts supported?
- Document request → Inspect actual document-generator requirements

#### Authority, identity, effective dates and facts supported?

Select company/employee identity, document kind, exact identifiers and source facts. Payroll source matching is covered separately.

- Yes → Inspect supported evidence-application contract
- No → Resolve source or generator gap

#### Inspect supported evidence-application contract

Retain original source before ingestion. Inspect supported projection fields rather than applying arbitrary text instructions.

- Next → Ingest, record/apply and verify destination

#### Ingest, record/apply and verify destination

Typed projection can update supported configuration. Tax-card recording is its own transition. Concrete payroll orchestration enforces these dependencies.

[Open related workflow: Payroll: facts and record matching](#payroll)

- Verified → Retain verified result and integration scope
- Unsupported or mismatch → Resolve source or generator gap

#### Inspect actual document-generator requirements

The declared generator describes supported document types and required period/employee/payroll records.

- Next → All required verified inputs available?

#### All required verified inputs available?

Do not infer a document generator from a method’s name or fabricate supporting payroll facts.

- Yes → Declared: generate and verify internal package
- No → Resolve source or generator gap

#### Declared: generate and verify internal package

Prepare_document_package output is an internal artifact. It is not an external authority submission.

- Verified → Retain verified result and integration scope
- Mismatch → Resolve source or generator gap

#### Retain verified result and integration scope

General routes still require executable adapters. Keep the difference between supported payroll evidence and all possible authority correspondence visible.

#### Resolve source or generator gap

Unsupported notice type, ambiguous identity, missing period or absent generator capability remains explicit.

### Cases to challenge

- An authority receipt must be genuine supplied evidence before acceptance is recorded.
- An available payroll document generator does not mean every requested certificate is supported.

### Implementation references

- experiments/jev/workflows/catalog.mjs — SHA-256 43e1474a46179564bdd4e37f24bcdb5bfd85b3dfb309abdcc13845ae9f1fe767
- experiments/jev/branching/plan.mjs — SHA-256 510cf64be4c544602e9546e432c39c10b3ad417745562d46d80b73e9f9eb6d1f
- experiments/jev/branching/actions.mjs — SHA-256 3ddbedaae79f427a3d411df09bab55ed2ce0694d1a43a6a55f5def2822a26362

<a id="recovery"></a>

## Late evidence, corrections and interruption

**Experimental** · There are several different recovery mechanisms. None should be described as a universal “retry the whole accounting job” rule.

```mermaid
flowchart TB
  event{"What changed or failed?"}:::decision
  intake["Recheck document publication ↗"]:::action
  pending{"Is the POS tender fact still pending?"}:::decision
  signature{"New, unattempted evidence signature?"}:::decision
  classify["Reassess tender without ledger writes"]:::action
  outcome{"Resolved, still missing or contradictory?"}:::decision
  settlement["Attempt separate supported settlement ↗"]:::action
  wait["Remain pending or leave resolved fact unchanged"]:::stop
  provider["Bounded provider retry only if configured"]:::action
  write["Inspect actual native ledger before any replay"]:::review
  review["Retain contradiction or recovery-required state"]:::review
  event -->|"Document resend/restart"| intake
  event -->|"New POS evidence"| pending
  event -->|"Model failure"| provider
  event -->|"Uncertain financial write"| write
  pending -->|"Yes"| signature
  pending -->|"No"| wait
  signature -->|"Yes"| classify
  signature -->|"No"| wait
  classify -->|"Completed"| outcome
  classify -->|"Interrupted"| review
  outcome -->|"Resolved"| settlement
  outcome -->|"Still missing"| wait
  outcome -->|"Contradiction"| review
  provider -->|"Attempts exhausted"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### What changed or failed?

Distinguish document intake replay, pending POS evidence, provider failure and uncertain financial write.

- Document resend/restart → Recheck document publication
- New POS evidence → Is the POS tender fact still pending?
- Model failure → Bounded provider retry only if configured
- Uncertain financial write → Inspect actual native ledger before any replay

#### Recheck document publication

Current tenant intake reuses unchanged classification and rechecks archive publication. New-message identity is not automatic economic-case linking.

[Open related workflow: Archive, readiness and resends](#archive)

#### Is the POS tender fact still pending?

The experimental evidence queue watches unresolved tender. Resolved entries are not universally invalidated by later contradictions.

- Yes → New, unattempted evidence signature?
- No → Remain pending or leave resolved fact unchanged

#### New, unattempted evidence signature?

Signature includes source hash, extracted-text hash and routing kind. Reordering or repeating identical evidence does not count as new.

- Yes → Reassess tender without ledger writes
- No → Remain pending or leave resolved fact unchanged

#### Reassess tender without ledger writes

Claim once for that signature; compare tender/form/origin with the recorded sale.

- Completed → Resolved, still missing or contradictory?
- Interrupted → Retain contradiction or recovery-required state

#### Resolved, still missing or contradictory?

A resolved tender may permit a separate settlement attempt, which still requires native duplicate checks.

- Resolved → Attempt separate supported settlement
- Still missing → Remain pending or leave resolved fact unchanged
- Contradiction → Retain contradiction or recovery-required state

#### Attempt separate supported settlement

Do not recreate the sale. Verify native identity and actual existing effects.

[Open related workflow: POS: sale or payment event?](#pos)

#### Remain pending or leave resolved fact unchanged

No repeated model decision for unchanged pending evidence. Later contradictions to already-resolved facts need an explicit correction process.

#### Bounded provider retry only if configured

Retry a model decision within configured attempts/deadline. This does not repeat Odoo operations. Exhaustion retains a precise failure.

- Attempts exhausted → Retain contradiction or recovery-required state

#### Inspect actual native ledger before any replay

An ambiguous dispatch or failed read-back may have created records. Scheduler stops further progress for reconciliation; it does not blindly repeat the mutation.

#### Retain contradiction or recovery-required state

An interrupted running queue claim is not automatically redispatched. The stage queue does not prove universal restart recovery or descendant correction propagation.

### Cases to challenge

- A timeout after posting is not permission to post again.
- A corrected document does not automatically propagate through every previously completed filing.

### Implementation references

- experiments/jev/workflows/evidence_dependencies.mjs — SHA-256 16bd3f96f405cf45af31d0f2d66316b43b0d48d2e4e7cbe2be43976ec5d74a86
- experiments/jev/workflows/pos_resume.mjs — SHA-256 a08da26b8930e4aeb492cd8194403ba5f8f7e36dd033c6996041825ddafe794b
- experiments/jev/branching/scheduler.mjs — SHA-256 3dbbef57b0b201ae0d19ac61e6afb7c215423db239bada85bcb1fe0f652455e7
- packages/tenant-workflows/engine.mjs — SHA-256 82641f78524149e1c3056c8a0c545d650f9a437046ae6b45af3fca42fc503fd3
- packages/workflow-runtime/runtime.mjs — SHA-256 ff87b39d52b5247976c45135c2dc51b7e34ae6f63ccd51cf791951f65b4155a2

<a id="bank-rules"></a>

## How automatic bank matching decides

**Experimental** · Native reconciliation rules try first; an unresolved result can then reach the experimental source-based matching fallback.

```mermaid
flowchart TB
  rules["Read automatic company reconciliation rules"]:::start
  refs{"Exact business reference found in payment text?"}:::decision
  one{"Exactly one open item for the reference?"}:::decision
  eligible{"Native eligibility and currency agree?"}:::decision
  automatic{"Native rule authorizes automatic reconciliation?"}:::decision
  state{"Candidate still open and company-correct?"}:::decision
  suspense{"Only supported liquidity and one suspense line?"}:::decision
  plan{"Odoo can complete the native plan?"}:::decision
  execute["Execute native reconciliation and inspect"]:::terminal
  fallback["Unresolved: return to row matching ↗"]:::review
  review["Stop automatic allocation for review"]:::review
  rules --> refs
  refs -->|"Yes"| one
  refs -->|"No; other rule may apply"| automatic
  one -->|"Yes"| eligible
  one -->|"No"| fallback
  eligible -->|"Yes"| automatic
  eligible -->|"No"| fallback
  automatic -->|"Yes"| state
  automatic -->|"No"| fallback
  state -->|"Yes"| suspense
  state -->|"No"| fallback
  suspense -->|"Yes"| plan
  suspense -->|"No"| review
  plan -->|"Yes"| execute
  plan -->|"No"| fallback
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Read automatic company reconciliation rules

Only enabled auto-reconcile invoice-matching or write-off-suggestion rules in this company are considered. Existing reconciled rows are returned without another mutation.

- Next → Exact business reference found in payment text?

#### Exact business reference found in payment text?

Preserve case, leading zeros and identifier boundaries. An invoice reference embedded in a longer slash/hyphen identifier is not a match.

- Yes → Exactly one open item for the reference?
- No; other rule may apply → Native rule authorizes automatic reconciliation?

#### Exactly one open item for the reference?

Detect multiple/duplicate invoice references before narrowing party, direction or currency. Do not silently settle one part of a combined payment.

- Yes → Native eligibility and currency agree?
- No → Unresolved: return to row matching

#### Native eligibility and currency agree?

Company, open-item domain, party/direction rules and currency must support the one selected candidate.

- Yes → Native rule authorizes automatic reconciliation?
- No → Unresolved: return to row matching

#### Native rule authorizes automatic reconciliation?

Rules can remain unresolved. A configured write-off rule can provide a native plan independently of invoice reference matching.

- Yes → Candidate still open and company-correct?
- No → Unresolved: return to row matching

#### Candidate still open and company-correct?

Lock and reread competing items. Changed/reconciled candidates do not reuse stale state.

- Yes → Only supported liquidity and one suspense line?
- No → Unresolved: return to row matching

#### Only supported liquidity and one suspense line?

Existing non-suspense allocation returns needs_review. Do not overwrite an earlier allocation.

- Yes → Odoo can complete the native plan?
- No → Stop automatic allocation for review

#### Odoo can complete the native plan?

Odoo prepares/recomputes suspense, applies configured rule and open items, then decides whether reconciliation is possible.

- Yes → Execute native reconciliation and inspect
- No → Unresolved: return to row matching

#### Execute native reconciliation and inspect

The handler reads is_reconciled. A successful operation is reported as native reconciliation, not an independent mathematical proof.

#### Unresolved: return to row matching

The row handler may ask for a single evidenced open item. No automatic match is not proof no payable/receivable exists.

[Open related workflow: Bank statements and reconciliation](#bank)

#### Stop automatic allocation for review

A native needs_review result blocks the model fallback for this row.

### Cases to challenge

- INV-001 must not match INV-001-REV merely because it is a prefix.
- Several open items sharing a reference are detected before choosing a party.

### Implementation references

- odoo_addons/eisledger_bank_reconcile/models/bank_statement_line.py — SHA-256 a3be6c93cb031b1be5ff0958c39c6dc2b2f8c0d860f5bdbefe45ce6f19e71ac4
- odoo_addons/eisledger_bank_reconcile/models/reconcile_model.py — SHA-256 a00000f6b4a81f1313e8fab3d20fcbc31c9df36e8b4b14a5e55a473d93488080
- experiments/jev/workflows/bank_rows.mjs — SHA-256 84e1ce4d389823d73d1b2069284b816692254a31501303814cebf27ce0b8006a

<a id="bank-balances"></a>

## Statement balances and reuse

**Experimental** · Opening and closing balances are copied from the statement. Odoo computes the resulting statement balance after row import.

```mermaid
flowchart TB
  source["Select explicit signed opening and closing balances"]:::start
  supported{"Both source balances uniquely supported?"}:::decision
  identity{"Same source statement already exists?"}:::decision
  create["Create native statement with source balances"]:::action
  read{"Existing or new statement matches source inputs?"}:::decision
  rows["Process native movement rows ↗"]:::action
  match{"Native closing and source balances agree?"}:::decision
  done["Statement balances match"]:::terminal
  review["Retain balance exception"]:::review
  source --> supported
  supported -->|"Yes"| identity
  supported -->|"No"| review
  identity -->|"One existing"| read
  identity -->|"Absent"| create
  identity -->|"Multiple"| review
  create --> read
  read -->|"Yes"| rows
  read -->|"No"| review
  rows --> match
  match -->|"Yes"| done
  match -->|"No"| review
classDef start fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef terminal fill:#dcebdd,stroke:#668c70,color:#244a31,rx:12,ry:12
classDef action fill:#fafff9,stroke:#98b39a,color:#2a4b35,rx:7,ry:7
classDef decision fill:#fff9e5,stroke:#b9a268,color:#5e5029
classDef review fill:#fff1df,stroke:#c3a070,color:#79532d,rx:7,ry:7
classDef gap fill:#f9e8e1,stroke:#bc8b7e,color:#824e42,rx:7,ry:7
classDef stop fill:#edf0ea,stroke:#a3af9e,color:#61705c,rx:12,ry:12
```

### Decisions and actions

#### Select explicit signed opening and closing balances

Do not derive balances from transactions. Preserve the full sign; unsupported parentheses/comma representations or too many candidates stay unresolved.

- Next → Both source balances uniquely supported?

#### Both source balances uniquely supported?

A missing or ambiguous balance returns unresolved. The bank-row runner can still process rows without a created statement; do not mistake that for complete statement verification.

- Yes → Same source statement already exists?
- No → Retain balance exception

#### Same source statement already exists?

Identity includes company, journal and original source hash. Search by generated source identity; more than one candidate is ambiguous.

- One existing → Existing or new statement matches source inputs?
- Absent → Create native statement with source balances
- Multiple → Retain balance exception

#### Create native statement with source balances

Creation records stated balance_start and balance_end_real. It does not create the opening journal entry.

- Next → Existing or new statement matches source inputs?

#### Existing or new statement matches source inputs?

Require exact identity, opening and stated closing balances. A changed existing record is not silently overwritten.

- Yes → Process native movement rows
- No → Retain balance exception

#### Process native movement rows

Row import links the statement where available. Read the final native statement once rows have been processed.

[Open related workflow: Bank statements and reconciliation](#bank)

- Next → Native closing and source balances agree?

#### Native closing and source balances agree?

Compare native balance_end with explicit closing, and preserve exact opening and stated closing. is_complete/is_valid are read but are not the whole match predicate.

- Yes → Statement balances match
- No → Retain balance exception

#### Statement balances match

This does not prove opening ledger correctness, absence of missing statements or correct counterpart allocation.

#### Retain balance exception

Never create a calculated balancing transaction to make the statement agree.

### Cases to challenge

- A balanced imported statement can still contain unallocated suspense entries.
- A changed extraction can require new interpretation even when original bytes are unchanged.

### Implementation references

- experiments/jev/workflows/bank_statement.mjs — SHA-256 f58eea304761a26d833d3935edc26c7f6216421778f8016da462583e45f42250
- experiments/jev/workflows/bank_rows.mjs — SHA-256 84e1ce4d389823d73d1b2069284b816692254a31501303814cebf27ce0b8006a
