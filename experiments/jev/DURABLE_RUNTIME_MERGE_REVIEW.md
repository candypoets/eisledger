# Durable runtime merge review — 2026-09-18

Fast-forwarded worktree/jev from cff2ccf to
ab11c5c050d84291919bb4f97684a142992efca3, including e00b5e8 (registry/runtime)
and ab11c5c (legacy POS crash experiment). Only packages/workflow-runtime was
added. No existing Jev workflow, addon, deployment or retained run was replaced.
Pre-merge hashes of 452 modified/untracked files matched afterward; all 40,027
retained evidence files retained their sizes and modification timestamps.
22 package tests and 88 existing Jev tests passed. No paid/live test was run.

## Fit

The registry models all economic cases and named branch instances, immutable
extractions/attempt history, current statuses and blockers, versioned consumed
outputs and stable native-effect identities. Explicit replay rebuilds selected
context while retaining previous attempts. Native effects require recover,
dispatch and verify adapters; uncertain dispatch is distinguished from a known
posting. This matches the desired operator-queryable registry, not a work queue.

## Required integration work

1. Preserve our concurrency: runtime.mjs runWorkflow acquires the tenant lock
   before the case and holds it through every await; its node loop is sequential.
   registry.mjs acquire rejects even another case in the same process. Merely
   calling runWorkflow from our row semaphore will raise BusyError. Introduce a
   job-owned execution scope that excludes other jobs while allowing up to 32
   independently tracked row cases/nodes within the owner. Retain case revision
   checks and short atomic registry transitions. Do not solve this with separate
   registries per row or by disabling tenant exclusivity.
2. Model bank document/extraction -> stable movement cases -> native effects.
   The current import key is source hash plus row index. It prevents duplicate
   replay of the same extraction, but changes when corrected OCR changes the
   source or row ordering. Economic identity must be established separately,
   with review for indistinguishable movements. Keep source occurrence identity
   as provenance and native effect ID as a durable operation marker.
3. Define fixed, versioned row workflows. Do not generate a varying per-document
   node list under one workflow version: the package pins the topology. Use
   related row cases and consumed output revisions for joins and settlements.
4. Split existing writes into recoverable boundaries: import/create, native
   rule attempt, evidence attachment and verification as appropriate. Existing
   parallel read/match code can be retained behind ctx.read/ctx.ask, but an opaque
   wrapper around the full executor does not provide branch-level recovery.
5. Prove real Odoo recovery and replay. The package's process-crash tests use a
   durable fake ledger. Its POS-48 experiment intentionally exercised the legacy
   executor: 48 posted without duplicates, 47 completed, one posted sale remained
   blocked/unpaid after death before evidence attachment. It is not proof of
   production-ready recovery with this registry.

## First migration acceptance tests

Use one tenant job and one canonical registry. Run 32 rows of one statement,
assert simultaneous active row attempts and stable per-row identities. Kill the
process after Odoo commits but before the local effect confirmation; reopen and
recover the original record without duplicate postings. Repeat after posting
but before source attachment and verify that only the missing attachment is
completed. Reorder/correct extraction rows and require identity resolution instead
of duplicate postings. Add missing Odoo configuration/evidence, explicitly replay
only affected paths, and verify unaffected effects are reused. Assert a second
tenant job is rejected throughout. Keep the native shared-invoice race tests.

The package is merged and available, but the active Jev executor has not been
switched to it. Our latest bank matching and parallel execution remain active.

## Follow-up: first two integration fixes

Implemented job-owned concurrency (up to 32 independent cases under one tenant
lock), dependency/case exclusion, and durable bank movement identity resolution.
The year driver uses one canonical registry and a fixed bank-row workflow; its
source occurrence and native import identities are now separate. Reordered OCR
reuses IDs, while changed/indistinguishable transactions stop for review. Existing
legacy imports are not silently assigned new identities. A corrected source file
needs an explicitly shared logical document ID; it cannot be inferred safely.

This is a narrow bank-driver migration, not full durable POS/invoice integration.
Raw Jev/native audit continues to be retained by the existing driver. The new
coarse row node does not yet turn each internal RPC into a durable effect.

TODO (explicitly deferred by user): recover a posted record whose source
attachment was not saved before process death. Split effect boundaries, repair
only the missing attachment, and prove it with disposable-Odoo crash tests.
No new live/paid tests or deployments were used for these fixes.
