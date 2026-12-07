"""Time limits: one per model session, none for the job.

EISLEDGER_AGENT_TIMEOUT_SECONDS bounds each session (provider retries included):
it only ends a session that hangs. A session that runs out of time is a crash,
rerun like any other; it never ends the job. The job itself has no deadline: it
runs until every story has passed or was blocked, so the reply is always written.
"""
from __future__ import annotations

import math
import os
from typing import Mapping

SESSION_ENV = 'EISLEDGER_AGENT_TIMEOUT_SECONDS'
DEFAULT_SESSION_SECONDS = 1800.0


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
