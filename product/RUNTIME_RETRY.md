# Bounded runtime recovery

The Codex workflow records `waiting_for_retry`, with a separate technical reason
`provider_capacity`. The control-store job remains `running`, retaining its existing
tenant claim and lock; no new job, model change, or client reply is created by retry.

Only the observed structured provider message “Selected model is at capacity.
Please try a different model.” qualifies. The event stream must identify exactly
one matching session, contain a failed turn, and contain no items, successful turn,
unknown events, or other errors. Malformed output fails closed. Existing candidate
output also prevents retry. Stderr and document text are never classified.

The same isolated session home and exact session ID are retained. Only the rejected
pass is repeated, never completed passes. Four total attempts per pass use 15/30/60
second exponential delays with ±20% jitter, inside the original workflow timeout.
Private per-attempt event/stderr files and the aggregate logs retain evidence.
No provider Retry-After is available in the currently recognized event shape.

This is in-container recovery, not a durable queue scheduler. A process/container
crash still requires inspection; the existing exclusive workflow marker prevents
blind replay. Session data and copied credentials are not persisted for restart.
The workflow record exposes the wait; control-store/API status remains `running`.
Validation errors, ambiguous interruptions and post-tool failures are not retried.
Previously failed campaign jobs are not automatically resumed.

Offline validation:

```
.venv/bin/pytest -q tests/test_codex_workflow.py tests/test_codex_runtime_retry.py
```

CLI session targeting follows the official
[non-interactive resume contract](https://developers.openai.com/codex/noninteractive/).
No deployment or paid replay is part of this implementation verification.

## Final-result feedback (2026-09-16)

Step 3 now receives explicit month/evidence/artifact requirements. Its candidate
is checked before the isolated session is destroyed. Allowlisted month/quarter,
required-evidence and review-PDF contract errors trigger at most two same-session
correction passes, sharing the original timeout. Other validation errors fail closed.
Feedback contains only static validator messages and field locations, not rejected
input values. The agent must retain honest unresolved assessments when support is
missing; validators are unchanged. This is not independent evidence certification.
Existing orchestrator ledger/artifact checks still apply after runtime validation.

Each correction retains separate output/events and validation diagnostics in the
workflow report. On success the original rejected candidate is preserved as
`codex-final.before-correction.json`; the accepted candidate occupies the usual final
path. No unconditional fourth accounting pass is added. Prompts forbid repeating
completed operations; this instruction does not mechanically guarantee zero tool
mutations. Agent temporary storage is now capped at 512 MiB within the existing
1 GiB container memory limit.
