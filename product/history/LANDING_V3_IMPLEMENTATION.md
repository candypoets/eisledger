# Approved landing v3 integration

Implemented from OpenDesign `eisledger-ai-accountant-landing`, `index-v3.html`, file version 5.
Exact provided export SHA-256: `ca20dd19556c9a5e70cf8487e26fec96848fbc8d3b982f286cc747522903b827`.

Initially prepared in `/tmp/eisledger-landing-integration` because the primary checkout's
`landing/` and nginx template are mounted into the live landing container.
User authorized rollout on 2026-09-07: assets were installed before the HTML and the
landing nginx container was recreated to load the headers. Public HTTPS checks passed
for pricing, examples, prefilled email links, CSP and responsive widths. No commit was made.
Design v1/v2 history was not modified. Pre-rollout files are retained in
`/tmp/eisledger-landing-before-rollout-bzecd34c`.

- Approved layout and visible copy preserved; only the example mailbox is replaced by
  the existing `__EISLEDGER_MAIL_ADDRESS__` nginx substitution.
- HTML, CSS and JavaScript are separate local assets. CSP permits local scripts/styles
  without unsafe-inline or eval; no external services or provider integration.
- EUR399/year (EUR299 without TVA), EUR15/employee/month and the 99+200+100 breakdown
  are retained. Annual estimator is 299 + optional TVA100 + employees*15*12.
- Ledger fixtures stay illustrative; prepared work and human review not started are separate.
  Review handoff remains explicitly coming next.
- All email links prefill an editable onboarding draft with company name, request, deadline and sender name. The subject is neutral and does not assume a plan purchase. Links retain the configured mailbox.
- Keyboard controls and reduced motion are preserved; visible input focus added.

## Verification

A disposable localhost-only nginx container used the staged files, production template
and configured-mailbox substitution. `scripts/check_landing.py` passed widths 320/390/768/1440,
invoice/payroll/letter keyboard interactions, FAQ keyboard toggle, calculator defaults,
TVA toggle, employee counts/invalid bounds, skip link, reduced motion, no page/console/CSP
errors, no horizontal overflow and correctly substituted mailto links. Visible copy was
compared with the approved source and matched exactly apart from mailbox substitution.
Desktop/mobile screenshots and pricing were visually reviewed.

Repeat against an isolated local nginx preview:

```sh
uv run --python 3.11 --with playwright python scripts/check_landing.py http://127.0.0.1:PORT --screenshots /tmp/landing-checks
```

Playwright Chromium must be installed for that check. Browser dependencies are validation
only and are not shipped with the static landing. On future authorized rollout, publish
both assets before the HTML references them and reload nginx for the new headers. Coordinate
with the repository deployment procedure; do not replace unrelated dirty application work.
