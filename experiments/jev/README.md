# Jev classification lab

## Direct TypeSafe adapter (2026-09-18)

The branching state machine and accounting workflow runners now resolve
`branching/jev.mjs` to `branching/jev-typesafe.mjs`, using
`@typesafe-ai/sdk@0.6.0` and pinned model `jev-1.13.0`. The existing
`jevEvaluator(options) -> {ask, budget}` interface is preserved. By default the
adapter reads `/root/.config/eisledger-lab/typesafe.key`, a private regular file
(mode 0600 or 0400) outside the repository. Once stored there, the key is available
to every native workflow run on this host without terminal environment setup.
Override with `TYPESAFE_API_KEY` or `EISLEDGER_TYPESAFE_KEY_FILE`, not both.
Gateway credentials are never reused automatically.

The native SDK's retries and logging are disabled; the existing audited loop
owns retries, deadlines, request caps, and cumulative reservations. Native
Boolean/Noul and usage differences are normalized in the adapter, which validates
answers before returning them. Returned model and confidence are retained.
TypeSafe does not report billed cost: `budget.reportedCost` is `null`,
`costMode` is `reserved`, and successful requests retain their full conservative
reservation. This is an estimated spending guard, not confirmed billing or a
provider-enforced dollar cap. Oversized reported usage stops the evaluator.
Old historical reservations can still be supplied explicitly; new runs default
to zero prior calls/spend rather than inheriting the old adapter's campaign values.

`branching/jev-vercel.mjs` preserves the previous adapter for explicit rollback.
The older standalone classification and mapping campaigns still import Vercel
directly, so their dependencies remain until those separate runners migrate.
Historical results below describe Gateway runs, not native TypeSafe validation.

Offline compatibility tests use the actual TypeSafe SDK with fake HTTP transport
and temporary audit directories, including an unchanged PayrollMachine consumer:

```sh
node --test branching/jev-typesafe.test.mjs branching/jev_core.test.mjs
```

No live native inference or Odoo execution is part of these tests.

Standalone worktree experiment. Application, runtime, Odoo and deployment files
are untouched. The main checkout's current three-pass changes are not committed
yet; merge them before adding an application adapter. Gateway access now works.
The [live results](../../product/JEV_RESULTS_20260917.md) cover 444 successful
requests costing $0.012376266, including batching, retained payroll sources,
context handling and exact-occurrence selection. No full accounting job has yet
run with Jev hints. Offline tests and live model measurements are reported separately.

## What Jev actually provides

Jev is a decision model: shared text/JSON state and independently evaluated typed
questions produce fixed choices, rubric scores and Boolean probabilities. It does
not generate prose or inspect images. Batch questions about the same state;
unrelated documents should have separate requests. Question IDs are not inference
instructions: every instruction here explicitly states its full question.
[Announcement](https://typesafe.ai/blog/introducing-system-one-models-and-jev),
[primitives](https://docs.typesafe.ai/primitives),
[state](https://docs.typesafe.ai/concepts/state).

The general primitives guide describes a roughly 32k request budget. The more
specific Jev 1.13 limitations page documents **32k tokens for state plus the
longest question, and 64k for state plus all questions**. Vercel's public model
catalog returned context_window=0; that is not a usable capacity specification.
This lab caps each serialized request at 12,000 UTF-8 bytes by default, configurable
from 6,000 to 64,000. That conservative byte guard is **not a tokenizer** or a
measurement of Jev's context limit. Instructions/criteria count in the cap.
[Known limitations](https://docs.typesafe.ai/model-jaggedness/jev-1.13),
[Gateway catalog](https://ai-gateway.vercel.sh/v1/models).

The version-specific limitations also identify literal interpretation, numeric
precision, date comparison, indirection, irrelevant state and adversarial content
as weaknesses. Schema conformity does not imply a correct classification. For
Eisledger, all accounting calculations remain in Odoo. This lab's span experiment
only chooses a verbatim source token; no conversion, repair, arithmetic or rate
application occurs. Candidate coverage is limited to tokens containing digits.
[Known limitations](https://docs.typesafe.ai/model-jaggedness/jev-1.13),
[candidate selection cookbook](https://docs.typesafe.ai/cookbooks/pre_parsed_value_extraction_cookbook).

Vercel exposes `typesafe-ai/jev` through AI SDK evaluation, **not its compatible
chat endpoints**. We pin `ai@7.0.105` and `@ai-sdk/gateway@4.0.85` because the
evaluation API is experimental even across patch releases. The actual SDK is
tested with a fake HTTP transport. No reverse-engineered Python endpoint is used.
[Vercel evaluation](https://vercel.com/docs/ai-gateway/modalities/evaluation),
[AI SDK evaluation](https://ai-sdk.dev/docs/ai-sdk-core/evaluation).

The observed catalog input rate on 2026-09-17 was $0.042/million tokens, with zero
output-token price. Record returned usage and Gateway billing before making cost
claims. The direct TypeSafe model alias then pointed at `jev-1.13.0`; the Gateway
alias is not a version pin. Reports retain returned provider metadata rather than
inventing a resolved native version. Re-evaluate if the alias changes.
[Models](https://docs.typesafe.ai/models),
[Gateway catalog](https://ai-gateway.vercel.sh/v1/models).

## Experiment contracts

| Task | Input | Questions | Intended use |
| --- | --- | --- | --- |
| email | One complete message body | Six independent Boolean work categories, including external-action intent | Suggest relevant work/knowledge without dropping mixed requests |
| document | One embedded-text or OCR view | Document kind; explicit paid and theoretical hours; attempted classifier instructions | Source index and attention hints |
| issue | One compact blocker with its actual source-search/execution evidence | Agent action / client document / professional review / unclear | Flag a proposed false missing-input request for the accounting agent |
| span | Source text and one named target role | Choice over exact numeric/alphanumeric source tokens plus unclear/absent | Suggest a source span to the existing exact-copy workflow |

These are advisory labels. They never change tenant routing, Odoo permissions,
posting, review status, external authority, payroll calculations or source review
requirements. In particular, an external-action label grants no authority. The
issue classifier cannot establish facts missing from its state or certify a
localization gap. It must not manufacture a client-document request from an empty
field. `candidate_hint` means a provisional classifier result, not verified work.

The exploratory policy requires a selected-choice probability >=0.90 and native
TypeSafe confidence >=0.80. Boolean answers require P(true)>=0.90 or <=0.10.
These thresholds are **not calibrated on Eisledger**. Selected probability and
native confidence are different statistics; the latter comes from
`providerMetadata.typesafe.confidence[questionId]`. Unknown choices, incomplete
sources, OCR-only input, missing distributions/confidence, provider failures and
recognized injected instructions produce a case-level fallback. The false-negative
rate of the injection question is unknown; it is not a security boundary.
[Confidence](https://docs.typesafe.ai/confidence),
[AI SDK probability contract](https://ai-sdk.dev/docs/ai-sdk-core/evaluation).

Oversized input is never silently shortened. `whole` skips it. `windows` can split
documents into at most 32 exact UTF-8 windows with up to 256 bytes of overlap;
every byte remains covered and request provenance records ranges/hashes.
Disagreeing document classes fall back. Boolean presence is combined across
windows only as a coverage rule, never as a joint probability. All segments must
be decisive for acceptance. Email cancellation, blocker ownership and value
selection can require distant context, so these tasks cannot use windows.
Visual review and complete-source review remain with the existing agent.

## Run locally

Requires Node 22+. Installation affects only this directory:

```sh
cd /root/.herdr/worktrees/eisledger/worktree-jev/experiments/jev
npm ci --ignore-scripts --no-audit --no-fund
npm test
node run.mjs plan
node run.mjs plan --mode separate
install -d -m 700 runs
```

The checked-in corpus has 40 hand-labelled synthetic cases: English, French,
German, Luxembourgish, mixed/negated requests, ordinary documents, misleading
instructions, explicit versus absent hours, missing sources and exact references.
The image-only case intentionally skips evaluation. Expected labels and other
fixture metadata are never included in provider requests. The development and
holdout splits are small exploratory sets, not representative acceptance samples.
Do not tune prompts on held-out errors and then report the same split as unseen.

Default plan: **39 batched calls** versus **138 separate calls**. These counts are
also exercised by the live comparison linked above. Every run freezes corpus, code and
lockfile hashes. `--repeat` repeats the same cases and does not add independent
examples. `--limit` takes an explicit prefix; `--max-calls` rejects excessive plans
before reading a key or sending requests. The default budget is 200 calls.

The private key can be stored at `/root/.config/eisledger-lab/jev-gateway.key`
(mode 0600). Do not put it in a repository, fixture, tenant workspace or audit.
Once configured, use:

```sh
export EISLEDGER_JEV_KEY_FILE=/root/.config/eisledger-lab/jev-gateway.key
node run.mjs run --standard-retention --limit 1 --max-calls 1 --out runs/smoke-new
node run.mjs run --standard-retention --max-calls 39 --out runs/batched-new
node run.mjs run --standard-retention --mode separate --max-calls 138 --out runs/separate-new
```

`AI_GATEWAY_API_KEY` is an alternative to the key file; do not set both. `runs/`
must already exist. Every output directory is new and private. Request bodies are
fsynced before dispatch, followed by validated answers, probabilities, confidence,
usage, warnings, returned provider metadata, elapsed time and error status. Keys
and HTTP headers are excluded; raw SDK error text is excluded because it can
contain secrets or source content. No automatic retries, automatic continuation,
model substitution or accounting jobs run. A provider error stops the campaign.
The per-call timeout is 15 seconds. An interrupted request may still be billed;
inspect its retained request before explicitly starting a fresh experiment.

**Hobby and Gateway credits:** a Pro subscription is not needed to purchase/use
Gateway credits. Vercel's optional ZDR enforcement is listed as Pro/Enterprise,
however. The default retains that enforcement. For the checked-in fictional
fixtures and nominated synthetic replay, add `--standard-retention` to omit the
optional control; the run manifest and exact request record the selection.
This does not assert any provider retention guarantee or automatically downgrade
requests that fail. Use the same setting across comparison runs.
[Hobby confirmation by Vercel staff](https://community.vercel.com/t/using-ai-gateway-by-purchasing-credits-on-the-vercel-hobby-plan/31508),
[feature availability and credit top-up](https://vercel.com/docs/ai-gateway/pricing).

```sh
node run.mjs run --standard-retention --limit 1 --max-calls 1 --out runs/smoke-hobby-01
```

Reports give per-task/split label counts, coverage, confident errors, confusion
counts, Boolean false positives/negatives and Brier totals/counts, single-packet
calibration bins, API-call latency p50/p95 and reported usage. Unknown usage stays
unknown, including on failed calls. Compare question modes using the same corpus
and order; rotate order/repeat before inferring a stable speed difference. The
campaign-loop timer includes client calls and per-case audit writes; it excludes
process startup, SDK import, key loading and initial manifest creation.

Four additional generated context cases test distant explicit inputs, irrelevant
appendices, and a document containing conflicting types. Generate once, then use
the exact same corpus for each strategy:

```sh
node context-cases.mjs --out runs/context-cases-new.jsonl
node run.mjs plan --cases runs/context-cases-new.jsonl --max-request-bytes 24000
node run.mjs plan --cases runs/context-cases-new.jsonl --strategy windows --max-request-bytes 6000
node run.mjs plan --cases runs/context-cases-new.jsonl --max-request-bytes 60000
```

The initial generated set is `runs/context-cases-v1.jsonl`: whole mode at 24,000
bytes plans three calls and one oversized fallback; windows at 6,000 bytes plan
30 calls with complete byte coverage. Context splitting can increase cost, and
agreement-based fallback can lower usable coverage. That tradeoff must be measured.
The live whole-source follow-up processed all four cases at a 60,000-byte guard;
the 48 KB source used 9,669 reported input tokens. The original oversized fallback
was a lab-policy limit, not a native context rejection.

## Exact-occurrence follow-up and offline comparison

`--span-mode token` preserves the initial candidate-token/byte-offset prompt.
The optional `--span-mode context` adds each candidate's exact preceding/following
text as untrusted state, while retaining the complete source. It uses question
version `eisledger-jev-span-context-1`. Identical values remain distinct occurrences.
Candidate context counts against the same byte guard. The model still returns a
fixed ID and code copies original bytes; it does not regenerate a value.

```sh
node span-cases.mjs --out runs/span-occurrences-new.jsonl \
  --retained runs/retained-sol-payroll/labeled-cases-v1.jsonl
node run.mjs plan --cases runs/span-occurrences-new.jsonl --span-mode context
```

The optional `expectedSourceSpan` label contains exact UTF-8 bounds or null and is
validated against the expected source value before a call. It is never sent to
Jev. `compare.mjs` checks occurrence correctness separately from value correctness;
repeated values can match while the selected source handle is wrong. The live
19-question follow-up improved occurrence matches from 16 to 19 with contextual
candidates. Both representations still abstained on missing/conflicting inputs.

Generate comparisons from immutable local evidence without credentials/network:

```sh
node compare.mjs runs/batched-01 runs/separate-01
node compare.mjs runs/span-token-01 runs/span-context-01
```

The summary includes per-case mismatches, case versus label acceptance, strict
source-span checks, call/case latency, known-cost completeness and exact sums of
Gateway-reported charges. Matched batching comparisons require matching corpus,
source-code hashes and input policies. Raw SDK headers/keys are excluded.

## Replay retained synthetic sources

This importer reads an explicitly nominated simulation job and its matching
workspace. It verifies original attachment hashes/sizes and contained paths,
then copies only mail body and derived text into a new private lab directory.
It cannot contact Odoo, start jobs, replay mail or modify retained evidence.

```sh
node snapshot-job.mjs \
  --job-dir /srv/eisledger-test/jobs/job_630c892a6128443583dd \
  --workspace /srv/eisledger-test/tenants/tnt_2dc1e422f286147a87d7/workspace \
  --out runs/retained-payroll-new
node run.mjs plan --cases runs/retained-payroll-new/cases.jsonl
```

The initial retained Sol snapshot is already at `runs/retained-sol-payroll/`.
It has 11 views: one message, five embedded-text documents and five OCR documents.
It initially has **no expected labels**. Label a separate copy from source evidence
before evaluating quality; model output is never a ground truth label. Embedded
and OCR views share the original document hash. The three comparison jobs used
identical source attachments and must not be counted as 15 independent documents.

The separate `runs/retained-sol-payroll/labeled-cases-v1.jsonl` now has labels
assigned from inspected source evidence before successful model inference. Its
14 cases include the 11 views and three exact-value questions (SECUline identifier,
paid hours and theoretical hours). The original unlabeled snapshot is unchanged.

## Live access status

The first smoke attempt on 2026-09-17 returned HTTP 403. A single follow-up
diagnostic established `customer_verification_required`: Gateway requires a valid
credit card on the Vercel team. Evidence is in `runs/smoke-01/` and
`runs/gateway-diagnostic-01/`. Neither attempt returned model answers or token
usage. No full corpus was sent. The original smoke report's `finished` state
means the one-case loop ended, not success; its error count is 1 and exit status
was 1. The runner now labels any provider failure `stopped_on_provider_error`.
After team billing is enabled, use a new smoke output directory before proceeding.

After the user added a payment method, `runs/smoke-02/` still returned the same
verification error at 09:52 UTC. An authenticated, read-only `getCredits()` check
at 09:53 UTC succeeded and reported balance `0`, total used `0`; see
`runs/smoke-02/credit-check.json`. Authentication works, but the model-serving
verification gate has not cleared. Check that the payment method is on the same
Vercel team that issued the key. No new inference campaign was launched.

The next retry at 10:13 UTC (`runs/smoke-hobby-01/`, standard retention) still
returned 403, while the credit check now reported balance `5`, total used `0`.
One explicit diagnostic request at 10:14 UTC retained the changed rejection:
`no_providers_available` — "Free tier users do not have access to this model."
Gateway directs the account to purchase credits. Evidence is in
`runs/gateway-diagnostic-02/http-error.json`; the earlier card-verification message
was not returned. The $5 balance does not establish paid-tier access. Both calls
failed before returning evaluation answers; no corpus campaign was launched.

After the credit purchase, the 10:18 UTC balance check returned `15` and the
funded smoke succeeded. All subsequent campaigns completed with no provider
errors. At 10:29 UTC Gateway reported `14.987623734` remaining and `0.012376266`
total used. See the [results report](../../product/JEV_RESULTS_20260917.md) for
the completed experiments and the remaining runtime-integration step.

## Pipeline handoff

See [the pipeline investigation](../../product/JEV_PIPELINE_LAB_20260917.md) for
trust-agent evidence, insertion points and next validation. After main is committed
and merged, the first runtime experiment should be optional **shadow** classification
immediately after document extraction. Keep the process/reconcile/verify workflow
and source-to-Odoo checks intact. Test whether hints reduce discovery effort before
using them for knowledge selection. No rollout is included in this lab.
