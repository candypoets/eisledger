import json
import os

import pytest

from eisledger.pipeline import jev as jev_module
from eisledger.pipeline import reconcile_candidates as rc
from eisledger.pipeline.jev import Jev, JevError, load_key, validate
from eisledger.pipeline.story import StoryContext
from eisledger.pipeline.stories import reconcile

SHA = 'ab' * 32
EUR = [1, 'EUR']


class FakeOdoo:
    """The Odoo surface the reconcile story uses. The addon methods are scripted:
    `rules` maps a line id to what eisledger_apply_reconcile_rules decides; the
    selected-items method reconciles the line unless `refuse_selected` names it."""

    def __init__(self, lines, items=(), moves=(), banks=(), rules=None, refuse_selected=(), partial=(), drafts=()):
        self.lines = {line['id']: dict(line) for line in lines}
        self.drafts = list(drafts)
        self.items, self.moves, self.banks = list(items), {m['id']: m for m in moves}, list(banks)
        self.rules = rules or {}
        self.refuse_selected, self.partial = set(refuse_selected), set(partial)
        self.calls = []

    def execute_kw(self, model, method, args, kwargs=None):
        kwargs = kwargs or {}
        self.calls.append((model, method, args))
        if model == 'account.bank.statement.line':
            if method == 'search_read':
                domain = args[0]
                if domain and domain[0][0] == 'eisledger_import_key':
                    prefix = domain[0][2].rstrip('%')
                    return [dict(l) for l in self.lines.values() if l['eisledger_import_key'].startswith(prefix)]
                return []   # other open lines of a partner: none in these fixtures
            if method == 'read':
                return [{'id': i, 'is_reconciled': self.lines[i]['is_reconciled']} for i in args[0]]
            if method == 'eisledger_apply_reconcile_rules':
                line_id = args[0][0]
                outcome = self.rules.get(line_id, {'status': 'unresolved', 'reason': 'no_automatic_rule_match'})
                if outcome == 'raise':
                    raise RuntimeError('Object account.bank.statement.line has no method eisledger_apply_reconcile_rules')
                if outcome.get('status') == 'reconciled_native':
                    self.lines[line_id]['is_reconciled'] = True
                return [dict(outcome, id=line_id)]
            if method == 'eisledger_reconcile_selected':
                line_id, item_ids = args[0][0], args[1]
                if line_id in self.refuse_selected:
                    return {'status': 'unresolved', 'reason': 'native_plan_incomplete', 'item_ids': item_ids}
                self.lines[line_id]['is_reconciled'] = True
                return {'status': 'reconciled_native', 'is_reconciled': True, 'item_ids': item_ids,
                        'partial': line_id in self.partial}
        if model == 'account.move.line' and method == 'search_read':
            return self.items[kwargs.get('offset', 0):kwargs.get('offset', 0) + kwargs['limit']]
        if model == 'account.move' and method == 'search_read':   # draft invoices with a ref
            return [dict(m) for m in self.drafts]
        if model == 'account.move' and method == 'read':
            return [self.moves[i] for i in args[0]]
        if model == 'res.partner.bank' and method == 'search_read':
            field, _, value = args[0][0]
            return [b for b in self.banks if b.get(field) == value or rc.rid(b.get(field)) == value]
        raise AssertionError(f'unexpected call {model}.{method}')

    def called(self, method):
        return [c for c in self.calls if c[1] == method]


class FakeJev:
    """Stands in for Jev; answers by a callable over (state, questions)."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def ask(self, state, questions):
        self.asked.append((state, questions))
        return {'model': 'jev-1.13.0', 'answers': self.answer(state, questions),
                'usage': {'input_tokens': 1, 'output_tokens': 1}}


def line(id, label, amount=-1171.0, partner=False, iban=False, page=1, n=1):
    return {'id': id, 'date': '2026-03-14', 'amount': amount, 'payment_ref': label, 'partner_id': partner,
            'partner_name': False, 'account_number': iban, 'currency_id': EUR, 'foreign_currency_id': False,
            'amount_currency': 0.0, 'journal_id': [7, 'Bank'], 'is_reconciled': False,
            'eisledger_import_key': f'{SHA}:p{page}:l{n}', 'statement_id': [3, 'stmt']}


def invoice(move_id, ref, residual=-1171.0, partner=(20, 'Garage Weber Sarl'), move_type='in_invoice', item_id=None, currency=EUR):
    item = {'id': item_id or move_id * 10, 'move_id': [move_id, f'BILL/{move_id}'], 'partner_id': list(partner),
            'account_id': [400, 'Payables'], 'currency_id': currency, 'amount_residual': residual,
            'amount_residual_currency': residual, 'date_maturity': '2026-03-31'}
    move = {'id': move_id, 'ref': ref, 'name': f'BILL/{move_id}', 'move_type': move_type,
            'invoice_date': '2026-03-01', 'partner_id': list(partner), 'currency_id': currency,
            'amount_residual': residual, 'amount_total': residual}
    return item, move


def context(tmp_path, client):
    job_dir = tmp_path / 'job'
    (job_dir / 'results').mkdir(parents=True)
    (job_dir / 'results' / 'bank.pdf.json').write_text(json.dumps({
        'attachment': 'bank.pdf', 'kind': 'bank_statement', 'observations': [],
        'work': {'currency': 'EUR', 'pages': []}}))
    job = {'message': {'attachments': [{'filename': 'bank.pdf', 'stored_path': 'in/bank.pdf', 'sha256': SHA}]}}
    return StoryContext(job_dir=job_dir, workspace=tmp_path, job=job, client=client, company={'name': 'Demo SARL'})


def build(items_moves):
    items = [im[0] for im in items_moves]
    moves = [im[1] for im in items_moves]
    return items, moves


# ---------------------------------------------------------------- candidates

def test_reference_anchor_matches_whole_references_only():
    assert rc.reference_anchor('VIR GARAGE WEBER FACT 2026114', '2026114')
    assert rc.reference_anchor('fact inv-7/2026, merci', 'INV-7/2026')
    assert not rc.reference_anchor('FACT 20261145', '2026114')
    assert not rc.reference_anchor('FACT X2026114', '2026114')
    assert not rc.reference_anchor('FACT 2026114', '')


def test_candidates_carry_reasons_and_exclusions():
    items, moves = build([invoice(1, '2026114'), invoice(2, '2026131'), invoice(3, '2026140', residual=500.0),
                          invoice(4, '2026150', currency=[2, 'USD']), invoice(5, 'OTHER', partner=(99, 'Else'))])
    open_items = rc.OpenItems(items, {m['id']: m for m in moves})
    partner = {'id': 20, 'name': 'Garage Weber Sarl', 'reason': 'partner_from_iban'}
    found, excluded = rc.candidates(line(1, 'FACT 2026114'), open_items, partner)
    assert [c['key'] for c in found] == ['id_1', 'id_2']          # reference first, then partner
    assert [r['reason'] for r in found[0]['reasons']] == ['reference_in_label', 'partner_from_iban']
    assert [r['reason'] for r in found[1]['reasons']] == ['partner_from_iban']
    assert found[0]['residual'] == '-1171.0' and found[0]['item_ids'] == [10]
    assert {e['move_id']: e['excluded'] for e in excluded} == {3: 'opposite_direction', 4: 'other_currency'}


def test_partner_from_iban():
    client = FakeOdoo([], banks=[{'id': 1, 'sanitized_acc_number': 'LU280019400644750000', 'partner_id': [20, 'Weber']}])
    partner = rc.line_partner(client, line(1, 'x', iban='LU28 0019 4006 4475 0000'))
    assert partner == {'id': 20, 'name': 'Weber', 'reason': 'partner_from_iban', 'iban': 'LU280019400644750000'}
    assert rc.line_partner(client, line(1, 'x', partner=[5, 'Set'])) == {'id': 5, 'name': 'Set', 'reason': 'partner_on_bank_line'}
    assert rc.line_partner(client, line(1, 'x')) is None


# ---------------------------------------------------------------- story

def test_mock_mode_passes_with_nothing_to_do(tmp_path):
    ctx = StoryContext(job_dir=tmp_path, workspace=tmp_path, job={}, client=None)
    assert reconcile.run(ctx, jev=None).status == 'passes'


def test_rules_match_needs_no_jev(tmp_path):
    client = FakeOdoo([line(1, 'FACT 2026114')], rules={1: {'status': 'reconciled_native'}})
    jev = FakeJev(lambda s, q: pytest.fail('Jev must not be asked'))
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    assert outcome.status == 'passes' and outcome.detail['lines'][0]['status'] == 'reconciled_rules'
    assert not jev.asked and not (tmp_path / 'job/results/match-input').exists()


def test_one_line_one_invoice_by_choice(tmp_path):
    items, moves = build([invoice(1, '2026114'), invoice(2, '2026131', partner=(21, 'Weber & Fils'))])
    client = FakeOdoo([line(1, 'VIR GARAGE WEBER FACT 2026114', partner=[20, 'Garage Weber Sarl'])], items, moves)
    jev = FakeJev(lambda s, q: {'match': {'type': 'choice', 'choice': 'id_1', 'confidence': .9,
                                          'probabilities': {k: 0 for k in q['match']['criteria']}}})
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    row = outcome.detail['lines'][0]
    assert row['status'] == 'reconciled_jev'
    assert client.called('eisledger_reconcile_selected')[0][2] == [[1], [10]]
    state, questions = jev.asked[0]
    assert set(questions['match']['criteria']) == {'NONE', 'AMBIGUOUS', 'id_1'}   # no MULTIPLE
    saved = json.loads((tmp_path / 'job/results/match-input/1.json').read_text())
    assert saved['candidates']['id_1']['reasons'][0] == {'reason': 'reference_in_label', 'reference': '2026114'}
    assert saved['rule_outcome']['status'] == 'unresolved' and saved['question'] == 'choice'
    assert state['candidates'] == saved['candidates']           # Jev sees only what step 1 wrote
    assert json.loads((tmp_path / 'job/results/match-output/1.json').read_text())['selected'] == ['id_1']
    assert [o.audience for o in outcome.observations] == ['info']


def test_instalments_each_line_alone_partial_then_full(tmp_path):
    items, moves = build([invoice(1, '2026114')])
    lines = [line(1, 'ACOMPTE 1 FACT 2026114', amount=-500.0, n=1), line(2, 'SOLDE FACT 2026114', amount=-671.0, n=2)]
    client = FakeOdoo(lines, items, moves, partial={1})
    jev = FakeJev(lambda s, q: {'match': {'type': 'choice', 'choice': 'id_1', 'confidence': .9,
                                          'probabilities': {k: 0 for k in q['match']['criteria']}}})
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    assert [r['status'] for r in outcome.detail['lines']] == ['partially_reconciled_jev', 'reconciled_jev']
    assert len(jev.asked) == 2


def test_one_line_several_invoices_yes_no_then_one_apply(tmp_path):
    items, moves = build([invoice(1, 'A-101'), invoice(2, 'A-102'), invoice(3, 'A-103')])
    client = FakeOdoo([line(1, 'FACTURES A-101 A-102 A-103')], items, moves)
    jev = FakeJev(lambda s, q: {key: {'type': 'boolean', 'probability': p}
                                for key, p in zip(q, (0.95, 0.9, 0.05))})
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    _, questions = jev.asked[0]
    assert set(questions) == {'id_1', 'id_2', 'id_3'} and all(q['type'] == 'boolean' for q in questions.values())
    assert client.called('eisledger_reconcile_selected') == [
        ('account.bank.statement.line', 'eisledger_reconcile_selected', [[1], [10, 20]])]
    assert outcome.detail['lines'][0]['status'] == 'reconciled_jev'


def test_yes_no_in_between_is_ambiguous_and_asks_client(tmp_path):
    items, moves = build([invoice(1, 'A-101'), invoice(2, 'A-102')])
    client = FakeOdoo([line(1, 'FACTURES A-101 A-102')], items, moves)
    jev = FakeJev(lambda s, q: {key: {'type': 'boolean', 'probability': .5} for key in q})
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    assert outcome.detail['lines'][0]['status'] == 'unmatched_jev_ambiguous'
    assert not client.called('eisledger_reconcile_selected')
    assert outcome.observations[0].audience == 'client' and 'A-101, A-102' in outcome.observations[0].text


def test_no_reference_uses_partner_open_lines(tmp_path):
    items, moves = build([invoice(1, '2026114')])
    client = FakeOdoo([line(1, 'VIREMENT', iban='LU280019400644750000')], items, moves,
                      banks=[{'id': 1, 'sanitized_acc_number': 'LU280019400644750000', 'partner_id': [20, 'Weber']}])
    jev = FakeJev(lambda s, q: {'match': {'type': 'choice', 'choice': 'id_1', 'confidence': .8,
                                          'probabilities': {k: 0 for k in q['match']['criteria']}}})
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    saved = json.loads((tmp_path / 'job/results/match-input/1.json').read_text())
    assert saved['partner']['reason'] == 'partner_from_iban'
    assert saved['candidates']['id_1']['reasons'] == [{'reason': 'partner_from_iban', 'partner_id': 20}]
    assert outcome.detail['lines'][0]['status'] == 'reconciled_jev'


def test_no_reference_no_partner_blocks_line_and_asks_client(tmp_path):
    items, moves = build([invoice(1, '2026114')])
    client = FakeOdoo([line(1, 'VIREMENT')], items, moves)
    jev = FakeJev(lambda s, q: pytest.fail('no candidates: no Jev call'))
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    assert outcome.status == 'passes'
    assert outcome.detail['lines'][0]['status'] == 'unmatched_no_candidates'
    [observation] = outcome.observations
    assert observation.audience == 'client' and 'Which invoice does it pay' in observation.text
    assert observation.item == 'bank.pdf p.1 line 1' and '-1171.0 EUR' in observation.text


def test_line_naming_a_draft_invoice_is_not_a_client_question(tmp_path):
    """Live run 1: the statement paid the invoice of the same mail, which post books
    as a draft; Odoo cannot match a draft, so the client was asked which invoice it pays."""
    drafts = [{'id': 5, 'ref': 'SYN-2026-0042', 'name': '/', 'partner_id': [20, 'Papeterie']},
              {'id': 6, 'ref': 'SYN-2026-004', 'name': '/', 'partner_id': [21, 'Other']}]
    client = FakeOdoo([line(1, 'SEPA transfer to Papeterie SYN-2026-0042', amount=-468.0),
                       line(2, 'Account maintenance fee October', amount=-12.5, n=2)], drafts=drafts)
    jev = FakeJev(lambda s, q: pytest.fail('no candidates: no Jev call'))
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    assert outcome.status == 'passes'
    first, second = outcome.detail['lines']
    assert first['status'] == 'unmatched_invoice_draft' and first['drafts'] == [5]
    assert second['status'] == 'unmatched_no_candidates'
    draft, fee = outcome.observations
    assert draft.audience == 'info' and 'SYN-2026-0042' in draft.text and 'draft' in draft.text
    assert fee.audience == 'client' and 'Which invoice does it pay' in fee.text
    assert len([c for c in client.calls if c[:2] == ('account.move', 'search_read')]) == 1   # loaded once


def test_without_jev_key_leftovers_are_review_observations(tmp_path, monkeypatch):
    monkeypatch.delenv('EISLEDGER_JEV_KEY_FILE', raising=False)
    items, moves = build([invoice(1, '2026114')])
    client = FakeOdoo([line(1, 'FACT 2026114')], items, moves)
    outcome = reconcile.run(context(tmp_path, client))
    assert outcome.status == 'passes' and outcome.detail['jev'].startswith('unavailable')
    assert outcome.detail['lines'][0]['status'] == 'unmatched_jev_unavailable'
    assert outcome.observations[0].audience == 'review'


def test_apply_refused_is_blocked_with_reason(tmp_path):
    items, moves = build([invoice(1, '2026114')])
    client = FakeOdoo([line(1, 'FACT 2026114')], items, moves, refuse_selected={1})
    jev = FakeJev(lambda s, q: {'match': {'type': 'choice', 'choice': 'id_1', 'confidence': .9,
                                          'probabilities': {k: 0 for k in q['match']['criteria']}}})
    outcome = reconcile.run(context(tmp_path, client), jev=jev)
    row = outcome.detail['lines'][0]
    assert row['status'] == 'blocked' and row['reason'] == 'native_plan_incomplete'
    assert outcome.observations[0].audience == 'review'


def test_one_blocked_line_does_not_stop_others(tmp_path):
    items, moves = build([invoice(1, '2026114')])
    client = FakeOdoo([line(1, 'VIREMENT', n=1), line(2, 'FACT 2026114', n=2)], items, moves,
                      rules={2: {'status': 'reconciled_native'}})
    outcome = reconcile.run(context(tmp_path, client), jev=None)
    assert [r['status'] for r in outcome.detail['lines']] == ['unmatched_no_candidates', 'reconciled_rules']


def test_missing_addon_blocks_story(tmp_path):
    client = FakeOdoo([line(1, 'FACT 2026114')], rules={1: 'raise'})
    outcome = reconcile.run(context(tmp_path, client), jev=None)
    assert outcome.status == 'blocked' and 'automatic matching did not run' in outcome.reason


def test_invalid_jev_choice_is_an_error_line_not_a_crash(tmp_path):
    items, moves = build([invoice(1, '2026114')])
    client = FakeOdoo([line(1, 'FACT 2026114')], items, moves)
    calls = []

    def transport(body, key):
        calls.append((body, key))
        criteria = body['questions']['match']['criteria']
        return {'model': 'jev-1.13.0', 'usage': {'input_tokens': 3, 'output_tokens': 1},
                'answers': {'match': {'type': 'choice', 'choice': 'MULTIPLE', 'confidence': .9,
                                      'probabilities': {k: 1 / len(criteria) for k in criteria}}}}
    outcome = reconcile.run(context(tmp_path, client), jev=Jev('secret', transport))
    assert outcome.detail['lines'][0]['status'] == 'jev_error'
    assert not client.called('eisledger_reconcile_selected')
    assert calls[0][1] == 'secret' and calls[0][0]['model'] == 'jev-1.13.0'
    for path in (tmp_path / 'job').rglob('*.json'):
        assert 'secret' not in path.read_text()


# ---------------------------------------------------------------- jev

def test_jev_packet_sends_boolean_as_noul_and_validates():
    sent = []

    def transport(body, key):
        sent.append(body)
        return {'model': 'jev-1.13.0', 'usage': {'input_tokens': 1, 'output_tokens': 1},
                'answers': {'a': {'type': 'noul', 'noul': .7},
                            'b': {'type': 'choice', 'choice': 'NONE', 'confidence': .6,
                                  'probabilities': {'NONE': .6, 'AMBIGUOUS': .3, 'id_1': .1}}}}
    questions = {'a': jev_module.boolean_question('?', 'y', 'n'),
                 'b': jev_module.choice_question('?', {'id_1': 'x'})}
    result = Jev('k', transport).ask({'item': 1}, questions)
    assert sent[0]['questions']['a']['type'] == 'noul' and questions['a']['type'] == 'boolean'
    assert result['answers']['a'] == {'type': 'boolean', 'probability': .7}
    assert result['answers']['b']['choice'] == 'NONE'


@pytest.mark.parametrize('bad', [
    {'model': 'other'},
    {'model': 'jev-1.13.0', 'answers': {}, 'usage': {'input_tokens': 1, 'output_tokens': 1}},
    {'model': 'jev-1.13.0', 'usage': {'input_tokens': 1, 'output_tokens': 1},
     'answers': {'q': {'type': 'choice', 'choice': 'X', 'confidence': 1, 'probabilities': {'NONE': .5, 'AMBIGUOUS': .5}}}},
    {'model': 'jev-1.13.0', 'usage': {'input_tokens': 1, 'output_tokens': 1},
     'answers': {'q': {'type': 'choice', 'choice': 'NONE', 'confidence': 1, 'probabilities': {'NONE': .9, 'AMBIGUOUS': .5}}}},
])
def test_jev_rejects_answers_outside_the_listed_keys(bad):
    with pytest.raises(JevError):
        validate({'q': jev_module.choice_question('?', {})}, bad)


def test_large_state_is_compacted_losslessly():
    rows = [{'ref': f'R{i}', 'residual': str(i)} for i in range(3000)]
    body = Jev('k', lambda b, k: b).packet({'rows': rows}, {'q': jev_module.choice_question('?', {})})
    assert body['state']['evidence']['rows']['$columns'] == ['ref', 'residual']
    assert body['state']['evidence']['rows']['$rows'][5] == ['R5', '5']


def test_key_file_must_be_private(tmp_path):
    key = tmp_path / 'jev.key'
    assert load_key({})[0] is None
    assert load_key({'EISLEDGER_JEV_KEY_FILE': str(key)})[0] is None
    key.write_text('abc\n')
    os.chmod(key, 0o644)
    assert load_key({'EISLEDGER_JEV_KEY_FILE': str(key)})[0] is None
    os.chmod(key, 0o600)
    assert load_key({'EISLEDGER_JEV_KEY_FILE': str(key)}) == ('abc', '')
    link = tmp_path / 'link.key'
    link.symlink_to(key)
    assert load_key({'EISLEDGER_JEV_KEY_FILE': str(link)})[0] is None
    assert 'abc' not in repr(Jev('abc'))
