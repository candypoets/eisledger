# Payroll branching lab

An offline state machine for the synthetic January 2025 payroll pack. It replaces one flat 66-question request with document routing, focused source questions, and dependent Odoo context queries. It does not assert that Jev outperforms Sol.

The fixture contains five PDFs: employer/CCSS registration and configuration; ACD employer identifier; AAA accident factor; Alice Focus's employment contract plus January period register; electronic tax card. Sources include EUR 3500.00 monthly salary, 40 hours/week, standard monthly hours 173, paid hours 173, theoretical hours 173, tax class 2 and EUR 115.00 monthly deduction. Scheduled period hours are not separately stated. The original retained pre-state has no Alice employee, contract or tax card; payroll configuration is incomplete.

```mermaid
flowchart TD
  OCR[Each extracted document] --> Classify[Jev: document kind]
  Classify --> Identity[Company and employee facts]
  Classify --> Notices[Employer / ACD / AAA facts]
  Classify --> Terms[Contract and period facts]
  Classify --> Card[Tax-card facts]
  Identity --> Company[Fetch scoped company candidates]
  Company --> Employee[Fetch employee candidates]
  Employee --> Contract[Fetch employee contracts or establish NEW]
  Employee --> TaxCard[Fetch employee tax cards or establish NEW]
  Terms --> Contract
  Card --> TaxCard
  Company --> Config[Fetch payroll configuration]
  Contract --> Plan[Construct inert Odoo input plan]
  TaxCard --> Plan
  Notices --> Plan
  Config --> Plan
  Classify -->|unsupported / ambiguous| Sol[Sol handoff packet]
  Plan -->|unresolved dependencies| Sol
```

`machine.mjs` owns state and transitions. Its injected evaluator receives only the current packet. Classification receives content without the fixture's known role or filename label. Source branches ask for exact source candidates and an explicit evidence-status decision. Conflicting/unsupported branch facts remain recorded but cannot feed matching or plan construction. Missing individual inputs do not discard unrelated supported facts. No confidence threshold is being certified in this prototype; decisions retain their original distributions.

`context.mjs` produces read-only `search_read` requests with field projections, company scope, employee dependencies and bounded pagination. The adapter must report completeness; a partial page cannot establish absence. New employees use symbolic references and require no query for nonexistent dependent records. `retainedTransport` runs those queries against the retained pre-operation fixture. A real read-only Odoo transport is deliberately not connected.

`plan.mjs` projects routed facts into the prior dry-run compiler. It preserves source literals and hashes, creates forward-safe result references, and separates authority evidence application from tax-card `action_record`. It does not execute anything. Native payslip defaults, full target normalization and configuration resolution remain Sol/Odoo dependencies. The declarative graph is not itself an executable CLI batch; the nested compiled RPC plan contains only the supported partial preparation steps. `dispatchAllowed` is false.

Each handoff contains the precise node question/context, selected source spans, original distributions in the trace, scoped Odoo query history, record decisions, source manifest, and unresolved reason. Full supplied documents accompany the case output. Sol dispatch is not performed.

Run:

```sh
node --test experiments/jev/branching/branching.test.mjs
node experiments/jev/branching/demo.mjs /tmp/jev-payroll-branches-new-directory
python3 experiments/jev/mapping/verify_batch.py /tmp/jev-payroll-branches-new-directory
```

The demo uses **scripted evaluator labels**, never Jev or Sol. It is a deterministic workflow demonstration, not a model benchmark. Labels live only in the demo/test driver, outside the machine and context loader. Twelve retained synthetic variants exercise routing; dedicated tests cover unknown documents, explicit conflict handoffs, duplicate employees, partial context, scope enforcement, byte-budget overflow and provider-stop behavior.

Latest demonstration: `../runs/branching-offline-v2/`. Earlier artifacts are retained unchanged. No paid calls were made: the previous mapping campaign's stop-on-provider-error boundary remains in effect. No Odoo writes, accounting jobs, deployment or external communications occurred.

## Dependency scheduler and real Odoo write test

The earlier offline-only boundary above describes the initial prototype. The user subsequently authorized disposable Odoo tenants, real writes, and cleanup. The machine still runs externally; no tenant image changes or deployment are involved.

`scheduler.mjs` schedules tasks by named `requires`/`produces` facts. Independent reads/decisions run concurrently; writes are serialized. A write publishes results only after a separate read-back verifier succeeds. Missing dependencies remain blocked. Cycles, duplicate producers and write nodes without verification fail before dispatch. Intent and verification events are flushed to an exclusive journal; a failed or ambiguous write stops further writes and requires reconciliation, with no automatic retry/resume.

`dependencies.mjs` distinguishes result-ID dependencies from state-transition dependencies: tax-card read-back requires both `card_apply` (the ID) and `card_record` (the recorded state). Employee creation requires company identity preparation. Contract creation requires employer evidence application and fresh employee-scoped context.

`odoo_rpc.py` uses the existing tenant-bound Odoo client. `transport.mjs` injects the explicitly selected company context and records each RPC intent/result. Secrets remain in the disposable orchestrator data directory outside tenant workspaces. No credentials are embedded in node packets or reports.

`disposable_tenant.py` is a host-side orchestrator maintenance entrypoint that delegates creation to the existing `EisledgerService.create_client` and `OdooProvisioner`. It does not call the public onboarding endpoint, which would start an accounting job. A unique lab data root isolates the control database, workspace and secrets. Cleanup calls Odoo's database manager for exactly the manifest-owned database and removes that owned root. No existing client database is used as a template.

`write_demo.mjs` executes the source-backed partial preparation plan on that disposable database. It deliberately reverses task declaration order. It archives and verifies the five synthetic source PDFs, applies company/employer facts, creates and verifies Alice, queries contracts and tax cards using her newly returned ID, creates the contract, applies electronic tax-card evidence, records the tax card, and queries fresh resulting context. Existing or incomplete dependent-record context cannot silently trigger creation; it requires selection/fallback.

The source-selection driver for this test is **scripted**, using the prior offline fixture. This tests the machine's real Odoo operations and context refresh, not live Jev decision quality or a complete payroll calculation. Payroll journals/accounts, native period preparation and calculation remain outside this write test.

Evidence:

- `../runs/branching-write-v1/`: initial live test, including a detected missing tax-card state-transition edge; retained unchanged.
- `../runs/branching-write-v2/`: corrected dependency graph on a second fresh database, with RPC journal and read-back results.
- Lifecycle manifests retain database deletion/workspace removal results. Both temporary tenants are deleted after the tests.

## Live Jev → Odoo → Jev loop

`jev_live.mjs` connects the actual Gateway evaluator to the branching machine. It reads no evaluator labels or scripted answers. Source documents are copied into the disposable workspace and hash-checked before writing identity/evidence references. It retrieves installed field metadata from the fresh database, asks Jev to classify and select source inputs, and asks Jev to match company/employee records.

When Jev selects NEW with sufficient local identity context, code creates and reads back the employee. Only the verified real ID is then supplied to fresh employee-scoped contract/tax-card queries and the following Jev questions. Those decisions feed the verified action scheduler. The last Jev node receives Odoo's actual resulting employee, contract and recorded tax-card records and selects the next unresolved branch. It does not authorize calculation, posting, payment or filing.

The evaluator journals requests before dispatch, records complete answers/usage/provider metadata, disables retries, and reserves spend conservatively. The shared experiment stays below 100 request reservations and $0.25, including earlier failed dispatch reservations. Keys remain outside tenant workspaces. Standard Gateway retention is used for synthetic data only.

Development evidence is retained rather than overwritten:

- `branching-jev-live-v1`: five successful classifications; the next call failed local SDK JSON validation because of an optional `undefined` property. An offline transport-stub regression proves that this condition dispatches no network request.
- `branching-jev-live-v2`: live source selection, but generic status questions caused inconsistent local decisions. No Odoo writes were forced through those handoffs.
- `branching-jev-live-v3`: explicit per-node task context resolved those branches; live employee, contract, employer evidence and tax-card writes/read-backs completed. The source-reference audit then identified an absent inbox copy in the disposable workspace.
- `branching-jev-live-v4`: repeated live loop with all original source documents materialized and hash-checked before writes.

These are adaptive development runs, not frozen held-out reliability measurements. A key lesson is that Jev questions are independent: each must receive its own task semantics in state/instructions. A status question cannot rely on seeing another question's NEW-record semantics. Unrelated candidate records must be distinguished from contradictory source assertions.

Original fixture blockers remain explicit: scheduled period hours are absent; payroll account/journal configuration, native payslip preparation and some identity normalization still require resolution. No complete payslip calculation is claimed.

## Tesseract comparison

`../runs/branching-jev-tesseract-v1/` repeats the live loop with the retained Tesseract `page-0001.ocr.txt` files (`eng+fra+deu+ltz`), verified byte-for-byte against the original job artifacts. This run did not invoke a new OCR process. Jev received OCR text only; PDFs remained local evidence. The selected source spans refer to OCR bytes and carry the OCR text hash plus original PDF hash.

With the same revised node definitions and a fresh disposable database, both extraction variants made 21 Jev calls, selected 52 source fields, created/verified Alice and her contract, and recorded/verified her tax card. 51 selected values were byte-identical; the remaining source statement preserved Tesseract's `J anuary` transcription instead of `January`. Both left scheduled period hours and payroll configuration unresolved and selected `resolve_configuration` next. The OCR run cost $0.004857384 versus $0.004839828 for embedded text. This one fixture shows equivalent supported preparation behavior, not an OCR quality advantage.

The database, workspace and filestore were removed. `comparison.json` contains the results and cleanup checks. Reproduce the evidence comparison offline with `python3 experiments/jev/branching/compare_ocr.py`. The experiment now has 91 total request reservations including earlier failed/local-validation attempts, with $0.152712756 conservatively reserved against the original $0.25 ceiling; further live work must account for the remaining budget.

## Isolated configuration investigation

The earlier `resolve_configuration` result was a routing result, not an executed Sol handoff. The original configuration node only inspected whether six posting links existed. All were unset, and no candidate-selection/application branch followed it. The final next-step question also omitted the configuration snapshot. These were workflow/context gaps.

`configuration.mjs` now implements scoped account/journal retrieval, chart-parent context, typed candidate selection, validation, and deterministic required-link readiness. The isolated runner exercises this independently of document classification and employee preparation. A broad initial fetch contained 336 type-valid accounts and exceeded choice cardinality before any paid call. Code narrowed candidates by account/group vocabulary to 56 records and supplied 86 relevant hierarchy groups. This is a focused retrieval heuristic; NONE still requires broader retrieval or review, not forced selection.

In `configuration-isolation-v2`, Jev chose a new dedicated payroll journal plus base-wage expense, current staff payable, wage withholding payable and CCSS payable accounts. Code created/applied/read back these five links. Supplying chart hierarchy changed the current staff-payable choice's probability from 0.77 to 0.96. The aggregate employer-expense link remained ambiguous: the installed chart supplies pension and other-social-cost accounts separately, whereas this payroll posting field receives aggregated employer contributions.

A separate, explicitly **hand-authored synthetic company policy** in `configuration-policy-variant-v1` allowed a new aggregate expense account. Jev selected the provided creation template; code created it, linked its actual returned ID and verified all six links. This counterfactual policy is not claimed to come from the original documents or to be a general accounting recommendation. Original fixture ambiguity is preserved.

One actual model error was retained: the generic read-back status question called five populated links out of six `configured` (0.61). The main machine now uses deterministic `configurationReadiness` checks and queues `configuration_candidates` when needed; it does not need Jev to count populated fields. The final next-step context now includes a fresh configuration snapshot.

The scheduled-hours blocker was also a contract mistake in the lab: installed Odoo field help allows deriving scheduled hours from the contract calendar when the override is unset. `period.mjs` routes that case to Odoo with calendar prerequisites; it neither invents a source number nor performs arithmetic. The live isolation question selected `derive_in_odoo`. Native period preparation still needs implementation/verification; no payroll calculation occurred.

Five paid requests cost $0.001351392. Total experiment reservations are now 96 of 100, with $0.159562284 conservatively reserved against the $0.25 ceiling. Twenty offline tests passed. The disposable database/workspace was deleted. See `../runs/configuration-policy-variant-v1/findings.json` for the combined audit summary. No paid Sol run occurred.
