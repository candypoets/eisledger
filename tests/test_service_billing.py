import json
from dataclasses import replace

import pytest

from eisledger.service_billing import ServiceBilling, TERMS
from eisledger.stripe_billing import StripeBilling
from eisledger.stripe_sandbox import SandboxPrice
from test_stripe_billing import billing, csrf, page_state, signed_for, event
from test_filing_handoff import owner_client
from test_vault import verified_tenant


@pytest.fixture
def packages(billing):
    service, tenant, client, fake, resumed = billing
    config = replace(service.settings.stripe_sandbox, prices={
        **service.settings.stripe_sandbox.prices,
        'year_end': SandboxPrice('price_yearend', 'prod_yearend', 20000),
        'tva_annual': SandboxPrice('price_tva', 'prod_tva', 10000),
        'payroll_employee_month': SandboxPrice('price_payroll', 'prod_payroll', 1500),
    })
    service.vault.settings = replace(service.vault.settings, stripe_sandbox=config)
    original = fake.call
    fake.service_items = {}
    def call(method, path, params=None, idempotency_key=None):
        if path.endswith('/line_items'):
            return {'object': 'list', 'data': fake.service_items[path.split('/')[-2]], 'has_more': False}
        result = original(method, path, params, idempotency_key)
        if method == 'POST' and params.get('mode') == 'payment':
            sid = result['id']
            fake.service_items[sid] = [{'price': {'id': params['line_items'][0]['price'], 'livemode': fake.livemode},
                                       'quantity': params['line_items'][0]['quantity']}]
        return result
    fake.call = call
    return billing


def purchase(client, service='year_end', period='2026', quantity='1', **extra):
    fields = {'csrf_token': csrf(page_state(client)[1]), 'service': service,
              'period': period, 'quantity': quantity, 'terms': TERMS, **extra}
    return client.post('/vault/billing/service', data=fields, headers={'origin': 'https://vault.example.com'}, follow_redirects=False)


def complete(packages, sid, number=1, **updates):
    service, tenant, client, fake, resumed = packages
    fake.sessions[sid].update({'status':'complete', 'payment_status':'paid', 'payment_intent':'pi_example', 'customer':'cus_test_1', **updates})
    body, headers = signed_for(fake, event('checkout.session.completed', {'id': sid}, number))
    return client.post('/vault/stripe/webhook', content=body, headers=headers)


@pytest.mark.parametrize('product,period,quantity', [('year_end','2026','1'), ('tva_annual','2026','1'), ('payroll_employee_month','2026-10','3')])
def test_service_purchase_payment_is_scoped_and_does_not_grant_ledger_or_approval(packages, product, period, quantity):
    service, tenant, client, fake, resumed = packages
    page = page_state(client)[1]
    assert 'Professional services' in page.text and '€200' in page.text and '€100' in page.text and '€15' in page.text
    first = purchase(client, product, period, quantity)
    assert first.status_code == 303, first.text
    params = fake.calls[-1][2]
    assert params['mode'] == 'payment' and params['line_items'][0]['quantity'] == int(quantity)
    assert params['payment_method_types'] == ['card']
    assert purchase(client, product, period, quantity).headers['location'] == first.headers['location']
    assert len(fake.calls) == 1
    sid = fake.checkout_id(1)
    assert page_state(client, '?checkout=service_returned')[0] != 'active'
    assert complete(packages, sid).status_code == 200
    assert complete(packages, sid).status_code == 200
    assert not service.subscription_usage.status(tenant['id'])['subscription_active'] and not resumed
    with service.store.connect() as db:
        row = db.execute('SELECT * FROM service_orders').fetchone()
        assert row['state'] == 'paid' and row['coverage_period'] == period and row['quantity'] == int(quantity)
        snapshot = json.loads(row['terms_json'])
        assert snapshot['tax_behavior'] == 'exclusive' and snapshot['terms_version'] == TERMS
        assert row['consent_actor'] == tenant['email']
        assert db.execute("SELECT count(*) FROM audit_events WHERE event_type='service.payment_confirmed'").fetchone()[0] == 1
        assert db.execute('SELECT count(*) FROM filing_handoff_requests').fetchone()[0] == 0
    assert 'Paid · professional review not yet confirmed' in page_state(client)[1].text
    assert 'Manage billing on Stripe' in page_state(client)[1].text
    assert purchase(client, product, period, quantity).headers['location'] == '/vault/app/billing'
    assert len(fake.sessions) == 1


@pytest.mark.parametrize('changes', [{'quantity':'0'},{'quantity':'1001'},{'quantity':'1.5'}, {'quantity':'2'},
                                   {'period':'2026-13'},{'period':'2026-01'}, {'terms':'old'}, {'service':'arbitrary'},
                                   {'price_id':'price_cheap'}])
def test_service_inputs_cannot_change_price_scope_or_consent(packages, changes):
    service, tenant, client, fake, resumed = packages
    assert purchase(client, **changes).status_code in {400,503}
    assert not fake.calls


def test_service_owner_isolation_origin_and_quantity_binding(packages):
    service, tenant, client, fake, resumed = packages
    token = csrf(page_state(client)[1])
    fields = {'csrf_token': token, 'service':'payroll_employee_month', 'period':'2026-10','quantity':'2','terms':TERMS}
    assert client.post('/vault/billing/service', data=fields).status_code == 403
    other = owner_client(service, verified_tenant(service, 'outsider@example.com'))
    assert other.post('/vault/billing/service', data=fields, headers={'origin':'https://vault.example.com'}).status_code == 403
    assert purchase(client,'payroll_employee_month','2026-10','2').status_code == 303
    assert purchase(client,'payroll_employee_month','2026-10','3').status_code == 409


@pytest.mark.parametrize('tamper', ['unpaid','reference','price','quantity'])
def test_unpaid_or_wrong_provider_object_does_not_mark_paid(packages, tamper):
    service, tenant, client, fake, resumed = packages
    assert purchase(client).status_code == 303
    sid = fake.checkout_id(1)
    changes = {}
    if tamper == 'unpaid': changes['payment_status'] = 'unpaid'
    if tamper == 'reference': changes['client_reference_id'] = 'another_order'
    if tamper == 'price': fake.service_items[sid][0]['price']['id'] = 'price_wrong'
    if tamper == 'quantity': fake.service_items[sid][0]['quantity'] = 99
    result = complete(packages, sid, **changes)
    assert result.status_code == (200 if tamper == 'unpaid' else 400)
    with service.store.connect() as db:
        assert db.execute('SELECT state FROM service_orders').fetchone()[0] == 'open'


def test_checkout_creation_retry_reuses_durable_idempotency_key(packages):
    service, tenant, client, fake, resumed = packages
    original = fake.call
    keys = []
    def uncertain(method, path, params=None, idempotency_key=None):
        keys.append(idempotency_key)
        if len(keys) == 1:
            raise ValueError('Stripe request could not complete')
        return original(method, path, params, idempotency_key)
    fake.call = uncertain
    assert purchase(client).status_code == 503
    with service.store.connect() as db:
        assert db.execute('SELECT state FROM service_orders').fetchone()[0] == 'creating'
    assert purchase(client).status_code == 303
    assert len(keys) == 2 and keys[0] == keys[1]
    with service.store.connect() as db:
        assert db.execute('SELECT count(*) FROM service_orders').fetchone()[0] == 1


def test_subscription_customer_is_reused_and_subscription_unchanged(packages):
    service, tenant, client, fake, resumed = packages
    client.post('/vault/billing/checkout', data={'csrf_token':csrf(page_state(client)[1])}, headers={'origin':'https://vault.example.com'})
    sid = fake.checkout_id(1)
    fake.complete(sid)
    body, headers = signed_for(fake, event('checkout.session.completed', {'id':sid}))
    assert client.post('/vault/stripe/webhook', content=body, headers=headers).status_code == 200
    assert purchase(client).status_code == 303
    assert fake.calls[-1][2]['customer'] == 'cus_test_1'
    assert complete(packages, fake.checkout_id(2), number=2).status_code == 200
    assert service.subscription_usage.status(tenant['id'])['subscription_active']
    with service.store.connect() as db:
        assert db.execute('SELECT subscription_id FROM billing_customers').fetchone()[0] == 'sub_test_1'
