"""The reply's brief: the client questions of a job as one numbered list (brief.json).

Code prepares it before the reply session: questions about the same subject and fact
become one, exact repeats become one, each keeps the files it came from. The session
answers by number (reply.json "requests" and "left_out"), so the check can see that no
question vanished without reading prose. Nothing here judges or rewrites a question.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

NAME = 'brief.json'
# A title a model story made up as a label (missing_contract_details): kept in the file,
# not shown to the session.
LABEL_ITEM = re.compile(r'[a-z0-9]+(?:_[a-z0-9]+)+')
_PAGE = re.compile(r'\s+p\.?\s*\d+$')
_FILE = re.compile(r'[^\s/]+\.[A-Za-z0-9]{2,5}')


def _norm(value: Any) -> str:
    return ' '.join(str(value or '').casefold().split())


def _row(obs: Any) -> dict[str, str]:
    get = obs.get if isinstance(obs, dict) else lambda key, default='': getattr(obs, key, default)
    return {key: str(get(key, '') or '') for key in ('story', 'audience', 'item', 'text', 'source', 'about', 'fact')}


def build(observations: list[Any]) -> list[dict[str, Any]]:
    """Numbered questions, in the order the job raised them."""
    questions: list[dict[str, Any]] = []
    index: dict[tuple[str, ...], dict[str, Any]] = {}
    for obs in observations:
        row = _row(obs)
        if row['audience'] != 'client' or not row['text'].strip():
            continue
        # "other" names no fact: two such questions about one subject are not the same question.
        if row['about'].strip() and row['fact'] and row['fact'] != 'other':
            key: tuple[str, ...] = ('subject', _norm(row['about']), row['fact'])
        else:
            key = ('text', _norm(row['item']), _norm(row['text']))
        # Only the client's own files are listed: "payroll-01.pdf p.1", never an Odoo record or a result file.
        source = _PAGE.sub('', row['source']).strip()
        if not (_PAGE.search(row['source']) or _FILE.fullmatch(source)) or source.startswith('Odoo '):
            source = ''
        question = index.get(key)
        if question is None:
            question = {'n': len(questions) + 1, 'story': row['story'], 'item': row['item'], 'text': row['text'],
                        'about': row['about'], 'fact': row['fact'], 'files': []}
            index[key] = question
            questions.append(question)
        if source and source not in question['files']:
            question['files'].append(source)
    return questions


def line(question: dict[str, Any]) -> str:
    """One question as the session reads it: its number, the item when it is not a label, the text."""
    item, text = str(question.get('item') or '').strip(), str(question.get('text') or '').strip()
    shown = text if not item or LABEL_ITEM.fullmatch(item) or _norm(item) in _norm(text) else f'{item}: {text}'
    files = ', '.join(question.get('files') or [])
    return f'{question["n"]}. {shown}' + (f' ({files})' if files else '')


def lines(questions: list[dict[str, Any]]) -> str:
    return '\n'.join(line(question) for question in questions) or '(none)'


def save(job_dir: Path, questions: list[dict[str, Any]]) -> Path:
    path = Path(job_dir) / NAME
    path.write_text(json.dumps(questions, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    path.chmod(0o644)   # the session's `check reply` reads it
    return path


def load(job_dir: Path) -> list[dict[str, Any]] | None:
    try:
        data = json.loads((Path(job_dir) / NAME).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return [q for q in data if isinstance(q, dict) and isinstance(q.get('n'), int)] if isinstance(data, list) else None
