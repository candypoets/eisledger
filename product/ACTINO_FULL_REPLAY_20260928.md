# Actino first email replay — 28 September 2026

The original first email and all 21 attachment bytes were replayed from the
saved test fixture into a fresh disposable Odoo tenant. The mailbox was
bypassed and no client email was sent. The current worktree runner and the
installed Luxembourg Odoo modules were used; the deployed orchestrators were
not updated.

Evidence: `/srv/eisledger-actino-jev-current/runs/actino-full-20260928b/full-first-email/`.
Tenant: `tnt_878cbd34b13ae3c6d986`; database:
`acct_tnt_878cbd34b13ae3c6d986`. The earlier lab attempt under
`actino-full-20260928` failed before invoice accounting because its host runner
could not reach company research; this replay set the research endpoint.

## Result

Odoo readback found eight posted supplier bills. Main's first run effectively
posted eleven. Seven document references overlap; this branch also posted SNCF
`1458435695-20260504` for a June 2025 journey, which main excluded from the
requested 2026 work. Main's four postings absent here are two Weezevent event
admissions, the Nexus fee, and the second parking receipt.

- Weezevent `M161920449` and `M170286797` remain pending on event venue.
- Nexus `INV-1d63fea2-2026-0054` failed when Jev exhausted provider retries.
- The second parking image `IMG_20260317_132328.jpg` failed source-quote
  validation in visual structure (`Paid entry` was not a literal excerpt).
- Three Sean invoices correctly remain pending on their missing printed
  currency. Four `invoice.extracted` events failed after bounded Jev retries.

Two posted bills have material treatment problems:

- Dropbox `R1QNKS1VKHM4` used domestic input tax ID 51 and debited EUR 17.42
  to recoverable VAT. Main recorded the gross EUR 119.88 without a VAT claim.
  Separate Luna assessment attempts on the same invoice had also returned
  unresolved for the tax, showing inconsistent treatment.
- Parking ticket `72569` used account `617100 Temporary staff` for a EUR 3.93
  transit expense. The accepted Luna rationale claimed it had selected
  transportation account `616800`, but the returned ID was 416 (`617100`).
  The validator did not detect the ID/name contradiction.

The final reply says eight invoices were posted, requests both event venues and
the three Sean currencies, and acknowledges unfinished work on our side. It
does not surface the two incorrect posted treatments. The runner drained its
event queue, but `snapshot.accountingComplete` is false.

## Scope of the recent tax changes

The production invoice path still uses a whole-invoice Luna assessment and a
separate Jev fast path. The new `invoice_tax_selection.mjs` unique-candidate
rule remains a diagnostic path and was not invoked in this full replay. The
Amazon invoices were posted with Odoo's price-inclusive intra-community goods
tax ID 201, rather than the diagnostic selector's tax ID 19. This full replay
therefore cannot validate the new unique-candidate rule in production.

## Jev hierarchy rerun

The subsequent run at
`/srv/eisledger-actino-jev-current/runs/actino-jev-hierarchy-20260928/full-first-email/`
used the same 21 source attachments and a new disposable Odoo database. The
normal invoice path tried the three-step Jev account hierarchy followed by
native tax selection; incomplete results went to the visual assessor. No
mailbox or client delivery was involved.

Odoo posted nine bills. Four were produced by the Jev hierarchy: Nexus
`INV-1d63fea2-2026-0054`, OpenAI `T9JWYO6U-0006`, Amazon towels
`DE6NDLJ1AEUI`, and the FIHCO spice-rack invoice `DE600004LNOH7I`.
The towel and spice-rack delivery charges used `616100 Transportation of
purchased goods`, and their bare discounts used `609900 Unallocated RDR`.
The native acquisition tax selected as ID 19 was converted by the Odoo
recording adapter to price-inclusive ID 201 for the gross source lines.
OpenAI used IT services account `613200` and native tax 43. A cited tenant VAT
identity also updated the empty Odoo company VAT field before later invoices.

The additional posted bill versus the preceding run was Nexus. The second
parking receipt used transportation account `616800`, correcting the earlier
temporary-staff posting. The SNCF and parking reference strings varied between
the two visual runs, so reference equality alone is not a reliable document
comparison. Main's earlier eleven-posting result remains ahead in count; two
event admissions still lack a settled treatment here.

The rerun still has material exceptions. Dropbox `R1QNKS1VKHM4` went through
the visual fallback and again posted domestic input tax 51, although the
correspondent simultaneously requested a corrected invoice. That posting
requires correction before the result can be considered reliable. EuroDNS
reached a draft whose overall Odoo total matched the source but whose line
amounts failed source verification, so it was not posted. Another visual
fallback case stopped when its partner changed during selection. Contractor
invoices 027 and 029 did not yield client-owned currency questions in this run
because internal intake failures intervened; the final reply requested only
invoice 028's currency. These internal failures mean the reply is incomplete
even though it correctly states that nine bills were posted.

The run made 295 Jev calls with 14 retries; the previous run made 223 calls
with 42 retries. Those are run measurements, not a stable cost or latency
comparison. The elapsed time was dominated by visual structure assessment of
the 21 attachments. Docker image build was about five seconds and the fresh
Odoo lab was ready in about 54 seconds. Docker's default bridge address pools
were exhausted by the host's existing networks, so the lab used the explicitly
assigned `10.251.3.0/24` network. Port 18095 was occupied and the lab used
18195. Neither issue explains the longer invoice-processing phase.
