import { Registry, runWorkflow } from "../index.mjs";
import { workflow } from "../examples/cash-deposit.mjs";
import { FakeLedger } from "./fake-ledger.mjs";
const [directory, crash] = process.argv.slice(2);
const registry = new Registry({
  path: directory + "/registry.sqlite",
  tenantId: "tenant-opaque",
  ledgerId: "ledger-incarnation",
  companyId: 1,
});
const ledger = new FakeLedger(directory + "/ledger.sqlite", {
  crash: crash || null,
});
await runWorkflow(registry, workflow, {
  caseId: "deposit",
  actor: "child-test",
  from: "eligibility",
  expectedRevision: registry.case("deposit").revision,
  services: { ledger },
});
ledger.close();
registry.close();
