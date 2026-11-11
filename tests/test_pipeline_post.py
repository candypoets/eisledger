import json

from eisledger.pipeline.accounts import AccountMap, free_code, placed_on_leaf
from eisledger.pipeline.story import StoryContext
from eisledger.pipeline.stories import post


class FakeOdoo:
    """Records execute_kw calls; a tiny in-memory store with Odoo-like domains.
    amount_total for a new move comes from `totals` (what Odoo would compute)."""

    def __init__(self, records=None, totals=None, refuse=None):
        self.records = {model: [dict(r) for r in rows] for model, rows in (records or {}).items()}
        self.totals = totals or {}
        self.refuse = refuse or {}
        self.calls = []
        self.next_id = 1000

    def _match(self, row, domain):
        for field, op, value in domain:
            actual = row.get(field)
            if isinstance(actual, list) and len(actual) == 2 and isinstance(actual[0], int):
                actual = actual[0]
            if op == '=' and not (actual == value or (value is False and not actual)):
                return False
            if op == '!=' and actual == value:
                return False
            if op == 'in' and actual not in value:
                return False
            if op == '=ilike' and str(actual or '').lower() != str(value).lower():
                return False
        return True

    def execute_kw(self, model, method, args, kwargs=None):
        kwargs = kwargs or {}
        self.calls.append((model, method, args, kwargs))
        if (model, method) in self.refuse:
            raise RuntimeError(self.refuse[(model, method)])
        rows = self.records.setdefault(model, [])
        if method in ('search', 'search_read'):
            found = [r for r in rows if self._match(r, args[0])]
            if method == 'search':
                return [r['id'] for r in found]
            return [{k: v for k, v in r.items() if k in kwargs.get('fields', r) or k == 'id'} for r in found]
        if method == 'read':
            return [{k: r.get(k) for k in ['id', *args[1]]} for r in rows if r['id'] in args[0]]
        if method == 'create':
            self.next_id += 1
            row = {'id': self.next_id, **args[0]}
            if model == 'account.move':
                row.update(state='draft', amount_total=self.totals.get(row['ref'], 0.0))
            if model == 'account.journal' and row.get('bank_acc_number'):
                self.next_id += 1
                self.records.setdefault('res.partner.bank', []).append({'id': self.next_id,
                    'sanitized_acc_number': ''.join(c for c in row['bank_acc_number'] if c.isalnum()).upper()})
                row['bank_account_id'] = self.next_id
            if model == 'account.bank.statement':
                for command in row.get('line_ids', []):
                    self.next_id += 1
                    self.records.setdefault('account.bank.statement.line', []).append(
                        {'id': self.next_id, 'statement_id': row['id'], **command[2]})
            rows.append(row)
            return row['id']
        if model == 'account.move' and method == 'action_post':
            for row in rows:
                if row['id'] in args[0]:
                    row['state'] = 'posted'
            return False
        if model == 'account.journal' and method == 'set_bank_account':
            self.next_id += 1
            self.records.setdefault('res.partner.bank', []).append(
                {'id': self.next_id, 'sanitized_acc_number': args[1]})
            for row in rows:
                if row['id'] in args[0]:
                    row['bank_account_id'] = self.next_id
            return None
        raise AssertionError(f'unexpected call {model}.{method}')

    def created(self, model):
        return [call for call in self.calls if call[:2] == (model, 'create')]


ACCOUNTS = [
    {'id': 1, 'code': '612230', 'name': 'Rent', 'lu_pcn_code': False, 'lu_default_pcn_code': False, 'deprecated': False},
    {'id': 2, 'code': '615000', 'name': 'Custom', 'lu_pcn_code': '61223', 'lu_default_pcn_code': False, 'deprecated': False},
    {'id': 3, 'code': '606100', 'name': 'Old', 'lu_pcn_code': False, 'lu_default_pcn_code': False, 'deprecated': True},
]


def invoice(number='W-114', total='119.00', pcn='61223', vat='LU12345678', direction='purchase'):
    return {'attachment': 'weber.pdf', 'kind': 'invoice', 'observations': [], 'work': {
        'direction': direction, 'number': number, 'date': '2026-03-04',
        'partner': {'name': 'Weber SARL', 'vat': vat}, 'currency': 'EUR', 'total': total,
        'lines': [{'description': 'Rent March', 'pcn': pcn, 'tax_id': 23, 'amount': '100.00',
                   'source': {'file': 'weber.pdf', 'page': 1}}],
        'source': {'file': 'weber.pdf', 'page': 1}}}


def statement(iban='LU28 0019 4006 4475 0000', currency='EUR'):
    return {'attachment': 'bank.pdf', 'kind': 'bank_statement', 'observations': [], 'work': {
        'iban': iban, 'currency': currency, 'pages': [{'page': 1, 'opening': '10.00', 'closing': '5.00', 'lines': [
            {'date': '2026-03-02', 'amount': '-7.00', 'label': 'Card', 'counterparty': 'Shop', 'nature': 'unknown'},
            {'date': '2026-03-03', 'amount': '2.00', 'label': 'Refund', 'nature': 'unknown'}]}, {'page': 2, 'lines': []}]}}


def context(tmp_path, results, client, attachments=()):
    job_dir = tmp_path / 'job'
    (job_dir / 'results').mkdir(parents=True)
    for name, data in results.items():
        (job_dir / 'results' / f'{name}.json').write_text(json.dumps(data))
    workspace = tmp_path / 'ws'
    workspace.mkdir()
    for name, content in attachments:
        (workspace / name).write_bytes(content)
    return StoryContext(job_dir=job_dir, workspace=workspace, job={'id': 'j1', 'message': {'attachments': []}}, client=client)


def base_records(**extra):
    return {'account.account': ACCOUNTS, 'res.currency': [{'id': 1, 'name': 'EUR'}],
            'res.partner': [{'id': 7, 'name': 'Weber SARL', 'vat': 'LU12345678', 'parent_id': False}], **extra}


# ---------------------------------------------------------------- leaf mapping

def test_override_wins_over_code_and_deprecated_is_ignored():
    assert [a['id'] for a in placed_on_leaf(ACCOUNTS, '61223')] == [2, 1]
    assert placed_on_leaf(ACCOUNTS, '6061') == []          # only a deprecated account sits there


def test_zero_padded_code_and_free_code():
    accounts = [{'id': 1, 'code': '612230'}, {'id': 2, 'code': '606100', 'deprecated': True}]
    assert [a['id'] for a in placed_on_leaf(accounts, '61223')] == [1]
    assert placed_on_leaf(accounts, '6122') == []          # 612230 is not 6122 + zeros
    assert free_code(accounts, '6061') == '6061000'         # deprecated codes stay taken
    assert free_code(accounts, '61224') == '612240'


def test_account_map_creates_leaf_plus_zeros(tmp_path):
    client = FakeOdoo(base_records())
    mapping = AccountMap(client, {'61224': 'Rent of machinery'})
    new = mapping.account_for('61224')
    assert client.created('account.account')[0][2][0] == {'code': '612240', 'name': 'Rent of machinery', 'account_type': 'expense'}
    assert mapping.account_for('61224') == new                # second call reuses, no second create
    assert len(client.created('account.account')) == 1
    assert mapping.account_for('61223') == 2                   # the override account


# ---------------------------------------------------------------- invoices

def test_mock_mode_and_no_results_pass(tmp_path):
    assert post.run(context(tmp_path, {}, None)).status == 'passes'
    outcome = post.run(context(tmp_path / 'b', {}, FakeOdoo()))
    assert outcome.status == 'passes' and outcome.observations == []


def test_equal_total_is_confirmed_with_attachment(tmp_path):
    client = FakeOdoo(base_records(), totals={'W-114': 119.0})
    ctx = context(tmp_path, {'weber.pdf': invoice()}, client, [('weber.pdf', b'%PDF-1')])
    outcome = post.run(ctx)
    assert outcome.status == 'passes'
    assert outcome.detail['invoices'][0]['state'] == 'posted'
    assert client.records['account.move'][0]['state'] == 'posted'      # Odoo confirmed it
    (move,) = client.created('account.move')
    values = move[2][0]
    assert values['move_type'] == 'in_invoice' and values['partner_id'] == 7 and values['ref'] == 'W-114'
    line = values['invoice_line_ids'][0][2]
    assert line['account_id'] == 2 and line['tax_ids'] == [(6, 0, [23])] and line['price_unit'] == '100.00'
    assert 'amount_total' not in values
    assert client.created('ir.attachment')[0][2][0]['res_model'] == 'account.move'
    assert [o.audience for o in outcome.observations] == ['info']
    assert 'confirmed' in outcome.observations[0].text


def test_odoo_refusing_to_confirm_keeps_the_draft_for_review(tmp_path):
    client = FakeOdoo(base_records(), totals={'W-114': 119.0}, refuse={('account.move', 'action_post'): 'lock date'})
    outcome = post.run(context(tmp_path, {'weber.pdf': invoice()}, client))
    assert outcome.detail['invoices'][0]['state'] == 'confirm_refused'
    (obs,) = outcome.observations
    assert obs.audience == 'review' and 'lock date' in obs.text
    assert client.records['account.move'][0]['state'] == 'draft'


def test_an_earlier_equal_draft_is_confirmed_on_the_next_run(tmp_path):
    client = FakeOdoo(base_records(**{'account.move': [{'id': 50, 'move_type': 'in_invoice', 'partner_id': 7,
        'ref': 'W-114', 'state': 'draft', 'amount_total': 119.0}]}))
    outcome = post.run(context(tmp_path, {'weber.pdf': invoice()}, client))
    row = outcome.detail['invoices'][0]
    assert (row['state'], row['created']) == ('posted', False) and client.created('account.move') == []


def test_unequal_total_keeps_draft_with_review_observation(tmp_path):
    client = FakeOdoo(base_records(), totals={'W-114': 117.0})
    outcome = post.run(context(tmp_path, {'weber.pdf': invoice()}, client))
    assert outcome.detail['invoices'][0]['state'] == 'total_mismatch'
    (obs,) = outcome.observations
    assert obs.audience == 'review' and '119.00' in obs.text
    assert client.records['account.move'][0]['state'] == 'draft'
    assert not [c for c in client.calls if c[1] == 'action_post']


def test_rerun_does_not_duplicate_move_or_attachment(tmp_path):
    client = FakeOdoo(base_records(), totals={'W-114': 119.0})
    ctx = context(tmp_path, {'weber.pdf': invoice()}, client, [('weber.pdf', b'%PDF-1')])
    post.run(ctx)
    again = post.run(ctx)
    assert len(client.created('account.move')) == 1
    assert len(client.created('ir.attachment')) == 1
    # The first run confirmed it; the second finds the posted number and books nothing.
    assert again.detail['invoices'][0]['state'] == 'already_posted'


def test_posted_number_is_not_duplicated(tmp_path):
    client = FakeOdoo(base_records(**{'account.move': [{'id': 50, 'move_type': 'in_invoice', 'partner_id': 7,
        'ref': 'W-114', 'state': 'posted', 'amount_total': 119.0}]}))
    outcome = post.run(context(tmp_path, {'weber.pdf': invoice()}, client))
    assert client.created('account.move') == []
    assert outcome.detail['invoices'][0]['state'] == 'already_posted'
    assert outcome.observations[0].audience == 'review'


def test_new_partner_and_new_leaf_account_are_created(tmp_path):
    client = FakeOdoo(base_records(), totals={'S-1': 50.0})
    result = invoice(number='S-1', total='50', pcn='70610', vat='', direction='sale')
    result['work']['partner'] = {'name': 'Client SA'}
    post.run(context(tmp_path, {'s.pdf': result}, client))
    assert client.created('res.partner')[0][2][0] == {'name': 'Client SA', 'is_company': True}
    assert client.created('account.account')[0][2][0]['code'] == '706100'
    assert client.created('account.account')[0][2][0]['account_type'] == 'income'
    assert client.created('account.move')[0][2][0]['move_type'] == 'out_invoice'


def test_odoo_refusal_becomes_observation(tmp_path):
    client = FakeOdoo(base_records(), refuse={('account.move', 'create'): 'tax not allowed'})
    outcome = post.run(context(tmp_path, {'weber.pdf': invoice()}, client))
    assert outcome.status == 'passes'
    assert outcome.detail['invoices'][0]['state'] == 'observation'
    assert 'tax not allowed' in outcome.observations[0].text


# ---------------------------------------------------------------- statements

def bank_records():
    return base_records(**{'res.partner.bank': [{'id': 4, 'sanitized_acc_number': 'LU280019400644750000'}],
        'account.journal': [{'id': 9, 'type': 'bank', 'bank_account_id': 4, 'currency_id': False}],
        'res.company': [{'id': 1, 'currency_id': [1, 'EUR']}]})


def test_statement_imported_once_with_import_keys(tmp_path):
    client = FakeOdoo(bank_records())
    ctx = context(tmp_path, {'bank.pdf': statement()}, client, [('bank.pdf', b'statement-bytes')])
    outcome = post.run(ctx)
    (create,) = client.created('account.bank.statement')
    values, kwargs = create[2][0], create[3]
    assert kwargs['context'] == {'eisledger_defer_rules': True}
    assert values['balance_start'] == '10.00' and values['balance_end_real'] == '5.00'
    lines = [command[2] for command in values['line_ids']]
    assert [line['amount'] for line in lines] == ['-7.00', '2.00']
    assert {line['journal_id'] for line in lines} == {9}
    assert len({line['eisledger_import_key'] for line in lines}) == 2
    assert outcome.detail['statements'][0]['state'] == 'ok'
    post.run(ctx)
    assert len(client.created('account.bank.statement')) == 1      # rerun: already imported


def test_statement_for_an_unknown_account_gets_a_new_bank_journal(tmp_path):
    client = FakeOdoo(bank_records())   # the only journal already holds another account
    outcome = post.run(context(tmp_path, {'bank.pdf': statement(iban='LU99 0000 0000 0000 0000')}, client))
    (created,) = client.created('account.journal')
    assert created[2][0] == {'name': 'Bank LU99 0000 0000 0000 0000', 'type': 'bank',
                             'bank_acc_number': 'LU99 0000 0000 0000 0000'}   # code and ledger account: Odoo's
    journal_id = client.records['account.journal'][-1]['id']
    lines = [c[2] for c in client.created('account.bank.statement')[0][2][0]['line_ids']]
    assert {line['journal_id'] for line in lines} == {journal_id}
    assert [o.audience for o in outcome.observations] == ['review', 'info']     # never the client
    assert 'was created' in outcome.observations[0].text


def test_statement_with_the_banks_own_number_is_imported(tmp_path):
    """The pack's statements print "Account: SIM-EUR" and no IBAN."""
    result = statement()
    del result['work']['iban']
    result['work']['account_number'] = 'SIM-EUR'
    client = FakeOdoo(bank_records())
    ctx = context(tmp_path, {'bank.pdf': result}, client)
    post.run(ctx)
    assert client.created('account.journal')[0][2][0]['bank_acc_number'] == 'SIM-EUR'
    post.run(ctx)                                             # found again by the sanitized number
    assert len(client.created('account.journal')) == 1 and len(client.created('account.bank.statement')) == 1


def test_statement_without_a_number_uses_the_only_bank_journal(tmp_path):
    result = statement()
    del result['work']['iban']
    client = FakeOdoo(bank_records())
    outcome = post.run(context(tmp_path, {'bank.pdf': result}, client))
    assert client.created('account.journal') == []
    assert outcome.detail['statements'][0]['journal_id'] == 9


def test_statement_without_a_number_and_no_journal_creates_one(tmp_path):
    result = statement()
    del result['work']['iban']
    records = bank_records()
    records['account.journal'], records['res.partner.bank'] = [], []
    client = FakeOdoo(records)
    outcome = post.run(context(tmp_path, {'bank.pdf': result}, client))
    assert client.created('account.journal')[0][2][0] == {'name': 'Bank', 'type': 'bank'}
    assert len(client.created('account.bank.statement')) == 1
    assert outcome.observations[0].audience == 'review'


def test_statement_without_a_number_and_several_journals_is_review_not_a_question(tmp_path):
    result = statement()
    del result['work']['iban']
    records = bank_records()
    records['account.journal'].append({'id': 10, 'type': 'bank', 'bank_account_id': False, 'currency_id': False})
    client = FakeOdoo(records)
    outcome = post.run(context(tmp_path, {'bank.pdf': result}, client))
    (obs,) = outcome.observations
    assert obs.audience == 'review' and 'several bank journals' in obs.text
    assert client.created('account.bank.statement') == [] and client.created('account.journal') == []


def test_first_statement_links_the_only_unlinked_bank_journal(tmp_path):
    """A new tenant's bank journal has no bank account yet; the first statement sets it,
    as Odoo's own statement import does, instead of asking the client."""
    records = bank_records()
    records['account.journal'] = [{'id': 9, 'name': 'Bank', 'type': 'bank', 'bank_account_id': False, 'currency_id': False}]
    records['res.partner.bank'] = []
    client = FakeOdoo(records)
    outcome = post.run(context(tmp_path, {'bank.pdf': statement()}, client))
    assert ('account.journal', 'set_bank_account', [[9], 'LU280019400644750000'], {}) in client.calls
    assert outcome.detail['statements'][0]['state'] == 'ok'
    assert len(client.created('account.bank.statement')) == 1
    assert [o.audience for o in outcome.observations] == ['info', 'info']
    assert 'had no bank account yet' in outcome.observations[0].text


def test_statement_gets_its_own_journal_when_several_are_free(tmp_path):
    records = bank_records()
    records['account.journal'] = [{'id': 9, 'type': 'bank', 'bank_account_id': False, 'currency_id': False},
                                  {'id': 10, 'type': 'bank', 'bank_account_id': False, 'currency_id': False}]
    records['res.partner.bank'] = []
    client = FakeOdoo(records)
    outcome = post.run(context(tmp_path, {'bank.pdf': statement()}, client))
    assert len(client.created('account.journal')) == 1 and len(client.created('account.bank.statement')) == 1
    assert 'client' not in [o.audience for o in outcome.observations]


def test_statement_currency_coverage_refusal_is_review(tmp_path):
    client = FakeOdoo(bank_records(), refuse={('account.bank.statement', 'create'): 'foreign_bank_currency_coverage_missing'})
    outcome = post.run(context(tmp_path, {'bank.pdf': statement()}, client))
    assert outcome.observations[0].audience == 'review' and 'ECB' in outcome.observations[0].text
    assert outcome.detail['statements'][0]['state'] == 'observation'
