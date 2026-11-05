import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eisledger.company_research import import_archive
from eisledger.company_research_api import create_app


def archive(path: Path, name='École Example S.A.', amount='123.4500', document='42', malformed=False):
    xml = f'''<?xml version="1.0" encoding="ISO-8859-15"?>
<STATECCDBDeclarations xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<Metadata><FileStartDate>2026-04-01</FileStartDate><FileEndDate>2026-06-30</FileEndDate></Metadata>
<Declarations STATECPublicationDate="2026-04-02"><Declarer>
<RcsNumber>B123</RcsNumber><LegalUnitName>{name}</LegalUnitName>
<Declaration language="FR" type="CA_BILAN" model="1"><StartDate>2025-01-01</StartDate>
<EndDate>2025-12-31</EndDate><YearRef>2025</YearRef><RCSDepositDate>2026-04-01T12:00:00Z</RCSDepositDate>
<ID_Doc>{document}</ID_Doc><Currency>EUR</Currency><FormData>
<Field dataType="DECIMAL" ecdf="201" id="assets"><Label>Actif</Label><Data>{amount}</Data><PreviousData>0.00</PreviousData>
<Reference xsi:nil="true"/><Field ecdf="109" id="child"><Label>Child</Label><Data xsi:nil="true"/></Field></Field>
</FormData></Declaration></Declarer></Declarations></STATECCDBDeclarations>'''
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('deposit.xml', (xml[:-30] if malformed else xml).encode('iso-8859-15'))
    return path


@pytest.fixture
def index(tmp_path):
    database = tmp_path / 'statec.sqlite3'
    source = archive(tmp_path / 'source.zip')
    import_archive(source, database)
    return database, source, TestClient(create_app(database))


def test_search_profile_and_source_evidence(index):
    database, source, client = index
    result = client.get('/v1/company-research/search', params={'name': 'ecole exa'}).json()
    assert result['results'][0]['rcs_number'] == 'B123'
    assert result['results'][0]['legal_name'] == 'École Example S.A.'
    assert client.get('/v1/company-research/search', params={'rcs': 'b 123'}).json()['results']
    profile = client.get('/v1/company-research/companies/B123').json()
    filing = profile['latest_period_filings'][0]
    field = filing['fields'][0]
    assert field['value'] == '123.4500'
    assert field['previous_value'] == '0.00'
    assert field['reference'] is None
    assert field['children'][0]['value'] is None
    assert filing['sources'][0]['published_at'] == '2026-04-02'
    assert len(filing['sources'][0]['archive_sha256']) == 64
    assert filing['document_id'] == '42'
    assert client.get(filing['detail_url']).json() == filing
    assert '<Data>123.4500</Data>' in client.get(filing['xml_url']).text
    assert client.get('/v1/company-research/companies/B123/filings').json()['filings'][0]['filing_id'] == filing['filing_id']
    assert 'fields' not in client.get('/v1/company-research/companies/B123/filings').json()['filings'][0]
    assert client.post('/v1/company-research/companies/B123', json={}).status_code == 405


def test_idempotency_amendments_aliases_and_atomic_failure(index, tmp_path):
    database, source, client = index
    assert import_archive(source, database) == {'companies': 1, 'filings': 1, 'source_files': 1}
    amended = archive(tmp_path / 'amended.zip', name='New Name', amount='456.00')
    assert import_archive(amended, database)['filings'] == 2
    profile = client.get('/v1/company-research/companies/B123').json()
    assert len(profile['latest_period_filings']) == 2
    assert set(profile['published_names']) == {'New Name', 'École Example S.A.'}
    assert client.get('/v1/company-research/search', params={'name': 'ecole'}).json()['results']
    page = client.get('/v1/company-research/companies/B123/filings?limit=1').json()
    assert page['next_offset'] == 1
    assert client.get('/v1/company-research/companies/B123/filings?limit=1&offset=1').json()['next_offset'] is None
    before = database.read_bytes()
    with pytest.raises(Exception):
        import_archive(archive(tmp_path / 'broken.zip', malformed=True), database)
    assert database.read_bytes() == before
    assert not list(tmp_path.glob('*.tmp'))


def test_validation_and_unavailable(index, tmp_path):
    _, _, client = index
    for params in ({}, {'name': '!!!'}, {'name': 'x', 'rcs': 'B123'}, {'rcs': 'bad'}, {'name': 'x', 'limit': 500}):
        assert client.get('/v1/company-research/search', params=params).status_code == 422
    for path in ('companies/B999', 'companies/B999/filings', 'filings/missing'):
        assert client.get('/v1/company-research/' + path).status_code == 404
    assert client.get('/v1/company-research/search', params={'name': '" OR *'}).status_code == 200
    assert TestClient(create_app(tmp_path / 'absent')).get('/health').status_code == 503


def test_doctype_is_rejected(tmp_path):
    source = tmp_path / 'evil.zip'
    with zipfile.ZipFile(source, 'w') as z:
        z.writestr('evil.xml', '''<!DOCTYPE STATECCDBDeclarations [<!ENTITY x SYSTEM "file:///etc/passwd">]>
<STATECCDBDeclarations><Declarations><Declarer><RcsNumber>B123</RcsNumber><LegalUnitName>&x;</LegalUnitName></Declarer></Declarations></STATECCDBDeclarations>''')
    with pytest.raises(ValueError, match='DTD'):
        import_archive(source, tmp_path / 'index.sqlite3')
    assert not (tmp_path / 'index.sqlite3').exists()


def test_missing_name_is_retained_by_rcs(tmp_path):
    database = tmp_path / 'index.sqlite3'
    import_archive(archive(tmp_path / 'blank.zip', name=''), database)
    client = TestClient(create_app(database))
    assert client.get('/v1/company-research/search?rcs=B123').json()['results'][0]['legal_name'] is None
    profile = client.get('/v1/company-research/companies/B123').json()
    assert profile['published_names'] == []
    assert profile['latest_period_filings'][0]['issues'] == ['missing_legal_name']


def test_agent_network_and_discovery_contract():
    root = Path(__file__).resolve().parents[1]
    compose = (root / 'compose.yaml').read_text()
    service = compose.split('  company-research:\n')[1].split('  agent-image:\n')[0]
    assert '      - odoo-api' in service
    assert ':/reference:ro' in service
    assert 'docker.sock' not in service
    assert 'ports:' not in service
    assert 'eisledger-company search' in (root / 'agent_context/pipeline/company.md').read_text()
    assert 'company-research' in (root / 'scripts/deploy.sh').read_text()


def test_runtime_passes_reference_url_to_tenant_container(tmp_path, monkeypatch):
    from unittest.mock import MagicMock
    import docker
    from eisledger.runtime import DockerAgentRuntime

    monkeypatch.setenv('EISLEDGER_COMPANY_RESEARCH_URL', 'http://company-research:8080')
    client = MagicMock()
    monkeypatch.setattr(docker, 'from_env', lambda: client)
    client.containers.create.return_value.wait.return_value = {'StatusCode': 0}
    (tmp_path / 'result.json').write_text('{}')
    runtime = DockerAgentRuntime('agent:test', 'deterministic', 'test-agent-network', None, 30,
                                 tmp_path / 'codex', tmp_path / 'codex')
    assert runtime.run(tmp_path / 'job.json', tmp_path, tmp_path / 'workspace') == {}
    kwargs = client.containers.create.call_args.kwargs
    assert kwargs['network'] == 'test-agent-network'
    assert kwargs['environment']['EISLEDGER_COMPANY_RESEARCH_URL'] == 'http://company-research:8080'
    assert {mount['bind'] for mount in kwargs['volumes'].values()} == {'/workspace', '/run/job'}


def test_cli_encodes_name_and_reports_unavailability(monkeypatch, capsys):
    from io import BytesIO
    from urllib.error import URLError
    from eisledger import company_research_cli as cli

    urls = []
    def fetch(url, timeout):
        urls.append(url)
        assert timeout == 20
        return BytesIO(b'{"results": []}')
    monkeypatch.setattr(cli, 'urlopen', fetch)
    monkeypatch.setenv('EISLEDGER_COMPANY_RESEARCH_URL', 'http://reference:8080/')
    monkeypatch.setattr('sys.argv', ['eisledger-company', 'search', '--name', 'École & SA'])
    cli.main()
    assert json.loads(capsys.readouterr().out) == {'results': []}
    assert urls == ['http://reference:8080/v1/company-research/search?name=%C3%89cole+%26+SA&limit=10&offset=0']
    def fail(*args, **kwargs):
        raise URLError('unavailable')
    monkeypatch.setattr(cli, 'urlopen', fail)
    with pytest.raises(SystemExit, match='1'):
        cli.main()
    assert 'continue unaffected work' in capsys.readouterr().err


def test_ambiguous_names_remain_separate_candidates(tmp_path):
    source = archive(tmp_path / 'source.zip')
    with zipfile.ZipFile(source) as z:
        xml = z.read('deposit.xml').decode('iso-8859-15')
    declarer = xml[xml.index('<Declarer>'):xml.index('</Declarer>') + len('</Declarer>')]
    xml = xml.replace('</Declarations>', declarer.replace('B123', 'B456') + '</Declarations>')
    with zipfile.ZipFile(source, 'w') as z:
        z.writestr('deposit.xml', xml.encode('iso-8859-15'))
    database = tmp_path / 'index.sqlite3'
    import_archive(source, database)
    client = TestClient(create_app(database))
    first = client.get('/v1/company-research/search?name=ecole&limit=1').json()
    second = client.get('/v1/company-research/search?name=ecole&limit=1&offset=1').json()
    assert first['next_offset'] == 1
    assert second['next_offset'] is None
    assert first['results'][0]['rcs_number'] == 'B123'
    assert second['results'][0]['rcs_number'] == 'B456'
