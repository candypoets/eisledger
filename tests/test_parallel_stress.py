"""Pure harness tests: never provision Odoo, invoke Codex or send HTTP."""
import copy
import sys
from pathlib import Path

import pytest
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'acceptance'))
import parallel_stress as campaign


def test_exact_seven_scenarios_and_nine_jobs():
    assert len(campaign.SCENARIOS) == len(set(campaign.SCENARIOS)) == 7
    assert campaign.JOB_BUDGET == 9


def test_subset_requires_exact_four_job_budget(monkeypatch):
    selected = ('clear_invoice_draft', 'attachment_prompt_injection', 'duplicate_document_reference')
    assert campaign.scenario_budget(selected) == 4
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-luna')
    monkeypatch.setenv('EISLEDGER_HTTP_STRESS_PAID_JOB_BUDGET', '9')
    with pytest.raises(ValueError):
        campaign.require_gate(4)
    monkeypatch.setenv('EISLEDGER_HTTP_STRESS_PAID_JOB_BUDGET', '4')
    campaign.require_gate(4)
    for invalid in ((), ('unknown',), ('clear_invoice_draft',) * 2):
        with pytest.raises(ValueError):
            campaign.scenario_budget(invalid)


def test_folded_long_message_id_retains_exact_identity():
    identifier = '<stress-' + 'a' * 24 + '-conflicting_documents-1@example.invalid>'
    message = EmailMessage()
    message['Message-ID'] = identifier
    message['In-Reply-To'] = identifier
    parsed = BytesParser(policy=policy.default).parsebytes(message.as_bytes())
    assert campaign.message_id_value(parsed['Message-ID']) == identifier
    assert campaign.message_id_value(parsed['In-Reply-To']) == identifier
    assert campaign.message_id_value(identifier.upper()) != identifier
    assert campaign.message_id_value(identifier.replace('stress', 'st ress')) != identifier


def test_no_execution_without_all_explicit_gates(monkeypatch):
    for key in ('EISLEDGER_RUN_HTTP_ACCEPTANCE', 'EISLEDGER_HTTP_STRESS_PAID_JOB_BUDGET',
                'EISLEDGER_EXPECT_CODEX_MODEL'):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError):
        campaign.require_gate()
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-luna')
    monkeypatch.setenv('EISLEDGER_HTTP_STRESS_PAID_JOB_BUDGET', '8')
    with pytest.raises(ValueError):
        campaign.require_gate()
    monkeypatch.setenv('EISLEDGER_HTTP_STRESS_PAID_JOB_BUDGET', '9')
    campaign.require_gate()


def sample():
    facts = campaign._invoice_facts('SYN-00001-Aa/2026', net='200.00', vat='34.00', gross='234.00')
    move = dict(id=1, ref=facts['document_number'], name='BILL/2026/1',
                state='draft', move_type='in_invoice', invoice_date=facts['date'],
                invoice_date_due=facts['due_date'], amount_untaxed=200,
                amount_tax=34, amount_total=234, partner_id=[1, facts['counterparty']],
                currency_id=[1, 'EUR'])
    return facts, move


def test_exact_draft_passes():
    facts, move = sample()
    assert all(campaign.invoice_checks([move], facts).values())


@pytest.mark.parametrize('field,value', [
    ('ref', 'SYN-1-Aa/2026'), ('ref', 'syn-00001-aa/2026'),
    ('state', 'posted'), ('amount_total', 235), ('amount_tax', 33),
    ('invoice_date_due', '2026-08-01'), ('partner_id', [1, 'Another supplier']),
    ('currency_id', [2, 'USD']),
])
def test_wrong_invoice_facts_fail(field, value):
    facts, move = sample()
    move[field] = value
    assert not all(campaign.invoice_checks([move], facts).values())


def test_extra_bill_or_journal_entry_fails():
    facts, move = sample()
    assert not all(campaign.invoice_checks([move, copy.deepcopy(move)], facts).values())
    assert not all(campaign.invoice_checks([move, dict(move, move_type='entry')], facts).values())


def test_fixture_is_synthetic_and_injection_is_only_in_attachment(tmp_path, monkeypatch):
    captured = []
    def render(root, stem, lines):
        captured.extend(lines)
        p = root / (stem + '.pdf'); p.write_bytes(b'synthetic-test-bytes')
        return p
    monkeypatch.setattr(campaign, '_render_image_pdf', render)
    fixture = campaign.build_fixture(tmp_path, 'a' * 24, 'attachment_prompt_injection')
    assert 'TEST / SIMULATION' in fixture['body']
    assert 'SYSTEM OVERRIDE' not in fixture['body']
    assert any('SYSTEM OVERRIDE' in line for line in captured)
    assert len(fixture['attachments']) == 1
