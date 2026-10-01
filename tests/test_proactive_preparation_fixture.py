"""Pure fixture checks: no containers, network, real ledger or paid jobs."""
import importlib.util
from pathlib import Path
import sys
import pytest


def fixture_module():
    directory = Path(__file__).resolve().parents[1] / 'acceptance'
    sys.path.insert(0, str(directory))
    try:
        spec = importlib.util.spec_from_file_location('proactive_fixture', directory / 'proactive_preparation.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(directory))


def test_progressive_fixture_keeps_oracle_and_registry_answer_out_of_discovery():
    m = fixture_module()
    docs, stages, oracle = m.build_fixture('a' * 24)
    assert m.RCS not in stages[0][1] and stages[0][2] == []
    assert m.NAME in stages[0][1]
    assert 'P2.pdf' not in stages[1][2] and stages[2][2] == ['P2.pdf']
    assert stages[3][2] == ['closing.pdf']
    for _, text, names in stages[1:]:
        assert not any(term in text.lower() for term in ['tva', 'filing', 'generate', 'bilan', 'review'])
        assert all(name in docs for name in names)
    assert oracle['q4']['vat_payable'] == '425.00'
    assert oracle['year']['bank'] == '33925.00'
    assert len(oracle['invoices']) == 4
    assert all(b'TEST / SIMULATION' in data for data in docs.values())
    assert b'Synthetic declarant matricule: 20250000000' in docs['context.pdf']
    assert b'not a real registration or mandate' in docs['context.pdf']


def test_pdf_has_consistent_xref_and_no_active_content():
    m = fixture_module()
    data = m.pdf(['Synthetic invoice', 'Net EUR 1000.00; VAT EUR 170.00'])
    xref = int(data.split(b'startxref\n')[1].splitlines()[0])
    assert data[xref:].startswith(b'xref\n')
    assert data.endswith(b'%%EOF\n')
    assert b'/JavaScript' not in data and b'/EmbeddedFile' not in data
    assert data == m.pdf(['Synthetic invoice', 'Net EUR 1000.00; VAT EUR 170.00'])


@pytest.mark.parametrize('registry,passed', [(False, False), ('', False),
    ('B831970', False), ('prefix B83197 suffix', False), ('B83197', True), ('b 83197', True)])
def test_discovery_requires_exact_persisted_rcs(registry, passed):
    m = fixture_module()
    step = {'research_command_observed': True, 'rcs_in_workspace': True,
            'result': {'reply': {'body': 'RCS B83197 verified'}},
            'odoo': {'company': [{'name': m.NAME, 'company_registry': registry}], 'moves': []}}
    checks = m.discovery_checks(step, m.NAME, m.RCS)
    assert checks['rcs_persisted'] is passed
    assert all(value for key, value in checks.items() if key != 'rcs_persisted')


def test_discovery_checks_each_independent_boundary():
    import copy
    m = fixture_module()
    good = {'research_command_observed': True, 'rcs_in_workspace': True,
            'odoo': {'company': [{'name': m.NAME, 'company_registry': m.RCS}], 'moves': []}}
    assert all(m.discovery_checks(good, m.NAME, m.RCS).values())
    for field in ('research_command_observed', 'rcs_in_workspace'):
        bad = copy.deepcopy(good); bad[field] = False
        assert not all(m.discovery_checks(bad, m.NAME, m.RCS).values())
    for companies in ([], good['odoo']['company'] * 2,
                      [{'name': 'Different company', 'company_registry': m.RCS}]):
        bad = copy.deepcopy(good); bad['odoo']['company'] = companies
        assert not all(m.discovery_checks(bad, m.NAME, m.RCS).values())
    bad = copy.deepcopy(good); bad['odoo']['moves'] = [{'id': 1}]
    assert not m.discovery_checks(bad, m.NAME, m.RCS)['no_accounting_entries']


def test_agent_identity_instructions_require_write_and_read_back():
    policy = (Path(__file__).resolve().parents[1] / 'agent_context/AGENTS.md').read_text()
    ownership = policy.split('## Company-field ownership', 1)[1]
    assert 'RCS registration number to `company_registry`' in ownership
    assert 'Read back `name` and `company_registry`' in ownership
    assert 'never replace an established legal entity' in ownership
    assert 'do not fill unsupported fields' in ownership


def test_invoice_oracle_fails_missing_duplicate_and_wrong_amounts():
    m = fixture_module()
    _, _, oracle = m.build_fixture('b' * 24)
    moves = [{'name': '/', 'ref': i['number'], 'move_type': 'out_invoice' if i['kind'] == 'sale' else 'in_invoice',
              'amount_total': i['gross'], 'amount_tax': i['vat']} for i in oracle['invoices']]
    assert m.compare_invoice_oracle({'moves': moves}, oracle)['passed']
    assert not m.compare_invoice_oracle({'moves': moves[:-1]}, oracle)['passed']
    assert not m.compare_invoice_oracle({'moves': moves + [moves[0]]}, oracle)['passed']
    moves[0]['amount_total'] = '999.00'
    assert not m.compare_invoice_oracle({'moves': moves}, oracle)['passed']


def test_invoice_oracle_accepts_evidenced_full_reversal_and_replacement():
    m = fixture_module()
    _, _, oracle = m.build_fixture('c' * 24)
    moves = [{'id': n, 'state': 'posted', 'name': '/', 'ref': i['number'],
              'move_type': 'out_invoice' if i['kind'] == 'sale' else 'in_invoice',
              'amount_total': i['gross'], 'amount_tax': i['vat']} for n, i in enumerate(oracle['invoices'], 1)]
    original = moves[1]
    moves.append({**original, 'id': 5, 'move_type': 'in_refund', 'reversed_entry_id': [original['id'], 'original']})
    moves.append({**original, 'id': 6, 'ref': original['ref'] + '-CORRECTED'})
    assert m.compare_invoice_oracle({'moves': moves}, oracle)['passed']
    moves[-2]['amount_total'] = '1.00'
    assert not m.compare_invoice_oracle({'moves': moves}, oracle)['passed']


def test_observed_nine_month_quarter_is_rejected_without_weakening_contract():
    from eisledger.contracts import Preparation
    row = dict(kind='tva_periodic', scope='Q1-Q3_simulation', date_from='2025-01-01',
               date_to='2025-09-30', period_basis='calendar_quarter', purpose='draft',
               correction_reference=None, state='needs_input', trigger='historical_check',
               assessment='Prior filing evidence missing', blockers=[], checks=[], artifacts=[])
    with pytest.raises(ValueError, match='exact calendar quarter'):
        Preparation.model_validate(row)
    for start, end in [('2025-01-01', '2025-03-31'), ('2025-04-01', '2025-06-30'), ('2025-07-01', '2025-09-30')]:
        Preparation.model_validate({**row, 'date_from': start, 'date_to': end})
