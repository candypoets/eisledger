# Ledger pages v2 — frontend integration

Implemented locally from the approved standalone exports in `/tmp/eisledger-pages-v2/` (OpenDesign `eisledger-vault-dashboard`: navigation-v2.html, documents-v2.html, accounting-v2.html). Deployed on 7 September 2026 after explicit user authorization, using `sh scripts/deploy.sh`. No commit. Production/test orchestrator and vault image parity and all four service health checks passed; deployed frontend/gateway source hashes match the tested workspace. Public Accounting access remains session-protected.

## Navigation and routes

Primary navigation: Overview, Documents, Accounting, Review, Settings. Accounting is `/vault/app/accounting`; its contextual navigation preserves the complete existing Books (`/vault/app/grand-livre`), TVA, Payroll and Year-end pages. Documents contains All documents and Correspondence. Review retains the current published needs-review documents only. Product/browser titles use Ledger.

The compact year selector is a native GET form with an explicit View button. Documents search and type filters are native GET parameters `q` and `kind`; changing year preserves them. Clear filters retains the selected year. Existing financial-period resolution, ambiguous-period warnings, archive-year semantics and unassigned-document separation remain intact. There is no prototype JavaScript or CSP expansion.

## Pages and evidence

Documents renders expandable records, original authorized download handles, actual published category filters and search over published title/filename/category/authority. Correspondence provides originals and email questions; unavailable explanations and next steps remain explicit. No relationships are guessed from document names or amounts.

Accounting reads optional summary/documents/grand_livre/payroll from one authenticated manifest snapshot. The initial cards show revenue, expenses and result before tax; bank/payroll figures remain available in an expandable group. Values, partial/unavailable states, cutoff, reasons and coverage use the existing summary renderer. A Books preview links account handles and the complete entry list. Preview amounts use summary company currency, never entry transaction currency. Missing company currency or projections stay unavailable.

TVA, Payroll and Year-end sections show archive-assigned document counts and links to full records. Calendar-aligned payroll may show published finalized/in-preparation payslip counts and specifically prepared DECSAL exports; this does not establish completeness, review or submission. Non-calendar financial metrics remain separate from calendar payroll detail navigation.

## Confirmed platform gaps

Platform read-only assessment confirmed no published direct document-to-entry relation, client-facing authority-letter explanation/next step/deadline, complete missing-input assessment, or per-filing professional-review/submission state. These are shown unavailable, with contextual browsing/email paths. Document presence proves none of these states. Authority facts existing inside Odoo are not implicitly exposed. No mandate, payment or submission actions were added.

## Verification

Tests cover authenticated routing, search/type/year behavior, HTML escaping, unknown filters, exact fiscal periods, missing sources, company versus transaction currency, payroll preparation semantics and preserved detail routes. Temporary fixture-backed HTTP browser checks at 320/390/1440 verify no overflow, native filtering and year submission, keyboard expansion, current navigation, preserved query parameters and no JavaScript errors. Screenshots: `/tmp/eisledger-v2-documents-{320,390,1440}.png` and accounting equivalents. Existing production reassurance footer is retained.

## Year selector follow-up (local, not deployed)

The user requested immediate navigation on year changes and explicitly removed the View button and no-JavaScript fallback. `/vault/assets/year.js` is a packaged application-owned external script, loaded with defer. CSP allows same-origin scripts and forbids script attributes; no inline handler or inline script was added. Native GET submission preserves the current route and supported document filters. A per-form guard prevents duplicate submission and resets on browser back/forward restoration. The form contains no submit button or noscript fallback.
