---
name: accounting-workbench
description: Operate the tenant accounting workbench with bounded source inspection, evidenced native batches, fixed-point settlement, artifact review and result handoff. Sol decides treatment; installed Odoo knowledge supplies accounting guidance.
---

# Accounting workbench

One continuous Sol operator establishes facts, selects treatment and directs Odoo.
Odoo alone calculates amounts, rates, rounding, payroll and report totals. Follow
AGENTS.md for tenant authority, evidence and external-action policy.

Start with `eisledger-odoo intake --prepare --output internal/JOB/intake`, where
JOB is the actual job ID. It returns current request/source/native state and an
editable compact contract. Sol decides whether any supported ledger work is
ready. An empty native guard does not classify sources or justify skipping work.
For intake/clarification with positively verified empty ledger, bank and report
state, author its explicit audit/result decisions and run `intake BUNDLE
DECISIONS --output internal/JOB/result.json`. The helper rechecks native/source
identity and composes durable evidence and the complete reply; no empty settle,
separate audit/result scaffolding or broad schema read is needed. Existing
activity/drafts, unknown capability, changed configuration or supported mutations
use the regular path below. The prepared projection remains useful on that path.

Reuse its bounded request, trusted
clock, source manifest/text and native company/history/open items/drafts. Select
exact fields or source lines when something is missing/truncated; follow relevant
pagination. Inspect every relevant original page, including deferred images.
Text extraction is not visual review. Preserve identifiers, printed facts, all
ambiguities and actual reviewed/unreadable/unreviewed pages.

`eisledger-odoo workbench-help TOPIC` gives exact inputs, outputs and failure rules
without RPC or code inspection. Load only needed topics: `inspect`, `records`,
`apply`, `bank`/`reconcile`, `reports`, `settle`, `status`, `artifacts`, `audit`,
`result`, `call-review`. Reuse contracts already read. Native `knowledge` and
selected `fields` answer concrete unfamiliar treatment/configuration questions;
helper contracts do not decide accounting. Full native APIs remain available.

- Apply source-bound batches with stable idempotency keys and `--save` receipts.
  Saved apply output gives exact native IDs and uncompared native outputs; source
  fields already verified by Odoo are not repeated. The full saved file is unchanged.
  For another exact value use `inspect --saved FILE --field POINTER`; optionally
  bind `--sha256` to its saved reference. This is local inspection, no new RPC.
  Prefer `apply FILE --recipes` for selected create/write/post inputs and every
  source invoice line. Recipes generate transport/readbacks, not classifications.
  Verify identity before create. Use exact source selectors, not guessed offsets
  or identifiers; inspect help covers literal text and table-column selectors.
  Native field metadata is authoritative; never guess localization aliases.
  `records` blocks unavailable fields before querying: blocked/null means no query,
  never an empty ledger or accounting capability gap. Choose actual names explicitly.
  For a proven selected bank relationship use `match-bank`; verify actual native
  reconciliation links/residuals. Historical ranks are candidates, not decisions.
  Preserve ambiguous inputs unposted with a precise blocker; continue unaffected
  work. Failed classification needs no second classifier or trial permutations.
- Run `settle --save internal/settlement.json` after ledger changes. Odoo ensures
  affected VAT/native fiscal-year drafts, reuses unchanged fingerprints/versions
  and generates all calculations/artifacts. Resolve supported native configuration
  from source evidence; `inspect --preparation MODEL --ids ...` provides singleton
  diagnostics. Settle again only after changed inputs. Compact state retains native
  validation evidence; repeat validation for actual failure/change/uncertainty.
  Annual developer-schema gaps stay precise internal gaps. No external authority.
- Use `artifact-check SETTLEMENT --output internal/inspection` for all delivered
  hashes/XML/PDF fields/page text/bounds and previews. Open supplied previews and
  flagged pages; investigate discrepancies and record actual coverage. Mechanical
  checks do not prove visual/expert review or submission acceptance. Keep all
  required artifacts/snapshots/validation records, zeros and review limitations.
- Build `source-audit --template --receipts SELECTED_FILES --output TEMPLATE`.
  Supply explicit source decisions via `source-audit DECISIONS --template-file
  TEMPLATE --output AUDIT`; exact contract is in audit help. Template retains
  bounded source text and selected verified native readbacks, not judgments.
  Decide every source's archive/disposition/pages and facts.assessment; add exact
  facts beyond retained excerpts using `$source_excerpt`/`$native_fields`. Write
  each distinct treatment/comparison once. Retain source-linked exceptions with
  client, internal configuration/capability and professional-review owners.
  Account for every input: processed/native links, duplicate/existing record,
  excluded/reason or unresolved/exact missing fact. Canonical archive rules remain
  in the archive reference below. Complete the audit after actual source/native/
  preview review; `review_limits.preview_review` acknowledges exact views. For
  earlier checkpoints use `--previous` deltas, not unchanged plan rewrites.
- Finish with `result-scaffold SETTLEMENT --output SCAFFOLD --decisions-output
  DECISIONS`, then `result-compose SCAFFOLD DECISIONS --output RESULT`.
  Result help covers exact summary/state/blocker/check types and references.
  Explicit shared defaults/check evidence avoid repetition; each scope selects
  differences and actual native references. Optional `blocker_catalog` writes
  each precise code/message once; each case explicitly selects catalog names or
  inline blockers. It never infers affected scopes. Every judgment remains Sol's.
  Reuse retained source/native comparisons, settlement and inspection evidence.
  Passed checks need evidence; omitted checks remain unknown. Unverified external
  history, missing inputs, internal gaps and professional review stay distinct.
  Draft purpose stays preparing; do not assert prepared/expert approval/submission
  without required evidence. Write one concise business reply and summary pointing
  to the complete audit; preserve every precise client question and material limit.
  Successful compose already validates its checksum-bound handoff. Repeat checks
  only after changed evidence/result or a concrete issue; never reprint all artifacts.
  Scaffold returns the exact compact decision contract beside the template.
  Reply body may select a private UTF8 text file with `{"$text":"internal/reply.txt"}`;
  this preserves authored line breaks without JSON escaping or retyping.

For uncertain mutation, `status --key KEY` and native readback precede retry; never
change keys or replay blindly. `status --deliver` recovers existing exports without
recalculation. A missing receipt while execution may continue is not failure.
`workbench-help call-review` documents explicit failed/uncertain receipt disposition.
Zero-RPC syntax failures need no ledger review; actual native failures remain.

Detailed guidance stays available for concrete gaps: [complete operator method](../../agent_context/workbench-operator.md),
[completion/readiness](../odoo-accounting/references/completing-work.md),
[artifact export](../odoo-accounting/references/artifact-export.md), and
[canonical source archive](../luxembourg-accounting/references/evidence-archive.md).
Load full result schema for novel payroll/correction fields or a precise validation
question. Payroll completes every supported employee through Odoo; preserve exact
issues for others. Never invent a missing calculation or ask the client to solve an
internal capability gap. Human review precedes external filing/payment, not draft
preparation. No real external acts are authorized by generated drafts.
