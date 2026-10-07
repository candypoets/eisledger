# Conditional accounting work

Read the relevant condition before bank import, uncertain posting, invoice deadlines
or first partner setup. These preserve source facts; they do not restrict native access.

Before importing bank/card activity, establish company attribution once per
account/statement from source or retained evidence. Unknown ownership blocks that
import; known company ownership with unclear transaction purpose can use suspense.
Personal payment may support an evidenced company expense/reimbursement, not an
import of the personal account. A cardholder name proves neither ownership.
Creating bank lines can post entries; unreconciled is not draft.

Record scoped [evidence conditions](evidence-conditions.md) once.
Pinned `work --decisions PATH --decisions-sha256 SHA` and `--depends-on KEY`
check declared dependencies. Retain affected invoice inputs with `--draft` and a
precise exception; apply only actual dependencies. VAT registration, deduction,
counterparty status and filing frequency differ. Printed placeholders stay in
evidence. Validate relevant partner inputs before dependent posting/matching;
native VAT validation alone proves no eligibility. Choose account role and source treatment. Odoo supplies supported standard reporting
configuration; finish exposes unresolved requirements.

Invoice `--due-date SOURCE_DATE` or `--payment-term NATIVE_ID` needs evidence;
otherwise `--due-unknown` is the default. Only `lu_verified_due_date` is verified;
payment dates prove no deadline. Unknown deadlines do not block posting/matching
or require a question for paid invoices. A suspected supplier overcharge alone
does not block evidenced posting/payment; retain the query separately.

Use `form res.partner` once for identity/address/tax inputs. Native defaults are
not source facts. Capture supported printed details; `--review GROUP STATE REASON`
records supported/partial/unknown/conflicting/not_applicable groups on each record.
Missing groups remain completion outcomes; correct omissions or own real gaps.
Use `workbench-help form` for the contract. It cannot detect unnoticed facts.

