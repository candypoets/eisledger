import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";

test("POS fault kills only after the selected confirmed native sale post", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "pos48-fault-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const marker = join(directory, "crash.json"),
    audit = join(directory, "audit.jsonl");
  const script = `
  import {openSync,writeSync,writeFileSync} from 'node:fs';
  const fd=openSync(process.argv[1],'wx',0o600);
  const emit=e=>writeSync(fd,JSON.stringify(e)+'\\n');
  for(const id of [1,2,3]){
   emit({event:'rpc_intent',request:{model:'account.move',method:'create',args:[{move_type:'out_receipt'}]}});
   emit({event:'rpc_result',model:'account.move',method:'create',result:id});
   emit({event:'rpc_intent',request:{model:'account.move',method:'action_post',args:[[id]]}});
   emit({event:'rpc_result',model:'account.move',method:'action_post',result:true});
  }
  writeFileSync(process.argv[1]+'.completed','unexpected');
 `;
  const child = spawnSync(
    process.execPath,
    [
      "--import",
      new URL("../integration/pos48-fault.mjs", import.meta.url).pathname,
      "--input-type=module",
      "-e",
      script,
      audit,
    ],
    {
      env: {
        ...process.env,
        POS48_CRASH_AFTER: "2",
        POS48_CRASH_MARKER: marker,
      },
      encoding: "utf8",
    },
  );
  assert.equal(child.signal, "SIGKILL", child.stderr);
  assert.equal(JSON.parse(readFileSync(marker)).posted, 2);
  assert.deepEqual(JSON.parse(readFileSync(marker)).moveIds, [2]);
  assert.equal(readFileSync(audit, "utf8").trim().split("\n").length, 8);
  assert.equal(existsSync(audit + ".completed"), false);
});
