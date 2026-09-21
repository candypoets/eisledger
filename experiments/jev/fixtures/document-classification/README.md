# Fast document classification checks

No Odoo, tenant provisioning, event loop, email delivery or correspondence model
is needed to evaluate this handler's classification logic.

Offline boundary tests (milliseconds):

```sh
node --experimental-sqlite --test packages/tenant-workflows/classification.test.mjs
```

Live Jev probe (roughly 11 seconds for the current 13 cases, network dependent):

```sh
node --experimental-sqlite experiments/jev/workflows/classification_probe.mjs
```

The command creates a fresh temporary output directory and prints its path. An
optional first argument selects a fresh output directory. It calls the actual
production `classifyDocument`; only original-file verification is stubbed because
these fixtures start after extraction. It makes real Jev calls using the existing
private lab credential configuration. Requests, answers, timings, reservations
and individual outcomes are retained. A failed expectation exits nonzero.

`cases.json` contains frozen extracted text and supplied company/related-document
context from the September 21 native scenario runs. Ten cases are consulting
S-01 and B-01, payroll company/employer/contract/tax-card documents, retail
acquirer advice/POS receipt/operating records and the retail bank statement.
Origins and source/text hashes retain their provenance. Absolute origin paths
are descriptive; the probe does not need those paths or the original test tenant.

Three additional cases are deliberately constructed: a different tenant identity
for the invoice; an invoice concatenated with a bank statement; and a 400-row
statement. The first two must stay in review. The generated statement must be
classified across all its chunks. These are small development checks, not an
independent held-out benchmark or a statistical accuracy estimate.

## Handler changes

- Explicit `company_information` and `operating_records` document kinds avoid
  forcing company profiles and shop guidance into transaction kinds. These are
  classification values, not claims of implemented onboarding/opening-entry work.
- Role/scope questions distinguish issuer/customer, employer, merchant, account
  holder and contextual evidence. Absent false/null company fields are omitted.
- Routing accepts selected probability >= .70 and confidence >= .65 (formerly
  .90/.80). Date selection retains .90/.80. NONE, unrelated, incomplete, mixed,
  unsupported and low-certainty decisions still stay in review.
- Date candidates can inflate a small statement into a huge packet because each
  candidate is repeated across questions. Oversized optional dating choices are
  omitted rather than blocking document classification. Period stays unresolved;
  this change does not implement period recovery.
- Text over 16,000 bytes is classified in consecutive, UTF-8-safe chunks of at
  most 8,000 bytes with shared header context. Every chunk is examined; kinds,
  roles and scope must agree, and every chunk must pass. Explicit boundary issues
  or conflicting classifications prevent admission. Artificial chunk boundaries
  are not themselves evidence of a missing page.
- The cap is 32 chunks / 256,000 text bytes. Larger sources receive an explicit
  `classification_text_budget_exceeded` finding. Large company/related context
  can separately hit `classification_context_budget_exceeded` (32 KB packet).
  Live job-wide Jev budgets still apply; many-chunk documents may exhaust the
  existing job budget. This is bounded support, not unlimited document ingestion.

These checks evaluate classification and admission, not extraction quality,
authenticity, economic correctness, Odoo recovery or complete downstream routing.
Existing event-handler tests cover publication and immutable envelopes separately.

## September 21 validation

Final live runs: `/tmp/classification-improved-v5/summary.json` (13/13,
11.21 seconds) and `/tmp/classification-improved-v6/summary.json` (13/13,
12.92 seconds). Each used 30 live Jev calls with a shared reservation of
approximately $0.0242; this is a reservation estimate, not reported billing.
These include ten frozen positive cases, two review cases and one generated
long statement. Earlier iterations scored 9/10, 10/13 and 12/13; the final
question changes addressed the observed problems rather than hiding those runs.

Five offline classifier tests passed; the broader JS runtime/workflow suite plus
historical document-intake tests passed 141/141 in 19.31 seconds
(`/tmp/classification-final-regression.log`). Counts overlap. The live probe's
original-file verification stub means archive integrity is not validated by the
13-case probe; the broader event tests retain actual temporary-workspace checks.
