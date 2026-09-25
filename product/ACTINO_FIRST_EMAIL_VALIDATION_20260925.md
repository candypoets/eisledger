# Actino first-email replay — 2026-09-25

## Result

The current Jev implementation performed worse on this end-to-end replay:
zero accounting entries versus main's eleven effective first-run postings.
The replay exposed a company initialization/dependency defect before invoice
accounting could execute. It does not establish a comparison of downstream
invoice extraction, tax selection or rounding quality.

## Exact scenario and isolation

Source: main message 56, original job `job_18b2e84a61d2423ba220`, received
2026-09-08. Original subject/body and all 21 attachment bytes were replayed;
every attachment SHA-256 was checked before submission. No second-email facts,
company fixture, main accounting records or previous classifications were supplied.
Only the transport sender and Message-ID were replaced for test isolation.

Fresh live tenant: `tnt_ad2b474a818b793c453c`.
Job: `job_c56c86787f51442899bf`.
Database: `acct_tnt_ad2b474a818b793c453c`.
HTTP mailbox bypass: Jeff test endpoint on port 18087. Actual Jev/Luna,
company research, Odoo and correspondence ran. Replies remained in the test
outbox; nothing was sent to Actino. Main was inspected read-only.

## Comparison

| Check | Main's first run | Current Jev replay |
| --- | --- | --- |
| Source attachments | 21 | Same 21, retained and archived |
| Effective posted bills/receipts | 11 | 0; native ledger has no moves |
| Duplicate handling | Two identical-byte duplicates and one equivalent Dropbox invoice excluded | Accounting duplicate handling not reached |
| Requested nonempty-account balance report | Reported produced in original result | Not produced |
| Remaining document questions | Missing Sean invoice currency, Pulse final invoice, Kimi company relationship, Dropbox tax evidence | All 21 stopped at company identity guard |
| Nexus rounding | Original EUR 50.01 bill reversed; EUR 50.00 replacement posted | Not reached |
| Company lookup | Original result retained placeholder company context | Public lookup identified ACTINO and updated Odoo, but too late for classification |

Main baseline: original reply, original per-document audit, and read-only Odoo
records created before the original job's finish time. The current main ledger
also contains later work; those later records were excluded. Some earlier
records were subsequently edited, notably the SNCF reference. The original
account-balance CSV path cited by main no longer exists in its workspace, so
report production is recorded as main's claim, not an artifact verified here.

## Confirmed cause

- Document classification ran from 10:48:50 to 10:49:41 UTC.
- Company research started at 10:49:23; the native identity update finished at
  10:49:54, after every document had already been classified.
- Document cases retained their startup company snapshot:
  `Company name pending verification`.
- `classifyDocument` reads `ctx.case.data.company`; its identity guard assigned
  `company_identity_required` to all 21 documents.
- `documentClassified` emitted `document.review_required`; that handler failed
  these events without a dependency on company identity updates.
- Native readback confirms Odoo company `ACTINO s.à r.l.`, RCS `B179563`, and
  zero accounting moves. The resolved identity did not refresh classification
  context or wake the failed documents.

The company-hint handler itself worked. Required engineering follow-up is to
sequence identity-sensitive classification after company research, read the
resolved company context, and retain a replayable dependency when identity is
pending. Changing dispatch priority alone would not fix the stale case snapshot.
No implementation fix or second replay was included in this baseline test.

## Actual reply

> Hello,
>
> We received and archived the 21 files attached to your email for Actino. The requested 2026 accounting review has not been completed, so I cannot yet confirm the invoices have been booked or give you reliable amounts for each nonempty account. The unfinished processing is on our side; I do not need another copy of the attachments.
>
> I understand you need this this week, but I cannot confirm completion by that deadline.
>
> Kind regards,
> Jeff

It correctly avoids blaming the client or claiming postings. It remains generic
and does not use the supplied sender name. Job status `succeeded` means the
runner and correspondence finished, not that accounting succeeded.

## Durable evidence

`/srv/eisledger-test-library/accounting/actino-first-20260925/` contains original
message/job records, main document audit, main native readback, replay payload,
accepted job, completed result, reply, final native readback, event summary and
a SQLite registry backup. The tenant workspace contains live model calls,
source archives and event attempts.
