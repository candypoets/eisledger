# Account selection from the tenant ledger

Use the transaction's evidenced economic substance, the installed Luxembourg chart,
and relevant prior posted treatment together. Account codes, names and tax defaults
are configuration; their existence does not establish applicability to a transaction.

Inspect the actual account schema and candidates:

```sh
eisledger-odoo call account.account fields_get --args-json '[["code","name","account_type","deprecated","company_id"]]' --kwargs-json '{"attributes":["string","help","type","selection"]}'
eisledger-odoo call account.account search_read --args-json '[[["deprecated","=",false]]]' --kwargs-json '{"fields":["code","name","account_type"],"order":"code","limit":100}'
```

Narrow the search by the account names/codes relevant to the supplied goods or
services. Page through results with `offset` if necessary; the first page is not
the complete chart. Inspect `account.move.line` fields, then search posted lines
for the actual partner and comparable service, using `parent_state = posted`,
`partner_id`, `name`, dates and `company_id` as appropriate. Read the related
invoice and retained source before reusing a classification. Select exact IDs
returned by Odoo; no example partner or account ID establishes a tenant fact.

Prefer a supported specific account and consistent treatment. Prior postings can
be wrong or concern different services. Document a reasoned change; preserve the
original record's history. Split materially different components only when the
evidence supplies reliable amounts and the distinction matters. When several
accounts remain defensible with the same statutory presentation, document the
choice instead of treating ordinary accounting judgment as missing client input.

Odoo 17 derives invoice-line taxes from configured product sale/purchase taxes
or account taxes, then maps them through the invoice fiscal position. A generic
expense category alone is not a complete automatic tax-classification interface.
Supply the evidenced product/category, counterparty and fiscal-context inputs;
use the applicable configured mapping when explicit tax selection is necessary.
Odoo computes amounts, rounding and totals. Do not independently calculate a rate
or amount, even when a mapping is missing; record the configuration/capability gap.
Read `account.tax` and fiscal-position metadata only as needed to select or diagnose
those mappings, then compare computed lines with the source-stated amounts. Use the localization's
applicable source references, researching official guidance where coverage is
missing or uncertain. Search stable invoice/business identifiers before creation,
then read back the actual posting and link it to its preserved evidence.
