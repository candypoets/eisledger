"""Server-rendered read-only pages for the client vault.

The vault gateway API stays JSON. These renderings expose the same payloads on
separate authenticated ``/vault/app`` routes. Every page is
read-only for accounting records. Company also exposes owner-only email contributor
management. An application-owned script changes the selected year. There are no uploads, payments, signing or filing approvals. Anything that changes the books happens by
email. All interpolated values are HTML-escaped; the CSP permits only same-origin external scripts.
"""

from __future__ import annotations

import html
import math
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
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
a:focus-visible, button:focus-visible, summary:focus-visible, input:focus-visible, select:focus-visible {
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
.year-period { margin: 10px 0 0; max-width: 62ch; color: var(--muted); font: 400 13px/1.5 var(--font-body); text-align: left; }
.year-period-warning { color: var(--accent); }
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

.financial-summary { margin-top: 76px; }
.financial-period-form { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 18px; }
.financial-period-form label { font: 550 11px var(--font-mono); text-transform: uppercase; letter-spacing: .07em; }
.financial-period-form select, .financial-period-form button { font: inherit; color: var(--fg); background: var(--bg); border: 1px solid var(--border); padding: 9px 12px; max-width: 100%; }
.financial-period-form button { cursor: pointer; }
.metrics-grid { margin-top: 24px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); }
.metric { display: block; padding: 24px 26px 22px 0; min-width: 0; }
.metric:nth-child(3n+2), .metric:nth-child(3n+3) { border-left: 1px solid var(--border); padding-left: 26px; }
.metric:nth-child(n+4) { border-top: 1px solid var(--border); }
.metric-number { font: 500 30px/1 var(--font-display); overflow-wrap: anywhere; }
.metric-label { margin: 6px 0 0; color: var(--muted); font: 400 14px/1.6 var(--font-body); }
.metric-source { margin-top: 10px; color: var(--muted); font: 550 10.5px/1.5 var(--font-mono); letter-spacing: .07em; text-transform: uppercase; }
.metric-partial .metric-source { color: var(--accent); }
.metric-qualifier { margin: 10px 0 0; font-size: 13px; color: var(--muted); }
.metric details { margin-top: 12px; font-size: 13px; color: var(--muted); overflow-wrap: anywhere; }
.metric summary { cursor: pointer; text-decoration: underline; text-underline-offset: 4px; }
.metric details p { margin: 8px 0 0; }
@media (max-width: 780px) {
  .financial-summary { margin-top: 52px; }
  .metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .metric { padding: 20px 12px 18px 0; }
  .metric:nth-child(3n+2), .metric:nth-child(3n+3) { border-left: 0; padding-left: 0; }
  .metric:nth-child(even) { border-left: 1px solid var(--border); padding-left: 14px; }
  .metric:nth-child(n+3) { border-top: 1px solid var(--border); }
  .metric-number { font-size: 26px; }
  .metric-label { font-size: 12px; line-height: 1.4; }
}
@media (max-width: 390px) {
  .metrics-grid { grid-template-columns: 1fr; }
  .metric, .metric:nth-child(even) { padding: 17px 0; border-left: 0; }
  .metric:nth-child(n+2) { border-top: 1px solid var(--border); }
}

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
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.contributors-section { padding: 36px 0 64px; }
.contributor-heading { display: flex; justify-content: space-between; align-items: center; gap: 24px; flex-wrap: wrap; }
.contributors-section h2 { font-size: 34px; }
.contributors-intro { max-width: 700px; color: var(--muted); }
.contributor-table { width: 100%; border-collapse: collapse; margin: 30px 0; }
.contributor-table th { text-align: left; font: 550 11px var(--font-mono); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); padding: 14px 12px 14px 0; border-bottom: 1px solid var(--fg); }
.contributor-table td { padding: 20px 12px 20px 0; border-bottom: 1px solid var(--border); font-size: 14px; }
.contributor-table strong { display: block; font-weight: 550; overflow-wrap: anywhere; }
.contributor-table small { display: block; color: var(--muted); overflow-wrap: anywhere; }
.contributor-table .quiet-button { color: var(--accent); min-height: 44px; font: 550 14px var(--font-body); text-transform: none; letter-spacing: normal; }
.contributor-meta { margin: 12px 0 0; color: var(--muted); font-size: 13px; max-width: 760px; }
.contributor-state { font: 550 11px var(--font-mono); text-transform: uppercase; letter-spacing: .04em; }
.contributor-active { color: var(--success); }
.contributor-suspended { color: var(--accent); }
.contributor-form { padding: 24px 0; border-block: 1px solid var(--border); margin-top: 28px; }
.contributor-form h3 { font-size: 25px; margin-bottom: 20px; }
.contributor-fields { display: grid; grid-template-columns: 1.4fr 1fr; gap: 24px; max-width: 800px; }
.contributor-form label { display: block; margin-bottom: 7px; font-size: 14px; }
.contributor-form input { width: 100%; box-sizing: border-box; padding: 12px; border: 1px solid var(--border); background: var(--bg); color: var(--fg); font: inherit; }
.contributor-button, .contributor-cancel { display: inline-block; box-sizing: border-box; min-height: 44px; padding: 10px 16px; border: 1px solid var(--fg); background: var(--fg); color: var(--surface); font: 550 14px/22px var(--font-body); cursor: pointer; text-decoration: none; }
.contributor-cancel { background: transparent; color: var(--fg); border-color: var(--border); }
.contributor-actions { display: flex; gap: 12px; margin-top: 20px; }
.contributor-empty { padding: 32px 0; border-block: 1px solid var(--border); margin: 28px 0; }
.contributor-empty h3 { font-size: 25px; }
.contributor-empty p { color: var(--muted); }
.contributor-example { border-top: 1px solid var(--border); padding-top: 30px; display: grid; grid-template-columns: .85fr 1.15fr; gap: 48px; }
.contributor-example h3 { font-size: 25px; }
.contributor-example p { color: var(--muted); max-width: 620px; }
.contributor-example dl { margin: 18px 0; display: grid; grid-template-columns: 36px minmax(0, 1fr); gap: 6px 18px; font-size: 14px; }
.contributor-example dt { color: var(--muted); }
.contributor-example dd { margin: 0; overflow-wrap: anywhere; }
.contributor-error { color: var(--accent); margin: 18px 0; }
@media (max-width: 700px) {
  .contributor-fields, .contributor-example { grid-template-columns: 1fr; gap: 20px; }
  .contributor-table thead { display: none; }
  .contributor-table tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; border-bottom: 1px solid var(--border); padding: 16px 0; }
  .contributor-table td { display: block; border: 0; padding: 5px 0; grid-column: 1; }
  .contributor-table td:not([data-label])::before { content: none; }
  .contributor-table td:last-child { grid-column: 2; grid-row: 1/5; }
  .contributor-table td[data-label]:before { content: attr(data-label) ': '; color: var(--muted); }
  .contributors-section h2 { font-size: 29px; }
}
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
.quiet { color: var(--muted); max-width: 62ch; }
.quiet a { color: var(--fg); text-underline-offset: 4px; }
.year-context { margin-left: auto; display: flex; gap: 16px; align-items: baseline; padding-left: 24px; border-left: 1px solid var(--border); }
.year-context a[aria-current="page"] { text-decoration: underline; text-underline-offset: 5px; }
.year-context .yc-label { font: 550 11px/44px var(--font-mono); text-transform: uppercase; color: var(--muted); }
@media (max-width: 760px) { .year-context { margin-left: 0; padding-left: 0; border-left: 0; } }
.year-switch {
  display: flex;
  gap: 20px;
  align-items: baseline;
  margin-top: 30px;
}
.year-switch a {
  font: 550 11px/1.6 var(--font-mono);
  letter-spacing: .08em;
  text-transform: uppercase;
  text-decoration: none;
  color: var(--muted);
}
.year-switch a:hover { color: var(--fg); }
.year-switch a[aria-current="page"] { color: var(--fg); text-decoration: underline; text-underline-offset: 5px; }
.person {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 20px;
  align-items: center;
  min-height: 66px;
  border-bottom: 1px solid var(--border);
}
.person:first-of-type { border-top: 1px solid var(--border); }
.person-amount { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.payroll-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  gap: 24px;
  align-items: center;
  min-height: 72px;
  padding: 14px 0;
  border-bottom: 1px solid var(--border);
}
.payroll-row:first-of-type { border-top: 1px solid var(--border); }
.payroll-status {
  font: 550 11px/1.6 var(--font-mono);
  letter-spacing: .08em;
  text-transform: uppercase;
  color: var(--muted);
  white-space: nowrap;
}
.payroll-amount { text-align: right; }
.payroll-amount .num { display: block; }
.doc-links { display: block; margin-top: 4px; font-size: 13px; color: var(--muted); }
.doc-links a { color: var(--fg); text-underline-offset: 3px; }
.year-total {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 24px;
  padding: 22px 0;
  border-bottom: 1px solid var(--fg);
}
.year-total strong { font: 500 22px var(--font-display); }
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
  .person { grid-template-columns: 1fr; padding: 14px 0; gap: 2px; }
  .person-amount { text-align: left; }
  .payroll-row { grid-template-columns: 1fr; gap: 2px; }
  .payroll-amount { text-align: left; }
  .year-total { grid-template-columns: 1fr; gap: 6px; }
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

APP_STYLES += """
.financial-summary-compact .metric { display:flex; flex-direction:column; }
.financial-summary-compact .metric-label { order:-1; margin-bottom:12px; font:400 13px var(--font-body); }
.navigation { display:flex; align-items:center; gap:24px; border-bottom:1px solid var(--border); }
.navigation .primary-nav { width:auto; margin:0; border:0; flex:1; gap:32px; }
.year-picker { display:flex; align-items:center; gap:10px; color:var(--muted); font-size:12px; }
.year-picker select,.year-picker button,.document-tools input,.document-tools select,.document-tools button { min-height:44px; padding:10px; border:1px solid var(--border); background:transparent; color:var(--fg); font:inherit; }
.secondary-nav { display:flex; gap:28px; border-bottom:1px solid var(--border); flex-wrap:wrap; }
.secondary-nav a { padding:18px 0; font-size:13px; text-decoration:none; color:var(--muted); }
.secondary-nav a[aria-current] { color:var(--fg); text-decoration:underline; text-decoration-color:var(--accent); text-underline-offset:8px; }
.v2-heading { padding-top:54px; padding-bottom:28px; }
.v2-heading h1 { font-size:52px; margin:14px 0 20px; line-height:1.12; }
.v2-intro { max-width:650px; font-size:17px; color:var(--muted); }
.document-tools { display:flex; flex-wrap:wrap; gap:16px; align-items:end; margin:26px 0; }
.document-tools label { display:flex; flex-direction:column; gap:6px; color:var(--muted); font-size:13px; }
.document-tools label:first-child { flex:1; }
.document-tools input { width:100%; }
.document-record { border-top:1px solid var(--border); padding:20px 0; overflow-wrap:anywhere; }
.document-record summary { cursor:pointer; display:flex; justify-content:space-between; gap:20px; }
.document-record strong { font-weight:500; }
.document-record small { display:block; color:var(--muted); margin-top:5px; }
.document-detail,.evidence-callout { padding:20px 24px; background:#f0ede7; margin:18px 0; font-size:14px; }
.document-detail p,.evidence-callout p { color:var(--muted); }
.evidence-callout { border-left:2px solid var(--accent); }
.v2-section { margin-bottom:40px; }
.work-status { padding:20px 0; border-top:1px solid var(--border); }
.work-status p { color:var(--muted); }
@media(max-width:700px) {
.navigation { display:block; padding-top:12px; }
.navigation .primary-nav { justify-content:space-between; gap:8px; overflow:visible; flex-wrap:wrap; }
.navigation .primary-nav a { font-size:12px; padding:12px 0; }
.year-picker { justify-content:flex-end; padding:10px 0; }
.v2-heading { padding-top:34px; }
.v2-heading h1 { font-size:39px; }
.document-tools { flex-direction:column; align-items:stretch; }
.document-record summary { display:block; }
.document-record summary > span:last-child { display:block; margin-top:12px; }
}

.navigation .primary-nav a[aria-current] { border-bottom:2px solid var(--accent); }
.v2-heading + .shell .financial-summary { margin-top:0; }

.navigation .primary-nav a { font:400 14px/1.6 var(--font-body); text-transform:none; letter-spacing:normal; min-height:68px; display:inline-flex; align-items:center; padding:0; }
.v2-heading h1 { font-family:Georgia,serif; font-weight:400; max-width:none; }
.v2-heading .eyebrow { font-weight:400; text-transform:none; letter-spacing:normal; }
.v2-section h2,.v2-heading + .shell h2 { font:400 28px/1.2 Georgia,serif; letter-spacing:-1px; }
.v2-section-head { display:flex; justify-content:space-between; align-items:baseline; gap:20px; }
.v2-section-head .quiet { font-size:12px; }
.document-tools label:first-of-type { flex:1; }
.v2-heading + .shell .metric-number { font-family:Georgia,serif; }
.more-figures { margin:24px 0; }
.more-figures > summary { cursor:pointer; }
.document-record summary > span:last-child { font-size:12px; }
@media(max-width:700px) {
.navigation .primary-nav a { font-size:12px; min-height:48px; }
.v2-section-head { display:block; }
.document-tools label:first-of-type { flex:auto; }
}
"""

NAV_ITEMS = (
    ("/vault/app", "Overview", "vault"),
    ("/vault/app/documents", "Documents", "documents"),
    ("/vault/app/accounting", "Accounting", "accounting"),
    ("/vault/app/needs-review", "Review", "needs_review"),
    ("/vault/app/company", "Settings", "company"),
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
    "grand_livre": ("Books", "/vault/app/grand-livre"),
    "documents": ("Documents", "/vault/app/documents"),
    "tva": ("TVA", "/vault/app/tva"),
    "payroll": ("Payroll", "/vault/app/payroll"),
    "year_end": ("Year-end", "/vault/app/year-end"),
    "correspondence": ("Correspondence", "/vault/app/correspondence"),
    "needs_review": ("Review", "/vault/app/needs-review"),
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
<title>{_esc(title)} | Eisledger Ledger</title>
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
        title="Ledger",
        heading="Your accounting, in view.",
        copy=(
            "Eisledger Ledger is a read-only view of your accounting information. "
            "It opens only from the private link Eisledger emails you — there is no "
            "password to remember and nothing here can be changed."
        ),
        link_href=_mailto(contact_email, "Ledger access") or None,
        button_label="Email Eisledger" if _contact(contact_email) else None,
        note="To request access or any accounting action, email Eisledger.",
    )


def render_open(state: str, contact_email: str | None = None) -> str:
    if state not in OPEN_STATES:
        state = "invalid"
    if state == "active":
        return _gate_page(
            title="Open your Ledger",
            heading="Open your Eisledger Ledger.",
            copy="This is a read-only view of your accounting information.",
            form_action="/vault/session",
            button_label="Open Ledger",
            note="The link expires. Your documents remain safely stored.",
        )
    headings = {
        "expired": "This secure link has expired.",
        "used": "This link was already used.",
        "revoked": "This link is no longer available.",
        "superseded": "A newer link has replaced this one.",
        "invalid": "This link doesn’t open your Ledger.",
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
            heading="This page isn’t in your Ledger.",
            copy="The page you asked for does not exist or is no longer part of this view.",
            link_href="/vault/app",
            button_label="Back to Overview",
        )
    if status_code == 503:
        return _gate_page(
            title="Ledger being prepared",
            heading="Your Ledger is being prepared.",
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
        copy="This page could not be shown. Nothing in your Ledger has changed.",
        link_href="/vault/app",
        button_label="Back to Overview",
    )


def resolve_year_context(documents: dict[str, Any] | None, payroll: dict[str, Any] | None,
                 ledger: dict[str, Any] | None, requested: str | None,
                 financial_summary: dict[str, Any] | None = None) -> dict[str, Any]:
    """Use the annual-accounts convention: a financial year is its start year."""
    periods = _financial_periods(financial_summary or {})
    values = [item.get("year") for item in (documents or {}).get("documents", [])]
    values.extend((payroll or {}).get("years", []))
    values.extend(item["date_from"][:4] for item in periods)
    for item in (ledger or {}).get("entries", []):
        day = str(item.get("date") or "")
        matching = [p for p in periods if p["date_from"] <= day <= p["date_to"]]
        if matching:
            values.extend(p["date_from"][:4] for p in matching)
        else:
            values.append(day[:4])
    years = {str(value) for value in values
             if re.fullmatch(r"[0-9]{4}", str(value)) and 1900 <= int(value) <= 2200}
    # A valid explicit year remains selected even when no records exist for it.
    if requested is not None and re.fullmatch(r"[0-9]{4}", requested) and 1900 <= int(requested) <= 2200:
        years.add(requested)
        selected = requested
    else:
        selected = max(years) if years else None
    matching = [p for p in periods if p["date_from"][:4] == selected]
    overlapping = [p for p in periods if p not in matching and any(
        p["date_from"] <= candidate["date_to"] and p["date_to"] >= candidate["date_from"]
        for candidate in matching)]
    matching.extend(overlapping)
    context = {"years": sorted(years, reverse=True), "selected": selected,
               "periods": matching, "date_from": None, "date_to": None,
               "calendar_year": False, "period_status": "unavailable"}
    if "overlapping_financial_periods" in (financial_summary or {}).get("reasons", []):
        context["period_status"] = "ambiguous"
    elif len(matching) == 1:
        first, last = matching[0]["date_from"], matching[0]["date_to"]
        context.update(date_from=first, date_to=last, period_status="available",
                       calendar_year=first == f"{selected}-01-01" and last == f"{selected}-12-31")
    elif len(matching) > 1:
        context["period_status"] = "ambiguous"
    elif selected and not any(p["date_from"][5:] != "01-01" or p["date_to"] != p["date_from"][:4] + "-12-31" for p in periods):
        # Preserve calendar browsing when no non-calendar convention is published.
        context.update(date_from=f"{selected}-01-01", date_to=f"{selected}-12-31",
                       calendar_year=True, period_status="calendar")
    selected_documents = _year_documents((documents or {}).get("documents", []), context)
    context["payroll_documents"] = [item for item in selected_documents if item.get("category") == "payroll_social"]
    context["section_states"] = {
        "grand_livre": "On file" if _year_entries((ledger or {}).get("entries", []), context) else "Nothing for this year",
        "payroll": "On file" if context["calendar_year"] and selected in (payroll or {}).get("per_year", {}) else "Nothing for this year",
    }
    for key, categories in {"documents": None, "tva": {"tva", "vat_tva"}, "year_end": {"year_end", "annual_accounts"},
                            "correspondence": {"correspondence"}, "needs_review": {"needs_review"}, "payroll": {"payroll_social"}}.items():
        items = [item for item in selected_documents if categories is None or item.get("category") in categories]
        if any(item.get("year") is not None for item in items):
            context["section_states"][key] = "On file"
        elif items:
            context["section_states"][key] = "Unassigned documents only"
        elif key != "payroll":
            context["section_states"][key] = "Nothing for this year"
    return context


def _year_documents(documents: list[dict[str, Any]], context: dict[str, Any] | None) -> list[dict[str, Any]]:
    selected = (context or {}).get("selected")
    return [item for item in documents if not selected or item.get("year") is None
            or str(item.get("year")) == selected]


def _year_entries(entries: list[dict[str, Any]], context: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not context or not context.get("selected"):
        return entries
    first = context.get("date_from")
    last = context.get("date_to")
    if not first or not last:
        return []
    return [entry for entry in entries if first <= str(entry.get("date") or "") <= last]


def _year_notice(context: dict[str, Any] | None) -> str:
    """Heading metadata; dates and unresolved period warnings stay explicit."""
    if not context or not context.get("selected"):
        return ""
    selected = context["selected"]
    if context.get("period_status") == "ambiguous":
        label = f"Year {selected} · Multiple financial periods are on file. Figures are unavailable until the period is clarified."
    elif context.get("date_from") and context.get("date_to"):
        label = f"{_day(context['date_from'])} – {_day(context['date_to'])}"
        return f'<p class="year-period">{_esc(label)}</p>'
    else:
        label = f"Year {selected} · Exact financial period dates are unavailable."
    return f'<p class="year-period year-period-warning" role="note">{_esc(label)}</p>'


def _nav(active: str, year_context: dict[str, Any] | None = None) -> str:
    accounting = active in {"accounting", "ledger", "tva", "payroll", "year_end"}
    parent = "accounting" if accounting else "documents" if active == "correspondence" else active
    links = []
    for href, label, key in NAV_ITEMS:
        current = ' aria-current="page"' if key == parent else ""
        links.append(f'<a href="{href}"{current}>{label}</a>')
    selector = ""
    if year_context and year_context.get("years"):
        options = ''.join(f'<option value="{_esc(year)}"' + (' selected' if year == year_context.get("selected") else '') + f'>{_esc(year)}</option>' for year in year_context["years"])
        selector = f'<form class="year-picker" method="get"><label for="financial-year">Year</label><select id="financial-year" name="year">{options}</select></form>'
    children = []
    if accounting:
        children = [("/vault/app/grand-livre", "Books", "ledger"), ("/vault/app/tva", "TVA", "tva"), ("/vault/app/payroll", "Payroll", "payroll"), ("/vault/app/year-end", "Year-end", "year_end")]
    elif parent == "documents":
        children = [("/vault/app/documents", "All documents", "documents"), ("/vault/app/correspondence", "Correspondence", "correspondence")]
    secondary = ''.join(f'<a href="{href}"' + (' aria-current="page"' if key == active else '') + f'>{label}</a>' for href, label, key in children)
    return '<div class="shell navigation"><nav class="primary-nav" aria-label="Ledger sections">' + ''.join(links) + '</nav>' + selector + '</div>' + (f'<nav class="shell secondary-nav" aria-label="{ "Accounting" if accounting else "Document" } sections">{secondary}</nav>' if secondary else '')


def _shell(
    *,
    title: str,
    active: str,
    body: str,
    company: str | None,
    contact_email: str | None,
    description: str | None = None,
    year_context: dict[str, Any] | None = None,
    contributor_management: bool = False,
) -> str:
    company_name = str(company or "").strip() or "Eisledger Ledger"
    subject = f"{company_name} — Ledger" if company else None
    email = _email_link(contact_email, subject)
    if not email:
        email = '<span class="email-link">Email Eisledger</span>'
    meta = (
        f'<meta name="description" content="{_esc(description)}">' if description else ""
    )
    contact = _contact_phrase(contact_email, subject)
    reassurance = (
        "Your accounting records are read-only. Here you can manage who may send documents by email. "
        "Contributors cannot open Ledger or receive accounting replies. Your secure session ends, your records do not."
        if contributor_management else
        "This is your read-only window. Nothing here can be changed, paid, signed, or submitted. "
        "Your documents are stored safely; this secure session ends, your records do not."
    )
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{meta}
<title>{_esc(title)} | Eisledger Ledger</title>
<style>{APP_STYLES}</style>
<script src="/vault/assets/year.js" defer></script>
</head>
<body>
<header class="shell site-header">
  <a class="wordmark" href="/vault/app" aria-label="Eisledger, return to Ledger overview">Eisledger<span>.</span></a>
  <div class="secure-status" role="status">Secure session active</div>
  {email}
</header>
{_nav(active, year_context)}
<main>
{body}
</main>
<footer class="reassurance">
  <div class="shell">
    <div class="reassurance-grid">
      <p class="eyebrow">A safe window</p>
      <div>
        <blockquote>{_esc(reassurance)}</blockquote>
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
    selected = (year_context or {}).get("selected")
    if selected:
        page = re.sub(r'href="(/vault/app(?:/[^"?#]*)?)"',
                      lambda match: f'href="{match[1]}?year={_esc(selected)}"', page)
    return page


def _preview_link(handle: str, label: str) -> str:
    return f'<a href="/vault/previews/{_esc(handle)}" target="_blank" rel="noopener" aria-label="Preview {_esc(label)} (opens in a new tab)">{_esc(label)}</a>'


def render_preview_unavailable(handle: str, filename: str, contact_email: str | None = None) -> str:
    body = f'<section class="shell v2-heading"><p class="eyebrow">Document preview</p><h1 id="page-title">Preview unavailable</h1><p>{_esc(filename)}</p><p>This file format cannot be previewed here. Download it to open it in a suitable application.</p><a href="/vault/downloads/{_esc(handle)}">Download</a></section>'
    return _shell(title="Document preview", active="documents", body=body, company=None, contact_email=contact_email)


def _doc_rows(documents: list[dict[str, Any]]) -> str:
    rows = []
    for item in documents:
        handle = _handle(item.get("handle"))
        title = _esc(item.get("title") or "Document")
        filename = _esc(item.get("filename") or "")
        if handle:
            title = _preview_link(handle, str(item.get("title") or "Document"))
            filename = _preview_link(handle, str(item.get("filename") or "Open original document"))
        size = _size(item.get("size"))
        download = (
            f'<a class="download" href="/vault/downloads/{handle}" '
            f'aria-label="Download {_esc(item.get("filename") or "document")}"><svg width="18" height="18" '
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
    assigned = [item for item in documents if item.get("year") is not None]
    unassigned = [item for item in documents if item.get("year") is None]
    return _classified_doc_groups(assigned) + (
        '<section class="doc-group" aria-label="Documents without an assigned year">'
        '<div class="group-title"><h3>Without an assigned year</h3></div>'
        '<p class="group-note">These documents are separate from the selected year.</p>'
        + _doc_rows(unassigned) + '</section>' if unassigned else ""
    )


def _classified_doc_groups(documents: list[dict[str, Any]]) -> str:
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
    assigned = [item for item in documents if item.get("year") is not None]
    unassigned = [item for item in documents if item.get("year") is None]
    return _document_slots(assigned) + (
        '<section aria-label="Documents without an assigned year"><h3>Without an assigned year</h3>'
        '<p class="quiet">These documents are separate from the selected year.</p>'
        + _document_slots(unassigned) + '</section>' if unassigned else ""
    )


def _document_slots(documents: list[dict[str, Any]]) -> str:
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
        if handle:
            title = _preview_link(handle, str(item.get("title") or "Document"))
            filename = _preview_link(handle, str(item.get("filename") or "Open original document"))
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


_FINANCIAL_METRICS = (
    ("opening_bank_book_balance", "Opening bank book balance", "Books"),
    ("bank_book_balance", "Bank book balance", "Books"),
    ("result_before_tax", "Result before tax", "Books"),
    ("revenue", "Revenue", "Books"),
    ("expenses", "Expenses", "Books"),
    ("payroll_cost", "Payroll cost", "Payroll"),
    ("closing_bank_book_balance", "Closing bank book balance", "Books"),
    ("employee_count", "Employees with finalized payslips", "Payroll"),
)


def _financial_periods(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("schema_version") != 1:
        return []
    periods = payload.get("periods")
    valid = []
    for item in periods if isinstance(periods, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            start = date.fromisoformat(item["date_from"])
            end = date.fromisoformat(item["date_to"])
        except (KeyError, TypeError, ValueError):
            continue
        key = f"{start.isoformat()}_{end.isoformat()}"
        if start <= end and item.get("key") == key:
            if item not in valid:
                valid.append(item)
    return sorted(valid, key=lambda item: item["date_to"], reverse=True)


def _financial_value(metric: dict[str, Any], employee_count: bool, currency: Any) -> str | None:
    if metric.get("status") not in {"available", "partial"} or not isinstance(metric.get("value"), str):
        return None
    try:
        value = Decimal(metric["value"])
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    unit = metric.get("unit")
    if employee_count:
        if unit != "employees" or value < 0 or value != value.to_integral_value():
            return None
        return f"{value:,.0f}"
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency) or unit != currency:
        return None
    text = format(value, ",f")
    return f"€{text}" if currency == "EUR" else f"{text} {currency}"


_FINANCIAL_REASONS = {
    "financial_periods_missing": "The company’s financial period dates are not on file yet.",
    "company_currency_missing": "The company currency is not available.",
    "company_scope_missing_or_ambiguous": "The company for these figures has not been established.",
    "expected_payroll_coverage_not_established": "Recorded payslips are included, but coverage of every expected employee and month has not been established.",
    "no_finalized_payroll_records": "No finalized payslips are available for this period.",
    "ledger_coverage_missing": "The dates covered by the ledger have not been established.",
    "ledger_coverage_incomplete": "The ledger does not cover the full requested period.",
    "pbt_mapping_missing": "The income-tax account mapping needed for a before-tax result is not available.",
    "bank_opening_history_missing": "The opening bank history is not available.",
    "bank_balance_coverage_incomplete": "The bank history does not cover the full requested period.",
    "opening_and_closing_classification_missing": "Opening and closing transfers have not been fully identified.",
}


def _financial_reasons(value: Any) -> list[str]:
    return [_FINANCIAL_REASONS.get(reason, _humanize(reason))
            for reason in value if isinstance(reason, str)] if isinstance(value, list) else []


def render_financial_summary(
    payload: dict[str, Any] | None, *, year_context: dict[str, Any] | None = None, compact: bool = False,
) -> str:
    """Render only the unique financial period belonging to the shared year."""
    context = year_context if year_context is not None else resolve_year_context(None, None, None, None, payload)
    year = context.get("selected")
    heading = '<section class="financial-summary' + (' financial-summary-compact' if compact else '') + '" aria-labelledby="financial-title"><h2 id="financial-title">Your financial year</h2>'
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        message = f"Financial figures are unavailable for {year}." if year else "Financial figures are not available yet."
        return heading + f'<p class="quiet">{_esc(message)}</p></section>'
    periods = [item for item in _financial_periods(payload) if item["date_from"][:4] == year]
    if len(periods) != 1 or context.get("period_status") == "ambiguous":
        periods = context.get("periods", periods)
        message = f"Financial figures are unavailable for {year or 'this year'}."
        if len(periods) > 1 or context.get("period_status") == "ambiguous":
            message += " Multiple financial periods are on file; the period must be clarified."
            if periods:
                message += " " + "; ".join(f"{_day(p['date_from'])} – {_day(p['date_to'])}" for p in periods) + "."
        reasons = " ".join(_financial_reasons(payload.get("reasons")))
        return heading + f'<p class="quiet">{_esc(message)}</p>' + (f'<p class="quiet">{_esc(reasons)}</p>' if reasons else "") + "</section>"
    selected = periods[0]
    selector = f'<p class="quiet">{_esc(_day(selected["date_from"]))} – {_esc(_day(selected["date_to"]))}</p>'
    activity_view = selected.get("period_basis") == "calendar_year_activity"
    if activity_view:
        selector += '<p class="quiet">Calendar-year activity only. The historical financial-year dates and completeness of the books have not been confirmed.</p>'
    selector += '<p class="quiet">Figures reflect the entries recorded in Odoo. They do not confirm that every document has been received or the books reviewed.</p>'
    metrics = selected.get("metrics")
    metrics = metrics if isinstance(metrics, dict) else {}
    cards = []
    metric_definitions = list(_FINANCIAL_METRICS)
    if compact:
        priority = {"revenue": 0, "expenses": 1, "result_before_tax": 2}
        metric_definitions.sort(key=lambda item: priority.get(item[0], 3))
    for key, label, source in metric_definitions:
        metric = metrics.get(key)
        metric = metric if isinstance(metric, dict) else {}
        if (activity_view or metric.get("basis") == "recorded_account_net_movements_not_final_performance") and key in {"revenue", "expenses"}:
            label = "Recorded income-account movements" if key == "revenue" else "Recorded expense-account movements"
        value = _financial_value(metric, key == "employee_count", payload.get("currency"))
        status = metric.get("status") if value is not None else "unavailable"
        status_label = {"available": "", "partial": " · Partial figures", "unavailable": " · Unavailable"}[status]
        notes = []
        if status == "partial":
            notes.append("These figures cover only part of the available records or period.")
        if status == "unavailable":
            notes.append("There is not enough supported information to show this figure.")
        if key == "revenue":
            notes.append("Includes other and financial income, net of refunds; not only turnover.")
        if key == "expenses":
            notes.append("Includes income-tax expense.")
        if key == "opening_bank_book_balance":
            notes.append(f"Posted entries dated before {_day(selected.get('date_from'))}.")
        if key == "closing_bank_book_balance" and selected.get("to_date") is True:
            label = "Closing bank book balance · to date"
            notes.append("This is the balance at the displayed cutoff, not a projected year-end balance.")
        if key == "employee_count":
            notes.append("Unique employees with finalized payslips in this financial period; not FTE or headcount at year-end.")
        if key == "payroll_cost":
            notes.append("Cost from finalized payslips in this financial period.")
        if "bank" in key:
            notes.append("Balance in the books; not a bank statement balance.")
        basis = metric.get("basis")
        if isinstance(basis, str) and basis:
            notes.append(_humanize(basis))
        reasons = _financial_reasons(metric.get("reasons"))
        qualifier = ('<p class="metric-qualifier">' + _esc(" ".join(reasons)) + "</p>") if reasons else ""
        coverage = metric.get("coverage")
        if isinstance(coverage, dict):
            if coverage.get("ledger_from") and coverage.get("ledger_through"):
                notes.append(f"Ledger coverage: {_day(coverage['ledger_from'])} – {_day(coverage['ledger_through'])}.")
            for field, title in (("finalized_payslips", "Finalized payslips"), ("usable_payslips", "Usable payslips"), ("draft_payslips", "Draft payslips")):
                if type(coverage.get(field)) is int:
                    notes.append(f"{title}: {coverage[field]}.")
        details = '<details><summary>About this figure</summary>' + ''.join(f'<p>{_esc(note)}</p>' for note in notes) + '</details>' if notes else ''
        cards.append(f'<article class="metric metric-{status}"><div class="metric-number">{_esc(value) if value is not None else "Unavailable"}</div><h3 class="metric-label">{label}</h3><div class="metric-source">{source}{status_label}</div>{qualifier}{details}</article>')
    cutoff = _day(selected.get("as_of"))
    updated = _day(payload.get("generated_at"))
    note = f"Figures through {cutoff}. " if cutoff else ""
    if updated:
        note += f"Records updated {updated}. "
    grid = '<div class="metrics-grid">' + ''.join(cards[:3] if compact else cards) + '</div>'
    if compact:
        grid += '<details class="more-figures"><summary>Bank and payroll figures</summary><div class="metrics-grid">' + ''.join(cards[3:]) + '</div></details>'
    return heading + selector + f'<p class="quiet">{_esc(note)}</p>' + grid + '</section>'


def render_index(
    payload: dict[str, Any],
    documents: dict[str, Any] | None,
    *,
    company: str | None = None,
    contact_email: str | None = None,
    year_context: dict[str, Any] | None = None,
    financial_summary: dict[str, Any] | None = None,
) -> str:
    if year_context is None:
        year_context = resolve_year_context(documents, None, None, None, financial_summary)
    company_name = str(payload.get("company") or company or "Your Eisledger workspace")
    updated = _day(payload.get("generated_at"))
    status = _humanize(payload.get("accounting_status"))
    guidance = str(
        payload.get("guidance") or "To request any accounting action, email Eisledger."
    )
    url = _mailto(contact_email, f"{company_name} — Ledger")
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
        document_list = _year_documents(documents["documents"], year_context)
        count = len(document_list)
        items.insert(
            0, _summary_item(_esc(f"{count:,}"), f"document{'s' if count != 1 else ''} on file")
        )
    payroll = payload.get("payroll")
    metric = payroll.get("metric") if isinstance(payroll, dict) else None
    if isinstance(metric, dict) and (year_context or {}).get("selected") not in {None, str(metric.get("year"))}:
        metric = None
    if financial_summary is None and (year_context or {}).get("calendar_year", True) and isinstance(metric, dict) and metric.get("employer_cost"):
        metric_label = f"Payroll cost · {metric.get('year')}"
        if metric.get("to_date"):
            metric_label += " to date"
        employees = metric.get("employees")
        if isinstance(employees, int) and employees > 0:
            metric_label += f" · {employees} employee{'s' if employees != 1 else ''}"
        items.insert(
            1 if document_list else 0,
            _summary_item(
                _esc(_money(metric["employer_cost"], metric.get("currency"))),
                metric_label,
            ),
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
            state_label = (year_context or {}).get("section_states", {}).get(key, "On file" if state == "available" else "Nothing yet")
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

    financial_cards = render_financial_summary(financial_summary, year_context=year_context)
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Your books</p>
      <h1 id="page-title">Everything in its place.</h1>
      {_year_notice(year_context)}
      <p class="company">{_esc(company_name)}</p>
      <p class="orientation">Your documents live in the <a href="/vault/app/documents">document browser</a>. For a plain-language view of the books, visit <a href="/vault/app/grand-livre">Books</a>; prepared filings are in <a href="/vault/app/tva">TVA</a> and <a href="/vault/app/year-end">year-end</a>.</p>
    </div>
    <div class="period-block">
      <p class="eyebrow">Workspace status</p>
      <p class="period">{_esc(status)}</p>
    </div>
  </div>
  {summary}
  {financial_cards}
</section>
{section_index}
{groups}
<section class="shell rule-section" aria-labelledby="guidance-title">
  <h2 id="guidance-title">Anything to change?</h2>
  <p class="section-lede">{guidance_html}</p>
</section>
"""
    page = _shell(
        title=f"Overview — {company_name}",
        active="vault",
        body=body,
        year_context=year_context,
        company=company_name,
        contact_email=contact_email,
        description=f"A secure, read-only window into the books for {company_name}.",
    )
    return page


def _document_records(documents: list[dict[str, Any]], contact_email: str | None) -> str:
    rows = []
    for item in documents:
        title = str(item.get("title") or "Document")
        category = str(item.get("category") or "other")
        label = CATEGORY_LABELS.get(category, _humanize(category))
        handle = _handle(item.get("handle"))
        download = (_preview_link(handle, 'Open original document') + f' · <a href="/vault/downloads/{handle}">Download</a>') if handle else '<span>Download unavailable</span>'
        title_html = _preview_link(handle, title) if handle else _esc(title)
        filename_html = _preview_link(handle, str(item.get('filename') or 'Open original document')) if handle else _esc(item.get('filename') or '')
        metadata = ' · '.join(str(v) for v in (label, item.get("year") or "Without an assigned year") if v)
        context = "Saved in your documents. A saved document does not establish that it has been posted, reviewed or submitted."
        link = 'Related accounting entry: unavailable. <a href="/vault/app/accounting">Browse accounting</a>'
        if category == "needs_review":
            context = "This document is being checked. A specific request for information is not available here; we will ask by email if needed."
            link = '<a href="/vault/app/needs-review">Open Review</a>'
        if category == "correspondence" or item.get("authority_correspondence") is True:
            context = "Explanation and next steps are not available in this published record. Read the original letter and ask Eisledger about its meaning, stated deadlines and any action needed."
            link = _email_link(contact_email, f"Explain this letter: {title}", "Ask about this letter")
        rows.append(f'<details class="document-record"><summary><span><strong>{title_html}</strong><small>{filename_html} · {_esc(metadata)}</small></span><span class="quiet">On file · Details +</span></summary><div class="document-detail"><p>{_esc(context)}</p>{download}<p>{link}</p></div></details>')
    return ''.join(rows)


def render_documents(
    payload: dict[str, Any], *, company: str | None = None,
    contact_email: str | None = None, year_context: dict[str, Any] | None = None,
    q: str = "", kind: str = "", correspondence: bool = False,
) -> str:
    documents = payload.get("documents")
    all_docs = _year_documents(documents if isinstance(documents, list) else [], year_context)
    if correspondence:
        all_docs = [d for d in all_docs if d.get("category") == "correspondence" or d.get("authority_correspondence") is True]
    categories = sorted({str(d.get("category") or "other") for d in all_docs})
    # Preserve unknown filters rather than silently broadening results.
    options = '<option value="">All types</option>' + ''.join(f'<option value="{_esc(c)}"' + (' selected' if c == kind else '') + f'>{_esc(CATEGORY_LABELS.get(c, _humanize(c)))}</option>' for c in sorted(set(categories + ([kind] if kind else []))))
    filtered = [d for d in all_docs if (not kind or str(d.get("category") or "other") == kind) and (not q or q.casefold() in ' '.join(str(d.get(k) or '') for k in ('title', 'filename', 'category', 'authority')).casefold())]
    selected = (year_context or {}).get("selected")
    year_input = f'<input type="hidden" name="year" value="{_esc(selected)}">' if selected else ''
    action = '/vault/app/correspondence' if correspondence else '/vault/app/documents'
    listing = ''
    for assigned in (True, False):
        group = [d for d in filtered if (d.get("year") is not None) == assigned]
        if group:
            listing += ('<section>' if assigned else '<section aria-label="Documents without an assigned year"><h3>Without an assigned year</h3><p class="quiet">These documents are separate from the selected year.</p>') + _document_records(group, contact_email) + '</section>'
    if not listing:
        listing = _empty('No matching documents. Try another name or type.' if q or kind else 'No documents are on file for this year.' if selected else 'No documents are on file yet.')
    heading = 'Letters, explained in context.' if correspondence else 'The source behind every answer.'
    body = f'''<section class="shell v2-heading" aria-labelledby="page-title"><p class="eyebrow">{_esc(company or 'Ledger')} · {'Correspondence' if correspondence else 'Documents'}</p><h1 id="page-title">{heading}</h1>{_year_notice(year_context)}<p class="v2-intro">Your invoices, bank records and authority letters, kept with the work they support. Open a document to see the information available.</p></section>
<section class="shell v2-section"><div class="v2-section-head"><h2>{'Correspondence' if correspondence else 'All documents'}</h2><p class="quiet">{len(filtered)} on file · Updated {_esc(_day(payload.get('generated_at')) or "date unavailable")}</p></div>
<form class="document-tools" method="get" action="{action}">{year_input}<label>Search documents<input type="search" name="q" value="{_esc(q)}" placeholder="Search by name or reference" maxlength="200"></label><label>Type<select name="kind">{options}</select></label><button type="submit">Apply filters</button><a href="{action}">Clear filters</a></form>{listing}</section>'''
    if not correspondence:
        letters = [d for d in filtered if d.get('category') == 'correspondence' or d.get('authority_correspondence') is True]
        body += '<section class="shell v2-section"><h2>Correspondence</h2><p class="quiet">Authority letters and notices, with their original evidence.</p>' + (_document_records(letters, contact_email).replace('<details class="document-record">', '<details class="document-record" open>') if letters else _empty('No correspondence matches this view.')) + '<p><a href="/vault/app/correspondence">Browse correspondence</a></p></section>'
    page = _shell(title='Correspondence' if correspondence else 'Documents', active='correspondence' if correspondence else 'documents', body=body, company=company, contact_email=contact_email, year_context=year_context)
    # Changing year keeps the current search and type constraints.
    hidden = f'<input type="hidden" name="q" value="{_esc(q)}"><input type="hidden" name="kind" value="{_esc(kind)}">'
    return page.replace('<form class="year-picker" method="get">', '<form class="year-picker" method="get">' + hidden)


def render_accounting(payload: dict[str, Any], *, company: str | None = None,
                      contact_email: str | None = None, year_context: dict[str, Any] | None = None) -> str:
    documents = _year_documents((payload.get('documents') or {}).get('documents', []), year_context)
    assigned = [d for d in documents if d.get('year') is not None]
    review = [d for d in assigned if d.get('category') == 'needs_review']
    callout = ('<strong>Documents are being checked.</strong><p>' + str(len(review)) + ' documents are on file in Review. Specific missing inputs and deadlines are not available in this view.</p><a href="/vault/app/needs-review">See documents in Review</a>') if review else '<strong>Missing information and open questions</strong><p>A complete missing-input assessment is unavailable. Ask Eisledger if you need to confirm what is still required.</p>'
    entries = _year_entries((payload.get('grand_livre') or {}).get('entries', []), year_context)
    entries_available = isinstance((payload.get('grand_livre') or {}).get('entries'), list) and (not (year_context or {}).get('selected') or bool((year_context or {}).get('date_from')))
    entries_note = f'{len(entries)} posted entries in this view.' if entries_available else 'Posted entries are unavailable for this period.'
    company_currency = (payload.get('summary') or {}).get('currency')
    currency_known = isinstance(company_currency, str) and bool(re.fullmatch(r'[A-Z]{3}', company_currency))
    rows = []
    for entry in entries[:10]:
        account = _handle(entry.get('account'))
        label = _esc(entry.get('label') or entry.get('partner') or 'Posted entry')
        link = f'<a href="/vault/app/accounts/{account}">{label}</a>' if account else label
        amounts = f'Debit {_money(entry.get("debit"), company_currency)} · Credit {_money(entry.get("credit"), company_currency)}' if currency_known else 'Amounts unavailable: company currency is not published.'
        rows.append(f'<div class="work-status">{link}<p>{_esc(_day(entry.get("date")))} · {_esc(entry.get("account_code") or "")} {_esc(entry.get("account_name") or "")}</p><span>{amounts}</span></div>')
    body = f'<section class="shell v2-heading"><p class="eyebrow">{_esc(company or "Ledger")} · Accounting</p><h1 id="page-title">Your accounting, in the open.</h1>{_year_notice(year_context)}<p class="v2-intro">See your figures, inspect the supporting work and understand what still needs attention. Ask for an explanation whenever you need one.</p></section><div class="shell">' + render_financial_summary(payload.get('summary'), year_context=year_context, compact=True) + f'<aside class="evidence-callout">{callout}</aside><section id="books" class="v2-section"><h2>Books</h2><p class="quiet">{entries_note} Showing up to ten; the complete published entries remain in Books.</p>' + (''.join(rows) or _empty('No posted entries are available for this year.')) + '<p><a href="/vault/app/grand-livre">Open all Books entries</a></p></section>'
    for key, title, categories in [('tva', 'TVA', {'tva', 'vat_tva'}), ('payroll', 'Payroll', {'payroll_social'}), ('year-end', 'Year-end', {'year_end', 'annual_accounts'})]:
        records = [d for d in assigned if d.get('category') in categories]
        document_note = f'{len(records)} supporting documents assigned to this archive year.' if isinstance((payload.get('documents') or {}).get('documents'), list) else 'Supporting document list unavailable.'
        payroll_note = '<p>Detailed payroll records are organised by calendar year; the financial figures above use the exact financial period.</p>' if key == 'payroll' else ''
        if key == 'payroll' and (year_context or {}).get('calendar_year'):
            year_payroll = (payload.get('payroll') or {}).get('per_year', {}).get((year_context or {}).get('selected'), {})
            for month in year_payroll.get('months', []):
                number = month.get('month')
                if type(number) is not int or not 1 <= number <= 12:
                    continue
                facts = []
                for field, label in [('payslips', 'finalized payslips on file'), ('in_preparation', 'payslips in preparation')]:
                    if type(month.get(field)) is int and month[field] >= 0:
                        facts.append(f'{month[field]} {label}')
                if month.get('declaration_prepared') is True:
                    facts.append('DECSAL export prepared; submission not established')
                if month.get('amounts_complete') is False:
                    facts.append('Amounts being checked')
                if facts:
                    payroll_note += f'<p>{_MONTHS_LONG[number - 1]}: {_esc(" · ".join(facts))}.</p>'

        body += f'<section id="{key}" class="v2-section"><h2>{title}</h2><div class="work-status"><p>{document_note}</p><p>Preparation completeness: unavailable · Professional review: unavailable · Submission: unavailable</p><p>Document presence alone does not establish preparation, review or submission status.</p>{payroll_note}<a href="/vault/app/{key}">Open complete {title} records</a></div></section>'
    body += '</div>'
    return _shell(title='Accounting', active='accounting', body=body, company=company, contact_email=contact_email, year_context=year_context)


def render_ledger(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
    year_context: dict[str, Any] | None = None,
) -> str:
    entries = payload.get("entries")
    entry_list = entries if isinstance(entries, list) else []
    selected = (year_context or {}).get("selected")
    entry_list = _year_entries(entry_list, year_context)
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
            "No posted entries are available for this year." if selected else
            "No posted entries yet. Once bookkeeping begins, the movements of your books appear here."
        )
    count = len(entry_list)
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Read-only · corrections happen by email</p>
      <h1 id="page-title">Books</h1>
      {_year_notice(year_context)}
      <p class="company">{_esc(company or "Eisledger Ledger")}</p>
    </div>
    <div class="period-block">
      <p class="eyebrow">Posted entries</p>
      <p class="period">{count:,}</p>
    </div>
  </div>
</section>
<section class="shell rule-section" aria-labelledby="entries-title">
  <h2 id="entries-title">Every posted entry</h2>
  <p class="section-lede">The record of your books, exactly as posted. <a href="/vault/downloads/grand-livre-csv">Download the ledger as CSV (all years)</a>. Updated {_esc(_day(payload.get('generated_at')))}.</p>
  {table}
</section>
"""
    return _shell(
        title="Books",
        active="ledger",
        body=body,
        year_context=year_context,
        company=company,
        contact_email=contact_email,
    )


def render_account(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
    year_context: dict[str, Any] | None = None,
) -> str:
    account = payload.get("account")
    account = account if isinstance(account, dict) else {}
    code = str(account.get("code") or "").strip()
    name = str(account.get("name") or "").strip()
    label = " · ".join(part for part in (code, name) if part) or "Account"
    account_type = str(account.get("account_type") or account.get("type") or "")
    entries = payload.get("entries")
    entry_list = entries if isinstance(entries, list) else []
    selected = (year_context or {}).get("selected")
    entry_list = _year_entries(entry_list, year_context)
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
        movements = _empty("No movements are available for this year." if selected else "No movements on this account yet.")
    type_line = (
        f'<p class="company">{_esc(account_type.replace("_", " "))}</p>' if account_type else ""
    )
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <a class="back-link" href="/vault/app/grand-livre">← Books</a>
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Read-only · corrections happen by email</p>
      <h1 id="page-title">{_esc(label)}</h1>
      {_year_notice(year_context)}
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
        year_context=year_context,
        company=company,
        contact_email=contact_email,
    )


_YEAR_VALUE = re.compile(r"^\d{4}$")


def _payroll_doc_links(documents: list[dict[str, Any]]) -> str:
    links = []
    for item in documents:
        handle = _handle(item.get("handle"))
        if not handle:
            continue
        title = _esc(item.get("title") or "Document")
        links.append(_preview_link(handle, str(item.get('title') or item.get('filename') or 'Open document')) + f' · <a href="/vault/downloads/{handle}">Download</a>')
    if not links:
        return ""
    return f'<span class="doc-links">{" · ".join(links)}</span>'


def _payroll_row(
    name: str,
    note_parts: list[str],
    status_label: str,
    net: Any,
    currency: str,
    documents: list[dict[str, Any]],
) -> str:
    notes = "".join(
        f'<span class="slot-note">{_esc(part)}</span>' for part in note_parts if part
    )
    links = _payroll_doc_links(documents)
    net_text = _money(net, currency) if net is not None else "—"
    net_caption = '<span class="slot-note">net calculated</span>' if net is not None else ""
    return f"""<article class="payroll-row">
<div><span class="slot-name">{_esc(name)}</span>{notes}{links}</div>
<span class="payroll-status">{_esc(status_label)}</span>
<span class="payroll-amount"><span class="num">{_esc(net_text)}</span>{net_caption}</span>
</article>"""


def _payroll_period_rows(
    periods: list[dict[str, Any]],
    *,
    kind: str,
    year_key: str,
    currency: str,
) -> str:
    rows = []
    for period in periods:
        payslips = period.get("payslips") if isinstance(period.get("payslips"), int) else 0
        in_preparation = (
            period.get("in_preparation")
            if isinstance(period.get("in_preparation"), int)
            else 0
        )
        if kind == "month":
            month = period.get("month")
            if not isinstance(month, int) or not 1 <= month <= 12:
                continue
            name = f"{_MONTHS_LONG[month - 1]} {year_key}"
        else:
            quarter = period.get("quarter")
            if not isinstance(quarter, int) or not 1 <= quarter <= 4:
                continue
            name = f"Q{quarter} {year_key}"
        if payslips:
            name += f" · {payslips} payslip{'s' if payslips != 1 else ''}"
        note_parts = []
        if period.get("gross") is not None:
            note_parts.append(f"{_money(period.get('gross'), currency)} gross")
        if period.get("declaration_prepared"):
            note_parts.append("Declaration prepared")
        if period.get("correction"):
            note_parts.append("Includes a correction")
        if in_preparation and payslips:
            note_parts.append(f"{in_preparation} more in preparation")
        if not period.get("amounts_complete", True):
            note_parts.append("Amounts being checked")
        documents = period.get("documents")
        rows.append(
            _payroll_row(
                name,
                note_parts,
                "Prepared" if payslips else "In preparation",
                period.get("net"),
                currency,
                documents if isinstance(documents, list) else [],
            )
        )
    return "".join(rows)


def render_payroll(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
    year: str | None = None,
    year_context: dict[str, Any] | None = None,
) -> str:
    company_name = str(company or "Eisledger Ledger")
    currency = str(payload.get("currency") or "")
    per_year = payload.get("per_year")
    per_year = per_year if isinstance(per_year, dict) else {}
    years = [
        str(item)
        for item in (payload.get("years") or [])
        if _YEAR_VALUE.fullmatch(str(item)) and str(item) in per_year
    ]
    selected = (year_context or {}).get("selected") or (year if year in years else (years[0] if years else None))
    current_year = payload.get("current_year")
    to_date = selected is not None and str(current_year) == selected

    switch = ""
    if years and not year_context:
        links = []
        for key in years:
            current = ' aria-current="page"' if key == selected else ""
            links.append(
                f'<a href="/vault/app/payroll?year={_esc(key)}"{current}>{_esc(key)}</a>'
            )
        switch = (
            '<div class="year-switch"><span class="eyebrow">Year</span>'
            + "".join(links)
            + "</div>"
        )

    body_sections = ""
    year_documents = []
    period_label = "Payroll"
    if year_context and not year_context.get("calendar_year", True):
        body_sections = _empty("Payroll figures are unavailable for this financial year. The published payroll totals cover calendar years and cannot represent this exact period.")
    elif not years or selected not in per_year:
        body_sections = _empty(
            ("No payroll records are available yet. " if not years else "No payroll records are available for this year. ")
            + "Payslips and social "
            "declarations appear here once payroll has been prepared."
        )
    else:
        view = per_year.get(selected) if isinstance(per_year.get(selected), dict) else {}
        months = view.get("months") if isinstance(view.get("months"), list) else []
        quarters = view.get("quarters") if isinstance(view.get("quarters"), list) else []
        roster = view.get("roster") if isinstance(view.get("roster"), list) else []
        totals = view.get("totals") if isinstance(view.get("totals"), dict) else {}
        annual_documents = (
            view.get("annual_documents") if isinstance(view.get("annual_documents"), list) else []
        )
        year_documents = (
            view.get("documents") if isinstance(view.get("documents"), list) else []
        )

        month_numbers = sorted(
            item["month"]
            for item in months
            if isinstance(item, dict) and isinstance(item.get("month"), int) and 1 <= item["month"] <= 12
        )
        if month_numbers:
            span = (
                f"{_MONTHS_LONG[month_numbers[0] - 1]}"
                f"–{_MONTHS_LONG[month_numbers[-1] - 1]} {selected}"
            )
            period_label = span
        else:
            period_label = f"Financial year {selected}"

        if roster:
            people = []
            for person in roster:
                if not isinstance(person, dict):
                    continue
                note_parts = []
                if person.get("role"):
                    note_parts.append(str(person["role"]))
                hours = person.get("monthly_hours")
                if isinstance(hours, (int, float)) and not isinstance(hours, bool):
                    note_parts.append(f"{hours:g} hours / month")
                note = " · ".join(note_parts)
                amount = ""
                if person.get("gross_monthly") is not None:
                    amount = (
                        f'{_esc(_money(person["gross_monthly"], currency))}'
                        " gross / month"
                    )
                people.append(
                    f"""<div class="person">
<div><span class="slot-name">{_esc(person.get('name') or 'Employee')}</span>{
                        f'<span class="slot-note">{_esc(note)}</span>' if note else ""
                    }</div>
<span class="person-amount">{amount}</span>
</div>"""
                )
            if people:
                body_sections += f"""
<section class="shell rule-section" aria-labelledby="team-title">
  <h2 id="team-title">The team this year</h2>
  {''.join(people)}
</section>"""

        rows = ""
        heading = ""
        if to_date and months:
            heading = "Monthly payroll"
            rows = _payroll_period_rows(
                months, kind="month", year_key=selected, currency=currency
            )
        elif quarters:
            heading = "The year, quarter by quarter"
            rows = _payroll_period_rows(
                quarters, kind="quarter", year_key=selected, currency=currency
            )
        annual_row = ""
        if annual_documents:
            annual_row = _payroll_row(
                f"CCSS annual statement · {selected}",
                ["On file"],
                "",
                None,
                currency,
                annual_documents,
            )
        if rows or annual_row:
            body_sections += f"""
<section class="shell rule-section" aria-labelledby="periods-title">
  <h2 id="periods-title">{_esc(heading or "Payroll documents")}</h2>
  <p class="section-lede">Calculated from finalized payslips. Payment and filing
  happen after review, outside Ledger.</p>
  {rows}{annual_row}
</section>"""

        total_parts = []
        if totals.get("gross") is not None:
            total_parts.append(f"{_money(totals['gross'], currency)} gross")
        if totals.get("net") is not None:
            total_parts.append(f"{_money(totals['net'], currency)} net calculated")
        if total_parts:
            span_label = f"{selected} to date" if to_date else f"{selected} total"
            body_sections += f"""
<section class="shell rule-section" aria-label="Year totals">
  <div class="year-total"><span>{_esc(span_label)}</span><strong>{_esc(' · '.join(total_parts))}</strong></div>
  {
                f'<p class="quiet">Employer cost, all social contributions included: '
                f'{_esc(_money(totals["employer_cost"], currency))} for {_esc(span_label)}.</p>'
                if totals.get("employer_cost") is not None
                else ""
            }
</section>"""
        elif months:
            body_sections += """
<section class="shell rule-section" aria-label="Year totals">
  <p class="quiet">Year totals are unavailable until every finalized payslip in
  this year has verified amounts.</p>
</section>"""

        if not body_sections:
            body_sections = _empty("No payroll records available for this year.")

    if year_context is not None:
        year_documents = year_context.get("payroll_documents", [])
    if year_documents:
        body_sections += f"""
<section class="shell rule-section" aria-labelledby="payroll-documents-title">
  <h2 id="payroll-documents-title">Documents on file</h2>
  {_slots(year_documents)}
</section>"""

    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <div class="hero-grid">
    <div>
      <p class="eyebrow">Read-only · payment and filing happen after review, outside Ledger</p>
      <h1 id="page-title">Payroll</h1>
      {_year_notice(year_context)}
      <p class="company">{_esc(company_name)}</p>
    </div>
    <div class="period-block">
      <p class="eyebrow">Period</p>
      <p class="period">{_esc(period_label)}</p>
    </div>
  </div>
  {switch}
</section>
{body_sections}
"""
    return _shell(
        title="Payroll",
        active="payroll",
        body=body,
        year_context=year_context,
        company=company_name,
        contact_email=contact_email,
    )


_CONTRIBUTOR_ERRORS = {
    "invalid_input": "Enter a valid email address and check the optional label.",
    "invalid_csrf": "This page could not authorise the change. Reload Ledger and try again.",
    "invalid_origin": "This page could not authorise the change. Reload Ledger and try again.",
    "contributor_limit": "You can have up to 20 contributors. Remove one before adding another.",
    "not_found": "This contributor is no longer available. Reload the list before trying again.",
}


def _contributor_date(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return "Not available"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return "Not available"
        parsed = parsed.astimezone(timezone.utc)
        return f"{parsed.day} {_MONTHS_LONG[parsed.month - 1]} {parsed.year}, {parsed:%H:%M} UTC"
    except ValueError:
        return "Not available"


def _render_contributors(payload: dict[str, Any] | None) -> str:
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        return ""
    contributors = payload.get("contributors")
    if not isinstance(contributors, list):
        return ""
    token = payload.get("csrf_token")
    can_manage = isinstance(token, str) and bool(token)
    csrf = f'<input type="hidden" name="csrf_token" value="{_esc(token)}">' if can_manage else ""
    rows = []
    for item in contributors:
        if not isinstance(item, dict) or item.get("state") not in {"active", "suspended"}:
            continue
        email = str(item.get("email") or "")
        label = str(item.get("label") or "")
        state = item["state"]
        last = _contributor_date(item.get("last_accepted_mail_at"))
        added = _contributor_date(item.get("added_at"))
        grant_id = str(item.get("id") or "")
        remove = ""
        if can_manage and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", grant_id):
            remove = (f'<form class="quiet-form" method="post" action="/vault/contributors/{quote(grant_id, safe="")}/remove">'
                      f'{csrf}<button class="quiet-button" type="submit" aria-label="Remove {_esc(email)}">Remove</button></form>')
        rows.append(f'<tr><td><strong>{_esc(email)}</strong><small>{_esc(label)}</small></td>'
                    f'<td><span class="contributor-state contributor-{state}">{state.title()}</span></td>'
                    f'<td data-label="Added">{_esc(added)}</td>'
                    f'<td data-label="Last accepted mail">{_esc(last)}</td><td>{remove}</td></tr>')
    listing = ('<table class="contributor-table" aria-label="Email contributors"><thead><tr>'
               '<th scope="col">Contributor</th><th scope="col">Status</th><th scope="col">Added</th>'
               '<th scope="col">Last accepted mail</th><th scope="col"><span class="sr-only">Actions</span></th>'
               '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table>') if rows else (
               '<div class="contributor-empty"><h3>No email contributors yet</h3><p>Add a sender, such as your correspondence service, '
               'to let them copy Eisledger on documents sent to your company.</p></div>')
    error = payload.get("error")
    feedback = f'<p class="contributor-error" role="alert">{_esc(_CONTRIBUTOR_ERRORS.get(str(error), "The change could not be completed. Reload this page and try again."))}</p>' if error else ""
    values = payload.get("form_values")
    values = values if isinstance(values, dict) else {}
    form = ""
    if can_manage and len(rows) < 20:
        form = f"""<form id="contributor-form" tabindex="-1" class="contributor-form" method="post" action="/vault/contributors/add" aria-label="Add email contributor">
<h3>Add an email contributor</h3>{csrf}<div class="contributor-fields"><div><label for="contributor-email">Exact email address</label><input id="contributor-email" name="email" type="email" required aria-describedby="contributor-email-help" placeholder="info@theoffice.example" autocomplete="off" autocapitalize="none" spellcheck="false" value="{_esc(values.get('email') or '')}"></div>
<div><label for="contributor-label">Label (optional)</label><input id="contributor-label" name="label" type="text" maxlength="120" placeholder="The Office · scanned mail" value="{_esc(values.get('label') or '')}"></div></div>
<p class="contributor-meta" id="contributor-email-help">Use one complete address. This allows mail from that address only, not its whole domain. Up to 20 contributors.</p><div class="contributor-actions"><button class="contributor-button" type="submit">Add contributor</button><a class="contributor-cancel" href="/vault/app/company#contributors-title">Cancel</a></div><p class="contributor-meta">Access starts immediately. No invitation or account is created.</p></form>"""
    elif can_manage:
        form = '<p class="quiet">You have reached the limit of 20 contributors. Remove one to add another.</p>'
    else:
        form = '<p class="quiet">Contributor management is temporarily unavailable. Reload this page to try again.</p>'
    owner = str(payload.get("owner_email") or "")
    owner_note = f'Accounting replies and Ledger access stay with {_esc(owner)}.' if owner else 'Accounting replies and Ledger access stay with the owner.'
    add_link = '<a class="contributor-button" href="#contributor-form">Add contributor</a>' if can_manage and len(rows) < 20 else ''
    return f"""<section class="shell rule-section contributors-section" aria-labelledby="contributors-title">
<div class="contributor-heading"><h2 id="contributors-title">Email contributors</h2>{add_link}</div>
<p class="contributors-intro">Allow a sender to copy Eisledger on emails to your company. They can contribute documents, but cannot open your Ledger or receive automatic confidential replies.</p>
<p class="contributor-meta">Changes take effect here, using your current secure session. Additions and removals are recorded. We email you a notice for your records; no email confirmation is needed.</p>
<p class="contributor-meta">{owner_note}</p>
{feedback}{form}{listing}
<div class="contributor-example"><div><h3>A copy for your books.</h3>
<dl><dt>From</dt><dd>info@theoffice.example</dd><dt>To</dt><dd>client@eisledger.example</dd><dt>Cc</dt><dd>eisledger@eisledger.example</dd></dl></div><div>
<p>Your company receives its ordinary scanned correspondence. Eisledger processes its copy in your company’s books and document archive.</p>
<p>The recipient must match one of your company’s verified client email addresses, and the sender must be allowed for your company. Questions and confidential accounting replies go to your company, not the contributor.</p>
<p>Suspended contributors cannot contribute new mail. Remove and add them again to reset their sender verification. Removing a contributor stops future intake; work already accepted continues and its records remain.</p></div></div>
</section>"""



def render_company(
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
    year_context: dict[str, Any] | None = None,
    contributors: dict[str, Any] | None = None,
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
    contributor_section = _render_contributors(contributors)
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <p class="eyebrow">Settings</p>
  <h1 id="page-title">Settings</h1>
      {_year_notice(year_context)}
  <p class="company">The details Eisledger keeps on file.</p>
</section>
<section class="shell rule-section" aria-label="Company details">
  {facts}
  <p class="orientation">If any of these details are wrong or out of date, {contact}.</p>
</section>
{contributor_section}
"""
    return _shell(
        title="Settings",
        contributor_management=bool(contributor_section),
        active="company",
        body=body,
        year_context=year_context,
        company=company or profile.get("legal_name"),
        contact_email=contact_email,
    )


def render_document_section(
    kind: str,
    payload: dict[str, Any],
    *,
    company: str | None = None,
    contact_email: str | None = None,
    year_context: dict[str, Any] | None = None,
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
            "title": "Review",
            "eyebrow": "Documents being checked",
            "lede": "Eisledger is checking these documents. If information is needed from you, we will ask by email.",
            "empty": "Nothing is being checked right now.",
        },
    }[kind]
    documents = payload.get("documents")
    document_list = _year_documents(documents if isinstance(documents, list) else [], year_context)
    available = payload.get("status") == "available" and document_list
    listing = _slots(document_list) if available else _empty("No documents are on file for this year." if (year_context or {}).get("selected") else config["empty"])
    body = f"""
<section class="shell hero" aria-labelledby="page-title">
  <p class="eyebrow">{_esc(config['eyebrow'])}</p>
  <h1 id="page-title">{_esc(config['title'])}</h1>
      {_year_notice(year_context)}
  <p class="company">{_esc(company or 'Eisledger Ledger')}</p>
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
        year_context=year_context,
        company=company,
        contact_email=contact_email,
    )
