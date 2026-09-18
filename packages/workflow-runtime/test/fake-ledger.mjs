import { DatabaseSync } from "node:sqlite";
import { hash } from "../registry.mjs";

// Durable native-system simulator. No accounting calculations or real Odoo.
export class FakeLedger {
  constructor(path, { crash = null, lostResponse = null } = {}) {
    this.db = new DatabaseSync(path);
    this.crash = crash;
    this.lostResponse = lostResponse;
    this.db.exec(`PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
   CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
   CREATE TABLE IF NOT EXISTS native(id INTEGER PRIMARY KEY AUTOINCREMENT,operation TEXT UNIQUE,plan_hash TEXT,value TEXT,records TEXT,active INTEGER DEFAULT 1);
   CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY,operation TEXT);`);
  }
  configure(value) {
    this.db
      .prepare("INSERT OR REPLACE INTO settings VALUES (?,?)")
      .run("transfer", JSON.stringify(value));
  }
  async configuration() {
    return {
      transferAccount: JSON.parse(
        this.db
          .prepare("SELECT value FROM settings WHERE key=?")
          .get("transfer")?.value ?? "null",
      ),
    };
  }
  async recover(op) {
    const row = this.db
      .prepare("SELECT * FROM native WHERE operation=?")
      .get(op.id);
    if (!row)
      return {
        status: "absent",
        safeToDispatch: true,
        evidence:
          "Durable unique operation marker absent in isolated test ledger",
      };
    if (!row.active) return { status: "absent", safeToDispatch: true };
    if (row.plan_hash !== hash(op.plan)) return { status: "unknown" };
    return {
      status: "applied",
      value: JSON.parse(row.value),
      records: JSON.parse(row.records),
    };
  }
  async post(op) {
    // Real adapters must repeat fresh precondition reads immediately before writes.
    this.db.exec("BEGIN IMMEDIATE");
    let result;
    try {
      this.db.prepare("INSERT INTO calls(operation) VALUES (?)").run(op.id);
      const inserted = this.db
        .prepare("INSERT INTO native(operation,plan_hash) VALUES (?,?)")
        .run(op.id, hash(op.plan));
      const recordId = Number(inserted.lastInsertRowid);
      result = {
        value: { nativeId: recordId },
        records: [
          {
            ...op.identity,
            model:
              op.plan.kind === "reconcile"
                ? "account.partial.reconcile"
                : "account.move",
            id: recordId,
          },
        ],
      };
      this.db
        .prepare("UPDATE native SET value=?,records=? WHERE id=?")
        .run(
          JSON.stringify(result.value),
          JSON.stringify(result.records),
          recordId,
        );
      this.db.exec("COMMIT");
    } catch (error) {
      this.db.exec("ROLLBACK");
      throw error;
    }
    if (this.crash === op.key) process.exit(73); // Native commit, no registry response.
    if (this.lostResponse === op.key) {
      this.lostResponse = null;
      throw Error("Response lost after native commit");
    }
    return result;
  }
  async reconcile(op) {
    return this.post(op);
  }
  async verify(op) {
    const row = this.db
      .prepare("SELECT * FROM native WHERE operation=?")
      .get(op.id);
    return {
      ok:
        !!row?.active &&
        row.plan_hash === hash(op.plan) &&
        JSON.stringify(op.value) === row.value,
      checked: "Exact operation marker, plan and native identity",
    };
  }
  count() {
    return this.db.prepare("SELECT COUNT(*) AS n FROM calls").get().n;
  }
  close() {
    this.db.close();
  }
}
