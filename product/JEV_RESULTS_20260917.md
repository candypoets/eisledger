# Jev lab results — 17 September 2026

Jev is useful for compact document classification, noticing explicitly supplied
inputs, and choosing exact source occurrences when candidates include their
surrounding text. The next useful experiment is optional shadow classification
after document extraction. These results do not establish an improvement in a
complete accounting job; no accounting workflow was run with Jev hints.

The funded account served **444 successful requests**, including the smoke test,
two ordering rounds of the batching comparison, retained-source replay, context
experiments and exact-occurrence experiments. Gateway reported **$0.012376266**
total used and **$14.987623734** remaining at 10:29 UTC. The sum of the retained
per-request Gateway costs matches that account usage. No paid request failed.

All calls used `typesafe-ai/jev`, `ai@7.0.105`, `@ai-sdk/gateway@4.0.85`, and
explicit standard retention for fictional/synthetic inputs. Each run preserves
its corpus, request bodies, code hashes, probabilities, native confidence,
usage, Gateway costs and timing in the worktree's ignored `experiments/jev/runs/`.
No real client records were sent. The account changes and credit purchase were
performed by the user.

## Batched questions

Same corpus and question contracts, sequential requests. Round two reversed the
order of the two modes. Both rounds used the same frozen runner code. Repetition
does not add independent examples.

| Mode | Calls per round | Campaign time, rounds 1 / 2 | Input tokens per round | Gateway cost per round | Correct labelled answers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Questions batched by source | 39 | 11.67 / 11.69 s | 29,946 | $0.001257732 | 91/91 in each round |
| Each question sent separately | 138 | 41.91 / 41.00 s | 59,630 | $0.002504460 | 91/91 in each round |

Batching reduced this classifier campaign's elapsed time by 71–72% and reported
input usage/cost by 49.8%. This is a comparison against sending the same Jev
questions separately, not against the existing accounting agent. Batched call
latency was about 263–264 ms at p50 and 385–386 ms at p95. Separate calls had
similar individual latency but accumulated about 1.09–1.12 s per source at p50.

The corpus contains 40 synthetic cases and 92 expected labels. The image-only
case is deliberately skipped, leaving 91 answered labels: 56 development and
35 holdout. Some cases label only a subset of the questions; unlabelled outputs
are not counted as correct. Case-level policy accepted 24–25/40 cases in either
mode. OCR/incomplete input, unclear/absent choices, detected classifier
instructions, and uncertain answers remain fallbacks.

No compared answer values changed between modes, but probabilities did. In the
first comparison, one company-setup answer moved from 0.90 support to 0.89 and
crossed the acceptance threshold. Thresholds are exploratory, not calibrated
reliability guarantees. The frozen holdout was not used to rewrite the original
email, document or issue questions.

## Retained payroll sources

The nominated Sol job's source replay used one email, five embedded document
texts, five OCR views of the same documents, and three source-value questions.
These are **five original PDFs**, not ten independent documents or fourteen
independent accounting cases. All labels were assigned from source evidence
before successful model inference.

- All five original document kinds were correct in both embedded and OCR views.
- The employment register's explicitly supplied paid and theoretical hours were
  detected, with P(true)=0.98 for both in the embedded view. This is the source
  input that the earlier Luna accounting runs failed to apply.
- The `TST001` SECUline source token was selected exactly.
- The replay matched all 45 value/classification labels in 14 calls, 4.37 seconds,
  and $0.000628740. Classifying only its five embedded document views took a
  summed 1.43 seconds of calls.
- Five of fourteen cases passed the full advisory policy. All OCR views retained
  visual-review fallback. Uncertainty about the instruction-detection question
  also held back the otherwise correctly classified AAA notice.

The initial value-only metric concealed an occurrence-selection problem: both
payroll-hour questions selected the **standard monthly hours** occurrence of
`173`, not their requested paid/theoretical occurrences. Low probability/native
confidence caused both to fall back. A correct string alone does not prove a
correct source handle. The follow-up below measures that distinction explicitly.

## Exact source occurrences

The follow-up freezes 19 labelled questions over 12 distinct source texts:
16 new synthetic questions over ten texts, plus three questions over two retained
texts. This is a targeted follow-up, not a fresh representative acceptance set.
Ground truth includes UTF-8 start/end byte offsets, with explicit null labels for
missing or unresolved inputs. Expected spans are never sent to the model.

| Candidate representation | Correct values | Correct occurrences or absence | Accepted source hints | Accepted wrong occurrences | Gateway cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Token and byte offsets | 19/19 | 16/19 | 9/19 | 0 | $0.000504504 |
| Token with exact before/after text | 19/19 | 19/19 | 17/19 | 0 | $0.000751128 |

The optional `--span-mode context` places each candidate's exact token and up to
80 preceding / 40 following Unicode code points in the input state. The full
source remains present for contradiction/correction context. It never merges
identical values into one candidate. Jev selects a candidate ID; code copies the
original source bytes. No value is generated, normalized, calculated or repaired.

On the retained contract, the improved representation selected paid hours at
bytes **734–737** and theoretical hours at **757–760**, with selected support
0.93 and 0.97 respectively. Both token-only results had selected the standard
hours at **544–547**. The two genuinely missing/conflicting cases still returned
the abstention option. Multilingual labels, duplicate invoice references, named
periods, an explicit correction and one injected instruction were also included.
One injection example does not establish prompt-injection resistance.

The improvement costs about 49% more input tokens in this small occurrence test
(12,012 to 17,884); campaign times were both about 6.4 seconds. Use contextual
candidates for the specific source roles that need exact copying, rather than
adding them to every document-classification request. Candidate snippets and all
questions count against the request budget; none are silently dropped to fit.

## Context handling

The byte guard is a lab setting, not Jev's tokenizer or native capacity limit.
The default remains 12,000 serialized UTF-8 bytes. The explicit override now
permits up to 64,000 bytes. The original 24,000-byte guard skipped the 48 KB
source; a follow-up with a 60,000-byte guard sent it whole successfully.

| Strategy on the same four stress cases | Calls | Expected labels matched | Full case hints | Campaign time | Gateway cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Whole, 24,000-byte guard | 3 | 12/16; four skipped | 2 | 1.29 s | $0.000362838 |
| Complete overlapping 6,000-byte windows | 30 | 13/16; three kind abstentions | 1 | 8.97 s | $0.001800414 |
| Whole, 60,000-byte guard | 4 | 16/16 | 2 | 2.08 s | $0.000768936 |

Whole requests retained the employment-document identity and found the explicit
hours at the end of 16 KB and 48 KB irrelevant appendices. The 48 KB source used
9,669 reported input tokens, took 580 ms, and cost $0.000406098. It did not test
Jev's full native context limit.

Windows covered every source byte but classified appendix-only fragments as
`other_or_unclear`. The conservative aggregation then abstained on the overall
document kind. The combined invoice/tax-card case also correctly stayed out of
accepted hints. The windowed result's three unmatched kind labels are abstentions
from conflicting segment classifications, not accepted incorrect document types.

Prefer one coherent document/page group that fits the measured budget. Preserve
fallback for an oversized source. Do not assume generic splitting improves
quality or cost, silently use only the first pages, or discard appendix evidence
because its local document kind is unknown. These synthetic repeated appendices
also do not represent every long real-world document.

## Integration decision

After main's current work is committed and merged, begin with an **off/shadow**
classifier adapter at the boundary after `prepare_document_inputs` and source
snapshot creation, before `run_workflow`. Keep the process/reconcile/verify passes
and their existing source/Odoo/artifact checks intact.

1. Classify one coherent text source per request, batching its independent
   questions. Prefer available embedded text; preserve OCR/image provenance and
   the existing visual review. Keep company/email routing independent of Jev.
2. Store private source-hash-bound labels, distributions, native confidence,
   question version, model metadata, timing, usage, and error/fallback reasons.
   In shadow mode, these do not change the accounting agent's input or behavior.
3. Keep the Gateway credential in an orchestrator-owned provider adapter. The
   current extraction hook lives inside the runner; runtime integration therefore
   needs an internal job-scoped adapter/proxy or precomputed job artifact. Do not
   place the Gateway key in the tenant workspace or accounting-agent environment.
   The Node AI SDK helper is a dependency to provision deliberately, not an
   assumed Python chat-compatible endpoint.
4. The subsequent hints experiment can add a compact source index and explicit
   input-presence flags. For exact copying, use contextual candidate selection
   and pass the original byte handle into the existing source-token/Odoo read-back
   workflow. Classifier confidence never establishes that Odoo applied the input.
5. Compare fresh matched full jobs with hints disabled/enabled: supported work,
   source-input coverage, incorrect client questions, tool/discovery calls,
   artifact checks, total time and cost. Only that test can establish pipeline
   savings or improved accounting completion.

Do not use these labels to calculate accounting, choose unsupported tax treatment,
skip source review or verification, set client blockers automatically, or grant
external filing/payment authority. Issue-owner classification is only useful when
its compact input includes the actual source-search and execution facts.

At completion of this lab, main remains at `a421c07` with the newer pipeline work
uncommitted. No merge, application/runtime integration, deployment, Odoo job,
client email, filing or payment was performed. The worktree contains the runnable
lab and this reviewable handoff; runtime integration awaits that main commit.

## Validation and retained evidence

**27 offline Node tests passed**, using the real pinned SDK with fake transport
and temporary workspaces. A smoke response exposed a floating-point boundary in
the lab's Boolean policy: P(true)=0.10 was incorrectly rejected by comparison
with `1 - 0.90`. This was fixed before both batching rounds and covered by a
boundary regression. The smoke's original report is preserved unchanged.

Reproduce the offline aggregate without a key:

```sh
cd experiments/jev
node compare.mjs runs/smoke-funded-01 runs/batched-01 runs/separate-01 \
  runs/separate-02 runs/batched-02 runs/retained-01 \
  runs/context-whole-01 runs/context-windows-01 \
  runs/span-token-01 runs/span-context-01 runs/context-whole-wide-01
```

The original aggregate is `runs/comparison-final-v1.json`; balance checks are
`runs/credit-funded-before.json` and `runs/credit-funded-after.json`. The
[measurement summary](../experiments/jev/results/20260917-summary.json)
contains aggregate metrics and hashes of the retained manifests/reports without
source text or credentials. The [lab README](../experiments/jev/README.md) links
official Jev/Vercel research and documents generation, planning and execution.
The [pipeline investigation](JEV_PIPELINE_LAB_20260917.md) records the trust-agent
audit evidence that motivated these experiments.
