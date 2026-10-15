# Unsupported bank lines

A bank line is unsupported when no invoice, receipt, payroll, tax, loan, transfer
or other source document explains it after matching. This procedure applies to
every period, whether there are three such lines or several hundred.

## Ask by email

- Ask the client in the consolidated reply. Never leave an unsupported line
  unmentioned, and never re-ask a line already answered or still awaiting a reply.
- Group lines that plainly share a counterparty, card merchant or recurring
  reference. Ask one question per group and list single unusual lines separately.
  Order by total amount, largest first. For long lists, ask about the groups that
  matter most for the open periods and say how many remaining lines follow.
- Show for each group or line: dates (or date range), count, amounts as stated by
  the bank, counterparty and bank reference. Do not show account codes.
- Offer these answers: business expense (send the invoice or receipt), salary,
  dividend, private withdrawal, or something else (transfer between own accounts,
  loan, refund…).
- Until answered, the line stays on the bank journal's suspense account in
  `needs_client_input` (then `needs_review`, below), with the exact question and the periods it affects.
  Unaffected work continues; returns that include open lines are labelled with
  the open count in `summary.missing_information`.

## Classify from the answer

The client's answer is the evidence. Retain its Message-ID with each classified
line. A standing answer ("all Delhaize card payments are private") covers the
matching lines of the group and later identical lines; record it as a client rule
with its source and apply it through Odoo reconciliation models where supported.
A line that does not clearly fit the rule is asked about again, not forced in.

Without invoice or receipt support, classify only as one of:

| Answer | Treatment |
|---|---|
| **Salary** | Payroll input for the named person and month: match the line to that payslip's net pay. If no payslip exists, the payroll month is prepared (or flagged for the missing facts) through the payroll workflow. Never book the bank line directly as gross salary expense. |
| **Dividend** | Annual dividends only, decided by the shareholders. Once the client confirms the gross amount, prepare the decision with `lu.profit.allocation` (`eisledger-odoo knowledge profit-allocation`): Odoo checks the amount is available, computes the legal reserve and withholding, and generates the French decision for review and signature. Never propose or derive the amount. The line is matched to the dividend payable once the signed decision is posted; until then it stays open. A payment during the year before any decision is not a dividend: ask whether it is a withdrawal to be settled by a later dividend. |
| **Withdrawal** | Company (S.à r.l., SA…): amount owed by the shareholder or manager on their current account. Sole trader: owner's drawings in equity. Take the accounts from `eisledger-odoo knowledge bookkeeping`, not from memory. |

- A sole trader has no salary or dividend from their own business: classify such
  answers as owner's drawings and say so in the reply.
- If the person paid is not identified, ask who received the money; do not guess.
- "Business expense" without the document stays open and asks for the document.
- No answer means no agent classification. Never default lines to any of the three.

## No answer: human review

Lines still unanswered when the period's package goes to human review are listed
in `needs_review` with the question asked, when it was asked and the periods
affected. The reviewing professional classifies them, asking the client once
more if they choose. The agent applies that classification in a later job as
reviewer evidence, recording its source like a client answer.

## Report

- Private withdrawals increase the shareholder's current-account balance. Mention
  the running balance from Odoo in the reply once it becomes material, and suggest
  a separate private account when private use recurs.
- Year-end cannot be presented as ready while unsupported lines remain open,
  whether they await the client or the reviewer.
- Record every open line in the exception record from
  [period-close.md](period-close.md).
