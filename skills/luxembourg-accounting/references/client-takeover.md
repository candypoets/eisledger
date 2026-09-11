# New-client onboarding and accounting takeover

## Establish scope and reuse available records

Confirm the legal entity and takeover date from the client's request and retained
evidence. Distinguish a newly incorporated company (which may already have capital,
formation costs and transactions) from an existing company changing accountants.
Do not initialize balances to zero merely because the tenant workspace is new.

Inspect existing Odoo records, supplied emails, attachments, archive and prior
reports first. Recover public LBR/RCS filings where accessible using available
tools; retain the company identifier, document period, retrieval date and source.
Public availability does not guarantee automated access. If retrieval is
unavailable, record that limitation and continue. Public annual accounts provide
reported aggregates and context, not a complete trial balance or asset register.

Identify the client's former accounting, invoicing, banking, payment-processing
and payroll systems. Prefer a single export bundle to many questions or a request
to recreate records manually. Use bank statements, invoices, contracts, prior
returns and authority notices to cross-check, not to invent missing detail.
Payments alone do not establish ownership, expense classification or VAT treatment.

Request eTVA-C, CCSS or other private authority records as client-supplied exports
when needed. Do not request authority credentials. Contact a previous accountant,
bank or other third party only when that communication is explicitly authorized.

Maintain a concise takeover workpaper under the existing reports layout: scope,
cutoff, sources and covered periods, established balances, provisional conclusions,
precise unresolved items and next client requests. This is supporting evidence,
not a second company master or ledger. Check it before repeating a question.
Consolidate requests for missing facts, explain why they matter, and accept useful
bulk exports in their available format.

## Establish opening balances and ongoing items

A full historical grand livre is useful but not universally required. Prefer an
account-by-account closing trial balance plus supporting schedules. Reconcile it
with the latest annual accounts and the cutoff records. At a mid-year takeover,
also establish the year-to-date activity needed for current-year reporting.

Collect the relevant detail for unpaid customer/vendor items, bank and cash
balances, fixed assets, inventory, loans, tax/social balances, equity, accruals
and prepayments. Payroll requires its applicable employee and historical context;
use the payroll reference rather than treating absent history as zero.

Import supported opening balances and ongoing items into the assigned Odoo
company. Coordinate opening entries with imported unpaid invoices, asset records
and inventory so the same balance is not posted twice. Do not reapply historical
VAT or depreciation already carried into the opening position. Verify the
resulting trial balance and reconcile subsidiary totals to their control accounts.
Inspect installed Odoo capabilities before choosing an import mechanism.

If the old accountant is unreachable, reconstruct what is supported from the
available records. Preserve the distinction between documented totals, supported
detail and unresolved differences. Do not invent account splits or use an
unexplained balancing adjustment to manufacture a complete opening position.
Continue unaffected current bookkeeping while recording scoped needs_review or
needs_client_input exceptions. Do not represent unknown prior-year activity as
zero or a carried-forward balance as current-year revenue.

Configure the company VAT regime in Odoo using the evidence workflow in
[vat-ecdf.md](vat-ecdf.md). Resolve Needs confirmation or explicitly request the
missing regime evidence; never silently assume quarterly.

## Assets and depreciation

For fixed assets, first seek the fixed-asset register and depreciation schedule
(tableau des immobilisations et amortissements). The grand livre can corroborate
acquisitions, disposals and account totals, but may not describe each asset or its
remaining depreciation schedule. Neither an aggregate balance sheet nor a ledger
alone proves an item is still owned and in use.

For each material asset establish, as relevant:

- description and identifier; company ownership or applicable contractual rights;
- acquisition cost and date, date placed in service, and supporting document;
- accumulated depreciation/impairment at the cutoff and resulting carrying amount;
- depreciation method, useful/remaining life, residual value and last booked period;
- disposal, replacement or continued-use status.

If the register is missing, reconstruct from purchase invoices, prior depreciation
workpapers, contracts, vehicle/property documents and client inventory/confirmation.
Bank payments and insurance schedules are discovery clues, not sufficient proof
of ownership or valuation. Distinguish leased or personally owned equipment from
company-owned assets; establish the appropriate treatment from the contract.
A fully depreciated asset may still be in use and should not disappear from the
inventory solely because its carrying value is zero. Inventory stock, financial
assets and receivables need their own supporting schedules, not a fixed-asset
depreciation workflow.

Example: an evidenced asset cost of EUR 10,000 with EUR 6,000 accumulated
depreciation has EUR 4,000 carrying value. Preserve the cost and accumulated
depreciation; do not import it as a newly purchased EUR 4,000 asset and restart
its life. Establish the remaining schedule before calculating future depreciation.

Reconcile reconstructed asset cost and accumulated depreciation to the opening
ledger. Do not infer a purchase date, useful life or individual asset allocation
from an aggregate net amount. Complete supported assets while isolating the ones
with missing facts. Record the source of each reconstruction and ask only the
remaining specific questions.

Odoo's documented asset functionality can generate depreciation schedules, but
module availability must be checked in the tenant; do not assume Enterprise asset
features are installed. Regardless of tooling, Odoo owns posted balances and the
workspace retains the source evidence and reconstruction workpapers.

## Sources

- [LBR consultation conditions](https://lbrcontent.public.lu/fr/informations/conditions-generales.html)
- [Odoo opening-data migration](https://www.odoo.com/documentation/19.0/fr/applications/finance/accounting/get_started.html)
- [Odoo asset and depreciation concepts](https://www.odoo.com/documentation/17.0/applications/finance/accounting/vendor_bills/assets.html)
- [Luxembourg eTVA access](https://guichet.public.lu/fr/entreprises/fiscalite/impots-benefices/tva/inscriptions/etva.html)
- [CCSS account summaries](https://ccss.public.lu/fr/commandes-certificats/employeurs/commande-recapitulatif-extraits-compte.html)

Check current source guidance and the installed Odoo version when executing.
