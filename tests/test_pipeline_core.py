"""Staged pipeline core: prd.json, the loop, sessions, prompts, lists, result mapping.

A fake command builder runs a small Python script instead of codex: it plays one
scripted session per call (writes files, a final answer, CLI events). check and
the code-story handlers are stubbed; no Odoo, no Codex.
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger.contracts import AgentResult
from eisledger.pipeline import prd as prd_file
from eisledger.pipeline import prompt as prompts
from eisledger.pipeline.lists import LIST_NAMES, leaf_of_account, write_lists
from eisledger.pipeline.runner import run_pipeline
from eisledger.pipeline.story import Observation, StoryOutcome

FAKE_CODEX = r'''
import json, os, sys, uuid
from pathlib import Path
final, scenario = Path(sys.argv[1]), Path(sys.argv[2])
story = os.environ['EISLEDGER_PIPELINE_STORY']
job = Path(os.environ['EISLEDGER_JOB_DIR'])
counter = scenario.with_suffix('.calls')
calls = json.loads(counter.read_text()) if counter.exists() else []
index = sum(1 for c in calls if c['story'] == story)
prompt = sys.stdin.read()
calls.append({'story': story, 'argv': sys.argv[3:], 'prompt': prompt,
              'path': os.environ['PATH'].split(os.pathsep)[0],
              'odoo_secret': 'EISLEDGER_ODOO_SECRET' in os.environ})
counter.write_text(json.dumps(calls))
plays = json.loads(scenario.read_text())[story]
play = plays[min(index, len(plays) - 1)]
print(json.dumps({'type': 'thread.started', 'thread_id': str(uuid.uuid4())}))
for rel, content in play.get('files', {}).items():
    path = job / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.chmod(0o644)
    path.write_text(content if isinstance(content, str) else json.dumps(content))
if play.get('turn_failed'):
    print(json.dumps({'type': 'turn.failed', 'error': {'message': 'boom'}}))
if 'final' in play:
    final.write_text(json.dumps(play['final']))
sys.exit(play.get('exit', 0))
'''

DONE = {'status': 'done', 'reason': ''}
COMPANY = {'facts': {'name': {'value': 'Acme Sarl', 'evidence': 'statec 1'}}, 'conflicts': [],
           'observations': []}
REPLY = {'language': 'en', 'subject': 'Re: March', 'body': 'Hello, we recorded March.'}


def invoice(name, observations=()):
    return {'attachment': name, 'kind': 'invoice', 'work': {}, 'observations': list(observations)}


class World:
    def __init__(self, tmp_path, scenario, attachments=('weber.pdf', 'bank.pdf')):
        self.tmp = tmp_path
        self.workspace = tmp_path / 'workspace'
        (self.workspace / 'inbox').mkdir(parents=True)
        self.job_dir = tmp_path / 'job'
        self.job_dir.mkdir()
        files = []
        for name in attachments:
            (self.workspace / 'inbox' / name).write_bytes(b'%PDF-1.4 ' + name.encode())
            files.append({'filename': name, 'stored_path': f'inbox/{name}'})
        self.job = {'id': 'job_1', 'tenant': {'id': 't1', 'legal_name': 'Acme', 'reply_language': 'en'},
                    'preparation_context': {'current_date': '2026-04-02'},
                    'message': {'external_message_id': '<m1@x>', 'subject': 'March',
                                'body': 'Here is March. {taxes} stays literal.', 'attachments': files}}
        (self.job_dir / 'job.json').write_text(json.dumps(self.job))
        self.scenario = tmp_path / 'scenario.json'
        self.scenario.write_text(json.dumps(scenario))
        self.script = tmp_path / 'fake_codex.py'
        self.script.write_text(FAKE_CODEX)
        self.checks = []
        self.handled = []

    def command(self, final, *, model, effort, workspace, output_schema):
        assert workspace == self.job_dir and Path(output_schema).is_file()
        return [sys.executable, str(self.script), str(final), str(self.scenario), model, effort]

    def calls(self):
        path = self.scenario.with_suffix('.calls')
        return json.loads(path.read_text()) if path.exists() else []

    def check(self, story_id, job_dir, workspace=None):
        assert workspace == self.workspace
        """Stub check: a result passes when it holds "good": true (company/reply: exists)."""
        self.checks.append(story_id)
        results = job_dir / 'results'
        if story_id == 'company':
            ok = (results / 'company.json').is_file()
            return SimpleNamespace(ok=ok, accepted=['company.json'] if ok else [],
                                   failures=[] if ok else [{'file': 'company.json', 'check': 'missing'}])
        if story_id == 'reply':
            ok = (results / 'reply.json').is_file()
            return SimpleNamespace(ok=ok, accepted=['reply.json'] if ok else [],
                                   failures=[] if ok else [{'file': 'reply.json', 'check': 'missing'}])
        accepted, failures = [], []
        for name in sorted(p.name for p in (job_dir / 'attachments').iterdir()):
            path = results / f'{name}.json'
            data = json.loads(path.read_text()) if path.is_file() else {}
            if data.get('good'):
                accepted.append(name)
            else:
                failures.append({'file': name, 'check': 'page 2: opening + lines != closing'})
        return SimpleNamespace(ok=not failures, accepted=accepted, failures=failures)

    def handler(self, story_id, outcome=None):
        def run(ctx):
            self.handled.append(story_id)
            assert ctx.job_dir == self.job_dir and ctx.company.get('facts')
            return outcome or StoryOutcome('passes', [Observation(story_id, 'info', story_id, 'done')])
        return run

    def run(self, handlers=None, **kwargs):
        handlers = handlers or {}
        all_handlers = {s: handlers.get(s) or self.handler(s) for s in ('post', 'payroll', 'reconcile', 'close')}
        return run_pipeline(self.job_dir, self.workspace, self.job, None, self.command,
                            check=self.check, handlers=all_handlers, use_private_home=False, **kwargs)

    def prd(self):
        return {s['id']: s for s in prd_file.load_prd(self.job_dir)['stories']}

    def progress(self):
        return prd_file.load_progress(self.job_dir)

    def observations(self):
        path = self.job_dir / 'observations.json'
        return [SimpleNamespace(**row) for row in json.loads(path.read_text())] if path.exists() else []


def good(name, **extra):
    return {**invoice(name), 'good': True, **extra}


@pytest.fixture(autouse=True)
def _timeout(monkeypatch):
    monkeypatch.setenv('EISLEDGER_AGENT_TIMEOUT_SECONDS', '120')


# ---------- prd.json ----------
def test_template_is_the_card_and_only_status_and_tries_change(tmp_path):
    job = {'id': 'j-8f3a', 'message': {'external_message_id': '<message-id>'}}
    prd = prd_file.write_prd(tmp_path, job)
    assert prd['job'] == 'j-8f3a' and prd['mail'] == '<message-id>'
    stories = {s['id']: s for s in prd['stories']}
    assert list(stories) == ['company', 'documents', 'post', 'payroll', 'reconcile', 'close', 'reply']
    assert {k: (s['runs'], s['needs'], s['max_tries']) for k, s in stories.items()} == {
        'company': ('luna · high', [], 2), 'documents': ('sol · medium', ['company'], 3),
        'post': ('code', ['documents'], 1), 'payroll': ('code', ['documents'], 1),
        'reconcile': ('code + jev', ['post'], 1), 'close': ('odoo', ['reconcile'], 1),
        'reply': ('sol · medium', ['*'], 3)}
    assert stories['close']['after'] == ['payroll'] and all('after' not in s for k, s in stories.items() if k != 'close')
    assert all(s['tries'] == 0 and s['status'] == 'open' for s in stories.values())
    assert len(stories['documents']['acceptance']) == 9
    assert prd_file.run_profile(stories['company']) == ('gpt-5.6-luna', 'high')
    assert prd_file.run_profile(stories['reply']) == ('gpt-6.1-sol', 'medium')
    assert prd_file.run_profile(stories['post']) is None
    # Written once: a second write keeps the existing file (resume).
    prd_file.set_status(prd, 'company', 'passes')
    prd_file.add_try(prd, 'company')
    prd_file.save_prd(tmp_path, prd)
    assert prd_file.write_prd(tmp_path, job)['stories'][0]['status'] == 'passes'
    prd['stories'][0]['goal'] = 'changed'
    with pytest.raises(ValueError):
        prd_file.save_prd(tmp_path, prd)


def test_pick_next_follows_needs_and_tries(tmp_path):
    prd = prd_file.build_prd({'id': 'j', 'message': {}})
    assert prd_file.pick_next(prd)['id'] == 'company'
    prd_file.set_status(prd, 'company', 'passes')
    assert prd_file.pick_next(prd)['id'] == 'documents'
    prd_file.set_status(prd, 'documents', 'failed')
    prd_file.story(prd, 'documents')['tries'] = 3
    assert prd_file.pick_next(prd) is None   # no tries left; nothing else is ready
    assert prd_file.propagate_blocks(prd) == {
        'documents': 'no tries left (3 of 3)', 'post': 'needs documents, which is blocked',
        'payroll': 'needs documents, which is blocked', 'reconcile': 'needs post, which is blocked',
        'close': 'needs reconcile, which is blocked'}
    assert prd_file.pick_next(prd)['id'] == 'reply'   # '*' waits for every other story to end
    prd2 = prd_file.build_prd({'id': 'j', 'message': {}})
    for s in ('company', 'documents', 'post'):
        prd_file.set_status(prd2, s, 'passes')
    assert [prd_file.pick_next(prd2)['id']] == ['payroll']
    prd_file.set_status(prd2, 'payroll', 'passes')
    assert prd_file.pick_next(prd2)['id'] == 'reconcile'
    prd_file.set_status(prd2, 'reconcile', 'passes')
    assert prd_file.pick_next(prd2)['id'] == 'close'
    assert not prd_file.ready(prd2, prd_file.story(prd2, 'reply'))
    # close waits for payroll to end, but a blocked payroll does not block it
    prd3 = prd_file.build_prd({'id': 'j', 'message': {}})
    for s in ('company', 'documents', 'post', 'reconcile'):
        prd_file.set_status(prd3, s, 'passes')
    assert prd_file.pick_next(prd3)['id'] == 'payroll'
    assert not prd_file.ready(prd3, prd_file.story(prd3, 'close'))
    prd_file.set_status(prd3, 'payroll', 'blocked')
    assert prd_file.propagate_blocks(prd3) == {}
    assert prd_file.pick_next(prd3)['id'] == 'close'


# ---------- the loop ----------
def test_happy_path_runs_every_story_and_maps_to_agent_result(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY,
                               'note.json': {'learned': ['RCS B1 on STATEC'], 'next': ''}}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf', observations=[
                           {'audience': 'client', 'item': 'weber.pdf', 'text': 'Which car?', 'source': 'weber.pdf p.1'}]),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    result = world.run()
    AgentResult.model_validate(result)
    assert result['reply'] == REPLY
    assert result['status'] == 'needs_client_input'
    assert 'needs_client_input: weber.pdf: Which car?' in result['summary']['risks']
    assert {s: v['status'] for s, v in world.prd().items()} == dict.fromkeys(world.prd(), 'passes')
    assert world.handled == ['post', 'payroll', 'reconcile', 'close']
    calls = world.calls()
    assert [c['story'] for c in calls] == ['company', 'documents', 'reply']
    assert calls[0]['argv'] == ['gpt-5.6-luna', 'high'] and calls[1]['argv'] == ['gpt-6.1-sol', 'medium']
    # session tools on PATH: check and pcn, plus eisledger-company only for company
    assert sorted(p.name for p in Path(calls[0]['path']).iterdir()) == ['check', 'eisledger-company', 'pcn']
    assert sorted(p.name for p in Path(calls[1]['path']).iterdir()) == ['check', 'pcn']
    assert not any(c['odoo_secret'] for c in calls)
    # the reply prompt carries the client question and the info lines
    assert 'Which car?' in calls[2]['prompt'] and '- post: done' in calls[2]['prompt']
    progress = world.progress()
    assert [e['story'] for e in progress] == ['company', 'documents', 'post', 'payroll', 'reconcile', 'close', 'reply']
    assert progress[0]['learned'] == ['RCS B1 on STATEC'] and progress[0]['model'] == 'luna'
    assert progress[1]['accepted'] == ['bank.pdf', 'weber.pdf']
    run = prd_file.load_run(world.job_dir)
    assert run['state'] == 'finished' and run['round'] == 7
    assert not (world.job_dir / 'note.json').exists()
    stored = json.loads((world.job_dir / 'observations.json').read_text())
    assert isinstance(stored, list) and {'story': 'post', 'audience': 'info', 'item': 'post',
                                         'text': 'done', 'source': ''} in stored


def test_observations_belong_to_their_story_and_are_session_readable(tmp_path):
    """Live run 1: company.json's observations were stored again under documents (it
    is a locked result too), a {"file", "page"} source became a Python repr, and the
    0600 observations.json hid every code-story observation from `check reply`."""
    company = {**COMPANY, 'observations': [{'audience': 'info', 'item': 'identity', 'text': 'cross-checked',
                                            'source': {'file': 'weber.pdf', 'page': 1}}]}
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': company}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf', observations=[
                           {'audience': 'info', 'item': 'weber.pdf', 'text': 'read', 'source': {'file': 'weber.pdf', 'page': 1}}]),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    world.run()
    path = world.job_dir / 'observations.json'
    stored = json.loads(path.read_text())
    assert [(o['story'], o['item']) for o in stored if o['item'] in ('identity', 'weber.pdf')] == [
        ('company', 'identity'), ('documents', 'weber.pdf')]
    assert {o['source'] for o in stored if o['item'] in ('identity', 'weber.pdf')} == {'weber.pdf p.1'}
    assert path.stat().st_mode & 0o777 == 0o644


def test_result_lists_the_odoo_records_code_stories_wrote(tmp_path):
    """Live run 2: summary.odoo_records was empty though post created a draft and a statement."""
    post = StoryOutcome('passes', detail={
        'invoices': [{'attachment': 'weber.pdf', 'number': 'W-1', 'move_id': 4, 'created': True, 'state': 'posted'},
                     {'attachment': 'x.pdf', 'number': 'X', 'state': 'observation'}],
        'statements': [{'attachment': 'bank.pdf', 'pages': [{'page': 1, 'state': 'imported', 'statement_id': 9},
                                                            {'page': 2, 'state': 'no_movements'}]}],
        'accounts_created': [{'id': 50, 'code': '603500', 'leaf': '6035'}]})
    reconcile = StoryOutcome('passes', detail={'lines': [
        {'id': 11, 'item': 'bank.pdf p.1 line 1', 'status': 'reconciled_jev'},
        {'id': 12, 'item': 'bank.pdf p.1 line 2', 'status': 'unmatched_no_candidates'}]})
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    result = world.run(handlers={'post': world.handler('post', post), 'reconcile': world.handler('reconcile', reconcile)})
    assert result['summary']['odoo_records'] == [
        {'model': 'account.account', 'reference': '603500 (PCN 6035)', 'action': 'created'},
        {'model': 'account.move', 'reference': '4 · W-1', 'action': 'created and confirmed'},
        {'model': 'account.bank.statement', 'reference': '9 · bank.pdf p.1', 'action': 'imported'},
        {'model': 'account.bank.statement.line', 'reference': '11 · bank.pdf p.1 line 1', 'action': 'reconciled jev'}]


def test_missing_company_facts_are_asked_and_the_job_goes_on(tmp_path):
    company = {'facts': {'name': {'value': 'Acme Sarl', 'evidence': 'statec 1'}},
               'cannot': {'rcs': {'reason': 'not in STATEC', 'looked': 'STATEC, mail'},
                          'managers': {'reason': 'no company papers', 'looked': 'mail, attachments'}},
               'conflicts': [{'fact': 'vat', 'values': [{'value': 'LU1', 'evidence': 'a.pdf p.1'},
                                                        {'value': 'LU2', 'evidence': 'b.pdf p.1'}]}],
               'observations': []}
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': company},
                     'final': {'status': 'cannot', 'reason': 'RCS number and managers found nowhere'}}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    result = world.run()
    prd = world.prd()
    assert all(prd[s]['status'] == 'passes' for s in prd)
    assert world.handled == ['post', 'payroll', 'reconcile', 'close']
    asked = [(o.item, o.text) for o in world.observations() if o.story == 'company' and o.audience == 'client']
    assert asked == [('RCS number', 'Please send the RCS number (an RCS extract shows it).'),
                     ('managers', 'Please send the names of the managers.'),
                     ('VAT number', 'Your documents disagree on the VAT number (the VAT registration '
                                    'certificate shows it): please confirm the right one.')]
    reply_prompt = world.calls()[-1]['prompt']
    assert 'Please send the RCS number' in reply_prompt and 'stopped before any posting' not in reply_prompt
    assert result['status'] == 'needs_client_input'


def test_company_blocked_only_reply_runs_and_asks(tmp_path):
    # no company.json that passes the check: the job stops before any posting
    world = World(tmp_path, {
        'company': [{'files': {}, 'final': {'status': 'cannot',
                                            'reason': 'VAT regime found nowhere (STATEC, mail, attachments)'}}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    result = world.run()
    prd = world.prd()
    assert prd['company']['status'] == 'blocked' and prd['reply']['status'] == 'passes'
    assert all(prd[s]['status'] == 'blocked' and prd[s]['tries'] == 0
               for s in ('documents', 'post', 'payroll', 'reconcile', 'close'))
    run = prd_file.load_run(world.job_dir)
    assert run['blocked']['post'].startswith('company blocked')
    assert [c['story'] for c in world.calls()] == ['company', 'reply']
    assert 'VAT regime found nowhere' in world.calls()[1]['prompt']
    assert world.handled == []
    AgentResult.model_validate(result)
    assert result['status'] == 'needs_client_input'
    assert any('VAT regime found nowhere' in m for m in result['summary']['missing_information'])


def test_a_paper_still_failing_after_the_last_try_is_set_aside_and_the_rest_goes_on(tmp_path):
    files = {'results/weber.pdf.json': good('weber.pdf'), 'results/bank.pdf.json': invoice('bank.pdf')}
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': files, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    seen = {}
    def post(ctx):
        seen['results'] = sorted(ctx.results())
        return StoryOutcome('passes', [])
    result = world.run(handlers={'post': post})
    prd = world.prd()
    assert prd['documents']['status'] == 'passes' and prd['documents']['tries'] == 3
    assert [c['story'] for c in world.calls()].count('documents') == 3
    assert all(prd[s]['status'] == 'passes' for s in ('post', 'payroll', 'reconcile', 'close', 'reply'))
    assert seen['results'] == ['weber.pdf']          # the paper set aside is never handed on
    failed = [e for e in world.progress() if e['story'] == 'documents']
    assert failed[0]['failed'][0] == {'file': 'bank.pdf', 'check': 'page 2: opening + lines != closing'}
    # the second documents session is told why the first failed, through progress.json
    second_prompt = [c for c in world.calls() if c['story'] == 'documents'][1]['prompt']
    assert 'opening + lines != closing' in second_prompt
    aside = json.loads((world.job_dir / 'results' / 'bank.pdf.json').read_text())
    assert aside['cannot']['set_aside_by'] == 'code'
    assert (world.job_dir / 'work' / 'rejected-bank.pdf.json').is_file()
    lines = [o for o in world.observations() if o.story == 'documents' and o.audience == 'review']
    assert len(lines) == 1 and lines[0].item == 'bank.pdf' and 'opening + lines != closing' in lines[0].text
    AgentResult.model_validate(result)


def test_cannot_is_a_failed_try_for_documents_not_a_stop(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf')},
                       'final': {'status': 'cannot', 'reason': 'bank.pdf is password protected'}}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    world.run()
    prd = world.prd()
    assert prd['documents']['status'] == 'passes' and prd['documents']['tries'] == 3
    assert 'documents' not in prd_file.load_run(world.job_dir)['blocked']
    assert prd['post']['status'] == 'passes'


def test_a_stray_file_in_results_crashes_nothing_and_is_never_read(tmp_path):
    files = {'results/weber.pdf.json': good('weber.pdf'), 'results/bank.pdf.json': good('bank.pdf'),
             'results/member_checks.json': [{'a': 1}], 'results/extra.pdf.json': good('extra.pdf')}
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': files, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    seen = {}
    def post(ctx):
        seen['results'] = sorted(ctx.results())
        return StoryOutcome('passes', [])
    world.run(handlers={'post': post})
    assert world.prd()['post']['status'] == 'passes'
    assert seen['results'] == ['bank.pdf', 'weber.pdf']   # only locked, accepted results


def test_a_zip_is_unpacked_by_code_and_each_file_inside_is_a_paper(tmp_path):
    import io, zipfile
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/pack__2025__a.pdf.json': good('pack__2025__a.pdf'),
                                 'results/pack__b.pdf.json': good('pack__b.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]}, attachments=('pack.zip',))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('2025/a.pdf', b'%PDF-1.4 a')
        archive.writestr('b.pdf', b'%PDF-1.4 b')
        archive.writestr('../escape.pdf', b'%PDF-1.4 c')
        archive.writestr('__MACOSX/._b.pdf', b'x')
    (world.workspace / 'inbox' / 'pack.zip').write_bytes(buffer.getvalue())
    world.run()
    names = sorted(p.name for p in (world.job_dir / 'attachments').iterdir())
    assert names == ['pack__2025__a.pdf', 'pack__b.pdf', 'pack__escape.pdf']    # flat names, nothing outside
    assert (world.job_dir / 'archives' / 'pack.zip').is_file()
    manifest = json.loads((world.job_dir / 'attachments.json').read_text())
    assert [row['member'] for row in manifest['papers']] == ['2025/a.pdf', 'b.pdf', '../escape.pdf']
    assert all(len(row['sha256']) == 64 and row['parent'] == 'pack.zip' for row in manifest['papers'])
    assert 'pack__2025__a.pdf' in [c for c in world.calls() if c['story'] == 'documents'][0]['prompt']
    # pack__escape.pdf got no result: after the last try code sets it aside and the mail goes on
    assert world.prd()['documents']['status'] == 'passes' and world.prd()['post']['status'] == 'passes'


def test_crash_reruns_with_tries_unchanged(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {}, 'exit': 1},
                    {'files': {}, 'turn_failed': True, 'final': DONE},
                    {'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}}, {'files': {}, 'final': DONE}]})
    world.run()
    prd = world.prd()
    assert prd['company']['tries'] == 1 and prd['company']['status'] == 'passes'
    assert prd['reply']['tries'] == 1
    crashes = [e for e in world.progress() if 'crash' in e]
    assert [e['story'] for e in crashes] == ['company', 'company', 'reply']
    assert prd_file.load_run(world.job_dir)['crashes'] == {'company': 2, 'reply': 1}


def test_repeated_crash_blocks_the_story_and_the_reply_is_still_written(tmp_path):
    world = World(tmp_path, {'company': [{'files': {}, 'exit': 3}],
                             'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    result = world.run()
    assert prd_file.load_run(world.job_dir)['state'] == 'finished'
    assert world.prd()['company']['status'] == 'blocked' and world.prd()['company']['tries'] == 0
    assert prd_file.load_run(world.job_dir)['blocked']['company'] == 'the session crashed 3 times'
    assert result['reply'] == REPLY


def test_code_story_crash_reruns_and_failure_blocks(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    attempts = []

    def flaky(ctx):
        attempts.append(1)
        if len(attempts) == 1:
            raise ConnectionError('odoo down')
        return StoryOutcome('failed', [Observation('post', 'review', 'weber.pdf', 'total differs')],
                            reason='weber.pdf total differs')
    world.run(handlers={'post': flaky})
    prd = world.prd()
    assert len(attempts) == 2 and prd['post']['tries'] == 1 and prd['post']['status'] == 'blocked'
    assert prd['reconcile']['status'] == 'blocked' and prd['payroll']['status'] == 'passes'
    assert prd['close']['status'] == 'blocked'


def test_accepted_results_are_locked(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [
            {'files': {'results/weber.pdf.json': good('weber.pdf'),
                       'results/bank.pdf.json': invoice('bank.pdf')}, 'final': DONE},
            {'files': {'results/weber.pdf.json': {**good('weber.pdf'), 'work': {'tampered': True}},
                       'results/bank.pdf.json': good('bank.pdf')},
             'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    world.run()
    weber = json.loads((world.job_dir / 'results/weber.pdf.json').read_text())
    assert weber['work'] == {}
    docs = [e for e in world.progress() if e['story'] == 'documents']
    assert docs[0]['accepted'] == ['weber.pdf'] and docs[0]['locked'] == ['weber.pdf.json']
    assert docs[1]['restored'] == [{'file': 'weber.pdf.json',
                                    'check': 'a locked accepted result was changed; restored'}]
    assert world.prd()['documents']['status'] == 'passes' and world.prd()['documents']['tries'] == 2
    run = prd_file.load_run(world.job_dir)
    assert set(run['locked']) == {'company.json', 'weber.pdf.json', 'bank.pdf.json', 'reply.json'}


def test_documents_without_attachments_passes_at_once(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]}, attachments=())
    world.run()
    assert [c['story'] for c in world.calls()] == ['company', 'reply']
    assert world.prd()['documents']['status'] == 'passes'


def test_simulation_footer_and_lists_written(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})
    world.run(simulation_mode=True)
    assert 'TEST / SIMULATION MODE' in world.calls()[0]['prompt']
    for name in LIST_NAMES:
        assert (world.job_dir / 'lists' / f'{name}.json').is_file()
    assert sorted(p.name for p in (world.job_dir / 'attachments').iterdir()) == ['bank.pdf', 'weber.pdf']


# ---------- prompts ----------
@pytest.mark.parametrize('story_id', ['company', 'documents', 'reply'])
def test_prompt_fills_every_field(tmp_path, story_id):
    world = World(tmp_path, {})
    prd = prd_file.write_prd(world.job_dir, world.job)
    write_lists(world.job_dir, world.job, None)
    from eisledger.pipeline.runner import Pipeline
    pipeline = Pipeline(world.job_dir, world.workspace, world.job, None, world.command)
    values = pipeline._reference_values(story_id)
    text = prompts.build_prompt(prd, story_id, [{'round': 1, 'story': 'company'}], values)
    body = text.replace(world.job['message']['body'], '')
    assert not re.findall(r'\{[a-z_]+\}', body)
    assert text.startswith('You work on one accounting job for one Luxembourg company.')
    assert f'You work on one story of this job: {story_id}.' in text
    assert f'check {story_id}' in text
    assert '{taxes} stays literal' in text   # client text is never expanded
    assert '"round": 1' in text


def test_fill_rejects_an_unknown_field():
    with pytest.raises(KeyError, match='nope'):
        prompts.fill('a {nope} b', {})


def test_reply_values_stopped_and_language(tmp_path):
    job = {'tenant': {'reply_language': 'fr', 'legal_name': 'Acme'}, 'message': {'subject': 'S', 'body': 'B'}}
    values = prompts.reply_values(job, {}, [Observation('documents', 'client', 'bank.pdf', 'page 3?'),
                                            Observation('post', 'info', 'weber.pdf', 'draft created')], 'stopped!')
    assert values['language'] == 'French' and values['company_name'] == 'Acme'
    assert values['questions'] == '1. bank.pdf: page 3?' and values['info'] == '- weber.pdf: draft created'
    assert values['stopped'] == 'stopped!'


# ---------- lists ----------
def test_lists_mock_mode_are_empty_but_pcn_leaves_are_read(tmp_path):
    values = write_lists(tmp_path, {'preparation_context': {'current_date': '2026-03-01'}}, None)
    assert values['pcn_leaves']['year'] == 2026
    codes = {row['code'] for row in values['pcn_leaves']['leaves']}
    assert codes and '10' not in codes and '101' in codes and '142' not in codes
    for name in ('taxes', 'posted', 'contracts', 'input_codes', 'accounts', 'history'):
        assert json.loads((tmp_path / 'lists' / f'{name}.json').read_text()) == []


def test_lists_from_a_fake_odoo_client(tmp_path):
    class Client:
        def execute_kw(self, model, method, args, kwargs=None):
            if model == 'account.tax':
                return [{'id': 23, 'name': '17% S', 'type_tax_use': 'sale', 'description': False}]
            if model == 'account.move':
                return [{'id': 5, 'name': 'BILL/1', 'ref': '2026-114', 'move_type': 'in_invoice',
                         'partner_id': [7, 'Garage Weber'], 'invoice_date': '2026-03-02'}]
            if model == 'hr.contract':
                raise RuntimeError('payroll not installed')
            if model == 'hr.rule.input':
                return [{'code': 'LU_OVERTIME_BASE', 'name': 'Overtime'}, {'code': 'LU_GRATUITY', 'name': 'G'}]
            if model == 'account.move.line':
                return [{'partner_id': [7, 'Garage Weber'], 'account_id': [3, '612230']}] * 4
            if model == 'account.account' and method == 'fields_get':
                return {'code': {}}
            if model == 'account.account' and method == 'search_read':
                return [{'id': 3, 'code': '612230'}, {'id': 4, 'code': '401000'}]
            if model == 'account.account':
                return [{'id': 3, 'code': '612230'}]
            if model == 'res.partner':
                return [{'id': 7, 'vat': 'LU1'}]
            if model == 'res.company':
                return [{'id': 1, 'lu_salary_expense_account_id': [3, '612230'],
                         'lu_net_salary_payable_account_id': False}]
            raise AssertionError(model)
    values = write_lists(tmp_path, {}, Client())
    assert values['taxes'][0]['id'] == 23 and values['posted'][0]['ref'] == '2026-114'
    assert values['contracts'] == []
    assert values['input_codes'] == [{'code': 'LU_OVERTIME_BASE', 'name': 'Overtime', 'time': True},
                                     {'code': 'LU_GRATUITY', 'name': 'G', 'time': False}]
    assert values['history'] == [{'partner': 'Garage Weber', 'partner_id': 7, 'vat': 'LU1',
                                  'leaves': {'61223': 4}}]
    assert values['payroll_accounts'] == {'gross_salary_expense': '61223'}
    assert json.loads((tmp_path / 'lists/errors.json').read_text()) == [
        {'list': 'contracts', 'error': 'RuntimeError'}]
    assert values['accounts'] == [{'code': '612230', 'pcn_leaf': '61223'}, {'code': '401000', 'pcn_leaf': '401'}]
    assert leaf_of_account('612230', None) == '61223' and leaf_of_account('612230', '61221') == '61221'


# ---------- agent_runner integration ----------
def test_codex_engine_runs_the_staged_pipeline_and_preserves_on_failure(tmp_path, monkeypatch):
    from eisledger import agent_runner
    from eisledger.pipeline import runner
    seen = {}

    def fake_pipeline(job_dir, workspace, job, client, command_builder, *, simulation_mode):
        seen.update(job_dir=job_dir, client=client, simulation=simulation_mode,
                    command=command_builder(Path('/f.json'), model='gpt-5.6-luna', effort='high',
                                            workspace=job_dir, output_schema=Path('/s.json')))
        return {'schema_version': 2, 'status': 'bookkeeping_in_progress', 'filing_preparations': [],
                'reply': REPLY, 'summary': {'actions': [], 'missing_information': [], 'odoo_records': [],
                                            'risks': [], 'payroll_case_ids': [],
                                            'payroll_client_document_issues': [],
                                            'payroll_review_packages': [], 'odoo_context': {}}}
    monkeypatch.setattr(runner, 'run_pipeline', fake_pipeline)
    job = {'id': 'j', 'tenant': {'id': 't', 'simulation_mode': True}}
    result = agent_runner._run_codex_job(job, tmp_path / 'job.json', tmp_path, None)
    assert result['summary']['agent_runtime'] == 'codex-pipeline'
    assert seen['simulation'] is True and seen['client'] is None and seen['job_dir'] == tmp_path
    command = seen['command']
    assert 'resume' not in command and command[command.index('--model') + 1] == 'gpt-5.6-luna'
    assert 'model_reasoning_effort="high"' in command and command[command.index('--cd') + 1] == str(tmp_path)

    preserved = []
    monkeypatch.setattr(runner, 'run_pipeline', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('x')))
    import eisledger.job_recovery as recovery
    monkeypatch.setattr(recovery, 'preserve', lambda *a: preserved.append(a))
    with pytest.raises(RuntimeError, match='x'):
        agent_runner._run_codex_job(job, tmp_path / 'job.json', tmp_path, None)
    assert len(preserved) == 1


def test_payroll_references_come_from_the_payroll_story_detail():
    from eisledger.pipeline.runner import payroll_case_ids, payroll_client_issues
    detail = {'months': [{'month': '2026-10', 'cases': [
        {'case_id': 7, 'client_issue_ids': [31, 32]}, {'case_id': 5, 'client_issue_ids': []},
        {'case_id': None}]}]}
    assert payroll_case_ids(detail) == [5, 7]
    assert payroll_client_issues(detail) == [{'case_id': 7, 'issue_id': 31}, {'case_id': 7, 'issue_id': 32}]
    assert payroll_case_ids({}) == [] and payroll_client_issues({'months': []}) == []


def test_stop_after_runs_one_story_at_a_time_and_resumes_to_the_same_end(tmp_path):
    """Bench mode: run.json "stop_after" ends the loop after that story; a rerun continues."""
    from eisledger.pipeline.runner import StoppedAfterStory
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})

    def stop_after(story):
        run = prd_file.load_run(world.job_dir)
        run['stop_after'] = story
        prd_file.save_run(world.job_dir, run)

    stop_after('documents')
    with pytest.raises(StoppedAfterStory) as stop:
        world.run()
    assert (stop.value.story_id, stop.value.status) == ('documents', 'passes')
    assert {s: v['status'] for s, v in world.prd().items()} == {
        'company': 'passes', 'documents': 'passes', 'post': 'open', 'payroll': 'open',
        'reconcile': 'open', 'close': 'open', 'reply': 'open'}
    assert world.handled == [] and prd_file.load_run(world.job_dir)['state'] == 'stopped'

    stop_after('post')
    with pytest.raises(StoppedAfterStory):
        world.run()
    assert world.handled == ['post'] and [c['story'] for c in world.calls()] == ['company', 'documents']

    stop_after('reply')   # the last story: the run finishes normally
    result = world.run()
    AgentResult.model_validate(result)
    assert world.handled == ['post', 'payroll', 'reconcile', 'close']
    assert prd_file.load_run(world.job_dir)['state'] == 'finished'

    stop_after('nonsense')
    with pytest.raises(ValueError, match='names no story'):
        world.run()


def test_blocked_payroll_is_reported_and_close_still_runs(tmp_path):
    world = World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf'),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': [{'files': {'results/reply.json': REPLY}, 'final': DONE}]})

    def no_batch(ctx):
        return StoryOutcome('blocked', [Observation('payroll', 'client', 'Alice · 2025-01', 'Send the contract.')],
                            reason='payroll 2025-01: no payroll batch could be opened')
    result = world.run(handlers={'payroll': no_batch})
    prd = world.prd()
    assert prd['payroll']['status'] == 'blocked' and prd['close']['status'] == 'passes'
    assert world.handled == ['post', 'reconcile', 'close']
    entry = next(e for e in world.progress() if e['story'] == 'payroll')
    assert entry['status'] == 'blocked' and entry['reason'] == 'payroll 2025-01: no payroll batch could be opened'
    prompt = world.calls()[-1]['prompt']   # the reply is told: the client question and that payroll is not done
    assert 'Send the contract.' in prompt and 'preparing the payroll: not completed yet' in prompt
    assert 'needs_review: payroll story blocked: payroll 2025-01: no payroll batch could be opened' in result['summary']['risks']


# ---------- the reply is always sent (map: "Proposal · a reply the client can act on", change D) ----------
QUESTION = {'audience': 'client', 'item': 'weber.pdf', 'text': 'Which car?', 'source': 'weber.pdf p.1'}


def _reply_world(tmp_path, reply_plays):
    return World(tmp_path, {
        'company': [{'files': {'results/company.json': COMPANY}, 'final': DONE}],
        'documents': [{'files': {'results/weber.pdf.json': good('weber.pdf', observations=[QUESTION]),
                                 'results/bank.pdf.json': good('bank.pdf')}, 'final': DONE}],
        'reply': reply_plays})


def test_a_reply_whose_check_still_fails_is_sent_and_flagged_for_staff(tmp_path, monkeypatch):
    world = _reply_world(tmp_path, [{'files': {'results/reply.json': REPLY}, 'final': DONE}])
    check = world.check

    def failing(story_id, job_dir, workspace=None):
        if story_id == 'reply':
            return SimpleNamespace(ok=False, accepted=[], failures=[
                {'file': 'reply.json', 'check': 'question 1 is behind no request and not in left_out'}])
        return check(story_id, job_dir, workspace)

    monkeypatch.setattr(world, 'check', failing)
    result = world.run()
    AgentResult.model_validate(result)
    assert result['reply'] == REPLY
    prd = world.prd()
    assert prd['reply']['status'] == 'passes' and prd['reply']['tries'] == 3
    assert ('needs_review: client reply: The reply was sent although its check still failed: question 1 is '
            'behind no request and not in left_out') in result['summary']['risks']
    brief = json.loads((world.job_dir / 'brief.json').read_text())
    assert [(q['n'], q['text'], q['files']) for q in brief] == [(1, 'Which car?', ['weber.pdf'])]
    assert '1. weber.pdf: Which car? (weber.pdf)' in world.calls()[-1]['prompt']


def test_a_reply_session_answering_cannot_is_a_failed_try_not_a_stop(tmp_path):
    world = _reply_world(tmp_path, [{'files': {}, 'final': {'status': 'cannot', 'reason': 'too many questions'}},
                                    {'files': {'results/reply.json': REPLY}, 'final': DONE}])
    result = world.run()
    assert result['reply'] == REPLY
    assert world.prd()['reply']['status'] == 'passes' and world.prd()['reply']['tries'] == 2
    assert 'reply' not in prd_file.load_run(world.job_dir)['blocked']


def test_no_readable_reply_at_all_and_code_writes_the_fixed_mail(tmp_path):
    world = _reply_world(tmp_path, [{'files': {}, 'final': {'status': 'cannot', 'reason': 'model outage'}}])
    result = world.run()
    AgentResult.model_validate(result)
    assert result['reply']['subject'] == 'Re: March' and result['reply']['language'] == 'en'
    assert result['reply']['body'] == (
        'Hello,\n\nWe have received your message and its documents. We are still working on them and will '
        'write to you again.\n\nTo go on, we need the following from you:\n\n'
        '1. weber.pdf: Which car? (weber.pdf)\n\nKind regards')
    risks = result['summary']['risks']
    assert any('No readable reply was written' in r for r in risks)
    assert any('could not finish: model outage' in r for r in risks)


def test_a_question_left_out_of_the_mail_becomes_a_line_for_staff(tmp_path):
    reply = dict(REPLY, requests=[], left_out=[1])
    world = _reply_world(tmp_path, [{'files': {'results/reply.json': reply}, 'final': DONE}])
    result = world.run()
    assert ('needs_review: question not sent to the client: Kept out of the client mail (another period than '
            'the one the client sent): 1. weber.pdf: Which car? (weber.pdf)') in result['summary']['risks']
