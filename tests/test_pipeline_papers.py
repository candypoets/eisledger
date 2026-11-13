"""A paper may be set aside; a bank line may say its account cannot be chosen; strays fail the check."""
import copy
import json

from eisledger.pipeline import papers
from eisledger.pipeline.check import check_story
from eisledger.pipeline.story import StoryContext

from test_pipeline_check import BANK, INVOICE, _bank_line, edited, job, problems, write  # noqa: F401


def set_aside(base, **observation):
    obs = {'audience': 'review', 'item': base['attachment'], 'text': 'No opening balance is printed.',
           'source': {'file': base['attachment'], 'page': 1}, **observation}
    return {'attachment': base['attachment'], 'kind': base['kind'],
            'cannot': {'reason': 'no opening or closing balance is printed', 'looked': [f'{base["attachment"]} p.1']},
            'observations': [obs]}


def test_a_paper_set_aside_passes_with_a_reason_and_a_line(job):
    write(job, 'bank-march.pdf', set_aside(BANK))
    assert problems(job, 'documents', 'bank-march.pdf') == []
    assert check_story('documents', job).ok


def test_a_paper_set_aside_needs_a_reason_where_it_looked_and_a_line(job):
    data = set_aside(BANK)
    data['cannot'] = {'reason': '', 'looked': []}
    write(job, 'bank-march.pdf', data)
    found = problems(job, 'documents', 'bank-march.pdf')
    assert any('cannot.reason' in p for p in found) and any('cannot.looked' in p for p in found)
    data = set_aside(BANK)
    data['observations'][0]['audience'] = 'info'
    write(job, 'bank-march.pdf', data)
    assert any('needs one client or review observation' in p for p in problems(job, 'documents', 'bank-march.pdf'))


def test_a_bank_line_may_say_its_account_cannot_be_chosen(job):
    data = edited(BANK, lambda d: _bank_line(d).update(nature='interest', label='Loan interest'))
    _bank_line(data).pop('pcn', None)
    write(job, 'bank-march.pdf', data)
    assert any('needs a pcn leaf, or "pcn_cannot"' in p for p in problems(job, 'documents', 'bank-march.pdf'))
    _bank_line(data)['pcn_cannot'] = 'the lender is not identified'
    write(job, 'bank-march.pdf', data)
    assert [p for p in problems(job, 'documents', 'bank-march.pdf') if 'pcn' in p] == []


def test_a_stray_file_in_results_fails_the_documents_check(job):
    assert check_story('documents', job).ok
    write(job, 'member_checks', [{'file': 'x'}])
    write(job, 'not-a-paper.pdf', copy.deepcopy(INVOICE))
    report = check_story('documents', job)
    assert not report.ok
    assert sorted(f['file'] for f in report.failures) == ['member_checks.json', 'not-a-paper.pdf.json']
    assert all('is not the result of a paper' in f['check'] for f in report.failures)


def test_the_loader_returns_only_locked_accepted_results(job):
    ctx = StoryContext(job, job, {})
    write(job, 'member_checks', [{'file': 'x'}])
    everything = set(ctx.results())                     # no run.json: every well-formed result, no crash
    assert 'member_checks' not in everything and 'weber-2026-114.pdf' in everything
    write(job, 'bank-march.pdf', set_aside(BANK))
    assert 'bank-march.pdf' not in ctx.results()        # set aside: never handed on
    (job / 'run.json').write_text(json.dumps({'locked': {'weber-2026-114.pdf.json': 'x'}}))
    assert set(ctx.results()) == {'weber-2026-114.pdf'}


def test_a_file_inside_a_zip_is_a_paper_for_the_check(job):
    (job / 'attachments').mkdir()
    (job / 'attachments' / 'pack__a.pdf').write_bytes(b'%PDF-1.4')
    (job / 'attachments.json').write_text(json.dumps({'papers': [
        {'name': 'pack__a.pdf', 'parent': 'pack.zip', 'member': 'a.pdf', 'sha256': '0' * 64}], 'archives': [], 'failed': []}))
    assert papers.members(job)['pack__a.pdf']['member'] == 'a.pdf'
    report = check_story('documents', job)
    assert any(f['file'] == 'pack__a.pdf' and 'is missing' in f['check'] for f in report.failures)
