import json
import sys
from eisledger import odoo_cli
from eisledger.workbench_help import help_contract, TOPICS
from eisledger.accounting_workbench import transport_contract


def test_helper_discovery_and_exact_schema_need_no_authentication_or_rpc(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'workbench-help', 'apply'])
    def forbidden(*args, **kwargs):
        raise AssertionError('Contract discovery must not authenticate or mutate')
    monkeypatch.setattr(odoo_cli, '_client', forbidden)
    monkeypatch.setattr(odoo_cli, '_recorded_client', forbidden)
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result['request_schema'] == transport_contract().operation_schema()
    operation = result['request_schema']['properties']['operations']['items']
    assert set(operation['properties']['steps']['items']['required']) == {'id','model','method','args','kwargs'}
    assert operation['properties']['verify']['minItems'] == 1


def test_each_contract_is_bounded_and_unknown_topics_are_not_silently_classified():
    for topic in TOPICS:
        value = help_contract(topic)
        assert len(json.dumps(value).encode()) < 8000
    assert set(help_contract()['topics']) == set(TOPICS)
