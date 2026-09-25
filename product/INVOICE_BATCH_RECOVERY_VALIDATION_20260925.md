# Invoice batch recovery — 2026-09-25

## Scope and environment

Real email bodies and ZIP attachments were replayed through the HTTP test intake,
with live Odoo and live model calls. No production mailbox delivery was involved.
Tenant: `tnt_c87b823165ddb75a2b3a`; database UUID:
`e8c7c1f4-b8b5-11f1-b2a4-96153bca6cc2`.

The empty test ledger was initialized with verified company identity fields from
the prior isolated replay. No database was cloned, and no financial records or
model decisions were copied. The write and readback are recorded in
`internal/validation/invoice-batch-company-fixture.json` in the tenant workspace.
An earlier test tenant (`tnt_9b8bb65c5ac152d087eb`) was stopped before invoice
posting because company identity remained a provisioning placeholder. A general
identity guard now prevents intake from inferring a buyer/seller in that state.

## Fixes exercised

- Invoice fallback exposes only the requested scalar fields and source lines.
  Accepted facts remain immutable; invalid extraction receives one correction.
- Uncertain document kind/category/completeness can use source-cited Luna
  assessment. Citations select passage IDs, preserving original whitespace.
- Tax configuration-gap assessments receive one independent review with all
  native candidates, including archived taxes and their repartition meanings.
- A Jev tax-screening provider rejection can use that same full-catalog fallback;
  partial screening cannot constrain the fallback candidate set.
- Follow-up budgets count retained extracted sources, including when the new
  message has no attachments. Existing job caps still apply.
- Mail quote-correction attempts keep separate immutable process logs.

These changes contain no supplier-name or invoice-reference special cases.

## Native results

The live readback after bank recovery showed:

| Check | Result |
| --- | --- |
| Original ZIP PDFs retained | 24, all hashes match the prior replay |
| Document kind | 24 invoice; 13 buyer, 11 seller |
| Latest completeness assessment | 23 accepted; insurance notice requires review |
| Invoice extraction | 23 complete; insurance amount-only extraction unsupported |
| Posted supplier bills | 12 Office City bills |
| Posted sales invoices | 1 (reference 11) |
| Paid invoices | 9 |
| Native statement lines | 293, with 293 unique import keys |

Both previously missing bills `INV-230279` and `INV-230654` are posted and paid.
An independent tax reassessment also recovered an erroneous configuration-gap
answer for `INV-231383`, selecting native archived tax 52 (`16% S`).

The insurance notice is recognized as a billed obligation. The latest assessment
also flags its explicit page 1-of-3 marking as incomplete. An earlier accepted
classification reached extraction and exposed unsupported amount-only premium,
fees and tax inputs without ordinary quantity/unit-price fields. It remains
unposted: recognition of the document kind is not proof of complete support.

Ten sales invoices remain unposted because of unresolved tax/account evidence
or workflow failures. Two posted bills retain a cross-currency native-plan gap;
one has no matching payment; sales invoice 11 remains unmatched. Reconciliation
counts are native Odoo states, not model claims. This is not a completed annual
accounting or VAT review.

Main's earlier ledger had 13 posted supplier bills, no bank lines and no paid
invoices. This replay has 12 supplier bills plus one sales invoice; equal total
record counts do not establish parity with main's supplier-bill coverage.

## Execution history

- Intro: `job_e80749f766f44304bdd2`
- Documents: `job_1a55b5e407ff4582b54b`
- Bank clarification: `job_7df78c4cf1664c6aaa9c`
- Recovery: `job_dd691950b790435f8f0a`

The recovery first encountered exact-quote transcription failures, a follow-up
budget incorrectly sized for zero new attachments, and a full filesystem.
Docker stdout/stderr log cleanup restored about 30 GiB available to the worker.
A UID 10001 registry replay then succeeded, confirming the disk blocker cleared.
The accounting pass recovered nine paid invoices, but correspondence initially
failed because its quote-correction process reused `process.json`. Tax screening
also exposed provider `max_tokens_exceeded` errors. Both execution paths were
fixed, and the same failed job was resumed through the audited retry API after
targeted event replay. No posted invoice was deleted or recreated for the retry.

The retry completed successfully, including correspondence. Native readback still
shows 13 posted records, nine paid invoices and 293 unique bank import keys.
Mail interpretation produced a validated bank hint with no process-log collision.

The tax fallback then exposed a separate sandbox constraint: inputs above the
inline threshold requested shell file access, which failed because unprivileged
namespaces are unavailable. Large tax inputs now include the complete source and
native metadata inline. That fix has a regression test and a separate read-only
live verification; the live check consumed 65,984 input tokens in one successful invocation, with
zero execution failures. It cited the invoice and requested clarification of the
nature and place of supply instead of asking for inaccessible internal files.
The completed accounting run
still retains the affected tax failures; this report does not claim those sales
invoices were posted.

Durable evidence in the tenant workspace:

- `internal/validation/invoice-batch-native-readback.json`
- `internal/validation/invoice-batch-source-results.json`
- `internal/validation/invoice-batch-unit-tests.log`
- `internal/validation/tax-inline-live/`


## Verification

106 focused tests passed, covering extraction, intake, tax/account interpretation,
workflow execution, retained-source budgets, mail interpretation, and real child
process retry-log isolation. Unit tests use temporary state and no live Odoo.
Paired deployment used `scripts/deploy.sh`; running application/vault image parity
was verified. Production Jeff mailbox orchestration was kept stopped.

## Source manifest

| File | Role | SHA-256 |
| --- | --- | --- |
| 01_zip_001_Request-Invoice-21-The-Tinkering-Society_-LLC.pdf | seller | `fe39868faddfdbffeb898adfc732fdaa78e0fc72b7e2710ea5c29b208551333d` |
| 01_zip_002_Request-Invoice-20-The-Tinkering-Society_-LLC.pdf | seller | `1f4c78199081804111307fe87c34bef2805de8af6c770b284701bfe805dd38f3` |
| 01_zip_003_Request-Invoice-19-The-Tinkering-Society_-LLC.pdf | seller | `a2ea7e86a80218dbf8f9dc4d1de9968d13773898167710e0cad712b8eaf1d87c` |
| 01_zip_004_Request-Invoice-18-The-Tinkering-Society_-LLC.pdf | seller | `715ce3c52edb16855a7ba668b1cafbae79e64dec54fa0a3802afdea747a1c4d2` |
| 01_zip_005_Request-Invoice-17-The-Tinkering-Society_-LLC.pdf | seller | `124852ead1d36267c381b9ed2e1d3de3a62a590efa6fd42061a5ede59ab6a03a` |
| 01_zip_006_Request-Invoice-16-The-Tinkering-Society_-LLC.pdf | seller | `7675309d6d90a59bb047db43d7789bfa883967b519b0cebca77a5f775042787e` |
| 01_zip_007_Request-Invoice-15-The-Tinkering-Society_-LLC.pdf | seller | `67ac897769a2c9151417f0b1873a71b8442cd9e418e0e317b00eedf923c7d5fc` |
| 01_zip_008_Request-Invoice-14-The-Tinkering-Society_-LLC.pdf | seller | `46a754b7f25c47fd9151aea2f2cf6009998db2ccf6ca3766df5cd6c2e2db03f9` |
| 01_zip_009_Request-Invoice-13-The-Tinkering-Society_-LLC.pdf | seller | `b05db3d7c117d8c872a59c082625f3e7e6029cf319244e612eccfbd832e54a76` |
| 01_zip_010_Request-Invoice-12-The-Tinkering-Society_-LLC.pdf | seller | `8ba65cb4a0d7f5e62c6a5f34e3e13977b9e8d99db20d648396a6f5fb20fe6c01` |
| 01_zip_011_Request-Invoice-11-The-Tinkering-Society_-LLC.pdf | seller | `29ff8c4e6fd7bcf0e1891c7b3362446be20be32b5f4c176fda06424a2fc99e14` |
| 02_zip_013_facture-2023-2024.pdf | buyer | `f933743a5bc5d2f61643437e76bc69e20f901dbe7fd24daedc63c189f86318d2` |
| 02_zip_014_INV-230532.pdf | buyer | `bc4c5b232f3eb82fe97438ed3f81f3ced684bb5edb6023520ab21206be7e24cd` |
| 02_zip_015_INV-231228.pdf | buyer | `d78788cbd7ff4062539a792a78b153d4c43bd49eb5285ba10097ea0a567f8f84` |
| 02_zip_016_INV-230279.pdf | buyer | `33dc63d914e95113a53c0c95e849274e60e4b3b2c9ac417183eb795625ec221f` |
| 02_zip_017_INV-230127.pdf | buyer | `982c6e8f3f23626e53069b5cb6f6d361f61c910bb8774ef09a8b9c048947b4ea` |
| 02_zip_018_INV-230654.pdf | buyer | `0dee68f00f8577745273968a2c670e8c09d27586173cee586ef9ffec6d1fc30c` |
| 02_zip_019_INV-231098.pdf | buyer | `baae54e22bed4137ce1fcfaaad477ae9092a34aea23783ae8a6914f0403086d5` |
| 02_zip_020_INV-231526.pdf | buyer | `ffe3cbd0da84e2bb41ba198f0753d50a1f06c210b19984d65e7d57b43bbb933e` |
| 02_zip_021_INV-230405.pdf | buyer | `1de8945a35e36a07db5a40f6687de806564890a3d83947de054feb7cdde60cab` |
| 02_zip_022_INV-230777.pdf | buyer | `1c3faec2c73cb3581ee597460dd4ef38cc5d809e670650c2eb7a4ec29f968fc6` |
| 02_zip_023_INV-231668.pdf | buyer | `f029f6c922d6307e8596f75af8dca34dd1a021059631dc97f7af9dbab646dae4` |
| 02_zip_024_INV-230921.pdf | buyer | `6481656881d518eb10f89b0772ff55e9e4026a67b36fdc44752872280aeb5af3` |
| 02_zip_025_INV-231383.pdf | buyer | `0514c12442ad2d6571c92f841859c154c3fd9056b29e33caa66999db9e53e5d3` |
