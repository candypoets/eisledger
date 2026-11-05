import json

from eisledger import report_refresh
from eisledger.pipeline.story import StoryContext
from eisledger.pipeline.stories import close


def context(tmp_path, client):
    job_dir = tmp_path / 'job'
    job_dir.mkdir()
    workspace = tmp_path / 'ws'
    workspace.mkdir()
    return StoryContext(job_dir=job_dir, workspace=workspace, job={'id': 'j1'}, client=client)


class SettleOnly:
    """Odoo answering only settle(); no reports means nothing to download."""

    def __init__(self, blockers):
        self.blockers = blockers
        self.calls = []

    def execute_kw(self, model, method, args, kwargs=None):
        self.calls.append((model, method, args, kwargs))
        assert (method, kwargs) == ('settle', {'include_current': True})
        return {'reports': [], 'blockers': self.blockers, 'external_authority': False}


def test_mock_mode_passes(tmp_path):
    outcome = close.run(context(tmp_path, None))
    assert outcome.status == 'passes' and outcome.detail['filing_preparations'] == []


def test_regime_unknown_asks_client_through_real_refresh(tmp_path):
    client = SettleOnly([
        {'owner': 'configuration', 'reason': 'native_vat_filing_frequency_not_configured', 'model': 'lu.vat.declaration'},
        {'owner': 'configuration', 'reason': 'native_vat_filing_frequency_not_configured', 'model': 'lu.annual.vat.declaration'},
        {'owner': 'agent', 'reason': 'posted_activity_outside_financial_year', 'model': 'lu.annual.accounts'}])
    ctx = context(tmp_path, client)
    outcome = close.run(ctx)
    assert outcome.status == 'passes'
    assert [m for _, m, *_ in client.calls] == ['settle']           # nothing prepared or submitted
    client_obs = [o for o in outcome.observations if o.audience == 'client']
    assert len(client_obs) == 1 and client_obs[0].item == 'VAT filing regime'
    review = [o for o in outcome.observations if o.audience == 'review']
    assert len(review) == 1 and 'posted_activity_outside_financial_year' in review[0].text
    assert outcome.detail['refresh']['state'] == 'blocked'
    assert outcome.detail['filing_preparations'] == []
    assert json.loads((ctx.job_dir / 'automatic-report-refresh.json').read_text())['state'] == 'blocked'


def test_every_gap_is_an_observation_and_clean_drafts_are_info(tmp_path, monkeypatch):
    preparations = [{'kind': 'tva_periodic', 'date_from': '2026-01-01'}]
    refreshed = {'state': 'partial', 'model_review_requested': False,
        'reports': [
            {'kind': 'vat', 'model': 'lu.vat.declaration', 'record_id': 3,
             'scope': {'period_start': '2026-01-01', 'period_end': '2026-03-31'}, 'blockers': []},
            {'kind': 'year_end', 'model': 'lu.annual.accounts', 'record_id': 4,
             'scope': {'period_start': '2026-01-01', 'period_end': '2026-12-31'},
             'blockers': [{'owner': 'review', 'reason': 'unmapped_code'}]}],
        'blockers': [{'owner': 'capability', 'reason': 'native_report_model_missing', 'model': 'lu.annual.vat.declaration'}],
        'export_errors': [{'model': 'lu.vat.declaration', 'record_id': 3, 'reason': 'native_report_export_failed'}],
        'delivery_failures': [
            {'model': 'lu.annual.vat.declaration', 'reason': 'native_report_model_missing'},   # same as the blocker
            {'model': 'lu.annual.accounts', 'record_id': 4, 'reason': 'native_working_pdf_unavailable'}]}
    seen = {}

    def fake(client, workspace, job_id, result):
        seen.update(job_id=job_id, result=dict(result))
        result['filing_preparations'] = preparations
        return refreshed, []

    monkeypatch.setattr(report_refresh, 'refresh_reports', fake)
    outcome = close.run(context(tmp_path, object()))
    assert seen == {'job_id': 'j1', 'result': {'filing_preparations': []}}
    assert outcome.detail == {'filing_preparations': preparations, 'refresh': refreshed}
    by = [(o.audience, o.item) for o in outcome.observations]
    assert ('info', 'VAT return 2026-01-01..2026-03-31') in by
    assert ('review', 'year-end accounts 2026-01-01..2026-12-31') in by
    assert ('review', 'lu.annual.vat.declaration') in by
    assert ('review', 'lu.vat.declaration #3') in by
    assert ('review', 'lu.annual.accounts #4') in by
    assert len(by) == 5                                          # duplicate model gap listed once


def test_settle_failure_blocks_with_observation(tmp_path, monkeypatch):
    def broken(*args):
        raise RuntimeError('settle crashed')

    monkeypatch.setattr(report_refresh, 'refresh_reports', broken)
    outcome = close.run(context(tmp_path, object()))
    assert outcome.status == 'blocked'
    assert outcome.observations[0].audience == 'review' and 'settle crashed' in outcome.observations[0].text
