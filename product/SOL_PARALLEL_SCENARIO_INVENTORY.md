# Three retained JEV workloads — 2026-10-02

The latest three-case campaign is
`/srv/eisledger-jeff-test-library/benchmarks/20260930-new-three`.
Its exact workloads are **GrandRoute, Cignite, and SaaS**, not the seven
synthetic full-year journeys. An earlier campaign under `20260930-v5` used
Actino, Exampleco, and GrandRoute. Those are separate historical experiments.

| Workload | Ordered source emails | Attachment occurrences / unique files | Scope |
| --- | ---: | ---: | --- |
| GrandRoute | 3 | 25 / 20 | Vehicle inventory and ordinary/margin sales, private acquisition, property/notary costs, capital, cross-border services, insurance, supplied payslip, 20 bank movements, automatic reports |
| Cignite | 4 | 4 / 4 | Logo/onboarding, Visa statement, training and EuroDNS documents; company/card ownership and billed-entity ambiguity |
| SaaS | 3 | 10 / 10 | EU business/consumer subscriptions, Stripe transactions/fees/payouts, hosting/API costs, personally funded expenses, missing legal/VAT identity and invoice defects |

Stage attachment counts are GrandRoute `0,7,18`, Cignite `1,1,1,1`,
and SaaS `0,0,10`. Each workload runs sequentially within its own new tenant;
different tenants may run concurrently. Future emails must stay outside the
accounting worker until their stage is admitted.

## Frozen source locations and verification

`acceptance/goal_workload_fixtures.py` loads only retained test evidence. For each
campaign `manifest.json` step, original message text/subject/date/message ID come
from `<scenario>/<NN>-<source_job>/main-job.json`. Original body hashes come from
the adjacent `input-manifest.json`. Replay `job.json` under
`/srv/eisledger-jeff-test/jobs/<job_id>/` provides the HTTP-test attachment paths;
bytes are read from that campaign tenant's test workspace. Every attachment is
verified against source and replay digests, source filenames and byte sizes.

All 39 attachment occurrences and all ten retained replay raw messages were
verified. Original body hashes all match. HTTP-test transport normalizes
newlines, so replay bodies differ from original source bytes: the loader retains
the original source body. Replay raw messages are retained and verified against
their own hashes, with original raw hashes recorded separately. It does not
mislabel reconstructed replay raw messages as unchanged original messages.

| Source manifest | SHA-256 |
| --- | --- |
| GrandRoute | `c8dd91988e5b13077d529d182d6644e08dc460a0b8c4135fe55ca8ba37246a4a` |
| Cignite | `55bd8d49e3ebd1fb04becbff0db22bcfbddfef1e41498e85ce1a38f212df3b22` |
| SaaS | `b681f9cb17a735c868302210789b5283bc1c66bb4e6cc8c40b2e2a499f3ac40a` |

Verified private fixtures are materialized inside this worktree under
`runtime/parallel-workload-fixtures/{grandroute,cignite,saas}.json`, mode 0600.
They contain private correspondence and document bytes and must not be committed
or printed. Public output from the loader is only counts and hashes. Tests use
temporary synthetic evidence and cover corrupted body/attachment rejection,
workspace escape prevention, preserved original newlines, and excluding old
accounting results from the fixture.

## Identity and simulation boundaries

Use fresh disposable ledgers, never any retained client database as a template.
GrandRoute's retained campaign explicitly uses simulation mode and names
GrandRoute Motors S.à r.l. Cignite names Cignite Partners sàrl, but some invoice
documents name PromoVie; source relevance must remain unresolved until supported.
SaaS never supplied an established legal name: its starting identity must remain
pending. Do not invent company registration, tax identifiers, bank ownership,
VAT filing frequency, or employee averages to make a benchmark post more rows.

These are retained mail-derived fixtures, not all wholly fictional documents.
Keep raw correspondence, private identities and historical vault links outside
committed product evidence. No outbound mail, external lookup of private links,
filing, payment, production deployment or real-client mutation is authorized.
Historical quoted replies are evidence of correspondence, not proof of work
completed inside a new benchmark ledger.

## Historical status and required comparison discipline

The Sept 30 three-case controller finished all ten jobs, but accounting completion
was not achieved. Cignite and SaaS posted no records; GrandRoute posted ten
invoices and reconciled eight bank lines, with unfinished special treatments.
The historical comparison used different runtime/date and unequal work. Its
token reduction percentages cannot establish an equivalent completed speedup.

On Oct 1 GrandRoute alone received a newer strictly matched replay: both
controllers finished, but hybrid completed less work and was slower. The
limitations newsletter retains that evidence. No prior three-case run is a
certified accounting baseline for this workbench.

New runs must freeze sources, company configuration, model/runtime, supported
outcomes, report artifacts and expected client/internal exceptions for each
route. Ambiguous identity can correctly leave a workload unposted, provided all
unaffected supported work, durable evidence, precise blockers and required
artifacts are complete. Historical main's posting choices are not ground truth.
Record incomplete runs as incomplete; never promote job success or record-count
equality to correctness or speed savings.
