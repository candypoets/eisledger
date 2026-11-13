"""The reply story alone, judged by code (map page "Reply story", proposal part 4).

    sudo .venv/bin/python acceptance/prd_reply_bench.py run [--repeat 3] [--only pack-payroll:2,...]
    sudo .venv/bin/python acceptance/prd_reply_bench.py judge          # judge the stored runs again

Fixtures: the job folders frozen just before the reply story by the reference run of
prd_bench.py (the one-mail company, mails 1 to 5 of the payroll company), plus "mail 2 as
it should arrive": the same folder with the questions the fixed stories raise. Nothing
upstream runs and no Odoo is needed. Each fixture is played `--repeat` times with real
model sessions; the reply of the reference run is the "before".

The judge has no opinion on wording. Per reply:
  grouping          "requests" and "left_out" equal one of the groupings written by hand in
                    acceptance/prd_bench_expected/<case>/<mail>.json (order is not judged)
  nothing lost      every numbered question is behind exactly one request or in left_out
  nothing invented  no request without a question, no unknown number, and the mail numbers
                    as many requests as "requests" lists (one request need not be numbered)
  words             counted and shown, not judged
  plain             no label, code, tool, step or staff word
  no repeat         no sentence twice
and per fixture: stable, the same grouping on every run.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import prd_bench as B  # noqa: E402
from eisledger.pipeline import brief  # noqa: E402
from eisledger.pipeline.check import INTERNAL_NAMES, REPLY_TOOLS  # noqa: E402

EXPECTED = Path(__file__).resolve().parent / 'prd_bench_expected'
OUT = B.ROOT / 'benches' / 'reply-judged'
FIXTURES = [('synthetic:live', 1, ''), ('pack:payroll', 1, ''), ('pack:payroll', 2, ''), ('pack:payroll', 3, ''),
            ('pack:payroll', 4, ''), ('pack:payroll', 5, ''), ('pack:payroll', 2, 'as-it-should-arrive')]
# Words that belong to our side of the work, never to a client mail.
STAFF_WORDS = re.compile(r'\b(drafts?|reconcil\w*|unmatched|matching|mapped|unmapped|open period|period is (?:still )?open|'
                         r'payables?|internal review|our review|posted|posting)\b', re.IGNORECASE)
NUMBERED = re.compile(r'^\s*(\d+)[.)]\s', re.MULTILINE)
JUDGED = ('grouping', 'nothing lost', 'nothing invented', 'plain', 'no repeat', 'stable')


def name(case: str, mail: int, variant: str) -> str:
    return f'{B.slug(case)}-{mail:02}' + (f'-{variant}' if variant else '')


def as_it_should_arrive(job_dir: Path) -> None:
    """Mail 2's folder with the client questions the fixed stories raise (Documents: none; Payroll: the
    two notices once; Company: managers and size, still unanswered) instead of the 18 of run 3."""
    path = job_dir / 'observations.json'
    rows = [row for row in json.loads(path.read_text()) if row.get('audience') != 'client']
    rows += [
        {'story': 'company', 'audience': 'client', 'item': 'managers', 'text': 'Please send the names of the managers.',
         'source': 'results/company.json cannot', 'about': 'company', 'fact': 'other'},
        {'story': 'company', 'audience': 'client', 'item': 'company size',
         'text': 'Please send the company size: micro, small, medium or large.',
         'source': 'results/company.json cannot', 'about': 'company', 'fact': 'other'},
        {'story': 'payroll', 'audience': 'client', 'item': 'payroll setup',
         'text': 'To compute your payslips we need two notices your company received: the notice of the Accident '
                 'Insurance Association (AAA) stating your bonus-malus factor, and the notice of the Mutualité des '
                 'employeurs stating your class. Please send both.',
         'source': 'Odoo res.company', 'about': 'company', 'fact': 'document'}]
    rows = [row for row in rows if not (row.get('story') == 'payroll' and row.get('audience') == 'review')]
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    # The documents results in the folder still carry the old questions; the brief is built from observations.json.


def play(case_name: str, mail: int, variant: str, run_no: int) -> dict[str, Any]:
    case = B.Case(case_name)
    record = case.state['mails'][str(mail)]
    seed = case.frozen(mail, 'close')
    folder = OUT / name(case_name, mail, variant) / f'run-{run_no}'
    job_dir = folder / record['job_id']
    B.copy_tree(seed, job_dir)
    workspace = folder / 'workspace'
    B.copy_tree(case.workspaces().host_workspace(case.state['tenant_id']), workspace)
    if variant == 'as-it-should-arrive':
        as_it_should_arrive(job_dir)
    # The folder was frozen with the reply story's old acceptance text; a job of today starts with this one.
    from eisledger.pipeline import prd as prd_file
    prd = B.load(job_dir / 'prd.json')
    template = next(story for story in prd_file.TEMPLATE if story['id'] == 'reply')
    for story in prd['stories']:
        if story['id'] == 'reply':
            story.update(goal=template['goal'], acceptance=template['acceptance'])
    stat = (job_dir / 'prd.json').stat()
    B.save(job_dir / 'prd.json', prd)
    import os
    os.chown(job_dir / 'prd.json', stat.st_uid, stat.st_gid)
    os.chmod(job_dir / 'prd.json', stat.st_mode & 0o777)
    case._network(case.network, internal=True)
    case._network(case.egress, internal=False)
    line = case.run_story(job_dir, workspace, 'reply', odoo=False)
    B.save(folder / 'run.json', line)
    B.log('reply bench', name(case_name, mail, variant), f'run {run_no}', line['status'], f'{line["seconds"]}s')
    return line


def _groups(reply: dict[str, Any]) -> tuple[frozenset, frozenset]:
    requests = reply.get('requests') if isinstance(reply.get('requests'), list) else []
    left = reply.get('left_out') if isinstance(reply.get('left_out'), list) else []
    return (frozenset(frozenset(group) for group in requests if isinstance(group, list)), frozenset(left))


def judge_reply(reply: dict[str, Any] | None, questions: list[dict[str, Any]], expected: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(reply, dict) or not isinstance(reply.get('body'), str):
        return {'sent': False}
    body = reply['body']
    text = f'{reply.get("subject", "")}\n{body}'
    known = {q['n'] for q in questions}
    requests = [group for group in reply.get('requests') or [] if isinstance(group, list)] \
        if isinstance(reply.get('requests'), list) else None
    out: dict[str, Any] = {'sent': True, 'words': len(body.split()),
                           'requests': requests, 'left_out': reply.get('left_out')}
    if requests is None:   # a reply of the old format: only the wording measures apply
        out.update({'grouping': None, 'nothing lost': None, 'nothing invented': None})
    else:
        given = [n for group in requests for n in group] + list(reply.get('left_out') or [])
        out['nothing lost'] = sorted(given) == sorted(known)
        numbered = len(NUMBERED.findall(body))
        out['nothing invented'] = (all(group for group in requests) and set(given) <= known
                                   and (numbered == len(requests) or (len(requests) <= 1 and numbered == 0)))
        out['numbered in the mail'] = numbered
        if expected is None:
            out['grouping'] = None
        else:
            accepted = [(frozenset(frozenset(g) for g in option['requests']), frozenset(option['left_out']))
                        for option in expected['accepted']]
            out['grouping'] = _groups(reply) in accepted
    labels = {str(q.get('item') or '') for q in questions if brief.LABEL_ITEM.fullmatch(str(q.get('item') or ''))}
    found = sorted({m.group(0).lower() for rx in (INTERNAL_NAMES, REPLY_TOOLS, STAFF_WORDS) for m in rx.finditer(text)}
                   | {label for label in labels if label in text})
    out['plain'] = not found
    out['not plain'] = found
    sentences = [' '.join(s.casefold().split()) for s in re.split(r'(?<=[.!?])\s+|\n+', body)]
    long = [s for s in sentences if len(s.split()) > 6]
    out['no repeat'] = len(long) == len(set(long))
    return out


def judge_fixture(case_name: str, mail: int, variant: str) -> dict[str, Any]:
    case = B.Case(case_name)
    record = case.state['mails'][str(mail)]
    label = name(case_name, mail, variant)
    expected_path = EXPECTED / B.slug(case_name) / (f'{mail:02}' + (f'-{variant}' if variant else '') + '.json')
    expected = json.loads(expected_path.read_text()) if expected_path.is_file() else None
    before_dir = case.frozen(mail, 'reply')
    before_questions = brief.build(B.load(before_dir / 'observations.json', []))
    before = judge_reply(B.load(before_dir / 'results' / 'reply.json'), before_questions, None)
    runs = []
    for folder in sorted((OUT / label).glob('run-*')):
        job_dir = folder / record['job_id']
        questions = brief.load(job_dir) or []
        reply = B.load(job_dir / 'results' / 'reply.json')
        result = judge_reply(reply, questions, expected)
        line = B.load(folder / 'run.json', {})
        prd = B.load(job_dir / 'prd.json') or {'stories': []}
        story = next((s for s in prd['stories'] if s['id'] == 'reply'), {})
        flagged = [row['text'] for row in B.load(job_dir / 'observations.json', []) if row.get('story') == 'reply']
        result.update(run=folder.name, status=story.get('status'), tries=story.get('tries'), seconds=line.get('seconds'),
                      flagged=flagged, questions=len(questions), subject=(reply or {}).get('subject'),
                      body=(reply or {}).get('body'))
        runs.append(result)
    groupings = {(_groups({'requests': r.get('requests'), 'left_out': r.get('left_out')})) for r in runs if r.get('sent')}
    stable = len(groupings) == 1 and all(r.get('sent') for r in runs) if runs else None
    for r in runs:
        r['stable'] = stable
    green = bool(runs) and all(r.get('sent') and all(r.get(m) is True for m in JUDGED) for r in runs)
    return {'fixture': label, 'expected': expected, 'before': before, 'runs': runs, 'stable': stable, 'green': green}


def report() -> list[dict[str, Any]]:
    rows = [judge_fixture(*fixture) for fixture in FIXTURES if (OUT / name(*fixture)).is_dir()]
    B.save(OUT / 'report.json', rows)
    mark = {True: 'ok', False: 'NO', None: '-'}
    for row in rows:
        b = row['before']
        print(f'\n{row["fixture"]}   before: ' + (f'{b["words"]} words, plain {mark[b["plain"]]}, no repeat {mark[b["no repeat"]]}'
                                                  if b.get('sent') else 'no mail') + f'   → {"GREEN" if row["green"] else "not green"}')
        for r in row['runs']:
            if not r.get('sent'):
                print(f'  {r["run"]}: NO MAIL · status {r.get("status")}')
                continue
            print(f'  {r["run"]}: {r["status"]} try {r["tries"]} · {r["words"]} words · {r["questions"]} questions → '
                  f'requests {r["requests"]} left_out {r["left_out"]} · '
                  + ' · '.join(f'{m} {mark[r.get(m)]}' for m in JUDGED)
                  + (f' · not plain: {r["not plain"]}' if r['not plain'] else '')
                  + (f' · flagged: {len(r["flagged"])}' if r['flagged'] else ''))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    command = sub.add_parser('run')
    command.add_argument('--repeat', type=int, default=3)
    command.add_argument('--only', default='')
    sub.add_parser('judge')
    args = parser.parse_args()
    if args.command == 'run':
        only = {item for item in args.only.split(',') if item}
        for case_name, mail, variant in FIXTURES:
            if only and name(case_name, mail, variant) not in only:
                continue
            for run_no in range(1, args.repeat + 1):
                play(case_name, mail, variant, run_no)
    report()


if __name__ == '__main__':
    main()
