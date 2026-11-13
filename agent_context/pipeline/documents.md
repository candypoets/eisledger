The company: {company}   name, VAT regime, fiscal year
Mail body (context for every attachment): {mail_body}

Many attachments: start one subagent per attachment (small ones may
share one). Give each the mail body and its file only. Each writes
results/<attachment>.json, descends pcn for its own lines in batches,
and runs check on its file. Wait for all, run check on every file,
and redo only the files that fail.

invoice · every line gets a pcn leaf: what this line is (the goods or
service bought or sold), decided from the line itself, since one
partner can bill different things. Never a heading.
  1. History first. {history} lists this partner's earlier leaves.
     Same kind of purchase → reuse that leaf, no pcn call.
  2. Else descend with  pcn <code> <code> …  It prints only the
     children of each code;  pcn  alone prints the classes.
     List every open line first, then descend all of them together,
     one call per level:  pcn 6 7  →  pcn 61 62 70  →  pcn 612 615 …
     4–6 calls per session, however many lines.
     Never list a code twice: progress.json keeps the paths earlier
     sessions took. Stop at a leaf: it shows this company's account.
- tax_id from TAXES, on the document's side: the tax it shows. EU
  supplier without VAT, our VAT number on it: intra-EU. Services from
  outside the EU without VAT: reverse charge. When unsure, the most
  likely, with the observation tax_uncertain.
- amounts and totals exactly as printed. Add nothing up.
bank statement: every line (date, label, amount with its sign) and
the opening and closing balance printed on each page. Also the number
the bank prints for this account, exactly as printed: iban when it is
an IBAN, else account_number (the bank's own number). It names the
account at the bank; it is never a PCN account. Every line also
gets a nature, what the movement is, read from its label:
  invoice_payment  a customer pays us, or we pay a supplier's invoice
  bank_fee         the bank's own charge (account fee, card fee)
  interest         interest paid or received on the account
  salary           net pay to an employee
  tax_social       a payment to a tax office or to social security
  own_transfer     between two accounts of this company
  unknown          the label does not say; the client will be asked
bank_fee and interest lines also get a pcn leaf, found like an
invoice line's (bank charges are usually 61333). No pcn on the others.
payroll: month only as the client states it, on the document or in
the mail; a contract start date is not a payroll month. A document
that only sets up or completes a person (contract, tax card) has no
month.
Who it is about: {contracts} lists every person with a contract, with
the reference their contract prints (EMP-A) when Odoo holds it. A
document naming a person by that name or by that reference means that
person: give their employee_id, never "new". Write "reference" on
the person whenever the document prints one. A person printed by a
reference that {contracts} does not hold, and with no name: give
{"reference": ...} alone; only a printed name makes a "new" person.
For each person in {contracts}, only what differs from the contract,
each with file + page: paid hours when there was any absence;
absences (kind, first, last day); input lines, a code from
{input_codes} with hours or an amount as printed; a start, end or
renewal date (parallel: true only when the documents show both jobs
running at once).
A person whose contract is a draft (status draft; "missing" lists
the facts not stated yet): employee_id and "facts" with only what
this document states of date_start, wage, hours_per_month,
hours_per_week, scheme, minimum_wage_status, ccss_matricule, tax_card.
A person not in {contracts}: name, start date,
wage, hours as printed (hours_per_month, hours_per_week, both when
both are printed; convert nothing), scheme (standard, apprentice,
student_holiday, student_term, occasional, pensioner,
foreign_exempt), minimum-wage status (cannot for a missing one), CCSS number and tax card when shown.
A missing fact of a new or draft person is "cannot" with the reason:
code asks the client. Write no client observation for it.
An employer notice (the Accident Insurance Association's bonus-malus
factor, the Mutualité des employeurs class): no people, no month,
no accounts; work.employer_notice = {"authority": aaa, mutualite or
ccss, "accident_factor" and/or "mde_class" exactly as printed,
"issued_date", "effective_from" when printed, "source"}. Convert
nothing.
A later month: what the document states for a month after its own
(planned leave, a contract change, a bonus) is not this mail's work
and never a question. Write it under work.announced as {"about",
"when", "what", "source"}, "when" as printed, and one info
observation with item "announced".
Never compute a salary, never fill a gap with a usual value.
- accounts, on every payroll result: a pcn leaf for each of the six
  lines a payslip writes: gross_salary_expense and
  employer_contribution_expense (class 6); net_salary_payable,
  wage_withholding_payable, social_security_payable and
  benefit_clearing (class 4). Already used by this company:
  {payroll_accounts}; reuse those, descend pcn for the others.
other: irrelevant, or a duplicate of a document in {posted}.

A paper that cannot be done is set aside, and the other papers go on.
When a fact its check requires is not printed (a statement without
opening or closing balance, an invoice without currency or amount, a
payroll paper without its month, a tax that TAXES does not hold), do
not guess and do not stop: write for that paper
{"attachment", "kind", "cannot": {"reason", "looked": ["file p.N"]},
"observations": [...]} with no "work", and one observation saying
what is missing: client when the client can send it, review when it
is ours to settle (a tax missing from TAXES is ours). Nothing of that
paper is booked. Use it only when the whole paper is unusable.
One bank line whose account cannot be chosen (a loan interest whose
lender is not identified) does not set the statement aside: leave
"pcn" out of that line, add "pcn_cannot": "<why>" and a client
observation; the statement is imported and that line stays open.

observations: {"audience": "client"|"info"|"review", "item", "text",
"source"}. An info observation only says what was done. Something the
paper does not give is never info: client when the client can send
it, review when we must decide. A client observation is a question; it also names what it
is about, so one question raised by several files is sent once:
"about" = the person (name as in {contracts}, else the name or
reference printed), else the file; "fact" = name, date_start, hours,
wage, scheme, minimum_wage_status, tax_card, ccss_number, absence,
paid_hours, input, contract_change, month, document, amount, tax or
other.

TAXES  {taxes}      POSTED  {posted}

Files: attachments are in attachments/: {attachments}
A zip is already unpacked: each file that was inside it is listed
above as <zip>__<path inside>, a paper like any other with its own
result. Never unpack anything yourself. results/ holds only
results/<paper>.json and note.json; anything else there fails check.
