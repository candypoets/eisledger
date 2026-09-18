#!/usr/bin/env node
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { Registry, runWorkflow } from "./index.mjs";

// The caller supplies a trusted project module, never an inbound attachment.
// It exports registryOptions, and for replay, workflow and services.
const [modulePath, command, ...args] = process.argv.slice(2);
if (
  !modulePath ||
  !["list", "inspect", "extraction", "replay"].includes(command)
) {
  console.error(
    "Usage: node --experimental-sqlite cli.mjs TRUSTED_MODULE list [FILTER_JSON] | inspect CASE | extraction ID | replay CASE NODE REVISION ACTOR",
  );
  process.exitCode = 2;
} else {
  let registry;
  try {
    const config = await import(pathToFileURL(resolve(modulePath)).href);
    registry = new Registry(config.registryOptions);
    let result;
    if (command === "list")
      result = registry.query(args[0] ? JSON.parse(args[0]) : {});
    if (command === "inspect") result = registry.inspect(args[0]);
    if (command === "extraction") result = registry.extraction(args[0]);
    if (command === "replay") {
      if (args.length !== 4 || !/^\d+$/.test(args[2]))
        throw Error("Replay requires CASE NODE REVISION ACTOR");
      result = await runWorkflow(registry, config.workflow, {
        caseId: args[0],
        from: args[1],
        expectedRevision: Number(args[2]),
        actor: args[3],
        services: config.services,
      });
    }
    console.log(JSON.stringify(result, null, 2));
  } catch (error) {
    console.error(`${error.name}: ${error.message}`);
    process.exitCode = 1;
  } finally {
    registry?.close();
  }
}
