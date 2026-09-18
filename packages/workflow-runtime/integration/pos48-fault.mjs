// Test-only preload: interrupt AFTER a confirmed native sale posting, before
// transport resolves its promise to the workflow. Never install in production.
import fs from "node:fs";
import { syncBuiltinESMExports } from "node:module";
const target = Number(process.env.POS48_CRASH_AFTER);
if (Number.isSafeInteger(target) && target > 0) {
  const original = fs.writeSync;
  let intent = null,
    posted = 0;
  const saleIds = new Set();
  fs.writeSync = function (fd, data, ...args) {
    const result = original.call(fs, fd, data, ...args);
    if (typeof data === "string") {
      let event;
      try {
        event = JSON.parse(data);
      } catch {
        return result;
      }
      if (event.event === "rpc_intent") intent = event.request;
      if (
        event.event === "rpc_result" &&
        event.model === "account.move" &&
        event.method === "create" &&
        ["out_receipt", "out_invoice"].includes(intent?.args?.[0]?.move_type)
      )
        saleIds.add(event.result);
      if (
        event.event === "rpc_result" &&
        event.model === "account.move" &&
        event.method === "action_post" &&
        intent?.args?.[0]?.some((id) => saleIds.has(id))
      ) {
        posted++;
        if (posted === target) {
          fs.fsyncSync(fd);
          fs.writeFileSync(
            process.env.POS48_CRASH_MARKER,
            JSON.stringify(
              {
                fault:
                  "SIGKILL after native sale posting, before caller completion",
                posted,
                moveIds: intent.args[0],
                at: new Date().toISOString(),
              },
              null,
              2,
            ),
            { flag: "wx", mode: 0o600, flush: true },
          );
          process.kill(process.pid, "SIGKILL");
        }
      }
    }
    return result;
  };
  syncBuiltinESMExports();
}
