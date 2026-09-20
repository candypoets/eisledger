# Jev lab: pipeline investigation, 17 September 2026

The standalone experiments are complete; see the [live results and integration
decision](JEV_RESULTS_20260917.md). Gateway served 444 requests for $0.012376266.
Runtime integration still awaits the user's main commit.

## Scope and evidence

Used the explicitly requested Herdr skill at
`/root/.agents/skills/herdr/SKILL.md`, verified the Herdr environment, and inspected
`eis-trust` in workspace `wP`, pane `wP:p6`, without prompting or interrupting it.
The main checkout `/root/code/eisledger` contains substantial uncommitted pipeline,
CLI and audit changes absent from this clean worktree's starting commit `a421c07`.
The user will commit main before those changes are merged for runtime integration.
This lab modifies only `experiments/jev/` and the Jev product reports.

Read-only evidence inspected:

- Main's `src/eisledger/{agent_runner,codex_workflow,document_extract}.py`.
- `product/MODEL_COMPARISON_20260916.md`, `THREE_PASS_SIMPLIFICATION.md`,
  `HARNESS_SIMPLIFICATION_20260916.md`, `EVIDENCE_SETUP_RELIABILITY_20260916.md`,
  `SOURCE_IDENTIFIER_COPYING_20260916.md`, `FAILED_CALL_FEEDBACK_20260916.md`,
  and `ODOO_TOOL_ERGONOMICS_20260917.md`.
- Raw process/reconcile/verify JSONL logs for the three jobs below; their retained
  workflow records and the Sol source extraction manifest/text/OCR/private audit.
- `/srv/eisledger-test-library/accounting/runs/model-comparison-60ca803c759e625bd01eaf1e/`
  is the comparison's published evidence location; the Sol continuation and
  supplemental-hours report preserve the distinction between original gates and
  the later semantic check.

## Current pipeline

```mermaid
flowchart TD
  A[Verified mailbox routing and preserved evidence] --> B[One claimed job for one tenant]
  B --> C[Worker validates source hashes and prepares PDF text, OCR and images]
  C --> D[Source snapshot and initial context]
  D --> E[Process: source review, inputs, Odoo operations and read-back]
  E --> F[Internal process checkpoint]
  F --> G[Reconcile: matching, dependent work and supplied-but-unapplied inputs]
  G --> H[Internal reconcile checkpoint]
  H --> I[Verify: preparation, artifact inspection, export and final reply]
  I --> J[Existing validation and bounded correction loop]
  J --> K[Durable result, Vault and one client reply]
  C -. proposed optional shadow labels .-> L[Jev: one compact source, parallel questions]
  L -. private classifications and probabilities .-> D
```

The three passes share one model and resumed session with an overall 1,800-second
deadline in the inspected workflow. First two passes return internal checkpoints;
only verification/correction returns the complete client-facing result. Actual
source review, tenant-bound Odoo calls, immutable artifact verification and durable
receipts remain necessary. The workflow permits at most two validation correction
passes; capacity rejection is distinct from retrying an accounting operation.

## What recent fixes address

| Observed mechanism | Existing correction | Implication for Jev |
| --- | --- | --- |
| TST001 became TS001 despite correct embedded text and OCR | Exact source-token handles and independent Odoo read-back | Select source spans, never regenerate identifiers |
| Evidence was sealed before valid consumer relationships; guessed shapes/fields failed | Atomic evidence application, evidence-contract discovery, field tools and receipt feedback | Classification can suggest evidence type; it does not replace installed contracts |
| Empty Odoo fields were treated as missing client facts | Source disposition tracking and explicit blocker ownership | A compact source/issue classification may flag false client questions |
| Large inspection and knowledge outputs dominate context | Compact inspection, sectioned knowledge and pagination | Measure after these fixes; do not credit Jev for already reduced output |
| A PDF in Odoo was mistaken for delivered evidence | Verified export and actual Vault download gates | Text classification cannot certify visual contents or delivery |
| Explicit 173 paid/theoretical hours were not applied | Sol's source comparison caught and corrected it; proposed broader input coverage | Presence/role labels may direct attention; actual destination/effective-value checks remain essential |

## Retained comparison

| Profile | Job | Job wall time reported by trust | Completed shell commands from raw phase logs | Result |
| --- | --- | --- | --- | --- |
| Luna low | `job_3844b31a250d471d907f` | 425.34 s | 24 / 11 / 5 | 24 original gates passed, but supplied hours were not applied |
| Luna max | `job_aa93b502af294444ac5e` | 1,801.02 s | 284 / 34 / 10 | Timeout during verification; supplied hours also not applied |
| Sol low | `job_630c892a6128443583dd` | 832.54 s | 22 / 19 / 10 | 24 original gates plus supplied-hours/PDF check passed |

Command counts are process/reconcile/verify, counting `item.completed` events of
type `command_execution`. They are not RPC counts. Sol's retained workflow timer
is 822.963 seconds, distinct from the outer job wall time. Its phase times are
362.207 / 241.950 / 218.799 seconds. No inference about causal speed gains or broad
model ranking follows from one payroll scenario per profile.

Several raw outputs contained tens of thousands of characters; examples include
Luna-low inspection output of 100,477 characters and Sol review-package output of
87,132. These are character counts, not token or bill estimates.
Resumed-session usage counters appear cumulative; summing phase counters would
misstate cost. Main's latest ergonomics work reports 62–65% smaller payroll
inspection outputs on retained Sol data, but has not demonstrated a new paid
runtime improvement in that report.

The five retained payroll PDFs all have one prepared page, no extraction warnings,
and available embedded/OCR text. The independent source text explicitly contains
`Paid hours 173; theoretical hours 173`. Sol's private audit records that the first
calculation used calendar hours, then the agent applied the supplied fields and
read back the corrected effective hours. This supports testing **attention to
explicit inputs**, not outsourcing payroll arithmetic.

## Recommended staged integration

1. Finish the standalone classifier experiment with the configured Gateway key.
   Freeze source labels before calls. Compare batched questions against separate
   calls, native confidence versus observed errors, embedded versus OCR views,
   exact-span selection and context-budget behavior. Measure failure coverage too.
2. Merge committed main. Add a provider-neutral classifier boundary after
   `prepare_document_inputs`, beside the existing source snapshot. Keep off/shadow
   configuration; never substitute Jev for the configured accounting model.
   Store source hashes, question version, model metadata, distributions and timing
   in a private job artifact. Key material stays outside tenant evidence.
3. Shadow the same synthetic source corpus with the three accounting passes intact.
   Compare classifications to independent labels, not to another model's prose.
   Replayed source views alone do not measure end-to-end savings.
4. Only after quality evidence, test advisory hints/knowledge-topic suggestions.
   Measure actual tool discovery, repeated calls, total latency, supported-work
   completion and source-to-ledger/PDF coverage on fresh matched jobs. Preserve
   human review for external acts. Uncertain classifications fall back to the
   existing agent; they do not automatically become `needs_client_input`.

Do not use Jev to choose tax treatment from incomplete evidence, calculate payroll,
compare accounting totals, waive source/image review, declare a filing ready or
authorize external acts. A document label alone is also insufficient evidence to
skip reconciliation or verification. Exact-match assertions belong in existing
code/Odoo read-back; Jev should be tested on the semantic role-selection part.

## Lab implementation and current validation

The [lab README](../experiments/jev/README.md) records official research sources,
contracts, commands and limitations. There are 40 labelled synthetic cases and a
read-only snapshot importer for nominated simulation jobs. The initial Sol replay
snapshot contains 11 views of five unique documents plus its email; labels are
initially withheld and OCR views are never treated as independent documents.

Current offline check: **27 Node tests passed** against the pinned real SDK with
mock transport and temporary workspaces. Coverage includes the Gateway request
contract, schema rejection, label/credential exclusion, exact Unicode byte spans,
budget/coverage handling, unknown/uncertain fallback, mixed requests, conservative
OCR handling, provider errors, metrics and source-import isolation. No Odoo test,
accounting job, external mail, filing, payment, deployment or main-tree mutation
was performed. The key file is configured with private permissions. Historical
access checks before the completed campaigns are preserved below. The first
smoke and one follow-up diagnostic returned HTTP 403: Vercel's
`customer_verification_required` requires a credit card on the team. No model
answer or usage was returned at that time. Failed evidence is retained under
`experiments/jev/runs/smoke-01/` and `runs/gateway-diagnostic-01/`.

The initial unlabeled replay remains unchanged. Its separately labelled copy has
14 cases (11 source views plus three exact-span questions), labelled from inspected
source text before successful inference. The four generated context cases compare
whole input at a 24,000-byte cap (three calls, one oversize fallback) with complete
6,000-byte windows (30 calls). Planned request counts do not establish savings.

Follow-up after the user added a payment method: the 09:52 UTC smoke retry still
returned `403 customer_verification_required`. The 09:53 UTC read-only Gateway
credit check authenticated successfully and returned balance `0`, total used `0`.
Evidence: `experiments/jev/runs/smoke-02/`. Key authentication is confirmed; the
account's serving-verification gate remains unresolved. Team scope must match the
key's issuing team; no account setting or credit purchase was changed by this lab.

Billing research confirmed that Gateway credits work on Hobby, while the optional
Vercel ZDR enforcement control is Pro/Enterprise. The lab now supports explicit
`--standard-retention` for fictional fixtures/synthetic replay; the default keeps
ZDR enforcement. Request and manifest evidence record that choice. No automatic
retention downgrade or retry was added. Compare runs with matching options.

At 10:13 UTC the next standard-retention smoke still returned 403, but the
authenticated credit check now showed balance `5`, total used `0`. One explicit
diagnostic request at 10:14 UTC identified the new reason:
`no_providers_available`, with "Free tier users do not have access to this model."
Gateway requires purchased credits for Jev; it no longer returned the earlier
card-verification message. The evidence is retained in `runs/smoke-hobby-01/` and
`runs/gateway-diagnostic-02/` under the lab. No evaluation answers were returned
and no corpus campaign was launched. Paid Gateway credits work on Hobby; a Pro
subscription is not required for this standard-retention synthetic experiment.

The subsequent credit purchase enabled access. The complete live results,
occurrence-selection correction, byte-budget follow-up and remaining shadow
integration work are recorded in [JEV_RESULTS_20260917.md](JEV_RESULTS_20260917.md).
