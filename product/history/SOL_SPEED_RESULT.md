# Validated Sol/JEV workbench result

The current implementation completes the matched accounting case in **362.234s
(6m02), 3.05× faster** than the completed 1106.017s (18m26) solo reference. The
fastest fully validated sample is **339.562s (5m40), 3.26×**, at the preceding
architecture milestone. Both preserve supported completion, evidence and artifacts.

| Measurement | Completed reference | Best validated sample | Same-code replication | Current implementation |
|---|---:|---:|---:|---:|
| Elapsed seconds | 1106.017 | 339.562 | 397.549 | 362.234 |
| Sol input tokens | 4,829,914 | 1,940,916 | 2,397,712 | 2,241,993 |
| Cached input | 4,637,824 | 1,808,000 | 2,272,768 | 2,111,232 |
| Uncached input | 192,090 | 132,916 | 124,944 | 130,761 |
| Output tokens | 27,343 | 7,420 | 8,734 | 7,240 |
| Shell executions | 83 | 49 | 38 | 23 |
| File-change tool items | 0 | 9 | 10 | 0 |
| Completed tool items, including images/files | 103 | 78 | 68 | 43 |
| Actual model tool calls | 41 | 22 | 25 | 26 |
| Native RPCs | 67 | 110 | 121 | 114 |

Tokens use native per-thread maxima; cumulative snapshots are never summed.
More native RPCs coexist with substantially less elapsed time. Fewer shell/tool
items in the current run coexist with more input than the best sample. Call count
is not a substitute for context, elapsed time or completed-work measurement.

The fixture is **one inbound request and seven identical PDF sources**, with four
invoices, four bank movements, quarterly VAT and a July–June financial year.
Every eligible run posts four invoices, verifies four native reconciliations,
ensures six draft scopes and retains 30 native XML/PDF/snapshot/validation artifacts.
Every original source page is reviewed; all 218 generated PDF pages receive
mechanical field/text/bounds checks and the same 20 previews receive actual visual
inspection. Intermediate pages are not claimed as visually or professionally reviewed.

The ambiguous fee remains unposted with precise client questions and its affected
VAT/year/comparative scopes. Annual developer XSD availability remains an internal
capability gap. Professional review and external filing history remain unverified.
No filing, payment or other externally authoritative action occurred. Drafts are
not represented as fully complete or submission-ready where those exceptions apply.

One continuous gpt-6.1-sol operator uses the existing provider-neutral runtime and
Odoo boundary. Public `eisledger-odoo` inspect/apply/settle/status contracts and the
[workbench skill](../../skills/accounting-workbench/SKILL.md) guide source selections,
native recipes, selected JEV bank reconciliation, idempotent receipts/recovery,
native VAT/fiscal fixed-point settlement, artifact inspection and compact handoff.
Exact saved fields need no code browsing or RPC. Full evidence remains durable.
Odoo owns every accounting calculation. There is no JEV event scheduler, extra
classifier or second accounting engine. Failed classification does not start a
repair-permutation pipeline or prevent unaffected supported work.

Fifteen completed optimization runs include one frozen-code replication. All
slower measurements and failed approaches are retained. The two unchanged-code
samples span 339.562–397.549s; the current run is 362.234s. These demonstrate a
threefold result on this case, **not a general or consistently repeatable elapsed
guarantee**. Larger/novel workloads require their own matched completed comparisons.
The historical main baseline timed out and is excluded from speed claims.
JEV's recorded 7.52M hybrid versus 5.70M historical input was also not a matched
saving; its reusable invariants were selected independently of that comparison.

Current code: `3cead8b`; best measured architecture: `a9ec1b6`. Ordinary regressions:
**1,524 passed**. Current native/source/artifact/manual gates passed. No production
deployment, real-client database mutation or other-worktree changes.

[All measurements and exact evidence paths](SOL_BENCHMARK_RESULTS.json),
[optimization journal and failed approaches](SOL_SPEED_AUDIT.md),
[architecture/benchmark plan](SOL_WORKBENCH_OPTIMIZATION.md).
Regenerate metadata with `PYTHONPATH=src .venv/bin/python acceptance/goal_benchmark_report.py --output product/history/SOL_BENCHMARK_RESULTS.json`.
