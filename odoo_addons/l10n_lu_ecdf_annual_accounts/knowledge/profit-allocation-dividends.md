# Profit allocation and dividends

`lu.profit.allocation` prepares the annual shareholders' decision for one validated
`lu.annual.accounts` year: approval of the accounts, allocation of the result,
dividend, and discharge of the managers. It covers the common sole-shareholder
S.à r.l. as well as written resolutions and an ordinary general meeting. Interim
dividends, share-premium distributions and a withholding gross-up borne by the
company are not supported; record them as capability gaps.

## Who decides what

- **The shareholders decide the gross dividend.** Take it only from the client's
  explicit agreement (email or document) and record the source in
  `source_evidence_json`. Never propose, round or derive the amount yourself. When
  the client asks how much is possible, run `action_compute` with a candidate amount
  and report `available` from Odoo.
- **The agent supplies facts:** legal form, decision form, decision date, meeting
  place, payment date, manager names, and each shareholder's name, contact, units
  and any withholding exemption with its evidenced basis. Take units and holders
  from the articles, register or client confirmation, never from the bank.
- **Odoo calculates everything else** with `action_compute`: legal reserve
  allocation, amount available for distribution, use of free reserves, carry
  forward, each shareholder's gross dividend, withholding and net dividend. It
  refuses unvalidated accounts, a decision dated within the year, a dividend above
  the available amount, interim dividends and unclassified reserves.

## Document and signature

1. `action_generate_document` renders the French decision PDF (`document`,
   `document_filename`, `document_sha256`). Archive it under
   `reports/annual_accounts/<allocated-fiscal-year>/profit_allocation/` and send it
   for human review with the year-end package. In simulation, keep the TEST / SIMULATION provenance.
2. After review, the client signs and returns it. The agent never signs, dates on
   the client's behalf or represents the decision as adopted before the signed copy
   arrives.
3. Archive the signed copy, set `signed_filename`, `signed_sha256` and
   `signed_source` (Message-ID or path), then `action_record_signed`.
4. `action_post_allocation` posts the allocation entry dated on the decision:
   result for the year, legal reserve (131), free reserves used (1381), carry
   forward (1412), net dividend payable per shareholder (4712) and withholding
   payable (46125). Every shareholder must be linked to a contact.

Paying the dividend and declaring and paying the withholding tax to the ACD are
external acts outside the agent's authority. Record the bank payment against 4712
and 46125 only when the bank statement shows it.

## Existing minutes

When the client already holds signed minutes, they control: read the decision date,
dividend and allocation from them, enter the same facts, and compare Odoo's results
with the minutes. A difference is an exception for review, never a reason to
replace either figure. Record the minutes as the signed copy.
