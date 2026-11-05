Already in Odoo (report a source that contradicts one):
{odoo_facts}
Still missing: {missing_facts}

Where to look, in this order:
1. STATEC, our index of published annual accounts:
     eisledger-company search --name "<name>"  or  --rcs B123456
     eisledger-company profile <rcs>   identity, names, periods
     eisledger-company filings <rcs>   every filing, newest first
     eisledger-company filing <id>     one filing with its fields
   A search result is a candidate only: accept it when its RCS
   number or exact legal name matches Odoo or the documents.
   STATEC has no managers, VAT number or address.
2. The mail body.
3. Attachments that look like company papers (articles, RCS
   extract, VAT certificate, the company's own invoice header).

Mail body: {mail_body}

Files: attachments are in attachments/. Write results/company.json:
{"facts": {"name"|"rcs"|"vat"|"vat_regime"|"fiscal_year"|"managers"|"company_size":
  {"value": ..., "evidence": "<STATEC filing id, or file p.N>"}},
 "cannot": {"<fact>": {"reason": ..., "looked": ...}},
 "conflicts": [{"fact": ..., "values": [{"value": ..., "evidence": ...}]}],
 "observations": [{"audience": "client"|"info"|"review", "item": ..., "text": ..., "source": ...}]}
vat_regime is annual, quarterly or monthly.
