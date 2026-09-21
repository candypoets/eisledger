import importlib.util
from datetime import date
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location('fx_evidence', Path(__file__).resolve().parents[1] / 'odoo_addons/eisledger_currency_rates/evidence.py')
fx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fx)


def xml(cubes):
    return ('<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube>' + cubes + '</Cube></gesmes:Envelope>').encode()


@pytest.mark.parametrize('day,expected', [('2025-01-01','2024-12-31'),('2025-01-05','2025-01-03'),('2025-04-21','2025-04-17'),('2025-12-28','2025-12-24')])
def test_preceding_publication_not_invented_weekend_rate(day,expected):
    assert fx.publication_day(date.fromisoformat(day)).isoformat() == expected


def test_ranges_include_preceding_publication_and_reject_future_or_unbounded():
    assert fx.requirements([{'currency':'USD','date_from':'2025-01-01'}]) == [('USD','2025-01-01','2024-12-31')]
    for row in [{'currency':'xxx','date_from':'2025-01-01'},{'currency':'USD','date_from':'2025-01-01','date_to':'2029-01-01'},{'currency':'USD','date_from':'2025-02-30'}]:
        with pytest.raises(ValueError): fx.requirements([row], today=date(2026,9,21))


def test_preserves_literals_and_hash_not_exchange_arithmetic():
    raw=xml('<Cube time="2025-01-03"><Cube currency="USD" rate="1.03000"/></Cube>')
    digest,rates=fx.parse_download(raw)
    assert rates == {'2025-01-03':{'USD':'1.03000'}}
    assert fx.parse_download(raw,digest)[0] == digest
    with pytest.raises(ValueError,match='hash'): fx.parse_download(raw,'0'*64)


@pytest.mark.parametrize('content', ['<Cube time="2025-01-03"><Cube currency="USD" rate="NaN"/></Cube>', '<Cube time="2025-01-03"><Cube currency="USD" rate="0"/></Cube>', '<Cube time="2025-01-03"><Cube currency="USD" rate="1"/><Cube currency="USD" rate="2"/></Cube>', '<Cube time="2025-01-03"/>'])
def test_invalid_or_ambiguous_rates_rejected(content):
    with pytest.raises(ValueError): fx.parse_download(xml(content))


def test_rejects_entities_and_wrong_source_shape():
    with pytest.raises(ValueError): fx.parse_download(b'<!DOCTYPE foo><foo/>')
    with pytest.raises(ValueError): fx.parse_download(b'<foo/>')


def test_committed_frozen_source_covers_every_required_publication():
    import gzip
    import json
    root=Path(__file__).resolve().parents[1]/'experiments/jev/fixtures/fx/ecb-20260921'
    manifest=json.loads((root/'manifest.json').read_text())
    raw=gzip.decompress((root/manifest['archive']).read_bytes())
    _, data=fx.parse_download(raw,manifest['sha256'])
    requested=fx.requirements(manifest['requested'])
    assert len(requested)==1365
    assert min(row[2] for row in requested)=='2024-12-31'
    assert all(currency in data.get(publication,{}) for currency,_,publication in requested)


def test_preload_refuses_concurrent_tenant_run_before_rpc(tmp_path):
    import fcntl
    script_spec=importlib.util.spec_from_file_location('historical_fx_script',Path(__file__).resolve().parents[1]/'scripts/historical_fx.py')
    script=importlib.util.module_from_spec(script_spec)
    script_spec.loader.exec_module(script)
    with (tmp_path/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):script.preload(tmp_path/'tenant.json',tmp_path/'frozen.json')


@pytest.mark.parametrize('literal', ['1e9999', '1e-9999', '9'*400])
def test_rejects_native_float_overflow_and_underflow_source(literal):
    with pytest.raises(ValueError,match='invalid_rate'):
        fx.parse_download(xml(f'<Cube time="2025-01-03"><Cube currency="USD" rate="{literal}"/></Cube>'))
