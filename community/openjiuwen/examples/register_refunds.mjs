// A synthetic finance export. Only Node built-ins, no RunProof imports or SDK.
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";

const [mode, source, ...extra] = process.argv.slice(2);
if (!["aligned", "swapped"].includes(mode) || !source || extra.length) {
  console.error("Usage: node register_refunds.mjs aligned|swapped NEW_DIRECTORY");
  process.exit(3);
}

const scope = { ledger: "SHOP9", window: "D2" };
const orders = [["O17", "CNY", 3700], ["O18", "CNY", 3700]];
const requests = [["Q7", "O17", "CNY", 3700], ["Q8", "O18", "CNY", 3700]];
const prior = [["R7", ...requests[0]], ["R8", ...requests[1]]];
const current = prior.map(row => [...row]);
// Keep both receipt IDs, orders, amounts and the number of notifications identical.
if (mode === "swapped") [current[0][1], current[1][1]] = [current[1][1], current[0][1]];

await mkdir(source);
async function save(name, data) {
  const bytes = Buffer.from(JSON.stringify(data, null, 2) + "\n", "utf8");
  await writeFile(join(source, name + ".json"), bytes, { flag: "wx" });
  return createHash("sha256").update(bytes).digest("hex");
}

async function snapshot(name, revision, receipts) {
  return { revision, sha256: await save(name, { ...scope, revision, receipts }) };
}

const previous = await snapshot("previous", 12, prior);
const latest = await snapshot("current", 13, [current[1], current[0], current[0]]);
const pin = await save("register", {
  schema: "runproof-refund-register/v1", ...scope, orders, requests, previous, current: latest,
});
console.log(JSON.stringify({ source, register_sha256: pin }));
