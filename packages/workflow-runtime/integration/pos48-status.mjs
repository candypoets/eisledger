// Read-only progress view; never loads tenant credentials or calls Odoo.
import fs from "node:fs";
import { join, resolve } from "node:path";
const root = resolve(process.argv[2] ?? ".");
const read = (path) => JSON.parse(fs.readFileSync(path, "utf8"));
const phases = {};
for (const phase of ["interrupted", "recovered", "replayed"]) {
  const directory = join(root, phase);
  if (!fs.existsSync(directory)) continue;
  const names = fs.readdirSync(directory);
  const checkpoints = names
    .filter((n) => /^checkpoint-\d+\.json$/.test(n))
    .sort((a, b) => Number(a.slice(11, -5)) - Number(b.slice(11, -5)));
  const requests = names
    .filter((n) => /^\d+-request\.json$/.test(n))
    .sort((a, b) => Number(a.split("-")[0]) - Number(b.split("-")[0]));
  const report = names.includes("report.json")
    ? read(join(directory, "report.json"))
    : checkpoints.length
      ? read(join(directory, checkpoints.at(-1)))
      : {};
  const latest = requests.length
    ? read(join(directory, requests.at(-1)))
    : null;
  const sales = (report.results ?? []).filter((r) => r.phase === "sale");
  phases[phase] = {
    finished: names.includes("report.json"),
    saleResults: sales.length,
    saleStatuses: Object.fromEntries(
      Object.entries(Object.groupBy(sales, (r) => r.status)).map(
        ([status, rows]) => [status, rows.length],
      ),
    ),
    latestQuestion: latest?.node,
    dispatchedCalls: latest?.budget.calls,
    cumulativeReservation: latest?.budget.reserved,
    failure: report.failure ?? null,
  };
}
console.log(
  JSON.stringify(
    {
      phases,
      crash: fs.existsSync(join(root, "crash.json"))
        ? read(join(root, "crash.json"))
        : null,
    },
    null,
    2,
  ),
);
