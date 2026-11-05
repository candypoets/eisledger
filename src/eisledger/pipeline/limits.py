"""Time limits: one per model session, one for the whole staged pipeline.

EISLEDGER_AGENT_TIMEOUT_SECONDS bounds each session (provider retries included).
EISLEDGER_PIPELINE_TIMEOUT_SECONDS bounds the job; it defaults to four sessions.
The orchestrator waits for the container a little longer than the pipeline limit
so the runner's own deadline fires first and records its state.
"""
from __future__ import annotations

import math
import os
from typing import Mapping

SESSION_ENV = 'EISLEDGER_AGENT_TIMEOUT_SECONDS'
PIPELINE_ENV = 'EISLEDGER_PIPELINE_TIMEOUT_SECONDS'
DEFAULT_SESSION_SECONDS = 1800.0
PIPELINE_FACTOR = 4
CONTAINER_GRACE_SECONDS = 120


def _positive(raw: str, name: str) -> float:
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f'{name} must be a number of seconds') from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be positive')
    return value


def session_seconds(environ: Mapping[str, str] | None = None) -> float:
    environ = os.environ if environ is None else environ
    raw = environ.get(SESSION_ENV, '').strip()
    return _positive(raw, SESSION_ENV) if raw else DEFAULT_SESSION_SECONDS


def pipeline_seconds(environ: Mapping[str, str] | None = None, *, session: float | None = None) -> float:
    environ = os.environ if environ is None else environ
    raw = environ.get(PIPELINE_ENV, '').strip()
    if raw:
        return _positive(raw, PIPELINE_ENV)
    return PIPELINE_FACTOR * (session_seconds(environ) if session is None else session)
