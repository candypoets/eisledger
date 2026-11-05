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
the opening and closing balance printed on each page.
payroll: for each person in {contracts}, only what differs from the
contract, each with file + page: paid hours when there was any
absence; absences (kind, first, last day); input lines, a code from
{input_codes} with hours or an amount as printed; a start, end or
renewal date (parallel: true only when the documents show both jobs
running at once). A person not in {contracts}: name, start date, hours
per month, wage, scheme, minimum-wage status (cannot for a missing
one), CCSS number and tax card when shown. Never compute a salary.
other: irrelevant, or a duplicate of a document in {posted}.

TAXES  {taxes}      POSTED  {posted}

Files: attachments are in attachments/: {attachments}
