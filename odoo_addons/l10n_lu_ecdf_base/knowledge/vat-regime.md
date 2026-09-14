# Evidenced company VAT regime

Read `res.company.l10n_lu_vat_filing_regime` and its live field help/selection.
`eisledger-odoo context` supplies the actual company ID. Query that company's
record with `read`; do not substitute the routing label or a workspace setting.

The current setting is `unknown`, `annual_only`, `quarterly` or `monthly`.
Establish its source and effective period from retained authority/company evidence.
An annual return alone, its filename, or an empty periodic-return folder does not
establish annual-only status. Keep unresolved evidence as a precise exception,
request the missing confirmation, and continue supported accounting work.

For historical preparation, inspect existing periodic/annual declarations and
retained evidence for that period. Their explicit regime remains independent of
today's company setting. New periodic declarations have no company default when
the setting is unknown or annual-only. Changes to today's setting do not rewrite
prior declarations. Save supported facts in Odoo and preserve their source and
effective date in the evidence trail.

The setting is not itself an authority assignment. Consult the applicable dated
source when circumstances or evidence conflict:
https://guichet.public.lu/en/entreprises/fiscalite/impots-benefices/tva/declarations/declaration-tva.html

Run `eisledger-odoo knowledge vat` or `annual-vat` for the installed preparation
workflow. Missing topics/models identify an installation or capability gap; they
do not establish that the client has failed to supply a document.
