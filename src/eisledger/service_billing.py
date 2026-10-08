"""Owner purchases of covered professional services, never filing authority.

A paid package covers one selected calendar year or payroll employee-month roster.
Stripe owns checkout amounts. Human assignment, mandate and approval remain separate.
"""
import json
import re
from datetime import datetime, timezone

from .stripe_billing import OBJECT_ID
from .util import new_id, utcnow

PACKAGES = {
    'year_end': {'title': 'Year-end accounts and annual business tax', 'price': '€200', 'unit': 'year',
                 'scope': 'Preparation, professional review and submission of year-end accounts and agreed annual business tax filings for the selected year.'},
    'tva_annual': {'title': 'Quarterly and annual TVA', 'price': '€100', 'unit': 'year',
                   'scope': 'Up to four quarterly TVA returns and the annual TVA return for the selected year, including professional review and submission.'},
    'payroll_employee_month': {'title': 'Payroll', 'price': '€15', 'unit': 'employee/month',
                               'scope': 'Preparation, professional review and submission of agreed payroll declarations for the selected month and employee count. Salary payments and amounts owed to authorities are separate.'},
}
TERMS = 'service-packages-2026-10-08-v1'


class ServiceBilling:
    def __init__(self, billing):
        self.billing, self.store, self.settings = billing, billing.store, billing.sandbox

    def context(self, tenant_id):
        with self.store.connect() as db:
            orders = db.execute('''SELECT id,service,coverage_period,quantity,state,paid_at,terms_json
                FROM service_orders WHERE tenant_id=? AND stripe_mode=? AND stripe_account_id=?
                ORDER BY consent_at DESC LIMIT 100''',
                (tenant_id, self.settings.mode, self.settings.account_id)).fetchall() if self.settings else []
        return {'packages': [{**details, 'service': service} for service, details in PACKAGES.items()
                             if self.settings and service in self.settings.prices],
                'orders': [dict(row) for row in orders], 'terms_version': TERMS}

    def start(self, tenant_id, actor, service, period, quantity, terms):
        if not self.billing.enabled or service not in PACKAGES or service not in self.settings.prices:
            raise ValueError('service_unavailable')
        if terms != TERMS or not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 1000:
            raise ValueError('invalid_service_input')
        pattern = r'20[0-9]{2}-(?:0[1-9]|1[0-2])' if service == 'payroll_employee_month' else r'20[0-9]{2}'
        if not isinstance(period, str) or not re.fullmatch(pattern, period) or (service != 'payroll_employee_month' and quantity != 1):
            raise ValueError('invalid_service_input')
        price = self.settings.prices[service]
        snapshot = {**PACKAGES[service], 'terms_version': TERMS, 'coverage_period': period,
                    'quantity': quantity, 'price_id': price.price_id, 'unit_amount': price.unit_amount,
                    'currency': 'eur', 'tax_behavior': 'exclusive', 'service_provider': 'Eisledger',
                    'conditions': 'Prices exclude VAT. Authority charges and work outside the agreed scope are separate. Professional assignment and an applicable mandate are required before submission. Covered reviews incur no additional service fee. No automatic renewal.'}
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            order = db.execute('''SELECT * FROM service_orders WHERE tenant_id=? AND service=?
                AND coverage_period=? AND stripe_mode=? AND stripe_account_id=?''',
                (tenant_id, service, period, self.settings.mode, self.settings.account_id)).fetchone()
            if order:
                if order['quantity'] != quantity:
                    raise ValueError('service_quantity_conflict')
                if order['state'] == 'paid':
                    raise ValueError('service_already_paid')
                if order['state'] == 'expired':
                    raise ValueError('service_checkout_expired')
                if order['state'] == 'open':
                    if order['session_expires_at'] <= utcnow():
                        raise ValueError('service_checkout_expired')
                    return order['checkout_url']
                # Stripe's idempotency keys expire after 24h. Never issue another
                # charge when an older creation attempt has an unknown outcome.
                if (datetime.now(timezone.utc) - datetime.fromisoformat(order['consent_at'])).total_seconds() > 23 * 3600:
                    raise ValueError('service_checkout_unknown')
            else:
                order_id, now = new_id('sorder'), utcnow()
                db.execute('''INSERT INTO service_orders(id,tenant_id,service,coverage_period,quantity,
                    stripe_mode,stripe_account_id,price_id,terms_json,consent_actor,consent_at,state)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,'creating')''',
                    (order_id, tenant_id, service, period, quantity, self.settings.mode, self.settings.account_id,
                     price.price_id, json.dumps(snapshot, sort_keys=True), actor, now))
                db.execute('INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)',
                           (tenant_id, 'service.consent_recorded', json.dumps({'order_id': order_id, 'terms': snapshot, 'actor': actor}), now))
                order = db.execute('SELECT * FROM service_orders WHERE id=?', (order_id,)).fetchone()
        tenant = self.store.get_tenant(tenant_id)
        params = {'mode': 'payment', 'line_items': [{'price': order['price_id'], 'quantity': order['quantity']}],
                  'client_reference_id': order['id'], 'payment_method_types': ['card'],
                  'invoice_creation': {'enabled': True, 'invoice_data': {'description':
                      PACKAGES[service]['title'] + ' — covered period ' + period, 'metadata': {'service_order_id': order['id']}}},
                  'custom_text': {'submit': {'message': 'Covered period: ' + period + '. No automatic renewal. Professional review and submission of the agreed scope are included; payment does not approve or submit a filing.'}},
                  'metadata': {'tenant_id': tenant_id, 'service_order_id': order['id']},
                  'success_url': self.billing._billing_url('service_returned'),
                  'cancel_url': self.billing._billing_url('service_canceled')}
        customer = self.billing.record(tenant_id) or {}
        if customer.get('customer_id'):
            params['customer'] = customer['customer_id']
        else:
            params.update(customer_email=tenant['email'], customer_creation='always')
        session = self.billing.api().call('POST', '/v1/checkout/sessions', params,
                                          idempotency_key='service-' + order['id'])
        if (not OBJECT_ID.fullmatch(str(session.get('id'))) or not str(session.get('url', '')).startswith('https://checkout.stripe.com/')
                or not isinstance(session.get('expires_at'), int)):
            raise ValueError('Invalid Stripe service checkout')
        expires = datetime.fromtimestamp(session['expires_at'], timezone.utc).isoformat()
        with self.store.connect() as db:
            db.execute('''UPDATE service_orders SET session_id=?,checkout_url=?,session_expires_at=?,state='open'
                WHERE id=? AND state='creating' ''', (session['id'], session['url'], expires, order['id']))
        return session['url']

    def checkout_event(self, session_id):
        with self.store.connect() as db:
            order = db.execute('SELECT * FROM service_orders WHERE session_id=?', (session_id,)).fetchone()
        if not order:
            return None
        if order['stripe_mode'] != self.settings.mode or order['stripe_account_id'] != self.settings.account_id:
            raise ValueError('Service checkout mode/account mismatch')
        session = self.billing.api().call('GET', '/v1/checkout/sessions/' + session_id)
        if (session.get('client_reference_id') != order['id'] or session.get('mode') != 'payment'
                or (session.get('metadata') or {}).get('service_order_id') != order['id']):
            raise ValueError('Service checkout identity mismatch')
        state = session.get('status')
        if state == 'complete' and session.get('payment_status') == 'paid':
            # Compare provider line items with the immutable order; never infer a
            # payment from a redirect or calculate service/tax amounts ourselves.
            items = self.billing.api().call('GET', '/v1/checkout/sessions/' + session_id + '/line_items')
            rows = items.get('data', [])
            if (items.get('has_more') or len(rows) != 1 or rows[0].get('quantity') != order['quantity']
                    or rows[0].get('price', {}).get('id') != order['price_id'] or session.get('currency') != 'eur'):
                raise ValueError('Service checkout price/quantity mismatch')
            if not OBJECT_ID.fullmatch(str(session.get('customer'))):
                raise ValueError('Service checkout customer missing')
            with self.store.connect() as db:
                existing = db.execute('SELECT customer_id FROM billing_customers WHERE tenant_id=?', (order['tenant_id'],)).fetchone()
                if existing and existing['customer_id'] != session['customer']:
                    raise ValueError('Service checkout customer mismatch')
                db.execute('INSERT OR IGNORE INTO billing_customers(tenant_id,customer_id,updated_at) VALUES (?,?,?)',
                           (order['tenant_id'], session['customer'], utcnow()))
                db.execute("UPDATE service_orders SET state='paid',payment_intent_id=?,paid_at=? WHERE id=? AND state!='paid'",
                           (session.get('payment_intent'), utcnow(), order['id']))
                if db.execute('SELECT changes()').fetchone()[0]:
                    db.execute('INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)',
                               (order['tenant_id'], 'service.payment_confirmed', json.dumps({'order_id': order['id'], 'session_id': session_id,
                                'coverage_period': order['coverage_period'], 'service': order['service'], 'review_state': 'not_started', 'submission_state': 'not_started'}), utcnow()))
        elif state == 'expired':
            with self.store.connect() as db:
                db.execute("UPDATE service_orders SET state='expired' WHERE id=? AND state!='paid'", (order['id'],))
        return order['tenant_id']
