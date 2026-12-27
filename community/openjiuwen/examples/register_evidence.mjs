// Independent example producer. No RunProof, SDK, services or network required.
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const token = label => typeof label === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(label);
const json = value => Buffer.from(JSON.stringify(value) + "\n", "utf8");

// Run this on the trusted producer's originals, before forwarding any copies.
// Each reference is [slot, custodian, beforeBuffers, reviewBuffers].
export function registerEvidence(references) {
  const slots = new Set(), unique = new Set();
  let total = 0;
  function group(files) {
    if (!Array.isArray(files) || files.length > 16) throw new TypeError("Expected a list of originals");
    const pins = Array.from(files, bytes => {
      if (!Buffer.isBuffer(bytes) || bytes.length > 16 * 1024 * 1024) {
        throw new TypeError("Provide original Buffers of at most 16 MiB each");
      }
      const pin = hash(bytes);
      unique.add(pin);
      if (++total > 64 || unique.size > 16) throw new RangeError("Register exceeds host limits");
      return pin;
    });
    if (pins.length !== new Set(pins).size) throw new TypeError("Repeated reference in one list");
    return pins;
  }
  if (!Array.isArray(references) || !references.length || references.length > 16) {
    throw new RangeError("Expected 1 to 16 register rows");
  }
  const rows = Array.from(references, row => {
    if (!Array.isArray(row) || row.length !== 4) throw new TypeError("Expected four columns");
    const [slot, custodian, before, review] = row;
    if (!token(slot) || !token(custodian) || slots.has(slot)) throw new TypeError("Check slot and custodian");
    slots.add(slot);
    const first = group(before), second = group(review);
    if (!first.length && !second.length) throw new TypeError("An empty row is not evidence");
    return [slot, custodian, first, second];
  });
  const bytes = json({ references: rows });
  return { bytes, sha256: hash(bytes) };
}

export async function example(folder) {
  const request = json({ change: "A21", setting: "banner", expected: 7 });
  const saved = json({ change: "A21", setting: "banner", revision: 8, value: "green" });
  const wrong = json({ change: "A22", setting: "banner", revision: 8, value: "green" });
  const approval = json({ change: "A21", ticket: "ticket-5" });
  const receipt = json({ change: "A21", revision: 8, applied: true });
  const same = (name, owner, data) => [name, owner, [data], [data]];
  const register = registerEvidence([
    same("change", "app", request),
    same("snapshot", "config", saved),
    ["approval", "config", [approval], []],
    same("review", "config", saved),
    same("receipt", "operator", receipt),
    same("other", "operator", wrong),
  ]);
  await mkdir(folder);
  const put = (file, bytes) => writeFile(join(folder, file), bytes, { flag: "wx" });
  for (const sub of ["inbox", "config", "operator"]) await mkdir(join(folder, sub));
  await put("inbox/request.json", request);
  await put("inbox/copy.dat", request);
  await put("inbox/state.json", wrong);
  await put("config/state.json", saved);
  await put("config/approval.bin", approval);
  await put("operator/receipt.bin", receipt);
  await put("register.json", register.bytes);
  return { register_sha256: register.sha256, slots: ["change", "snapshot", "approval", "review", "receipt"],
    folder: resolve(folder), synthetic: true, writes_authorized: false };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [folder, ...extra] = process.argv.slice(2);
  if (!folder || extra.length) {
    console.error("Usage: node register_evidence.mjs NEW_DIRECTORY");
    process.exitCode = 3;
  } else {
    try {
      console.log(JSON.stringify(await example(folder)));
    } catch {
      console.error("Keep prior evidence. Choose a new directory under an existing parent.");
      process.exitCode = 3;
    }
  }
}
