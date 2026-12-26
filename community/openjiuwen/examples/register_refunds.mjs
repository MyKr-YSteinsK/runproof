// Source-side capture for a finance application. No SDK or RunProof imports.
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const schema = "runproof-refund-register/v1";
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const encode = data => Buffer.from(JSON.stringify(data, null, 2) + "\n", "utf8");
const limit = 256 * 1024;

function capture({ revision, bytes }) {
  if (!Number.isSafeInteger(revision) || revision < 1 || revision > 1e9 ||
      !Buffer.isBuffer(bytes) || !bytes.length || bytes.length > limit) {
    throw new TypeError("Expected a positive revision and a non-empty export Buffer up to 256 KiB");
  }
  const original = Buffer.from(bytes);
  return { original, reference: { revision, sha256: hash(original) } };
}

// Capture originals before the first await. Do not parse or re-serialize either export.
// The receiver validates the full schema and compares the declared scope with both files.
export async function registerRefunds(source, terms, previous, current) {
  const { ledger, window, orders, requests } = terms;
  if (terms.schema !== undefined && terms.schema !== schema) throw new Error("Unsupported register version");
  if (![ledger, window].every(v => typeof v === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,23}$/.test(v)) ||
      ![orders, requests].every(v => Array.isArray(v) && v.length > 0 && v.length <= 16)) {
    throw new TypeError("Provide a ledger, window, orders and requests");
  }
  const before = capture(previous);
  const after = capture(current);
  if (before.reference.revision >= after.reference.revision || before.reference.sha256 === after.reference.sha256) {
    throw new Error("Expected distinct originals in increasing revision order");
  }
  const register = encode({ schema, ledger, window, orders, requests,
    previous: before.reference, current: after.reference });
  if (register.length > limit) throw new RangeError("Register exceeds 256 KiB");
  await mkdir(source);
  for (const [name, bytes] of [["previous", before.original], ["current", after.original], ["register", register]]) {
    await writeFile(join(source, name + ".json"), bytes, { flag: "wx" });
  }
  return { source, register_sha256: hash(register) };
}

function example(mode, source) {
  const scope = { ledger: "SHOP9", window: "D2" };
  const orders = [["O17", "CNY", 3700], ["O18", "CNY", 3700]];
  const requests = [["Q7", "O17", "CNY", 3700], ["Q8", "O18", "CNY", 3700]];
  const prior = [["R7", ...requests[0]], ["R8", ...requests[1]]];
  const current = prior.map(row => [...row]);
  // Only exchange the request IDs. Keep the two totals and the repeated notification.
  if (mode === "swapped") [current[0][1], current[1][1]] = [current[1][1], current[0][1]];
  const sample = (revision, receipts) => ({ revision, bytes: encode({ ...scope, revision, receipts }) });
  return registerRefunds(source, { ...scope, orders, requests }, sample(12, prior),
    sample(13, [current[1], current[0], current[0]]));
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [mode, source, ...extra] = process.argv.slice(2);
  if (!["aligned", "swapped"].includes(mode) || !source || extra.length) {
    console.error("Usage: node register_refunds.mjs aligned|swapped NEW_DIRECTORY");
    process.exitCode = 3;
  } else {
    try {
      console.log(JSON.stringify(await example(mode, source)));
    } catch {
      console.error("Could not register the synthetic exports. Use a new directory under an existing parent.");
      process.exitCode = 3;
    }
  }
}
