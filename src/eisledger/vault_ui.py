"""Server-rendered read-only pages for the client vault.

The vault gateway API stays JSON. These renderings expose the same payloads on
separate authenticated ``/vault/app`` routes. Every page is
view/download only: no scripts, no uploads, no payments, no signing, no
approvals, and no action language. Anything that changes the books happens by
email. All interpolated values are HTML-escaped; the CSP forbids scripts, so
nothing here relies on JavaScript.
"""

from __future__ import annotations

import html
import math
import re
from datetime import datetime
from typing import Any
from urllib.parse import quote

APP_STYLES = """
:root {
  --bg: oklch(98% 0.004 95);
  --surface: oklch(100% 0.002 95);
  --fg: oklch(20% 0.018 70);
  --muted: oklch(48% 0.012 70);
  --border: oklch(90% 0.006 95);
  --accent: oklch(52% 0.10 28);
  --success: oklch(43% 0.09 150);
  --font-display: 'Iowan Old Style', Charter, Georgia, serif;
  --font-body: -apple-system, 'Segoe UI', system-ui, sans-serif;
  --font-mono: ui-monospace, 'SFMono-Regular', Consolas, monospace;
  --page: min(1180px, calc(100% - 48px));
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--fg);
  font: 16px/1.6 var(--font-body);
  -webkit-font-smoothing: antialiased;
}
a { color: inherit; }
a:focus-visible, button:focus-visible, summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 4px;
}
.shell { width: var(--page); margin-inline: auto; }
.eyebrow {
  margin: 0;
  font: 550 12px/1.4 var(--font-mono);
  letter-spacing: .08em;
  text-transform: uppercase;
  color: var(--muted);
}
.site-header {
  min-height: 92px;
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 34px;
  align-items: center;
  border-bottom: 1px solid var(--fg);
}
.wordmark { font: 600 25px/1 var(--font-display); text-decoration: none; letter-spacing: -.02em; }
.wordmark span { color: var(--accent); }
.secure-status {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  color: var(--muted);
  font-size: 13px;
  white-space: nowrap;
}
.secure-status::before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 0 3px oklch(43% .09 150 / .12);
}
.email-link {
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  color: var(--accent);
  font-weight: 550;
  text-underline-offset: 5px;
  text-decoration-thickness: 1px;
}
.email-link:hover { color: oklch(42% .10 28); }
.primary-nav {
  width: var(--page);
  margin: 0 auto;
  min-height: 54px;
  display: flex;
  align-items: center;
  gap: 24px;
  border-bottom: 1px solid var(--border);
  overflow-x: auto;
}
.primary-nav a {
  flex: 0 0 auto;
  font: 550 11px/44px var(--font-mono);
  letter-spacing: .07em;
  text-transform: uppercase;
  text-decoration: none;
  color: var(--muted);
}
.primary-nav a[aria-current="page"], .primary-nav a:hover { color: var(--fg); }
.hero { padding: clamp(64px, 9vw, 110px) 0 54px; }
.hero-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(250px, .65fr);
  gap: 60px;
  align-items: end;
}
h1, h2, h3 { font-family: var(--font-display); font-weight: 500; margin: 0; }
h1 { max-width: 720px; font-size: clamp(44px, 6.5vw, 78px); line-height: 1.05; letter-spacing: -.03em; margin: 9px 0 14px; }
h2 { font-size: clamp(30px, 4vw, 44px); line-height: 1.12; letter-spacing: -.02em; }
.company { margin: 8px 0 0; font-size: 17px; color: var(--muted); }
.orientation { margin: 26px 0 0; max-width: 62ch; color: var(--muted); font-size: 14px; }
.orientation a { color: var(--fg); text-underline-offset: 4px; }
.period-block { padding-bottom: 9px; }
.period-block .period { margin: 8px 0 0; font: 500 clamp(24px, 3vw, 34px)/1.2 var(--font-display); letter-spacing: -.01em; }
.summary-strip {
  margin-top: 64px;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  border-top: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
}
.summary-item { padding: 22px 24px 20px 0; }
.summary-item + .summary-item { border-left: 1px solid var(--border); padding-left: 24px; }
.summary-number { font: 500 27px/1.2 var(--font-display); }
.summary-label { margin-top: 6px; color: var(--muted); font-size: 13px; }
.rule-section { border-top: 1px solid var(--fg); padding: clamp(52px, 7vw, 84px) 0; }
.rule-section h2 { margin-bottom: 12px; }
.section-lede { max-width: 60ch; margin: 0 0 40px; color: var(--muted); }
.section-lede a { color: var(--fg); text-underline-offset: 4px; }
.section-index {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  border-top: 1px solid var(--border);
}
.section-index a {
  display: block;
  padding: 18px 18px 18px 0;
  border-bottom: 1px solid var(--border);
  text-decoration: none;
}
.section-index a:hover .section-name { text-decoration: underline; text-underline-offset: 4px; }
.section-name { display: block; font-weight: 550; }
.section-state { display: block; color: var(--muted); font: 550 11px/1.6 var(--font-mono); letter-spacing: .08em; text-transform: uppercase; }
.doc-group { margin-top: 52px; scroll-margin-top: 24px; }
.doc-group:first-of-type { margin-top: 0; }
.group-title {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 20px;
  padding-bottom: 13px;
  border-bottom: 1px solid var(--fg);
}
.group-title h3 { font-size: 23px; letter-spacing: -.01em; }
.group-count { color: var(--muted); font-size: 13px; white-space: nowrap; }
.group-note { margin: 14px 0 0; color: var(--muted); font-size: 13px; }
.doc-row {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 96px 48px;
  gap: 18px;
  align-items: center;
  min-height: 72px;
  border-bottom: 1px solid var(--border);
}
.doc-icon { color: var(--muted); width: 21px; height: 24px; }
.doc-name { font-weight: 550; line-height: 1.35; }
.doc-sub { display: block; color: var(--muted); font-size: 13px; font-weight: 400; }
.doc-meta { color: var(--muted); font-size: 13px; white-space: nowrap; }
.download {
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  justify-self: end;
  border: 1px solid transparent;
  color: var(--fg);
}
.download:hover { background: var(--surface); border-color: var(--border); }
.download.textual { width: auto; padding: 0 14px; font-weight: 550; text-underline-offset: 4px; text-decoration: underline; }
.download.textual:hover { text-decoration-thickness: 2px; background: none; border-color: transparent; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th {
  text-align: left;
  color: var(--muted);
  font: 550 11px/1.4 var(--font-mono);
  letter-spacing: .08em;
  text-transform: uppercase;
  padding: 0 14px 13px;
  border-bottom: 1px solid var(--fg);
}
td { padding: 16px 14px; border-bottom: 1px solid var(--border); vertical-align: top; }
th:first-child, td:first-child { padding-left: 0; }
th:last-child, td:last-child { padding-right: 0; }
th.number, td.number { text-align: right; }
.desc { font-weight: 550; }
.sub { display: block; color: var(--muted); font-size: 13px; }
.number { font-variant-numeric: tabular-nums; white-space: nowrap; }
.account-link { text-underline-offset: 4px; }
.slot {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 96px 96px;
  gap: 20px;
  align-items: center;
  min-height: 72px;
  border-bottom: 1px solid var(--border);
}
.slot:first-of-type { border-top: 1px solid var(--border); }
.slot-name { font-weight: 550; }
.slot-note { display: block; color: var(--muted); font-size: 13px; }
.facts { margin: 0; border-top: 1px solid var(--fg); }
.fact {
  display: grid;
  grid-template-columns: minmax(160px, .4fr) minmax(0, 1fr);
  gap: 24px;
  padding: 18px 0;
  border-bottom: 1px solid var(--border);
}
.fact dt { color: var(--muted); font: 550 11px/1.7 var(--font-mono); letter-spacing: .08em; text-transform: uppercase; }
.fact dd { margin: 0; font-weight: 550; }
.movement {
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr) 110px 110px 110px;
  gap: 18px;
  align-items: center;
  min-height: 72px;
  border-bottom: 1px solid var(--border);
}
.movement.head {
  min-height: 44px;
  border-bottom: 1px solid var(--fg);
  font: 550 11px/1.4 var(--font-mono);
  letter-spacing: .08em;
  text-transform: uppercase;
  color: var(--muted);
}
.movement time { color: var(--muted); font-size: 14px; }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.back-link { display: inline-block; margin-bottom: 20px; font: 550 11px/1.4 var(--font-mono); letter-spacing: .07em; text-transform: uppercase; text-decoration: none; color: var(--muted); }
.back-link:hover { color: var(--fg); }
.empty {
  padding: 30px 0;
  border-top: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
  color: var(--muted);
  max-width: 62ch;
}
.empty a { color: var(--fg); text-underline-offset: 4px; }
.reassurance { background: var(--fg); color: var(--bg); padding: clamp(56px, 8vw, 92px) 0; }
.reassurance-grid { display: grid; grid-template-columns: 1fr 2fr; gap: 40px; }
.reassurance .eyebrow { color: oklch(78% .008 80); }
.reassurance blockquote {
  margin: 0;
  max-width: 820px;
  font: 500 clamp(24px, 3.6vw, 38px)/1.32 var(--font-display);
  letter-spacing: -.015em;
}
.reassurance-contact { margin: 30px 0 0; color: oklch(82% .008 80); }
.reassurance-contact a { color: var(--bg); text-underline-offset: 5px; }
.reassurance-contact a:hover { color: oklch(88% .03 70); }
.legal-line {
  border-top: 1px solid oklch(100% 0 0 / .16);
  margin-top: 56px;
  padding-top: 20px;
  color: oklch(72% .008 80);
  font-size: 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
}
.legal-line .wordmark { font-size: 17px; color: var(--bg); }
.quiet-form { margin: 0; }
.quiet-button {
  background: none;
  border: 0;
  padding: 0;
  color: inherit;
  font: 550 11px/1.6 var(--font-mono);
  letter-spacing: .08em;
  text-transform: uppercase;
  text-decoration: underline;
  text-underline-offset: 4px;
  cursor: pointer;
}
@media (max-width: 780px) {
  :root { --page: min(100% - 32px, 680px); }
  .site-header { grid-template-columns: 1fr auto; gap: 10px; min-height: 82px; }
  .secure-status { grid-column: 1 / -1; grid-row: 2; padding-bottom: 14px; }
  .hero { padding-top: 56px; }
  .hero-grid, .reassurance-grid { grid-template-columns: 1fr; gap: 26px; }
  .summary-strip, .section-index { grid-template-columns: 1fr; }
  .summary-item, .summary-item + .summary-item { padding: 16px 0; border-left: 0; }
  .summary-item + .summary-item { border-top: 1px solid var(--border); }
  .doc-row { grid-template-columns: 26px minmax(0, 1fr) 44px; gap: 12px; padding: 14px 0; }
  .doc-meta { grid-column: 2; }
  .download { grid-column: 3; grid-row: 1 / span 2; }
  .slot { grid-template-columns: minmax(0, 1fr) 80px; padding: 14px 0; gap: 12px; }
  .slot .doc-meta { grid-column: 1; }
  table, thead, tbody, tr, th, td { display: block; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; }
  tr { padding: 14px 0; border-bottom: 1px solid var(--border); }
  td { display: grid; grid-template-columns: 105px 1fr; padding: 4px 0; border: 0; text-align: left !important; }
  td::before { content: attr(data-label); color: var(--muted); font: 550 10px/1.5 var(--font-mono); letter-spacing: .07em; text-transform: uppercase; }
  .number { white-space: normal; }
  .fact { grid-template-columns: 1fr; gap: 4px; }
  .movement { grid-template-columns: 1fr auto; padding: 14px 0; }
  .movement.head { display: none; }
  .movement .num { grid-column: 2; }
  .legal-line { display: block; }
  .legal-line > * { display: block; margin-top: 6px; }
}
@media (max-width: 390px) {
  :root { --page: calc(100% - 24px); }
  h1 { font-size: 42px; }
  .email-link { font-size: 14px; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
}
"""

GATE_STYLES = """
:root {
  --bg: oklch(98% 0.004 95);
  --surface: oklch(100% 0.002 95);
  --fg: oklch(20% 0.018 70);
  --muted: oklch(48% 0.012 70);
  --border: oklch(90% 0.006 95);
  --accent: oklch(52% 0.10 28);
  --font-display: 'Iowan Old Style', Charter, Georgia, serif;
  --font-body: -apple-system, 'Segoe UI', system-ui, sans-serif;
  --font-mono: ui-monospace, 'SFMono-Regular', Consolas, monospace;
}
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; background: var(--bg); color: var(--fg); font: 16px/1.6 var(--font-body); }
a { color: inherit; }
a:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px; }
.header { width: min(1180px, calc(100% - 48px)); margin: auto; min-height: 92px; display: flex; align-items: center; border-bottom: 1px solid var(--fg); }
.wordmark { color: var(--fg); font: 600 25px var(--font-display); text-decoration: none; }
.wordmark span { color: var(--accent); }
main { width: min(1180px, calc(100% - 48px)); margin: auto; min-height: calc(100vh - 92px); display: grid; align-content: center; padding: 70px 0; }
.eyebrow { margin: 0; color: var(--muted); font: 550 11px/1.4 var(--font-mono); letter-spacing: .08em; text-transform: uppercase; }
h1 { max-width: 750px; font: 500 clamp(44px, 7vw, 72px)/1.06 var(--font-display); letter-spacing: -.03em; margin: 12px 0 22px; }
.copy { max-width: 590px; color: var(--muted); margin: 0 0 30px; }
.copy a { color: var(--fg); text-underline-offset: 4px; }
.action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 48px;
  width: max-content;
  padding: 0 20px;
  border: 0;
  background: var(--fg);
  color: var(--bg);
  text-decoration: none;
  font: 550 16px/1.4 var(--font-body);
  cursor: pointer;
}
.action:hover { background: oklch(28% .018 70); }
.note { margin-top: 28px; padding-top: 22px; border-top: 1px solid var(--border); max-width: 590px; font-size: 13px; color: var(--muted); }
.note a { color: var(--fg); text-underline-offset: 4px; }
@media (max-width: 390px) {
  .header, main { width: calc(100% - 24px); }
  h1 { font-size: 40px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { transition-duration: .01ms !important; animation-duration: .01ms !important; }
}
"""

_FILE_ICONS = """<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<symbol id="file-icon" viewBox="0 0 24 28"><path d="M3.5 1.5h10l7 7v18h-17z" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M13.5 1.5v7h7" fill="none" stroke="currentColor" stroke-width="1.5"/></symbol>
<symbol id="down-icon" viewBox="0 0 24 24"><path d="M12 3v12m-4-4 4 4 4-4M5 20h14" fill="none" stroke="currentColor" stroke-width="1.7"/></symbol>
</defs></svg>"""

NAV_ITEMS = (
    ("/vault/app", "The vault", "vault"),
    ("/vault/app/documents", "Documents", "documents"),
    ("/vault/app/grand-livre", "The ledger", "ledger"),
    ("/vault/app/tva", "TVA", "tva"),
    ("/vault/app/year-end", "Year-end", "year_end"),
    ("/vault/app/correspondence", "Correspondence", "correspondence"),
    ("/vault/app/company", "Company", "company"),
)

CATEGORY_ORDER = (
    "sales_invoices",
    "purchase_invoices",
    "receipts",
    "bank_statements",
    "payment_proofs",
    "payroll_social",
    "direct_tax",
    "tva",
    "year_end",
    "contracts",
    "fixed_assets",
    "correspondence",
    "needs_review",
    "other",
)

CATEGORY_LABELS = {
    "sales_invoices": "Sales invoices",
    "purchase_invoices": "Supplier invoices",
    "receipts": "Receipts",
    "bank_statements": "Bank",
    "payment_proofs": "Payment proofs",
    "payroll_social": "Payroll and social",
    "direct_tax": "Direct tax",
    "tva": "TVA",
    "year_end": "Year-end",
    "contracts": "Contracts",
    "fixed_assets": "Fixed assets",
    "correspondence": "Correspondence",
    "needs_review": "Being checked",
    "other": "Other documents",
}

SECTION_LABELS = {
    "grand_livre": ("The ledger", "/vault/app/grand-livre"),
    "documents": ("Documents", "/vault/app/documents"),
    "tva": ("TVA", "/vault/app/tva"),
    "year_end": ("Year-end", "/vault/app/year-end"),
    "correspondence": ("Correspondence", "/vault/app/correspondence"),
    "needs_review": ("Being checked", "/vault/app/needs-review"),
}

STATUS_LABELS = {
    "ready": "Ready",
    "working": "Work in progress",
    "provisioning": "Being set up",
    "provisioning_failed": "Setup paused — we are looking into it",
    "agent_error": "Paused — we are looking into it",
    "needs_client_input": "Waiting for your reply by email",
    "bookkeeping_in_progress": "Bookkeeping in progress",
}

OPEN_STATES = {"active", "expired", "used", "revoked", "superseded", "invalid"}
OPAQUE_HANDLE = re.compile(r"^[a-z]+_[a-f0-9]{24}$")

_MONTHS_LONG = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_MONTHS_SHORT = tuple(name[:3] for name in _MONTHS_LONG)


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _humanize(status: Any) -> str:
    text = str(status or "").strip()
    if not text:
        return "Active"
    return STATUS_LABELS.get(text, text.replace("_", " ").capitalize())


def _day(value: Any) -> str:
    """Render an ISO date/datetime as '31 August 2026'; fall back to the raw text."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return text
    return f"{parsed.day} {_MONTHS_LONG[parsed.month - 1]} {parsed.year}"


def _short_day(value: Any) -> str:
    """Render an ISO date as '31 Aug 2026'; fall back to the raw text."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return text
    return f"{parsed.day} {_MONTHS_SHORT[parsed.month - 1]} {parsed.year}"


def _size(value: Any) -> str:
    try:
        size = int(value)
    except (TypeError, ValueError):
        return ""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _money(value: Any, currency: Any) -> str:
    amount = _number(value)
    if amount is None:
        return "—"

    text = f"{amount:,.2f}"
    code = str(currency or "").strip()
    if code == "EUR":
        return f"€{text}"
    if code:
        return f"{text} {_esc(code)}"
    return text


def _number(value: Any) -> float | None:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return None
    return amount if math.isfinite(amount) else None


def _handle(value: Any) -> str | None:
    handle = str(value or "")
    return handle if OPAQUE_HANDLE.fullmatch(handle) else None


def _contact(contact_email: str | None) -> str:
    return str(contact_email or "").strip()


def _mailto(contact_email: str | None, subject: str | None = None) -> str:
    address = _contact(contact_email)
    if not address:
        return ""
    url = f"mailto:{quote(address, safe='@')}"
    if subject:
        url += f"?subject={quote(subject)}"
    return url


def _email_link(contact_email: str | None, subject: str | None = None, label: str = "Email Eisledger") -> str:
    url = _mailto(contact_email, subject)
    if not url:
        return ""
    return f'<a class="email-link" href="{_esc(url)}">{_esc(label)}</a>'


def _contact_phrase(contact_email: str | None, subject: str | None = None) -> str:
    url = _mailto(contact_email, subject)
    if url:
        return f'<a href="{_esc(url)}">{_esc(_contact(contact_email))}</a>'
    return "email Eisledger"


def _gate_page(
    *,
    title: str,
    heading: str,
    copy: str,
    eyebrow: str = "Secure access",
    form_action: str | None = None,
    button_label: str | None = None,
    link_href: str | None = None,
    note: str | None = None,
) -> str:
    if form_action and button_label:
        control = (
            f'<form method="post" action="{_esc(form_action)}">'
            f'<button class="action" type="submit">{_esc(button_label)}</button></form>'
        )
    elif link_href and button_label:
        control = f'<a class="action" href="{_esc(link_href)}">{_esc(button_label)}</a>'
    else:
        control = ""
    note_html = f'<p class="note">{note}</p>' if note else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)} | Eisledger</title>
<style>{GATE_STYLES}</style>
</head>
<body>
<header class="header"><a class="wordmark" href="/" aria-label="Eisledger home">Eisledger<span>.</span></a></header>
<main>
<p class="eyebrow">{_esc(eyebrow)}</p>
<h1>{_esc(heading)}</h1>
<p class="copy">{copy}</p>
{control}
{note_html}
</main>
</body>
</html>"""


def render_home(contact_email: str | None = None) -> str:
    return _gate_page(
        title="The vault",
        heading="Your accounting, in view.",
        copy=(
            "The Eisledger vault is a read-only view of your accounting information. "
            "It opens only from the private link Eisledger emails you — there is no "
            "password to remember and nothing here can be changed."
        ),
        link_href=_mailto(contact_email, "Vault access") or None,
        button_label="Email Eisledger" if _contact(contact_email) else None,
        note="To request access or any accounting action, email Eisledger.",
    )


def render_open(state: str, contact_email: str | None = None) -> str:
    if state not in OPEN_STATES:
        state = "invalid"
    if state == "active":
        return _gate_page(
            title="Open your vault",
            heading="Open your Eisledger vault.",
            copy="This is a read-only view of your accounting information.",
            form_action="/vault/session",
            button_label="Open vault",
            note="The link expires. Your documents remain safely stored.",
        )
    headings = {
        "expired": "This secure link has expired.",
        "used": "This link was already used.",
        "revoked": "This link is no longer available.",
        "superseded": "A newer link has replaced this one.",
        "invalid": "This link doesn’t open a vault.",
    }
    titles = {
        "expired": "Secure link expired",
        "used": "Secure link already used",
        "revoked": "Link unavailable",
        "superseded": "Link replaced",
        "invalid": "Link unavailable",
    }
    return _gate_page(
        title=titles[state],
        heading=headings[state],
        copy=(
            "Your documents remain safely stored. Request a fresh link — if this "
            "address is eligible, Eisledger will email it immediately."
        ),
        form_action="/vault/access/resend",
        button_label="Send a fresh link",
        note="Secure links only ever go to the verified email address Eisledger already has for you.",
    )


def render_confirmation(contact_email: str | None = None) -> str:
    return _gate_page(
        title="Check your email",
        heading="Check your email.",
        copy=(
            "If this link belongs to a verified Eisledger address, a fresh link "
            "is on its way."
        ),
        form_action="/vault/access/resend",
        button_label="Send again",
        note="The fresh link arrives only at the verified email address.",
    )


def render_error(status_code: int, contact_email: str | None = None) -> str:
    if status_code == 401:
        return _gate_page(
            title="Session ended",
            heading="Your secure session has ended.",
            copy=(
                "Open the latest link Eisledger emailed you, or request a fresh "
                "one from the email address we already have for you."
            ),
            link_href="/",
            button_label="Back to the start",
        )
    if status_code == 404:
        return _gate_page(
            title="Not found",
            heading="This page isn’t in your vault.",
            copy="The page you asked for does not exist or is no longer part of this view.",
            link_href="/vault/app",
            button_label="Back to the vault",
        )
    if status_code == 503:
        return _gate_page(
            title="Vault being prepared",
            heading="Your vault is being prepared.",
            copy=(
                "The latest records are being organised. Please try again in a "
                "few minutes."
            ),
            link_href="/vault/app",
            button_label="Try again",
        )
    return _gate_page(
        title="Something went wrong",
        heading="Something went wrong.",
        copy="This page could not be shown. Nothing in your vault has changed.",
        link_href="/vault/app",
        button_label="Back to the vault",
    )


def _nav(active: str) -> str:
    links = []
    for href, label, key in NAV_ITEMS:
        current = ' aria-current="page"' if key == active else ""
        links.append(f'<a href="{href}"{current}>{label}</a>')
    return (
        '<nav class="primary-nav" aria-label="Vault sections">'
        + "".join(links)
        + "</nav>"
    )


def _shell(
    *,
    title: str,
    active: str,
    body: str,
    company: str | None,
    contact_email: str | None,
    description: str | None = None,
) -> str:
    company_name = str(company or "").strip() or "Eisledger vault"
    subject = f"{company_name} — the vault" if company else None
    email = _email_link(contact_email, subject)
    if not email:
        email = '<span class="email-link">Email Eisledger</span>'
    meta = (
        f'<meta name="description" content="{_esc(description)}">' if description else ""
    )
    contact = _contact_phrase(contact_email, subject)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{meta}
<title>{_esc(title)} | Eisledger</title>
<style>{APP_STYLES}</style>
</head>
<body>
<header class="shell site-header">
  <a class="wordmark" href="/vault/app" aria-label="Eisledger, return to the vault overview">Eisledger<span>.</span></a>
  <div class="secure-status" role="status">Secure session active</div>
  {email}
</header>
{_nav(active)}
<main>
{body}
</main>
<footer class="reassurance">
  <div class="shell">
    <div class="reassurance-grid">
      <p class="eyebrow">A safe window</p>
      <div>
        <blockquote>This is your read-only window. Nothing here can be changed, paid, signed, or submitted. Your documents are stored safely; this secure session ends, your records do not.</blockquote>
        <p class="reassurance-contact">Questions are always welcome at {contact}.</p>
      </div>
    </div>
    <div class="legal-line">
      <span>Eisledger<span style="color:var(--accent)">.</span> · Secure access for {_esc(company_name)}</span>
      <form class="quiet-form" method="post" action="/vault/logout"><button class="quiet-button" type="submit">Sign out</button></form>
    </div>
  </div>
</footer>
</body>
</html>"""


def _doc_rows(documents: list[dict[str, Any]]) -> str:
    rows = []
    for item in documents:
        handle = _handle(item.get("handle"))
        title = _esc(item.get("title") or "Document")
        filename = _esc(item.get("filename") or "")
        size = _size(item.get("size"))
        download = (
            f'<a class="download" href="/vault/downloads/{handle}" '
            f'aria-label="Download {filename}"><svg width="18" height="18" '
            'aria-hidden="true"><use href="#down-icon"/></svg></a>'
            if handle
            else '<span class="download" aria-label="Download unavailable">—</span>'
        )
        rows.append(
            f"""<article class="doc-row">
<svg class="doc-icon" aria-hidden="true"><use href="#file-icon"/></svg>
<div class="doc-name">{title}<span class="doc-sub">{filename}</span></div>
<div class="doc-meta">{_esc(size)}</div>
{download}
</article>"""
        )
    return "".join(rows)


def _doc_groups(documents: list[dict[str, Any]]) -> str:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in documents:
        category = str(item.get("category") or "other")
        grouped.setdefault(category, []).append(item)
    ordered = [key for key in CATEGORY_ORDER if key in grouped]
    ordered.extend(sorted(key for key in grouped if key not in CATEGORY_ORDER))
    sections = []
    for key in ordered:
        items = grouped[key]
        label = CATEGORY_LABELS.get(key, key.replace("_", " ").capitalize())
        count = f"{len(items)} document" + ("s" if len(items) != 1 else "")
        note = ""
        if key == "needs_review":
            note = (
                '<p class="group-note">Eisledger is still checking these. Nothing '
                "is needed from you here — if something is required, we will email "
                "you.</p>"
            )
        sections.append(
            f"""<section class="doc-group" aria-labelledby="group-{_esc(key)}">
<div class="group-title"><h3 id="group-{_esc(key)}">{_esc(label)}</h3><span class="group-count">{_esc(count)}</span></div>
{note}
{_doc_rows(items)}
</section>"""
        )
    return "".join(sections)


def _slots(documents: list[dict[str, Any]]) -> str:
    rows = []
    for item in documents:
        handle = _handle(item.get("handle"))
        title = _esc(item.get("title") or "Document")
        filename = _esc(item.get("filename") or "")
        size = _esc(_size(item.get("size")))
        download = (
            f'<a class="download textual" href="/vault/downloads/{handle}" '
            f'aria-label="Download {filename}">Download</a>'
            if handle
            else '<span class="doc-meta">Unavailable</span>'
        )
        rows.append(
            f"""<div class="slot">
<div><span class="slot-name">{title}</span><span class="slot-note">{filename}</span></div>
<span class="doc-meta">{size}</span>
{download}
</div>"""
        )
    return "".join(rows)


def _empty(text: str, contact_email: str | None = None) -> str:
    return f'<p class="empty">{text}</p>'


def _summary_item(value: str, label: str) -> str:
    return (
        f'<div class="summary-item"><div class="summary-number">{value}</div>'
        f'<div class="summary-label">{_esc(label)}</div></div>'
    )


def render_index(
    payload: dict[str, Any],
    documents: dict[str, Any] | None,
    *,
    company: str | None = None,
    contact_email: str | None = None,
) -> str:
    company_name = str(payload.get("company") or company or "Your Eisledger workspace")
    updated = _day(payload.get("generated_at"))
    status = _humanize(payload.get("accounting_status"))
    guidance = str(
        payload.get("guidance") or "To request any accounting action, email Eisledger."
    )
    url = _mailto(contact_email, f"{company_name} — the vault")
    if url:
        guidance_html = _esc(guidance).replace(
            "email Eisledger.", f'<a href="{_esc(url)}">email Eisledger</a>.'
        )
        if guidance_html == _esc(guidance):
            guidance_html = f'{_esc(guidance)} (<a href="{_esc(url)}">{_esc(_contact(contact_email))}</a>)'
    else:
        guidance_html = _esc(guidance)

    items = [_summary_item(_esc(status), "Workspace status")]
    document_list: list[dict[str, Any]] = []
    if documents and isinstance(documents.get("documents"), list):
        document_list = documents["documents"]
        count = len(document_list)
        items.insert(
            0, _summary_item(_esc(f"{count:,}"), f"document{'s' if count != 1 else ''} on file")
        )
    if updated:
        items.append(_summary_item(_esc(updated), "Records updated"))
    summary = f'<div class="summary-strip">{"".join(items)}</div>'

    sections = payload.get("sections")
    index_links = []
    if isinstance(sections, dict):
        for key, (label, href) in SECTION_LABELS.items():
            state = sections.get(key)
            if state not in {"available", "not_available"}:
                continue
            state_label = "On file" if state == "available" else "Nothing yet"
            index_links.append(
                f'<a href="{href}"><span class="section-name">{_esc(label)}</span>'
                f'<span class="section-state">{state_label}</span></a>'
            )
    section_index = ""
    if index_links:
        section_index = (
            '<section class="shell rule-section" aria-labelledby="sections-title">'
            '<h2 id="sections-title">Where things live</h2>'
            '<p class="section-lede">Each area shows the client-visible records '
            "currently on file. Nothing displayed here is invented.</p>"
            f'<div class="section-index">{"".join(index_links)}</div></section>'
        )

    groups = ""
    if document_list:
        groups = (
            '<section class="shell rule-section" aria-labelledby="vault-title">'
            '<h2 id="vault-title">Latest documents</h2>'
            '<p class="section-lede">Your organised records, ready to read or download. '
            '<a href="/vault/app/documents">Browse every document</a>.</p>'
            f"{_FILE_ICONS}{_doc_groups(document_list[:24])}</section>"
        )

    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Your books</p>
      <h1 id="page-title">Everything in its place.</h1>
      <p class="company">{_esc(company_name)}</p>
      <p class="orientation">Your documents live in the <a href="/vault/app/documents">vault browser</a>. For a plain-language view of the books, visit <a href="/vault/app/grand-livre">the ledger</a>; prepared filings are in <a href="/vault/app/tva">TVA</a> and <a href="/vault/app/year-end">year-end</a>.</p>
    </div>
    <div class="period-block">
      <p class="eyebrow">Workspace status</p>
      <p class="period">{_esc(status)}</p>
    </div>
  </div>
  {summary}
</section>
{section_index}
{groups}
<section class="shell rule-section" aria-labelledby="guidance-title">
  <h2 id="guidance-title">Anything to change?</h2>
  <p class="section-lede">{guidance_html}</p>
</section>
"""
    return _shell(
        title=f"The vault — {company_name}",
        active="vault",
        body=body,
        company=company_name,
        contact_email=contact_email,
        description=f"A secure, read-only window into the books for {company_name}.",
    )


def render_documents(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
) -> str:
    documents = payload.get("documents")
    document_list = documents if isinstance(documents, list) else []
    count = len(document_list)
    if document_list:
        listing = _doc_groups(document_list)
    else:
        listing = _empty(
            "No documents are on file yet. Client-visible accounting documents "
            "appear here once they have been processed."
        )
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <p class="eyebrow">Read-only · organised by category</p>
  <h1 id="page-title">Documents</h1>
  <p class="company">{count:,} on file · updated {_esc(_day(payload.get('generated_at')))}</p>
</section>
<section class="shell rule-section" aria-label="All documents">
  {_FILE_ICONS}{listing}
</section>
"""
    return _shell(
        title="Documents",
        active="documents",
        body=body,
        company=company,
        contact_email=contact_email,
    )


def render_ledger(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
) -> str:
    entries = payload.get("entries")
    entry_list = entries if isinstance(entries, list) else []
    rows = []
    for entry in entry_list:
        date = _esc(_short_day(entry.get("date")))
        partner = str(entry.get("partner") or "").strip()
        label = str(entry.get("label") or "").strip()
        if partner and label:
            description = f'<span class="desc">{_esc(partner)}</span><span class="sub">{_esc(label)}</span>'
        elif partner or label:
            description = f'<span class="desc">{_esc(partner or label)}</span>'
        else:
            description = '<span class="desc">Entry</span>'
        account_name = str(entry.get("account_name") or "").strip()
        account_code = str(entry.get("account_code") or "").strip()
        account_label = " · ".join(part for part in (account_code, account_name) if part)
        handle = _handle(entry.get("account"))
        if handle:
            account_html = (
                f'<a class="account-link" href="/vault/app/accounts/{_esc(handle)}">'
                f"{_esc(account_label)}</a>"
            )
        else:
            account_html = _esc(account_label or "—")
        currency = str(entry.get("currency") or "").strip()
        debit = _number(entry.get("debit"))
        credit = _number(entry.get("credit"))
        rows.append(
            f"""<tr>
<td data-label="Date">{date}</td>
<td data-label="Description">{description}</td>
<td data-label="Account">{account_html}</td>
<td data-label="Debit" class="number">{_money(debit, currency) if debit not in {None, 0} else "—"}</td>
<td data-label="Credit" class="number">{_money(credit, currency) if credit not in {None, 0} else "—"}</td>
<td data-label="Balance" class="number">{_money(entry.get("balance"), currency)}</td>
</tr>"""
        )
    if entry_list:
        table = f"""<div class="table-wrap"><table>
<thead><tr><th scope="col">Date</th><th scope="col">Description</th><th scope="col">Account</th><th scope="col" class="number">Debit</th><th scope="col" class="number">Credit</th><th scope="col" class="number">Balance</th></tr></thead>
<tbody>{"".join(rows)}</tbody>
</table></div>"""
    else:
        table = _empty(
            "No posted entries yet. Once bookkeeping begins, the movements of "
            "your books appear here."
        )
    count = len(entry_list)
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Read-only · corrections happen by email</p>
      <h1 id="page-title">The ledger</h1>
      <p class="company">{_esc(company or "Eisledger vault")}</p>
    </div>
    <div class="period-block">
      <p class="eyebrow">Posted entries</p>
      <p class="period">{count:,}</p>
    </div>
  </div>
</section>
<section class="shell rule-section" aria-labelledby="entries-title">
  <h2 id="entries-title">Every posted entry</h2>
  <p class="section-lede">The record of your books, exactly as posted. <a href="/vault/downloads/grand-livre-csv">Download the ledger as CSV</a>. Updated {_esc(_day(payload.get('generated_at')))}.</p>
  {table}
</section>
"""
    return _shell(
        title="The ledger",
        active="ledger",
        body=body,
        company=company,
        contact_email=contact_email,
    )


def render_account(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
) -> str:
    account = payload.get("account")
    account = account if isinstance(account, dict) else {}
    code = str(account.get("code") or "").strip()
    name = str(account.get("name") or "").strip()
    label = " · ".join(part for part in (code, name) if part) or "Account"
    account_type = str(account.get("account_type") or account.get("type") or "")
    entries = payload.get("entries")
    entry_list = entries if isinstance(entries, list) else []
    rows = []
    for entry in entry_list:
        currency = str(entry.get("currency") or "").strip()
        debit = entry.get("debit")
        credit = entry.get("credit")
        balance = entry.get("balance")
        partner = str(entry.get("partner") or "").strip()
        text = str(entry.get("label") or "").strip()
        description = " — ".join(part for part in (partner, text) if part) or "Entry"
        rows.append(
            f"""<div class="movement">
<time>{_esc(_short_day(entry.get('date')))}</time>
<div><span class="desc">{_esc(description)}</span></div>
<span class="num">{_money(debit, currency)}</span>
<span class="num">{_money(credit, currency)}</span>
<span class="num">{_money(balance, currency)}</span>
</div>"""
        )
    if entry_list:
        movements = (
            '<div class="movement head"><span>Date</span><span>Description</span>'
            '<span class="num">Debit</span><span class="num">Credit</span>'
            '<span class="num">Balance</span></div>'
            + "".join(rows)
        )
    else:
        movements = _empty("No movements on this account yet.")
    type_line = (
        f'<p class="company">{_esc(account_type.replace("_", " "))}</p>' if account_type else ""
    )
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <a class="back-link" href="/vault/app/grand-livre">← The ledger</a>
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Read-only · corrections happen by email</p>
      <h1 id="page-title">{_esc(label)}</h1>
      {type_line}
    </div>
    <div class="period-block">
      <p class="eyebrow">Posted movements</p>
      <p class="period">{len(entry_list):,}</p>
    </div>
  </div>
</section>
<section class="shell rule-section" aria-label="Account movements">
  {movements}
</section>
"""
    return _shell(
        title=label,
        active="ledger",
        body=body,
        company=company,
        contact_email=contact_email,
    )


def render_company(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
) -> str:
    profile = payload.get("company")
    profile = profile if isinstance(profile, dict) else {}
    fields = (
        ("legal_name", "Legal name"),
        ("rcs_number", "RCS number"),
        ("vat_number", "VAT number"),
        ("registered_address", "Registered address"),
        ("fiscal_year_end", "Fiscal year-end"),
        ("vat_filing_frequency", "TVA filing frequency"),
    )
    rows = []
    for key, label in fields:
        value = profile.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        rows.append(
            f'<div class="fact"><dt>{_esc(label)}</dt><dd>{_esc(value.strip())}</dd></div>'
        )
    if rows:
        facts = f'<dl class="facts">{"".join(rows)}</dl>'
    else:
        facts = _empty("No company details are on file yet.")
    contact = _contact_phrase(contact_email, "Company details")
    if _contact(contact_email):
        contact = f"email {contact}"
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <p class="eyebrow">On record</p>
  <h1 id="page-title">Company</h1>
  <p class="company">The details Eisledger keeps on file.</p>
</section>
<section class="shell rule-section" aria-label="Company details">
  {facts}
  <p class="orientation">If any of these details are wrong or out of date, {contact}.</p>
</section>
"""
    return _shell(
        title="Company",
        active="company",
        body=body,
        company=company or profile.get("legal_name"),
        contact_email=contact_email,
    )


def render_document_section(
    kind: str,
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
) -> str:
    config = {
        "tva": {
            "title": "TVA",
            "eyebrow": "Read-only TVA records",
            "lede": "TVA reports and supporting documents appear here when available.",
            "empty": "No TVA documents are on file yet. When a return or worksheet is prepared, it appears here.",
        },
        "year_end": {
            "title": "Year-end",
            "eyebrow": "Read-only year-end records",
            "lede": "Annual reports and supporting documents appear here when available.",
            "empty": "No year-end documents are on file yet. When annual work is prepared, it appears here.",
        },
        "correspondence": {
            "title": "Correspondence",
            "eyebrow": "Letters and notices, kept in order",
            "lede": "Authority correspondence that concerns your company, stored and downloadable.",
            "empty": "No correspondence is on file yet. Letters and notices appear here once received and organised.",
        },
        "needs_review": {
            "title": "Being checked",
            "eyebrow": "Still on our desk, not yours",
            "lede": "Eisledger is still checking these documents. Nothing is needed from you here — if something is required, we will email you.",
            "empty": "Nothing is being checked right now.",
        },
    }[kind]
    documents = payload.get("documents")
    document_list = documents if isinstance(documents, list) else []
    available = payload.get("status") == "available" and document_list
    listing = _slots(document_list) if available else _empty(config["empty"])
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <p class="eyebrow">{_esc(config['eyebrow'])}</p>
  <h1 id="page-title">{_esc(config['title'])}</h1>
  <p class="company">{_esc(company or 'Eisledger vault')}</p>
</section>
<section class="shell rule-section" aria-label="{_esc(config['title'])} documents">
  <p class="section-lede">{_esc(config['lede'])}</p>
  {listing}
</section>
"""
    return _shell(
        title=str(config["title"]),
        active=kind,
        body=body,
        company=company,
        contact_email=contact_email,
    )
