"""The Ralph loop: plain code, no managing agent (design card "The loop").

1 pick the next story (open, every need passed, tries below max_tries)
2a a code story runs its handler directly · 2b a model story runs a fresh session
3 the runner re-runs check (the same function the session ran):
  pass → passes · fail → tries + 1 · "cannot" accepted → blocked
4 write prd.json (status, tries), progress.json (the round + note.json), run.json
5 repeat until every story passed or was blocked.

A model/API error or crash reruns the story with tries unchanged. Accepted
results are locked: code keeps a copy and a hash, and restores any change.
Each session has its own deadline (EISLEDGER_AGENT_TIMEOUT_SECONDS) inside the
job's (EISLEDGER_PIPELINE_TIMEOUT_SECONDS, limits.py).

Bench mode: run.json "stop_after": "<story>" ends the loop as soon as that story
has passed or was blocked, and run() raises StoppedAfterStory instead of building
a result. Only the runner can write run.json; the orchestrator never sets it.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import shutil
import time
from pathlib import Path
from typing import Any, Callable

from . import isolation, limits, papers
from . import prd as prd_file
from . import prompt as prompts
from . import brief
from .lists import load_lists, write_lists
from .sessions import PrivateCodexHome, SessionCrash, run_session
from .story import Observation, StoryContext, StoryOutcome, source_text

CODE_STORIES = ('post', 'payroll', 'reconcile', 'close')
MAX_CRASHES = 2           # reruns per story after a crash, tries unchanged
# The only mail code writes, when the model wrote none: (opening, before the questions, closing).
FALLBACK_REPLY = {
    'en': ('Hello,\n\nWe have received your message and its documents. We are still working on them and will '
           'write to you again.', 'To go on, we need the following from you:', 'Kind regards'),
    'fr': ('Bonjour,\n\nNous avons bien reçu votre message et ses documents. Nous y travaillons encore et vous '
           'écrirons à nouveau.', 'Pour continuer, nous avons besoin de ceci :', 'Cordialement'),
    'de': ('Guten Tag,\n\nwir haben Ihre Nachricht und die Unterlagen erhalten. Wir arbeiten noch daran und melden '
           'uns wieder.', 'Um fortzufahren, benötigen wir Folgendes von Ihnen:', 'Mit freundlichen Grüßen'),
}
LOCKED = '.locked'        # results/.locked/<name>: code's copy of each accepted result
# What a blocked step means for the client, in plain words (no story names).
PLAIN = {'company': 'confirming your company details',
         'documents': 'reading the attached documents',
         'post': 'recording the documents as draft entries',
         'payroll': 'preparing the payroll',
         'reconcile': 'matching the bank lines',
         'close': 'updating the VAT and year-end drafts',
         'reply': 'writing this reply'}


class StoppedAfterStory(Exception):
    """run.json asked the loop to stop after this story (a bench, never a client job)."""

    def __init__(self, story_id: str, status: str):
        super().__init__(f'stopped after {story_id} ({status})')
        self.story_id, self.status = story_id, status


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _default_check(story_id: str, job_dir: Path, workspace: Path | None = None):
    from .check import check_story   # company, documents, reply only
    return check_story(story_id, job_dir, workspace=workspace)


def _default_handler(story_id: str) -> Callable[[StoryContext], StoryOutcome]:
    return importlib.import_module(f'eisledger.pipeline.stories.{story_id}').run


def _field(report, name, default):
    return report.get(name, default) if isinstance(report, dict) else getattr(report, name, default)


def schema_path() -> Path:
    return prompts.context_dir() / 'session-final.schema.json'


def copy_attachments(job: dict[str, Any], workspace: Path, job_dir: Path) -> list[str]:
    """Put each attachment in jobs/<id>/attachments/, the only folder a session reads."""
    folder = job_dir / 'attachments'
    folder.mkdir(exist_ok=True)
    names = []
    for attachment in (job.get('message') or {}).get('attachments', []):
        stored = attachment.get('stored_path')
        source = (workspace / stored).resolve() if stored else None
        if source is None or workspace.resolve() not in source.parents or not source.is_file():
            continue
        name = Path(str(attachment.get('filename') or source.name)).name or source.name
        stem, suffix, n = Path(name).stem, Path(name).suffix, 1
        while name in names:
            n += 1
            name = f'{stem}-{n}{suffix}'
        target = folder / name
        if not target.exists():
            shutil.copyfile(source, target)
        names.append(name)
    return names


class Pipeline:
    def __init__(self, job_dir: Path, workspace: Path, job: dict[str, Any], client,
                 command_builder, *, simulation_mode: bool = False,
                 check: Callable | None = None, handlers: dict[str, Callable] | None = None,
                 use_private_home: bool = True):
        self.job_dir, self.workspace, self.job, self.client = Path(job_dir), Path(workspace), job, client
        self.command_builder = command_builder
        self.simulation_mode = simulation_mode
        self.check = check or _default_check
        self.handlers = handlers or {}
        self.use_private_home = use_private_home
        self.results = self.job_dir / 'results'
        self.home: PrivateCodexHome | None = None
        self.stop_after: str | None = None

    # ---------- locked results ----------
    def _result_path(self, name: str) -> Path:
        path = self.results / name
        return path if name.endswith('.json') and path.is_file() else self.results / f'{name}.json'

    def lock(self, run: dict[str, Any], names: list[str]) -> list[str]:
        """Keep a copy and a hash; the result itself becomes a runner-owned
        read-only file, which a session (another user, sticky folder) cannot change."""
        locked = []
        (self.results / LOCKED).mkdir(mode=0o755, parents=True, exist_ok=True)
        for name in names:
            path = self._result_path(name)
            if path.is_symlink() or not path.is_file() or path.name in run['locked']:
                continue
            data = path.read_bytes()
            isolation.write_owned(self.results / LOCKED / path.name, data, 0o444)
            isolation.write_owned(path, data, 0o444)
            run['locked'][path.name] = hashlib.sha256(data).hexdigest()
            locked.append(path.name)
        return locked

    def enforce_locks(self, run: dict[str, Any]) -> list[dict[str, str]]:
        """Restore any locked result a session changed or removed; report each one."""
        failures = []
        for name, digest in run['locked'].items():
            path, copy = self.results / name, self.results / LOCKED / name
            if not path.is_symlink() and path.is_file() and _sha(path) == digest:
                continue
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            isolation.write_owned(path, copy.read_bytes(), 0o444)
            failures.append({'file': name, 'check': 'a locked accepted result was changed; restored'})
        return failures

    # ---------- observations ----------
    def _observations_path(self) -> Path:
        return self.job_dir / 'observations.json'

    def load_observations(self) -> list[dict[str, str]]:
        """observations.json: a list of Observation.as_json(); the reply check reads it."""
        path = self._observations_path()
        return json.loads(path.read_text()) if path.exists() else []

    def save_observations(self, story_id: str, items: list[Observation]) -> None:
        """Replace this story's observations, keeping every other story's."""
        stored = [row for row in self.load_observations() if row.get('story') != story_id]
        stored += [item.as_json() for item in items]
        prd_file._atomic_write(self._observations_path(), stored)
        # The reply session's `check reply` reads it (questions to cover, figures
        # allowed); _atomic_write's mkstemp file would be runner-only (0600).
        self._observations_path().chmod(0o644)

    def observations(self) -> list[Observation]:
        return [Observation(**row) for row in self.load_observations()]

    def _result_observations(self, story_id: str, names: list[str]) -> list[Observation]:
        out = []
        for name in names:
            path = self._result_path(name)
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            item_default = data.get('attachment') or path.name[:-len('.json')]
            for row in data.get('observations') or []:
                if isinstance(row, dict) and row.get('audience') in ('client', 'info', 'review') and row.get('text'):
                    out.append(Observation(story_id, row['audience'], str(row.get('item') or item_default),
                                           str(row['text']), source_text(row.get('source')),
                                           str(row.get('about') or ''), str(row.get('fact') or '')))
        return out

    # ---------- the loop ----------
    def company(self) -> dict[str, Any]:
        path = self.results / 'company.json'
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def attachments(self) -> list[str]:
        return sorted(p.name for p in (self.job_dir / 'attachments').iterdir()) \
            if (self.job_dir / 'attachments').is_dir() else []

    def share_folders(self) -> None:
        """The session may add files only to results/ and attachments/ (plus its own
        sessions/<round>/ and CODEX_HOME). The job folder itself, prd.json,
        progress.json, run.json, lists/, .tools/ and results/.locked/ stay runner-only."""
        for folder in (self.results, self.job_dir / 'attachments', self.job_dir / 'work'):
            folder.mkdir(parents=True, exist_ok=True)
            isolation.share_dir(folder)

    def run(self) -> dict[str, Any]:
        self.share_folders()
        copy_attachments(self.job, self.workspace, self.job_dir)
        papers.unpack(self.job_dir)   # each file inside a zip becomes a paper of its own
        prd = prd_file.write_prd(self.job_dir, self.job)
        write_lists(self.job_dir, self.job, self.client)
        run = prd_file.load_run(self.job_dir)
        stop_after = run.get('stop_after')
        if stop_after is not None and stop_after not in prd_file.STORY_IDS:
            raise ValueError(f'run.json stop_after names no story: {stop_after!r}')
        self.stop_after = stop_after
        run['state'] = 'running'
        prd_file.save_run(self.job_dir, run)
        started = time.monotonic()
        self.session_limit = limits.session_seconds()
        budget = limits.pipeline_seconds(session=self.session_limit)
        try:
            if self.use_private_home and any(
                    s['status'] in prd_file.RETRYABLE and s['id'] in prd_file.MODEL_STORIES
                    for s in prd['stories']):
                with PrivateCodexHome(self.job_dir, simulation_mode=self.simulation_mode) as home:
                    self.home = home
                    self._loop(prd, run, started, budget)
                    home.state = 'completed'
            else:
                self._loop(prd, run, started, budget)
        except Exception as exc:
            run['state'] = 'failed'
            run['error_type'] = type(exc).__name__
            prd_file.save_run(self.job_dir, run)
            raise
        finally:
            self.home = None
        if stop_after and not prd_file.finished(prd):
            run['state'] = 'stopped'
            prd_file.save_run(self.job_dir, run)
            raise StoppedAfterStory(stop_after, prd_file.story(prd, stop_after)['status'])
        run['state'] = 'finished'
        prd_file.save_run(self.job_dir, run)
        return build_result(self.job_dir, prd, run, self.observations())

    def _loop(self, prd, run, started, budget) -> None:
        while True:
            for story_id, reason in prd_file.propagate_blocks(prd).items():
                run['blocked'][story_id] = reason
            prd_file.save_prd(self.job_dir, prd)
            prd_file.save_run(self.job_dir, run)
            if self.stop_after and prd_file.story(prd, self.stop_after)['status'] in prd_file.TERMINAL:
                return
            item = prd_file.pick_next(prd)
            if item is None:
                if not prd_file.finished(prd):
                    raise RuntimeError('Pipeline stalled with open stories it cannot start')
                return
            if time.monotonic() - started >= budget:
                raise TimeoutError('Accounting workflow deadline exceeded')
            run['round'] += 1
            run['story'] = item['id']
            prd_file.save_run(self.job_dir, run)
            try:
                if item['id'] in CODE_STORIES or (item['id'] == 'documents' and not self.attachments()):
                    entry = self._code_round(prd, run, item)
                else:
                    entry = self._model_round(prd, run, item, started, budget)
            except SessionCrash as exc:
                crashes = run['crashes'].get(item['id'], 0) + 1
                run['crashes'][item['id']] = crashes
                prd_file.append_progress(self.job_dir, {
                    'round': run['round'], 'story': item['id'], 'model': self._model_name(item),
                    'accepted': [], 'failed': [], 'learned': [], 'next': '',
                    'crash': str(exc)[:300]})
                if crashes > MAX_CRASHES and item['id'] == 'reply':
                    # The model is out: the client still gets a mail (the reply never fails).
                    self._send_reply_anyway(prd, [], f'the session crashed {crashes} times')
                    prd_file.save_prd(self.job_dir, prd)
                    continue
                if crashes > MAX_CRASHES:
                    raise RuntimeError(f'{item["id"]} story crashed {crashes} times') from exc
                continue  # rerun, tries unchanged
            prd_file.append_progress(self.job_dir, entry)

    def _model_name(self, item) -> str:
        profile = prd_file.run_profile(item)
        return profile[0] if profile else 'code'

    # ---------- 2a code story ----------
    def _code_round(self, prd, run, item) -> dict[str, Any]:
        story_id = item['id']
        if story_id == 'documents':   # nothing to do passes at once
            outcome = StoryOutcome('passes', reason='no attachments')
        else:
            handler = self.handlers.get(story_id)
            if handler is None:
                try:
                    handler = _default_handler(story_id)
                except (ImportError, AttributeError):
                    handler = None
            if handler is None:
                outcome = StoryOutcome('blocked', reason='story handler is not installed',
                                       observations=[Observation(story_id, 'review', story_id,
                                                                 'This step has no installed handler.')])
            else:
                ctx = StoryContext(self.job_dir, self.workspace, self.job, self.client, self.company())
                try:
                    outcome = handler(ctx)
                except Exception as exc:
                    raise SessionCrash(f'{story_id} handler raised {type(exc).__name__}') from exc
                if not isinstance(outcome, StoryOutcome) or outcome.status not in ('passes', 'failed', 'blocked'):
                    raise SessionCrash(f'{story_id} handler returned no StoryOutcome')
        prd_file.add_try(prd, story_id)
        failed = []
        if outcome.status == 'failed':
            failed = [{'file': story_id, 'check': outcome.reason or 'check failed'}]
            if item['tries'] >= item['max_tries']:
                self._block(prd, run, story_id, outcome.reason or 'check failed')
            else:
                prd_file.set_status(prd, story_id, 'failed')
        elif outcome.status == 'blocked':
            self._block(prd, run, story_id, outcome.reason or 'blocked')
        else:
            prd_file.set_status(prd, story_id, 'passes')
        self.save_observations(story_id, list(outcome.observations))
        if outcome.detail:
            details = self.job_dir / 'story-details.json'
            stored = json.loads(details.read_text()) if details.exists() else {}
            stored[story_id] = outcome.detail
            prd_file._atomic_write(details, stored)
        prd_file.save_prd(self.job_dir, prd)
        prd_file.save_run(self.job_dir, run)
        return {'round': run['round'], 'story': story_id, 'model': 'code', 'status': item['status'],
                'accepted': [], 'failed': failed, 'learned': [], 'next': '',
                **({'reason': outcome.reason} if outcome.reason else {})}

    def _block(self, prd, run, story_id, reason) -> None:
        prd_file.set_status(prd, story_id, 'blocked')
        run['blocked'][story_id] = reason

    # ---------- 2b model story ----------
    def _reference_values(self, story_id: str) -> dict[str, str]:
        if story_id == 'company':
            try:
                facts = prompts.odoo_company_facts(self.client)
            except Exception:
                facts = {}
            return prompts.company_values(self.job, facts)
        if story_id == 'documents':
            return prompts.documents_values(self.job, self.company(), load_lists(self.job_dir),
                                            self.attachments())
        observations = self.reply_observations()
        # The numbered questions the session answers by number; `check reply` reads the same file.
        brief.save(self.job_dir, brief.build(observations))
        return prompts.reply_values(self.job, self.company(), observations, self.stopped())

    def stopped(self) -> str:
        prd = prd_file.load_prd(self.job_dir)
        if prd_file.story(prd, 'company')['status'] != 'blocked':
            return ''
        reason = prd_file.load_run(self.job_dir)['blocked'].get('company', '')
        return 'The job was stopped before any posting. Missing company facts: ' + (reason or 'see questions')

    def reply_observations(self) -> list[Observation]:
        """Client + info observations, and one info line per blocked step."""
        prd = prd_file.load_prd(self.job_dir)
        out = [o for o in self.observations() if o.audience in ('client', 'info')]
        for item in prd['stories']:
            if item['status'] == 'blocked' and item['id'] not in ('company', 'reply'):
                out.append(Observation(item['id'], 'info', PLAIN[item['id']], 'not completed yet'))
        return out

    def _model_round(self, prd, run, item, started, budget) -> dict[str, Any]:
        story_id = item['id']
        model, effort = prd_file.run_profile(item)
        footer = ''
        if self.simulation_mode:
            from ..codex_workflow import SIMULATION_PROMPT_FOOTER
            footer = SIMULATION_PROMPT_FOOTER
        text = prompts.build_prompt(prd, story_id, prd_file.load_progress(self.job_dir),
                                    self._reference_values(story_id), footer=footer)
        for note in (self.job_dir / 'note.json', self.results / 'note.json'):
            note.unlink(missing_ok=True)
        session_start = time.monotonic()
        left = budget - (session_start - started)
        if left <= 0:
            raise TimeoutError('Accounting workflow deadline exceeded')
        answer, session = run_session(
            self.job_dir, self.home, self.command_builder, story_id=story_id, round_no=run['round'],
            model=model, effort=effort, prompt=text, schema=schema_path(),
            started=session_start, budget=min(self.session_limit, left))
        note = self._take_note()
        restored = self.enforce_locks(run)
        report = self.check(story_id, self.job_dir, self.workspace)
        ok = bool(_field(report, 'ok', False))
        accepted = [str(name) for name in _field(report, 'accepted', []) or []]
        failures = [{'file': str(_field(row, 'file', '')), 'check': str(_field(row, 'check', ''))}
                     for row in (_field(report, 'failures', []) or [])]
        newly_locked = self.lock(run, accepted)
        if story_id == 'documents':
            # Only attachment results: company.json's observations are the company story's.
            self._save_document_observations(run)
        elif story_id == 'company':
            self.save_observations('company', self._result_observations('company', ['company.json']))
        prd_file.add_try(prd, story_id)
        cannot = answer['status'] == 'cannot' and bool(answer['reason'])
        if ok:
            # A checked company.json passes even when the session answered cannot: each
            # fact it could not find is a question to the client, and the rest of the
            # job goes on (AGENTS.md: complete all unaffected work).
            prd_file.set_status(prd, story_id, 'passes')
            if story_id == 'company':
                from .company_facts import apply as apply_company_facts
                from .company_facts import client_questions
                written = apply_company_facts(self.client, self.job_dir)
                self.save_observations('company', [*self._result_observations(
                    'company', ['company.json']), *client_questions(self.job_dir), *written])
            elif story_id == 'reply':
                self.save_observations('reply', self._left_out_lines())
        elif story_id == 'reply':
            # No check stops a mail. "cannot" is a failed try; after the last one the mail
            # goes out as written and what still failed is filed for staff.
            if item['tries'] >= item['max_tries']:
                self._send_reply_anyway(prd, failures, answer['reason'] if cannot else '')
            else:
                prd_file.set_status(prd, story_id, 'failed')
        elif story_id == 'documents':
            # One paper never stops the mail. "cannot" is a failed try; after the last one
            # code sets aside each paper still failing and the accepted ones go on.
            if item['tries'] < item['max_tries']:
                prd_file.set_status(prd, story_id, 'failed')
            elif self._set_aside_failing(run, failures):
                self._save_document_observations(run)
                prd_file.set_status(prd, story_id, 'passes')
            else:
                self._block(prd, run, story_id, answer['reason'] if cannot else 'check still failing after the last try')
        elif cannot:
            self._block(prd, run, story_id, answer['reason'])
        elif item['tries'] >= item['max_tries']:
            self._block(prd, run, story_id, 'check still failing after the last try')
        else:
            prd_file.set_status(prd, story_id, 'failed')
        prd_file.save_prd(self.job_dir, prd)
        prd_file.save_run(self.job_dir, run)
        entry = {'round': run['round'], 'story': story_id, 'model': model.split('-')[-1],
                 'status': item['status'], 'accepted': accepted, 'failed': failures,
                 'learned': note.get('learned', []), 'next': note.get('next', ''),
                 'answer': answer, **({'locked': newly_locked} if newly_locked else {}),
                 **({'restored': restored} if restored else {})}
        if session.get('usage'):
            entry['usage'] = session['usage']
        return entry

    # ---------- one paper never stops the mail ----------
    def _save_document_observations(self, run: dict[str, Any]) -> None:
        # Only paper results: company.json's observations are the company story's.
        rows = self._result_observations(
            'documents', sorted(name for name in run['locked'] if name not in ('company.json', 'reply.json')))
        for row in papers.failed(self.job_dir):
            what = f'{row.get("member")} inside {row.get("parent")}' if row.get('member') else str(row.get('parent'))
            rows.append(Observation('documents', 'review', what,
                                    f'This file could not be unpacked ({row.get("reason")}); nothing of it was booked.',
                                    str(row.get('parent') or '')))
        self.save_observations('documents', rows)

    def _set_aside_failing(self, run: dict[str, Any], failures: list[dict[str, str]]) -> bool:
        """After the last try: each paper whose result still fails its check is set aside by
        code, with the failing check lines as a review line. A session's stray working
        files are moved out of results/. False when there is no paper to set aside."""
        known = set(self.attachments())
        by_file: dict[str, list[str]] = {}
        for row in failures:
            by_file.setdefault(row['file'], []).append(row['check'])
        done = False
        for name, checks in by_file.items():
            path = self.results / (name if name.endswith('.json') and name not in known else f'{name}.json')
            if name not in known:   # a stray working file
                if path.is_file() and not path.is_symlink():
                    (self.job_dir / 'work').mkdir(exist_ok=True)
                    shutil.move(str(path), str(self.job_dir / 'work' / path.name))
                continue
            if path.name in run['locked']:
                continue
            if path.is_file() and not path.is_symlink():
                (self.job_dir / 'work').mkdir(exist_ok=True)
                shutil.move(str(path), str(self.job_dir / 'work' / f'rejected-{path.name}'))
            text = ('This paper was set aside and nothing of it was booked: its result still failed the check '
                    'after the last try. ' + ' · '.join(' '.join(check.split()) for check in checks))[:900]
            result = {'attachment': name, 'kind': 'other',
                      'cannot': {'reason': 'the result did not pass its check after the last try',
                                 'looked': [name], 'set_aside_by': 'code'},
                      'observations': [{'audience': 'review', 'item': name, 'text': text,
                                        'source': {'file': name, 'page': 1}}]}
            path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
            self.lock(run, [name])
            done = True
        return done or bool(run['locked'])

    # ---------- the reply is always sent ----------
    def _send_reply_anyway(self, prd, failures: list[dict[str, str]], reason: str = '') -> None:
        """The last reply goes out although its check still fails; each failure is a line for staff.
        Only with no readable reply at all does code write one: fixed sentences and the questions as recorded."""
        flagged = [Observation('reply', 'review', 'client reply',
                               f'The reply was sent although its check still failed: {row["check"]}'[:600],
                               'results/reply.json') for row in failures[:12]]
        if reason:
            flagged.append(Observation('reply', 'review', 'client reply',
                                       f'The reply session answered that it could not finish: {reason}'[:600],
                                       'results/reply.json'))
        if not self._reply_is_sendable():
            self._write_fallback_reply()
            flagged.insert(0, Observation('reply', 'review', 'client reply',
                                          'No readable reply was written; the client received the standard '
                                          'sentences and the open questions as recorded. Please follow up.',
                                          'results/reply.json'))
        self.save_observations('reply', [*flagged, *self._left_out_lines()])
        prd_file.set_status(prd, 'reply', 'passes')

    def _left_out_lines(self) -> list[Observation]:
        """A question the reply kept out of the mail is not lost: it becomes a line for staff."""
        try:
            data = json.loads((self.results / 'reply.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        left = data.get('left_out') if isinstance(data, dict) else None
        numbers = {n for n in left if isinstance(n, int)} if isinstance(left, list) else set()
        return [Observation('reply', 'review', 'question not sent to the client',
                            f'Kept out of the client mail (another period than the one the client sent): '
                            f'{brief.line(question)}'[:600], 'results/reply.json')
                for question in brief.load(self.job_dir) or [] if question['n'] in numbers]

    def _reply_is_sendable(self) -> bool:
        try:
            data = json.loads((self.results / 'reply.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return False
        return (isinstance(data, dict) and isinstance(data.get('subject'), str) and data['subject'].strip() != ''
                and isinstance(data.get('body'), str) and data['body'].strip() != '')

    def _write_fallback_reply(self) -> None:
        questions = brief.build(self.reply_observations())
        language = str((self.job.get('tenant') or {}).get('reply_language') or '').lower()
        opening, asking, closing = FALLBACK_REPLY.get(language, FALLBACK_REPLY['en'])
        subject = str((self.job.get('message') or {}).get('subject') or '').strip()
        body = opening + ('\n\n' + asking + '\n\n' + '\n'.join(brief.line(q) for q in questions) if questions else '')
        reply = {'language': language if language in FALLBACK_REPLY else 'en',
                 'subject': subject if subject.lower().startswith('re:') else f'Re: {subject}'.strip(),
                 'body': body + '\n\n' + closing,
                 'requests': [[q['n']] for q in questions], 'left_out': []}
        self.results.mkdir(parents=True, exist_ok=True)
        path = self.results / 'reply.json'
        path.write_text(json.dumps(reply, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    def _take_note(self) -> dict[str, Any]:
        """Copy the session's note.json (learned, next) and remove it for the next session."""
        for path in (self.results / 'note.json', self.job_dir / 'note.json'):
            if not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                data = {}
            path.unlink()
            if isinstance(data, dict):
                learned = data.get('learned', [])
                learned = [learned] if isinstance(learned, str) else learned
                return {'learned': [str(x)[:500] for x in learned if isinstance(x, (str, int, float))][:20]
                        if isinstance(learned, list) else [],
                        'next': str(data.get('next') or '')[:1000]}
        return {}


# ---------- result mapping (contracts.AgentResult) ----------
def _reply(job_dir: Path) -> dict[str, Any]:
    from ..contracts import Reply
    data = json.loads((job_dir / 'results' / 'reply.json').read_text(encoding='utf-8'))
    reply = {'language': data.get('language'), 'subject': data.get('subject'), 'body': data.get('body')}
    if reply['language'] not in ('en', 'fr', 'de', 'lb'):
        reply['language'] = None
    return Reply.model_validate(reply).model_dump()


RECONCILED = ('reconciled_rules', 'reconciled_jev', 'partially_reconciled_jev')


def story_records(details: dict[str, Any]) -> list[dict[str, str]]:
    """The Odoo records the code stories wrote, from their own details."""
    post = details.get('post') or {}
    rows = [{'model': 'account.account', 'reference': f'{a.get("code")} (PCN {a.get("leaf")})',
             'action': 'created'} for a in post.get('accounts_created') or [] if isinstance(a, dict)]
    for invoice in post.get('invoices') or []:
        if isinstance(invoice, dict) and invoice.get('move_id'):
            rows.append({'model': 'account.move',
                         'reference': f'{invoice["move_id"]} · {invoice.get("number") or ""}'.strip(' ·'),
                         'action': ('created and confirmed' if invoice.get('created') else 'confirmed')
                                   if invoice.get('state') == 'posted'
                                   else ('created draft' if invoice.get('created') else 'kept draft')
                                   if invoice.get('state') in ('total_mismatch', 'confirm_refused')
                                   else str(invoice.get('state'))})
    for statement in post.get('statements') or []:
        for page in (statement.get('pages') or []) if isinstance(statement, dict) else []:
            if isinstance(page, dict) and page.get('statement_id'):
                rows.append({'model': 'account.bank.statement',
                             'reference': f'{page["statement_id"]} · {statement.get("attachment")} p.{page.get("page")}',
                             'action': 'imported'})
    for line in (details.get('reconcile') or {}).get('lines') or []:
        if isinstance(line, dict) and line.get('status') in RECONCILED:
            rows.append({'model': 'account.bank.statement.line', 'reference': f'{line.get("id")} · {line.get("item")}',
                         'action': line['status'].replace('_', ' ')})
    return rows


def _payroll_cases(payroll: dict[str, Any]) -> list[dict[str, Any]]:
    """The payroll story's detail: {'months': [{'month', 'cases': [{'case_id', 'client_issue_ids', ...}]}]}."""
    return [case for month in payroll.get('months') or [] for case in month.get('cases') or []
            if isinstance(case.get('case_id'), int) and case['case_id'] > 0]


def payroll_case_ids(payroll: dict[str, Any]) -> list[int]:
    return sorted({case['case_id'] for case in _payroll_cases(payroll)})


def payroll_client_issues(payroll: dict[str, Any]) -> list[dict[str, int]]:
    return [{'case_id': case['case_id'], 'issue_id': issue_id} for case in _payroll_cases(payroll)
            for issue_id in case.get('client_issue_ids') or []]


def build_result(job_dir: Path, prd: dict[str, Any], run: dict[str, Any],
                 observations: list[Observation]) -> dict[str, Any]:
    """Map the finished pipeline to the existing AgentResult so delivery is unchanged."""
    job_dir = Path(job_dir)
    if prd_file.story(prd, 'reply')['status'] != 'passes':
        raise RuntimeError('The reply story did not pass; no client reply to deliver')
    details_path = job_dir / 'story-details.json'
    details = json.loads(details_path.read_text()) if details_path.exists() else {}
    client = [o for o in observations if o.audience == 'client']
    review = [o for o in observations if o.audience == 'review']
    blocked = {item['id']: run['blocked'].get(item['id'], '') for item in prd['stories']
               if item['status'] == 'blocked'}
    risks = [f'needs_client_input: {o.item}: {o.text}' for o in client]
    risks += [f'needs_review: {o.item}: {o.text}' for o in review]
    risks += [f'needs_review: {story_id} story blocked: {reason}' for story_id, reason in blocked.items()]
    if 'company' in blocked:
        risks.insert(0, f'needs_client_input: company facts: {blocked["company"]}')
    payroll = details.get('payroll') or {}
    close = details.get('close') or {}
    odoo_records = [row for story_id in ('post', 'payroll', 'reconcile', 'close')
                    for row in (details.get(story_id) or {}).get('odoo_records', [])
                    if isinstance(row, dict) and {'model', 'reference', 'action'} <= set(row)]
    odoo_records += story_records(details)
    status = 'needs_client_input' if client or 'company' in blocked else 'bookkeeping_in_progress'
    result = {
        'schema_version': 2, 'status': status,
        'filing_preparations': list(close.get('filing_preparations') or []),
        'reply': _reply(job_dir),
        'summary': {
            'actions': [f'{o.item}: {o.text}'[:500] for o in observations if o.audience == 'info'],
            'missing_information': [f'{o.item}: {o.text}'[:500] for o in client]
                                   + ([blocked['company']] if 'company' in blocked else []),
            'odoo_records': [{'model': str(r['model']), 'reference': str(r['reference']),
                              'action': str(r['action'])} for r in odoo_records],
            'risks': risks,
            'payroll_case_ids': payroll_case_ids(payroll),
            'payroll_client_document_issues': payroll_client_issues(payroll),
            'payroll_review_packages': list(payroll.get('payroll_review_packages') or []),
            'odoo_context': {},
        },
    }
    from ..contracts import AgentResult
    AgentResult.model_validate(result)
    return result


def run_pipeline(job_dir: Path, workspace: Path, job: dict[str, Any], client, command_builder,
                 *, simulation_mode: bool = False, check: Callable | None = None,
                 handlers: dict[str, Callable] | None = None, use_private_home: bool = True) -> dict[str, Any]:
    """Run the staged pipeline for one job; returns an AgentResult-shaped dict.

    command_builder(final_path, *, model, effort, workspace, output_schema) -> argv
    for one fresh `codex exec` session. check / handlers are injectable for tests.
    """
    return Pipeline(job_dir, workspace, job, client, command_builder, simulation_mode=simulation_mode,
                    check=check, handlers=handlers, use_private_home=use_private_home).run()
