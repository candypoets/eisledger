if (!process.env.WORKFLOW_TEST_DIRECTORY)
  throw Error("Test directory required");
export const registryOptions = {
  path: process.env.WORKFLOW_TEST_DIRECTORY + "/registry.sqlite",
  tenantId: "tenant-opaque",
  ledgerId: "ledger-incarnation",
  companyId: 1,
};
