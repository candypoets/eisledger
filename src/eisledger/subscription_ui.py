"""Settings › Billing: the Ledger support subscription, paid on Stripe-hosted pages.

The page shows price, coverage, included-work use and current state. Its two forms
only ask the control plane for a Stripe-hosted URL (Checkout or Customer Portal) and
redirect there. Nothing here takes card details or grants an entitlement; returning
from Stripe is display-only until the verified webhook has been recorded.
"""
from datetime import datetime
from html import escape

from . import vault_ui

STRIPE_FORM_ACTIONS = "https://checkout.stripe.com https://billing.stripe.com"
STYLES = """<style>
.billing-plan{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(260px,.8fr);gap:56px;align-items:start}
.billing-price{font:500 40px/1.1 var(--font-display);letter-spacing:-.02em;margin:6px 0 2px}
.billing-price small{font:400 15px var(--font-body);color:var(--muted);letter-spacing:0}
.billing-covers{margin:22px 0 0;padding:0;list-style:none;border-top:1px solid var(--border)}
.billing-covers li{padding:12px 0;border-bottom:1px solid var(--border);display:grid;grid-template-columns:22px 1fr;gap:10px}
.billing-covers li::before{content:"—";color:var(--accent)}
.billing-covers li.not{color:var(--muted)}
.billing-covers li.not::before{content:"×";color:var(--muted)}
.billing-panel{background:var(--surface);border:1px solid var(--border);padding:26px}
.billing-panel p{margin:0 0 12px;color:var(--muted)}
.billing-panel strong{color:var(--fg);font-weight:550}
.billing-state{display:inline-block;margin:0 8px 12px 0;font:550 10.5px/1.5 var(--font-mono);letter-spacing:.07em;text-transform:uppercase;padding:3px 8px;border:1px solid var(--border);color:var(--muted)}
.billing-state.ok{color:var(--success)}
.billing-state.warn{color:var(--accent)}
.billing-button{display:block;width:100%;min-height:48px;padding:12px 20px;border:1px solid var(--fg);background:var(--fg);color:var(--surface);font:550 15px var(--font-body);cursor:pointer}
.billing-button.secondary{background:transparent;color:var(--fg)}
.billing-button:disabled{background:transparent;color:var(--muted);border-color:var(--border);cursor:not-allowed}
.billing-leave{font-size:13px;margin-top:10px!important}
.billing-leave::before{content:"↗ ";color:var(--accent)}
.billing-notice{border-left:2px solid var(--accent);background:#f0ede7;padding:18px 22px;margin:0 0 30px}
.billing-notice.calm{border-left-color:var(--fg)}
.billing-notice strong{display:block;font:500 20px/1.3 var(--font-display)}
.billing-notice p{margin:6px 0 0;color:var(--muted)}
.billing-meter{margin-top:30px;padding-top:22px;border-top:1px solid var(--border)}
.billing-meter .bar{height:6px;background:var(--border);margin:12px 0 8px;position:relative}
.billing-meter .bar span{position:absolute;inset:0 auto 0 0;background:var(--fg)}
.billing-meter .bar.near span{background:var(--accent)}
.billing-meter p{font-size:13px;color:var(--muted);margin:0}
@media(max-width:780px){.billing-plan{grid-template-columns:1fr;gap:28px}}
</style>"""


def _date(value):
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return f"{moment.day} {moment:%B %Y}"


def _notice(title, body, calm=False):
    return (f'<div class="billing-notice{" calm" if calm else ""}" role="status"><strong>{escape(title)}</strong>'
            f'<p>{escape(body)}</p></div>')


def _form(action, label, csrf, *, secondary=False, disabled=False, note=None):
    button = (f'<button class="billing-button{" secondary" if secondary else ""}" type="submit"'
              f'{" disabled" if disabled else ""}>{escape(label)}</button>')
    form = (button if disabled else
            f'<form method="post" action="{action}"><input type="hidden" name="csrf_token" value="{escape(csrf)}">{button}</form>')
    return form + (f'<p class="billing-leave">{escape(note)}</p>' if note else '')


def billing_state(context, checkout=None):
    """Derive the page state from recorded status; the return URL alone grants nothing."""
    usage, billing = context['subscription'], context['billing']
    status = billing.get('subscription_status')
    if usage['subscription_active']:
        if status == 'past_due':
            return 'past_due'
        return 'canceling' if billing.get('cancel_at_period_end') else 'active'
    # Locked only after returning from Stripe. An abandoned Checkout must not lock the
    # page; subscribing again reuses that same open session, so it still cannot pay twice.
    if checkout == 'returned':
        return 'confirming'
    if usage['admission_reason'] == 'usage_unknown':
        return 'usage_unknown'
    if status in {'canceled', 'unpaid', 'incomplete_expired'}:
        return 'ended'
    if usage['admission_reason'] == 'subscription_required':
        return 'paused'
    budget, cost = usage['free_budget_nano_usd'], usage['estimated_cost_nano_usd']
    return 'near' if not budget or cost * 100 >= budget * 80 else 'offer'


def render_billing(context, contact_email=None, checkout=None):
    usage, billing = context['subscription'], context['billing']
    csrf, state = context.get('csrf_token', ''), billing_state(context, checkout)
    budget, cost = usage['free_budget_nano_usd'], usage['estimated_cost_nano_usd']
    used = min(100, cost * 100 // budget) if budget else 100
    available = bool(billing.get('enabled'))
    subscribe = _form('/vault/billing/checkout', 'Continue to Stripe to subscribe', csrf, disabled=not available,
                      note='You leave Ledger for a Stripe-hosted page. Nothing is charged until you confirm there.'
                      if available else None)
    if not available:
        subscribe += ('<p>Online subscription is not open yet. '
                      + vault_ui._contact_phrase(contact_email, 'Subscribe to Eisledger') + '.</p>')
    portal = (_form('/vault/billing/portal', 'Manage billing on Stripe', csrf, secondary=True,
                    note='Payment method, invoices and cancellation are handled on Stripe’s billing page.')
              if billing.get('portal_available') else '')
    renews = _date(billing.get('current_period_end'))
    notice = (_notice('You returned from Stripe without subscribing.', 'Nothing was charged and nothing changed.', calm=True)
              if checkout == 'canceled' and not usage['subscription_active'] else '')
    if state == 'offer':
        panel = ('<span class="billing-state">Optional for now</span><p>You can subscribe whenever you like. '
                 '<strong>Until the included AI work is used up, nothing changes if you don’t.</strong></p>' + subscribe)
    elif state == 'near':
        notice = notice or _notice('Most of the included AI work is used.', 'When it runs out, a subscription is needed to start new work. Everything already prepared stays available either way.', calm=True)
        panel = '<span class="billing-state warn">Allowance nearly used</span><p>Subscribe now to avoid any pause in new work.</p>' + subscribe
    elif state == 'paused':
        notice = _notice('A subscription is needed to start new work.', 'The included AI work is used up. Documents you email are still received and kept; Eisledger prepares them as soon as Stripe confirms your subscription. Work that had already started was finished.')
        panel = ('<span class="billing-state warn">New work paused</span><p><strong>Still available:</strong> reading your Ledger, '
                 'downloading documents and emailing Eisledger.</p>' + subscribe)
    elif state == 'confirming':
        notice = _notice('Confirming your subscription with Stripe.', 'Returning from Stripe does not activate anything on its own. Your subscription becomes active when Stripe confirms the payment, usually within seconds. Refreshing this page changes nothing.', calm=True)
        panel = ('<span class="billing-state">Awaiting Stripe confirmation</span><p>Subscribing again is locked while this payment is confirmed, so you cannot pay twice.</p>'
                 + _form('', 'Continue to Stripe to subscribe', csrf, disabled=True))
    elif state == 'usage_unknown':
        notice = _notice('We need to check your usage before starting new AI work.', 'This does not mean your included work is used up. Your documents are kept; you do not need to resend them.')
        panel = '<span class="billing-state">Checking usage</span><p>You can still subscribe now if you wish.</p>' + subscribe
    elif state == 'ended':
        notice = _notice('Your subscription has ended.', 'Everything prepared while you were subscribed stays here, with its evidence. Starting new AI work needs a subscription again.', calm=True)
        panel = '<span class="billing-state">Ended</span><p>Subscribe again any time; a new yearly period starts when Stripe confirms.</p>' + subscribe + portal
    elif state == 'active':
        panel = ('<span class="billing-state ok">Active</span>'
                 + (f'<p>Renews on <strong>{escape(renews)}</strong> at €99 excluding VAT. Stripe emails you before renewing.</p>'
                    if renews else '<p>Your subscription is active.</p>') + portal)
    elif state == 'canceling':
        notice = _notice('Your subscription will not renew.', f'It stays active until {renews}. You can resume it on Stripe’s billing page before then.'
                         if renews else 'It stays active until the end of the paid period.', calm=True)
        panel = '<span class="billing-state ok">Active</span><span class="billing-state">Not renewing</span><p>No further charge.</p>' + portal
    else:  # past_due
        notice = _notice('Your renewal payment did not go through.', 'Stripe will try again automatically. Updating your payment method on Stripe’s billing page settles it straight away. Nothing has been lost.')
        panel = '<span class="billing-state warn">Payment failed</span><p>Stripe is retrying the renewal.</p>' + portal
    meter = ''
    if not usage['subscription_active']:
        meter = (f'<div class="billing-meter"><p class="eyebrow">Included AI work before subscribing</p>'
                 f'<div class="bar{" near" if used >= 80 else ""}" role="meter" aria-valuemin="0" aria-valuemax="100" '
                 f'aria-valuenow="{used}" aria-label="Included AI work used"><span style="width:{used}%"></span></div>'
                 f'<p>{used}% of the included AI work used'
                 + ('' if usage['usage_complete'] else '; some recent work is still being counted') + '.</p></div>')
    heading = 'Subscribed' if usage['subscription_active'] else 'Not subscribed'
    body = f"""{STYLES}
<section class="shell hero" aria-labelledby="page-title">
  <p class="eyebrow">Settings · Billing</p>
  <h1 id="page-title">Ledger support</h1>
  <p class="company">One subscription, once a year. It pays for Eisledger’s AI-assisted bookkeeping. <strong>Human reviews are never part of it</strong>; each is a separate one-time purchase.</p>
</section>
<section class="shell rule-section" aria-labelledby="plan-title" data-billing-state="{state}">
  {notice}
  <div class="billing-plan">
    <div>
      <p class="eyebrow">Your plan</p>
      <h2 id="plan-title">AI-augmented Ledger support</h2>
      <p class="billing-price">€99 <small>per year · excluding VAT</small></p>
      <p class="orientation">Billed once a year by Stripe on behalf of Eisledger. VAT and the total appear on the invoice Stripe issues; they are not calculated on this page.</p>
      <ul class="billing-covers" aria-label="What the subscription covers">
        <li>Eisledger keeps reading the documents you email and preparing your books.</li>
        <li>Prepared TVA, year-end and payroll work stays visible here, with its evidence.</li>
        <li class="not">A person reviewing a filing: that is a separate one-time purchase.</li>
        <li class="not">Filing or representing you before an authority: never included.</li>
      </ul>
      {meter}
    </div>
    <aside class="billing-panel" aria-live="polite"><p class="eyebrow">{heading}</p>{panel}</aside>
  </div>
</section>"""
    return vault_ui._shell(title='Billing', active='billing', body=body, company=None, contact_email=contact_email)


def register_subscription_routes(application, control, authorized, contact_email):
    from urllib.parse import parse_qs
    from fastapi import Cookie, HTTPException, Request
    from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
    from .vault_gateway import SESSION_COOKIE

    def context(session):
        authorized(session)
        result = control.call('billing_status', session=session or '')
        if not result.get('ok'):
            raise HTTPException(403 if result.get('error') == 'owner_required' else 503,
                                detail='Billing status unavailable')
        return result

    @application.get('/vault/app/billing')
    def billing_page(checkout: str | None = None,
                     session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
        page = render_billing(context(session), contact_email,
                              checkout if checkout in {'returned', 'canceled'} else None)
        # The two forms redirect to Stripe-hosted pages; allow only those form targets.
        csp = ("default-src 'none'; script-src 'self'; script-src-attr 'none'; style-src 'unsafe-inline'; "
               f"form-action 'self' {STRIPE_FORM_ACTIONS}; base-uri 'none'; frame-ancestors 'none'")
        return HTMLResponse(page, headers={'Content-Security-Policy': csp})

    @application.get('/vault/app/subscription')
    def subscription_moved():
        return RedirectResponse('/vault/app/billing', status_code=308)

    @application.get('/vault/billing')
    def billing_status(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
        result = context(session)
        return JSONResponse({'subscription': result['subscription'], 'billing': result['billing']})

    async def stripe_redirect(request: Request, action: str, session: str | None):
        current = context(session)
        if (not current.get('origin') or request.headers.get('origin') != current['origin']
                or request.headers.get('sec-fetch-site') not in {None, 'same-origin'}):
            raise HTTPException(403, detail='invalid_origin')
        body = await request.body()
        try:
            values = parse_qs(body.decode('utf-8'), strict_parsing=True, max_num_fields=1) if len(body) <= 512 else None
        except (ValueError, UnicodeError):
            values = None
        if not values or set(values) != {'csrf_token'} or len(values['csrf_token']) != 1:
            raise HTTPException(400, detail='invalid_input')
        result = control.call('billing_' + action, session=session or '', csrf_token=values['csrf_token'][0])
        if not result.get('ok'):
            if result.get('error') == 'already_subscribed':
                return RedirectResponse('/vault/app/billing', status_code=303)
            code = 403 if result.get('error') in {'invalid_csrf', 'owner_required'} else 503
            raise HTTPException(code, detail=result.get('error') or 'billing_failed')
        target = str(result.get('redirect', ''))
        if not target.startswith(('https://checkout.stripe.com/', 'https://billing.stripe.com/')):
            raise HTTPException(502, detail='billing_failed')
        return RedirectResponse(target, status_code=303)

    @application.post('/vault/billing/checkout')
    async def billing_checkout(request: Request, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
        return await stripe_redirect(request, 'checkout', session)

    @application.post('/vault/billing/portal')
    async def billing_portal(request: Request, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
        return await stripe_redirect(request, 'portal', session)

    @application.post('/vault/stripe/webhook')
    async def stripe_webhook(request: Request):
        # Public, sessionless. The control plane verifies the signature with a secret
        # this gateway never holds, then re-reads the subscription from Stripe.
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 256 * 1024:
                return JSONResponse({'received': False}, status_code=413)
        try:
            payload = body.decode('utf-8')
        except UnicodeError:
            return JSONResponse({'received': False}, status_code=400)
        result = control.call('stripe_webhook', payload=payload,
                              signature=request.headers.get('stripe-signature', ''))
        return JSONResponse({'received': bool(result.get('ok'))}, status_code=200 if result.get('ok') else 400)
