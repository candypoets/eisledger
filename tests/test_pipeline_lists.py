import ast
from pathlib import Path

from eisledger.pipeline.lists import TIME_CODES

ENGINE = Path(__file__).resolve().parents[1] / 'odoo_addons/eisledger_lu_payroll/models/lu_engine.py'


def test_time_codes_match_payroll_engine():
    tree = ast.parse(ENGINE.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'LU_TIME_COMPONENT_CODES':
            engine = {element.value for element in node.value.args[0].elts}
            break
    else:
        raise AssertionError('LU_TIME_COMPONENT_CODES not found')
    assert TIME_CODES == engine


class _Client:
    def __init__(self, regime):
        self.regime, self.calls = regime, []

    def execute_kw(self, model, method, args, kwargs=None):
        self.calls.append((model, method, args))
        if method == 'search_read':
            return [{'id': 1, 'l10n_lu_vat_filing_regime': self.regime}]
        return True


def _company(tmp_path, value):
    import json
    (tmp_path / 'results').mkdir()
    (tmp_path / 'results' / 'company.json').write_text(json.dumps(
        {'facts': {'vat_regime': {'value': value, 'evidence': {'file': 'a.pdf', 'page': 1}}}}))


def test_company_regime_written_only_when_unknown(tmp_path):
    from eisledger.pipeline.company_facts import apply
    _company(tmp_path, 'quarterly')
    client = _Client('unknown')
    [obs] = apply(client, tmp_path)
    assert obs.audience == 'info'
    assert client.calls[-1] == ('res.company', 'write', [[1], {'l10n_lu_vat_filing_regime': 'quarterly'}])


def test_company_regime_conflict_kept_for_review(tmp_path):
    from eisledger.pipeline.company_facts import apply
    _company(tmp_path, 'annual')
    client = _Client('monthly')
    [obs] = apply(client, tmp_path)
    assert obs.audience == 'review'
    assert all(call[1] != 'write' for call in client.calls)
    assert apply(None, tmp_path) == []
