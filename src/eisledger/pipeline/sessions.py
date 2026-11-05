"""One fresh `codex exec` session per story round (never resumed).

Reuses codex_workflow's private CODEX_HOME / auth-refresh handling and its
provider-capacity retry (_run_pass). A session's workspace is the job folder; it
gets the `check` and `pcn` tools (and eisledger-company for the company story)
on PATH, and no Odoo credential or Jev key in its environment. In the agent
container it runs as the session user (isolation.py), which cannot read either.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from uuid import UUID

from .. import codex_workflow
from . import isolation
from ..codex_usage import rollout_summary

SESSION_STATUSES = ('done', 'cannot')
# Never handed to a session: the staged design gives it no Odoo or Jev access.
_WITHHELD_ENV = ('EISLEDGER_ODOO_SECRET', 'EISLEDGER_ODOO_DATABASE', isolation.JEV_KEY_ENV)


class SessionCrash(RuntimeError):
    """Model/API error or crash: the story reruns with tries unchanged."""


def _tool(path: Path, module: str) -> None:
    path.write_text('#!/bin/sh\nexec ' + json.dumps(sys.executable)
                    + f" -c 'import sys; from {module} import main; sys.exit(main())' \"$@\"\n",
                    encoding='utf-8')
    path.chmod(0o755)


def install_tools(job_dir: Path, story_id: str) -> Path:
    """Write the session's PATH folder: check, pcn, and eisledger-company for company."""
    folder = job_dir / '.tools' / story_id
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.iterdir():
        stale.unlink()
    _tool(folder / 'check', 'eisledger.pipeline.check')
    _tool(folder / 'pcn', 'eisledger.pipeline.pcn')
    if story_id == 'company':
        _tool(folder / 'eisledger-company', 'eisledger.company_research_cli')
    return folder


class PrivateCodexHome:
    """One private CODEX_HOME for the whole pipeline run (as run_workflow does).

    Only auth.json is copied in; transcripts never reach the shared profile. Each
    session is a new thread, so sharing the home gives no session another's memory.
    """

    def __init__(self, job_dir: Path, *, simulation_mode: bool = False):
        self.job_dir = Path(job_dir)
        self.simulation_mode = simulation_mode
        self._tmp = None
        self._monitor = None
        self._auth = None
        self._original = None
        self.state = 'started'

    @property
    def path(self) -> Path:
        return Path(self._tmp.name)

    def __enter__(self) -> 'PrivateCodexHome':
        self._tmp = tempfile.TemporaryDirectory(prefix='eisledger-codex-')
        auth = Path(os.environ['CODEX_HOME']) / 'auth.json'
        if not auth.is_file():
            self._tmp.cleanup()
            raise RuntimeError('Codex login file is unavailable')
        self._auth, self._original = auth, auth.read_bytes()
        isolation.share_dir(self.path, isolation.PRIVATE_HOME_MODE)
        (self.path / 'auth.json').write_bytes(self._original)
        # The session (group) may read and refresh the login copy; no one else.
        (self.path / 'auth.json').chmod(0o660 if isolation.active() else 0o600)
        from ..codex_live_usage import LiveUsageMonitor
        self._monitor = LiveUsageMonitor(self.path, self.job_dir).start()
        return self

    def traces(self) -> list[Path]:
        return sorted(self.path.glob('sessions/**/*.jsonl'))

    def __exit__(self, *exc) -> None:
        try:
            if self._monitor is not None:
                self._monitor.stop()
            isolation.end_session([self.path])
            try:
                counters = rollout_summary(self.traces())
                counters['workflow_state'] = 'failed' if exc[0] else self.state
                (self.job_dir / 'codex-rollout-usage.json').write_text(json.dumps(counters, indent=2) + '\n')
            except (OSError, ValueError, TypeError):
                (self.job_dir / 'codex-rollout-usage.json').write_text(json.dumps({
                    'usage_observed': False, 'counter_extraction_failed': True}) + '\n')
            codex_workflow._save_auth_refresh(self._auth, self._original, self.path / 'auth.json')
        finally:
            isolation.empty_as_session(self.path)
            self._tmp.cleanup()


def end_session(job_dir: Path, folder: Path, home: PrivateCodexHome | None) -> None:
    """Stop the session's leftovers, then drop links and special files it left in
    the folders the runner reads next (final.json, results/, attachments/)."""
    shared = [folder, job_dir / 'results', job_dir / 'attachments']
    isolation.end_session(shared + ([home.path] if home is not None else []))
    for path in shared:
        isolation.sanitize(path)


def session_usage(traces: list[Path]) -> dict[str, int] | None:
    try:
        known = rollout_summary(traces)['known_usage']
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return {'input_tokens': known.get('input_tokens', 0), 'cached': known.get('cached_input_tokens', 0),
            'output_tokens': known.get('output_tokens', 0)}


def run_session(job_dir: Path, home: PrivateCodexHome | None, command_builder, *, story_id: str,
                round_no: int, model: str, effort: str, prompt: str, schema: Path,
                started: float, budget: float) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run one fresh session in the job folder; returns (final answer, session record).

    started/budget bound this session: the caller passes the session start and
    the smaller of the session limit and what is left of the pipeline limit.
    Raises SessionCrash for a nonzero exit, failed turn, missing/invalid final
    answer or wrong session identity; TimeoutError when the deadline passes.
    """
    job_dir = Path(job_dir)
    folder = job_dir / 'sessions' / f'{round_no:02d}-{story_id}'
    folder.mkdir(parents=True, exist_ok=True)
    isolation.share_dir(folder)   # codex writes final.json here
    final, events, log = folder / 'final.json', folder / 'events.jsonl', folder / 'stderr.log'
    for stale in [final, events, log, *folder.glob('*-attempt-*')]:
        stale.unlink(missing_ok=True)
    tools = install_tools(job_dir, story_id)
    environment = {key: value for key, value in os.environ.items() if key not in _WITHHELD_ENV}
    environment.update(PATH=str(tools) + os.pathsep + os.environ.get('PATH', ''),
                       EISLEDGER_JOB_DIR=str(job_dir.resolve()), EISLEDGER_PIPELINE_STORY=story_id)
    if home is not None:
        environment['CODEX_HOME'] = str(home.path)
        if isolation.active():   # the runner's HOME is not the session's
            environment['HOME'] = str(home.path)
    marker = folder / 'session.json'
    report: dict[str, Any] = {'version': 1, 'story': story_id, 'round': round_no, 'model': model,
                              'effort': effort, 'state': 'started', 'passes': []}
    entry: dict[str, Any] = {'phase': story_id, 'state': 'running'}
    report['passes'].append(entry)
    before = set(home.traces()) if home is not None else set()
    phase_start = time.monotonic()

    def build(final_path, _session_id):
        # Always fresh: a provider retry starts a new thread rather than resuming one.
        return command_builder(final_path, model=model, effort=effort, workspace=job_dir,
                               output_schema=schema)
    try:
        try:
            completed, used_events = codex_workflow._run_pass(
                build, final, None, prompt, job_dir, environment, events, log,
                started, budget, marker, report, entry, preexec_fn=isolation.session_preexec())
        except RuntimeError as exc:  # provider retries exhausted
            raise SessionCrash(str(exc)) from exc
        finally:
            end_session(job_dir, folder, home)
        if completed.returncode != 0:
            raise SessionCrash(f'{story_id} session exited with {completed.returncode}')
        threads = []
        for line in used_events.read_text().splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SessionCrash(f'{story_id} session wrote invalid events') from exc
            if event.get('type') == 'turn.failed':
                raise SessionCrash(f'{story_id} session turn failed')
            if event.get('type') == 'thread.started':
                threads.append(str(UUID(event['thread_id'])))
        if len(threads) != 1:
            raise SessionCrash(f'{story_id} session identity could not be verified')
        try:
            answer = json.loads(final.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise SessionCrash(f'{story_id} session returned no final answer') from exc
        if (not isinstance(answer, dict) or answer.get('status') not in SESSION_STATUSES
                or not isinstance(answer.get('reason', ''), str)):
            raise SessionCrash(f'{story_id} session final answer does not match its schema')
        entry['state'] = report['state'] = 'completed'
        report['session_id'] = threads[0]
        return {'status': answer['status'], 'reason': answer.get('reason', '').strip()}, report
    except Exception:
        entry['state'] = report['state'] = 'failed'
        raise
    finally:
        entry['elapsed_seconds'] = round(time.monotonic() - phase_start, 3)
        if home is not None:
            usage = session_usage([path for path in home.traces() if path not in before])
            if usage is not None:
                report['usage'] = usage
        marker.write_text(json.dumps(report, indent=2) + '\n')
        for source, target in ((events, 'codex-events.jsonl'), (log, 'codex-stderr.log')):
            for attempt in [source, *sorted(folder.glob(f'{source.stem}-attempt-*{source.suffix}'))]:
                if attempt.exists():
                    with attempt.open('rb') as src, (job_dir / target).open('ab') as dst:
                        shutil.copyfileobj(src, dst)
