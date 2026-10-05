"""Ledger subscription visibility. Checkout is intentionally not advertised as live."""
from . import vault_ui


def render_subscription(status, contact_email=None):
    if status['subscription_active']:
        state = 'Your subscription is active.'
    elif status['admission_reason'] == 'subscription_required':
        state = 'Your free allowance has been used. Subscribe to continue AI accounting support.'
    elif status['admission_reason'] == 'usage_unknown':
        state = 'We need to check your usage before starting further AI work. Your documents remain available.'
    else:
        state = 'You can subscribe at any time. AI support requires a subscription once your free allowance is used.'
    contact = vault_ui._email_link(contact_email, 'Subscribe to Eisledger') if contact_email else ''
    body = f'''<section class="shell hero"><h1 id="page-title">Subscription</h1>
      <h2>AI-augmented Ledger support</h2><p>€99/year excluding VAT.</p>
      <p>{state}</p><p>Human reviews are separate one-time purchases.</p>
      <p>Your existing records remain available when AI work is paused.</p>
      <p>Online subscription checkout is coming next.</p>{contact}</section>'''
    return vault_ui._shell(title='Subscription', active='subscription', body=body,
                           company=None, contact_email=contact_email)


def register_subscription_routes(application, control, authorized, contact_email):
    from fastapi import Cookie, HTTPException
    from fastapi.responses import HTMLResponse, JSONResponse
    from .vault_gateway import SESSION_COOKIE

    def context(session):
        authorized(session)
        result = control.call('subscription_status', session=session or '')
        if not result.get('ok'):
            raise HTTPException(403 if result.get('error') == 'owner_required' else 503,
                                detail='Subscription status unavailable')
        return result['subscription']

    @application.get('/vault/app/subscription')
    def subscription_page(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
        return HTMLResponse(render_subscription(context(session), contact_email))

    @application.get('/vault/subscription')
    def subscription_status(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
        return JSONResponse(context(session))
