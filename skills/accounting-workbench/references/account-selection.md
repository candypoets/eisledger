# Account and tax selection

Each invoice line's account and tax are chosen as successive decisions, each one
narrowing the next: kind → group → parent → account → tax family → tax. The
tools show the official alternatives at every step and their native
consequences; the choice is yours, from the source evidence. Nothing is selected
automatically.

At every step: decide what the source line itself is (what was bought or sold),
not the company's general activity or another line. If no option fits, or several
fit equally and the difference matters, record a precise exception for that line
instead of forcing a choice.

## Step 1 — kind, group, parent: `--account-menu`

```sh
eisledger-odoo inspect --candidates purchase --account-menu --accounting-date 2026-08-31 --save internal/JOB/menu-purchase.json
```

Returns the official Luxembourg chart (PCN, pinned `CA_PLANCOMPTA` profile of the
year) for this company and direction. Call it once per job, the first time a line
needs an account, and reuse the saved file for later lines; call it again with
`sale` for income lines.

- `purchase` lists classes 2 (formation expenses, fixed assets), 3 (inventories)
  and 6 (charges); `sale` lists class 7 (income).
- Rows are `[code, official English label, active company accounts, children]`:
  kind (two digits, e.g. `61 Other external charges`) > group (three digits,
  `613 Remuneration of intermediaries and professional fees`) > parent (four
  digits or a shallower leaf, `6134 Professional fees`).
- Counts are this company's active accounts placed under the node by effective
  PCN resolution (see placement below). A zero count means no company account
  sits there yet.
- Classes 1, 4 and 5 (equity and liabilities, debtors/creditors, financial
  accounts) are not in the menu; use `--chart` for them (step 2).
- If `account_menu.state` is not `resolved`, use `--chart` from the root.

## Step 2 — account: `--chart PARENT`

```sh
eisledger-odoo inspect --candidates purchase --chart 6134 --accounting-date 2026-08-31 --save internal/JOB/chart-6134.json
```

- `--save NEW_FILE` is required, a new file per call. `--accounting-date` selects
  the year's PCN profile (2023–2026); use the transaction's accounting date.
- `purchase|sale` sets `direction_compatible` on the listed accounts; it does not
  filter the chart.
- A four-digit parent or a leaf lists its accounts (up to the page limit). A
  broader code returns its child nodes, and lists accounts only once five or fewer
  remain. `--chart` with no code starts at classes 1–7. A code that is not a PCN
  node is answered from its nearest ancestor (`requested_prefix_state:
  not_a_pcn_node`).

`candidate_context.chart` fields:

| Field | Meaning |
|---|---|
| `node` | `code`, `label.EN`/`label.FR`, `postable`, `annual_lines`. `null` at the root. |
| `path` | Ancestors from the class down, with English labels. |
| `children[]` | `code`, `label`, `postable` (an account may be classified here) or `has_children`, `tenant_accounts`, `deprecated_accounts`, `annual_lines` (named when the node feeds three or fewer statement lines), `annual_line_count`, `next_argv` (exact next command with a fresh save path). |
| `tenant_accounts_here`, `account_ids`, `accounts_has_more` | Accounts under this node and those listed now. |
| `next_step` | Present when accounts are not yet listed. |
| `unplaced_accounts` | Accounts whose code starts with the requested code but resolve to no PCN leaf: `count`, `by_reason`, `accounts[]` (`id`, `code`, `name`, `account_type`, `reason`). |
| `no_company_account` | At a postable leaf with no active account: `free_resolving_code` and the native options. |
| `post_with` | Which value to post with. |

Listed accounts appear in `candidate_context.accounts` (`record_view`):

- `id` — the Odoo account ID: post with `work` `line --account ID`. PCN codes such
  as `61348` are not account IDs.
- `code`, `name`, `account_type`, `deprecated`, `reconcile`; `tax_ids` are the
  account's native default taxes (configuration, not evidence).
- `pcn_resolution` — `resolved_code`, `basis` (`explicit_override` from
  `lu_pcn_code`, `native_default` from `lu_default_pcn_code`, or `account_code`),
  `annual_presentation.lines` (official statement lines), and for customer and
  supplier accounts `annual_presentation.opposite_partner_balances` (customers with
  a credit balance: 4015, creditors; suppliers with a debit balance: 44113/44123,
  debtors).
- `annual_vat_fields` — the account's effective annual VAT form fields, each with
  its official label and outline path (e.g. `332`: "A. Total frais généraux > 30.
  Frais de bureau"); `effective_annual_fields` lists the codes alone.
- `lu_vat_purchase_category`, `reporting_basis`, `lu_reporting_review_required` —
  purchase category and whether the classification is a native default or an
  explicit override to reassess.
- `posted_history` (when partner history is requested), `selection_basis`
  (`chart_node`).

## Step 3 — tax family: `--tax-menu`

```sh
eisledger-odoo inspect --candidates purchase --tax-menu --account-ids 412 --tax-rate 17 --save internal/JOB/taxes.json
```

Lists every installed tax for the direction, grouped by **VAT-return effect**: the
VAT-return boxes its base and tax lines feed, with rates and box numbers removed.
Taxes that differ only by rate share a family; domestic supplier VAT,
intra-Community acquisitions, imports for business or non-business purposes,
reverse charge (EU or non-EU supplier) and their exempt variants are separate
families. Names are shown, not interpreted.

- `--account-ids` — the chosen account; its default taxes are marked. The
  company's default tax is marked too. Defaults are configuration, not evidence.
- `--tax-rate R` — the evidenced printed rate; lists only taxes at that rate and
  includes archived ones (earlier rates such as 16% or 13% may apply to earlier
  source dates). Without it only active taxes are listed.
- `--include-archived-taxes` — also list archived taxes without a rate filter.
- Refund move types use the refund repartition lines.

`candidate_context.tax_menu` fields: `defaults[]` (marked taxes with their family),
`families[]` (`family` key, `vat_return_effect`, `active`/`archived` counts,
`rates`, up to eight `taxes` as `[id, name, rate]`, `next_argv`),
`families_not_listed` (families hidden because they hold only archived taxes or
none at the selected rate), `reporting_state`.

## Step 4 — tax: `--tax-family KEY`

Run the family's `next_argv` (it keeps `--account-ids` and `--tax-rate`). Each tax
row gives: `id` (post with `work` `line --tax ID`), `name`, `rate`, `amount_type`,
`price_include`, `active`, `label`, `defaults`, `template` (the localization
template it was created from), `fiscal_position_mappings` (positions that replace
it and with which tax, e.g. an EU position mapping a domestic tax to its
intra-Community variant) and `vat_return` (each base/tax line with its signed box
and official path).

Within one family, taxes feed the same VAT-return boxes; what distinguishes them
is shown by their name, template and fiscal-position mappings. Odoo calculates the
tax amounts; compare the posted result with the source.

## Placement of accounts on the chart

An account is placed by the same effective PCN resolution the annual accounts
use: `lu_pcn_code`, else `lu_default_pcn_code`, else its own code. A code resolves
to a leaf when it equals the leaf or is the leaf followed only by zeros
(`613480` and `6134800` resolve to `61348`; `613481` does not). An explicit
override therefore appears under its classified leaf. Deprecated accounts are
counted separately and not listed.

A custom account (one not created from the localization chart template) that has
posted lines but resolves to no leaf is returned by `finish` as a
`pcn_mapping_missing` gap even when its balance nets to zero, so a clearing account
created during the work is classified before it carries a balance.

Accounts that resolve to no leaf appear in `unplaced_accounts` with their reason:
`unmapped_code` (no PCN position, e.g. `703001`), or
`leaf_allocation_or_unclosed_balance_required` (a heading needing a leaf, e.g.
`431000`, or accounts excluded from annual classification such as `106*` private
withdrawals and `142000` current-year result). They may still carry history.

## Example

A supplier invoice for legal advice from a Luxembourg firm, 17% VAT printed, dated
2026-08-31:

1. Menu: kind `61 Other external charges` > group `613 Remuneration of
   intermediaries and professional fees` > parent `6134 Professional fees`.
2. `--chart 6134` lists the leaves `61341 Legal, litigation and similar fees`,
   `61342 Accounting, tax consulting, auditing and similar fees`, `61348 Other
   professional fees` and their accounts; choose the row `id` of the legal-fees
   account.
3. `--tax-menu --account-ids ID --tax-rate 17` lists the families at 17%; the
   domestic one reads "tax + Total input tax > Invoiced by other taxable persons
   for goods or services supplied".
4. Its `next_argv` lists `17% G`, `17% S` and archived variants with templates and
   fiscal-position mappings; choose the tax `id` the evidence supports.

## When the leaf has no account

`no_company_account` appears at a postable leaf with no active company account:
`free_resolving_code` is an unused code that resolves there (the leaf followed by
zeros); alternatively any account can carry `lu_pcn_code` for the leaf. Creating
or reclassifying an account is a configuration decision; record its reason and
evidence with the reporting fields.

## Other selectors

- `--account-code PREFIX` — flat list of accounts whose code starts with PREFIX.
- `--account-name TEXT` — accounts whose name contains TEXT.
- `--account-ids ID ...` — specific accounts (without `--tax-menu`).
- `--partner-ids ID ...` / `--partner-name TEXT` with the `history` section —
  accounts and taxes used on this partner's posted invoices.
- `--candidate-section partners|history|accounts|taxes|bank` (repeatable) — fetch
  and show only those sections; `taxes` with `--tax-ids` adds signed tags, report
  ancestry and fiscal-position mappings for specific taxes.
- `--reporting-search LABEL` with `--accounting-date` — page through installed
  annual VAT field labels (`--reporting-after N`; `--reporting-form TVA_DECAS` for
  the simplified form) to find a field for an override.

One call uses either `--chart`, `--tax-menu`, or the account/partner selectors, each with one value: `--chart`, `--tax-family`, `--account-code`, `--account-name` and `--partner-name` given twice are rejected before any read; run one call per code (each child's `next_argv`).
