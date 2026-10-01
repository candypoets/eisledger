# Luna low replay with consolidated instructions

Run `61fd6fae5c18bbed1bcad072`: **generation acceptance failed**, all four
accounting jobs completed successfully at runtime. No intervention, record repair,
model substitution or softened gate was used. No external mail, filing, handoff
or payment was invoked.

## Reproducible execution

```sh
EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna .venv/bin/python acceptance/luna_image_probe.py
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna .venv/bin/python acceptance/proactive_preparation.py --execute
```

Deployment passed health and parity checks. Probe passed in 11.857 seconds.
The agent image was `sha256:f7d13e5bdf13b16147673172b3f4ec7c756bb456642111df513395d9e08f9092`.
Host/image instructions matched:

- AGENTS.md: `88fd3c2185037c3a754453ffb93db090e924d78734c9adc2f275cb535c65c355`.
- Completion reference: `d95d15f1037c659ab4eab6f97ce24fb74026752fef49427ebf99986ef16eb4d2`.

The paid harness exited 1 with `generation_gate_failed`. Redacted evidence:
`/srv/eisledger-test-library/accounting/runs/proactive-61fd6fae5c18bbed1bcad072/evidence.json`.
Probe evidence: `/srv/eisledger-test-library/accounting/runs/luna-probe-14c0b5b1666902472b40ef1d/report.json`.

## Timing and gates

Worker start-to-finish, excluding initial provisioning:

| Stage | Luna low seconds | Earlier Sol seconds |
| --- | ---: | ---: |
| Discovery | 200.717 | 205.960 |
| Incomplete quarter | 306.215 | 701.748 |
| Missing invoice | 243.881 | 431.514 |
| Closing information | 278.325 | 503.757 |

Full harness wall time was 1111.384 seconds (18m31s), versus the earlier Sol
32m05s. This is not an equal-output speedup: Luna produced no filing package, and
instructions plus XML/deposit fixes differ from the older Sol baseline.

| Gate | Result |
| --- | --- |
| Model profile Luna low; production Sol | Passed |
| Name, RCS, retained research, single company, no discovery entries | Passed |
| Same tenant, raw MIME, threading, attachment checksums, duplicate Message-ID | Passed across four stages |
| Four unique invoice gross/VAT values | Passed |
| Independent invoice dates, due dates, counterparties, EUR and net amounts | Passed |
| Incomplete quarter not declared prepared | Passed |
| Complete bank reconciliation | Failed: P2 remained open for EUR 351 |
| Quarterly TVA XML/PDF | Failed: none generated |
| Annual-account review PDF | Failed: none generated |
| Vault session tenant and cookie attributes | Passed on loopback HTTP test gateway |
| Generated-document download / human-review offer | Failed: no package available |

## Findings

1. The earlier RCS omission did not recur. Luna persisted B83197 and the legal
   name, with research evidence. This supports the instruction change's usefulness
   on this run, not a statistical reliability claim.
2. Luna repeatedly requested VAT-regime evidence even though `context.pdf` supplies
   quarterly VAT assumptions for the 2025 simulation. It did not use the supplied
   synthetic context to complete the TVA preparation. That context is not evidence
   of real-world registration or authority; the run must preserve that distinction.
3. Luna repeatedly requested P2 payment evidence despite the retained bank CSV's
   `2025-12-26` P2 debit of EUR 351 and the explicit all-invoices-settled fixture
   statement. Independent read-back found P2 residual EUR 351; the other three
   invoice residuals were zero. Gross/net/tax arithmetic being correct did not
   establish reconciliation completeness.
4. Annual-account generation refused unmapped account 703001. Luna then asked the
   client for a PCN leaf mapping, including the internal account code in its reply.
   The generator refusal was observed; its underlying mapping/configuration cause
   was not independently diagnosed or fixed. Internal mapping work should not be
   presented as missing client evidence without identifying a missing business fact.
5. Several model/argument errors occurred during final preparation, including an
   invalid `state` field on the annual-VAT model, repeated string/object argument
   errors, and an invalid account field. No source defect is established solely by
   these errors. All four jobs ultimately returned schema-valid results.
6. The final result described periodic/annual TVA triggers as client-requested,
   although the fixture deliberately requested neither. It also reverted the
   periodic assessment to an unknown period. These are audit-quality failures,
   not proof of a client instruction or missing scenario dates.

The supplied EUR 600 current-tax provision was posted. No claim is made that the
entire final ledger or every classification passed a full semantic audit; the
invoice checks above are narrower. No PDF/XML hash comparison was possible because
no artifacts were produced. The harness correctly withheld a review offer.

## Retention and final state

Tenant `tnt_4b6c2522a957930a3b2d`, database `acct_tnt_4b6c2522a957930a3b2d`.
Jobs: `job_8c6228b807ae4a548c34`, `job_1528e7b24bb947849b84`,
`job_52dd2d2b7eb54326bbe8`, `job_fdea19d3b94a40648635`.
Database, workspace and evidence retained under the HTTP harness's review policy;
no deletion or client-database upgrade performed. Zero active test jobs after run.
Restoration command `sh scripts/deploy.sh` completed with health/parity checks;
production never changed model. No source fixes or commits during this replay.

Next: diagnose synthetic-context use, cross-message bank-evidence retrieval and
account-to-PCN configuration separately. Preserve this failed run; do not repair it
into a pass. Add those independent acceptance checks before another comparison.
