import hashlib
import importlib
import io
import json
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from eisledger.ecdf_allocator import EcdfReferenceAllocator, AllocationConflict, AllocationUnavailable
from eisledger.ecdf_allocator_api import allocator_router
from test_ecdf_generators import services, transport, account_args

T1, T2 = 'tnt_' + 'a' * 20, 'tnt_' + 'b' * 20
TOKEN1, TOKEN2 = 'a' * 40, 'b' * 40
NOW = datetime(2026, 9, 15, 12, tzinfo=timezone.utc).timestamp()


def key(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


class Clock:
    def __init__(self):
        self.wall, self.elapsed = NOW, 0.0
    def sleep(self, duration):
        self.wall += duration
        self.elapsed += duration


@pytest.fixture
def allocator(tmp_path):
    obj = EcdfReferenceAllocator(tmp_path / 'allocator.sqlite3')
    obj.register_tenant(T1, TOKEN1)
    obj.register_tenant(T2, TOKEN2)
    return obj


def _process_reserve(args):
    path, index = args
    return EcdfReferenceAllocator(path).reserve(T1 if index % 2 else T2, '000000', key(index))


def test_processes_and_tenants_share_one_reference_namespace(allocator):
    with ProcessPoolExecutor(max_workers=4) as pool:
        values = list(pool.map(_process_reserve, [(allocator.path, i) for i in range(40)]))
    assert len(set(values)) == 40
    with ThreadPoolExecutor(max_workers=8) as pool:
        retries = list(pool.map(lambda _: allocator.reserve(T1, '000000', key('retry')), range(20)))
    assert len(set(retries)) == 1
    other = allocator.reserve(T2, '000000', key('retry'))
    assert other != retries[0]
    assert EcdfReferenceAllocator(allocator.path).reserve(T1, '000000', key('retry')) == retries[0]
    with pytest.raises(AllocationConflict):
        allocator.reserve(T1, 'ABCDEF', key('retry'))


def test_rollover_wait_clock_rollback_and_restart(allocator):
    clock = Clock()
    obj = EcdfReferenceAllocator(allocator.path, clock=lambda: clock.wall,
        monotonic=lambda: clock.elapsed, sleep=clock.sleep)
    values = [obj.reserve(T1, '000000', key(i)) for i in range(100)]
    assert values[98] == '000000X20260915T12000099'
    assert values[99] == '000000X20260915T12000101'
    assert 1 <= clock.elapsed < 2
    clock.wall = NOW - 3600
    with pytest.raises(AllocationUnavailable):
        obj.reserve(T2, '000000', key('rollback'))
    assert obj.reserve(T1, '000000', key(99)) == values[-1]
    clock.wall = NOW + 2
    assert obj.reserve(T2, '000000', key('rollback')) == '000000X20260915T12000201'


def test_no_future_reference_when_clock_stays_exhausted(allocator):
    clock = Clock()
    obj = EcdfReferenceAllocator(allocator.path, clock=lambda: NOW,
        monotonic=lambda: clock.elapsed, sleep=lambda n: setattr(clock, 'elapsed', clock.elapsed + n), max_wait=.1)
    for i in range(99):
        obj.reserve(T1, 'ABCDEF', key(i))
    with pytest.raises(AllocationUnavailable):
        obj.reserve(T1, 'ABCDEF', key(99))
    assert clock.elapsed == pytest.approx(.1)


def client_for(allocator):
    app = FastAPI()
    app.include_router(allocator_router(allocator))
    return TestClient(app)


def test_api_auth_binding_and_no_accounting_payload(allocator):
    client = client_for(allocator)
    body = {'prefix': '000000', 'request_key': key('api')}
    assert client.post('/internal/ecdf/references', json=body).status_code == 401
    assert client.post('/internal/ecdf/references', headers={'Authorization': 'Bearer wrong'}, json=body).status_code == 401
    headers = {'Authorization': 'Bearer ' + TOKEN1}
    assert client.post('/internal/ecdf/references', headers=headers, json={**body, 'tenant_id': T2}).status_code == 422
    first = client.post('/internal/ecdf/references', headers=headers, json=body).json()
    assert client.post('/internal/ecdf/references', headers=headers, json=body).json() == first
    assert client.post('/internal/ecdf/references', headers=headers, json={**body, 'prefix': 'CUSTOM'}).status_code == 409
    second = client.post('/internal/ecdf/references', headers={'Authorization': 'Bearer ' + TOKEN2}, json=body).json()
    assert second['reference'] != first['reference']
    assert set(first) == {'reference', 'request_key'}


@pytest.mark.parametrize('kind', ['monthly', 'quarterly', 'annual_tva', 'annual_accounts'])
def test_shared_reference_consumed_by_each_generator(allocator, services, transport, kind):
    helper = importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.reference_client')
    client = client_for(allocator)
    class Opener:
        def open(self, req, timeout):
            assert timeout == 5
            body = json.loads(req.data)
            assert set(body) == {'prefix', 'request_key'}
            reply = client.post('/internal/ecdf/references', json=body,
                headers={'Authorization': req.get_header('Authorization')})
            assert reply.status_code == 200
            return io.BytesIO(reply.content)
    request_key = helper.reference_request_key(kind, 17, {'synthetic': True})
    ref = helper.allocate_reference('http://allocator', TOKEN1, '000000', request_key, opener=Opener())
    assert helper.allocate_reference('http://allocator', TOKEN1, '000000', request_key, opener=Opener()) == ref
    transport = dict(transport, interface='ZILFMC', file_reference=ref)
    q, accounts, _ = services
    if kind == 'monthly':
        xml = q.build_monthly_tva_xml(**transport, year=2024, period=1, fields={})[0]
    elif kind == 'quarterly':
        xml = q.build_tva_xml(**transport, year=2024, period=1, fields={})[0]
    elif kind == 'annual_tva':
        annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
        xml = annual.build_annual_tva_xml(**transport, year=2024, fields={}, regime='annual_only', choices={'999': 1}, as_of='2027-01-01')[0]
    else:
        xml = accounts.build_annual_accounts_xml(**transport, snapshot=accounts.annual_snapshot(**account_args()))
    assert '<FileReference>' + ref + '</FileReference>' in xml
    ecdf = importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.ecdf')
    assert ecdf.transport_provenance(xml)['test_only'] is True


def test_client_failure_and_response_binding(services):
    helper = importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.reference_client')
    class Broken:
        def open(self, *_args, **_kwargs):
            raise TimeoutError('sensitive URL/token must not be reported')
    with pytest.raises(helper.ReferenceAllocationError, match='No local reference') as failure:
        helper.allocate_reference('http://allocator', TOKEN1, '000000', key('x'), opener=Broken())
    assert 'sensitive' not in str(failure.value)
    class Mismatch:
        def open(self, *_args, **_kwargs):
            return io.BytesIO(json.dumps({'reference':'000000X20260915T12000001', 'request_key':key('other')}).encode())
    with pytest.raises(helper.ReferenceAllocationError):
        helper.allocate_reference('http://allocator', TOKEN1, '000000', key('x'), opener=Mismatch())


def test_lost_response_retry_reuses_committed_reservation(allocator, services):
    helper = importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.reference_client')
    client = client_for(allocator)
    replies = []
    class LostOnce:
        def open(self, req, timeout):
            result = client.post('/internal/ecdf/references', json=json.loads(req.data),
                                 headers={'Authorization': req.get_header('Authorization')})
            replies.append(result.json())
            if len(replies) == 1:
                raise TimeoutError('response lost after commit')
            return io.BytesIO(result.content)
    opener = LostOnce()
    args = ('http://allocator', TOKEN1, '000000', key('lost'))
    with pytest.raises(helper.ReferenceAllocationError):
        helper.allocate_reference(*args, opener=opener)
    reference = helper.allocate_reference(*args, opener=opener)
    assert reference == replies[0]['reference'] == replies[1]['reference']


def test_api_storage_failure_is_retryable_and_private(allocator, monkeypatch):
    import sqlite3
    client = client_for(allocator)
    def unavailable(*_args):
        raise sqlite3.OperationalError('private storage location')
    monkeypatch.setattr(allocator, 'reserve', unavailable)
    response = client.post('/internal/ecdf/references',
        headers={'Authorization': 'Bearer ' + TOKEN1}, json={'prefix':'000000', 'request_key':key('down')})
    assert response.status_code == 503
    assert 'private' not in response.text
