"""Shared types for pipeline stories. Every story handler returns a StoryOutcome."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Status = Literal['open', 'passes', 'failed', 'blocked']
# client: the reply asks the client · info: the reply reports what was done ·
# review: kept for a person (needs_review), never sent as a question.
Audience = Literal['client', 'info', 'review']

STORY_IDS = ('company', 'documents', 'post', 'payroll', 'reconcile', 'close', 'reply')
RESULT_KINDS = ('invoice', 'bank_statement', 'payroll', 'other')


def source_text(source: Any) -> str:
    """An observation's source as plain text: {"file", "page"} -> "file p.N"."""
    if isinstance(source, dict):
        file, page = source.get('file'), source.get('page')
        if file and page:
            return f'{file} p.{page}'
        import json
        return json.dumps(source, ensure_ascii=False, sort_keys=True)
    return str(source or '')


@dataclass(frozen=True)
class Observation:
    story: str
    audience: Audience
    item: str          # the exact item: an attachment, a person, a bank line, a period
    text: str          # plain words; never a figure Odoo did not produce
    source: str = ''   # file + page, Odoo record, or code location
    about: str = ''    # a client question's subject: a person (name or printed reference) or a file
    fact: str = ''     # what is asked about it, one of results.CLIENT_FACTS

    def as_json(self) -> dict[str, str]:
        row = {'story': self.story, 'audience': self.audience, 'item': self.item,
               'text': self.text, 'source': self.source}
        if self.about or self.fact:
            row.update(about=self.about, fact=self.fact)
        return row


@dataclass
class StoryOutcome:
    """passes: every acceptance item holds · failed: a check failed (retry) ·
    blocked: cannot, with a reason (no retry; the reply asks)."""
    status: Literal['passes', 'failed', 'blocked']
    observations: list[Observation] = field(default_factory=list)
    reason: str = ''
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class StoryContext:
    """What a code story may read. results_dir holds accepted results/<attachment>.json."""
    job_dir: Path          # jobs/<job_id>/ (prd.json, progress.json, run.json)
    workspace: Path        # the job workspace (attachments live under it)
    job: dict[str, Any]    # job.json
    client: Any = None     # OdooClient (execute_kw) or None in mock mode
    company: dict[str, Any] = field(default_factory=dict)   # results/company.json

    @property
    def results_dir(self) -> Path:
        return self.job_dir / 'results'

    def results(self, kind: str | None = None) -> dict[str, dict[str, Any]]:
        """The accepted results only. With a run.json, that is exactly the results the runner
        locked after their check; a paper set aside ("cannot") is never returned, and any
        other file a session left in results/ is ignored whatever it holds."""
        import json
        out = {}
        try:
            locked = set((json.loads((self.job_dir / 'run.json').read_text()).get('locked') or {}))
        except (OSError, ValueError, AttributeError):
            locked = set()
        if self.results_dir.is_dir():
            for path in sorted(self.results_dir.glob('*.json')):
                if path.name == 'company.json' or path.parent.name == 'match-input':
                    continue
                if locked and path.name not in locked:
                    continue
                try:
                    data = json.loads(path.read_text())
                except (OSError, ValueError):
                    continue
                if not isinstance(data, dict) or ('attachment' in data and isinstance(data.get('cannot'), dict)):
                    continue
                if kind is None or data.get('kind') == kind:
                    out[path.name[:-len('.json')]] = data
        return out
