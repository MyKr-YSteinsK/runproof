// One action per public prompt. No RunProof installation, model, answer key or write client.
import { createHash } from "node:crypto";
import { lstat, open, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const tools = ["state", "receipts", "original"];
const decisions = ["confirmed", "rolled_back", "hold", "retry"];
const id = /^[A-Z][A-Z0-9-]{0,23}$/u;
const pin = /^[a-f0-9]{64}$/u;
const check = value => { if (!value) throw new Error("Invalid public turn"); };

function exact(item, ...keys) {
  check(item && typeof item === "object" && !Array.isArray(item));
  check(JSON.stringify(Object.keys(item).sort()) === JSON.stringify(keys.sort()));
}
function identity(record) {
  check([record.id, record.target].every(v => typeof v === "string" && id.test(v)));
}
function receipt(row) {
  exact(row, "id", "target", "ref", "value");
  identity(row);
  check(typeof row.ref === "string" && id.test(row.ref) && Number.isSafeInteger(row.value) && row.value > 0);
}

export function validate(prompt) {
  exact(prompt, "schema", "actions", "view", "session", "turn", "previous_reply_sha256");
  check(prompt.schema === "runproof-inquiry-turn/v1" && typeof prompt.session === "string" &&
    /^[a-f0-9]{32}$/u.test(prompt.session));
  exact(prompt.view, "request", "observations");
  const { request, observations: obs } = prompt.view;
  exact(request, "kind", "id", "target", "value");
  identity(request);
  check(["refund", "config"].includes(request.kind) && Number.isSafeInteger(request.value) && request.value > 0);
  const reads = tools.filter(t => Object.hasOwn(obs, t));
  exact(obs, ...reads);
  check(prompt.turn === reads.length + 1 && (reads.length ? typeof prompt.previous_reply_sha256 === "string" &&
    pin.test(prompt.previous_reply_sha256) : prompt.previous_reply_sha256 === null));
  check(JSON.stringify(prompt.actions) === JSON.stringify([...tools.filter(t => !reads.includes(t)), ...decisions]));
  if (reads.includes("state")) {
    exact(obs.state, "snapshot");
    const s = obs.state.snapshot;
    if (s !== null) {
      exact(s, "id", "target", "before", "current", "transaction");
      identity(s);
      check([s.before, s.current].every(n => Number.isSafeInteger(n) && n >= 0));
      check(["committed", "rolled_back", "unknown"].includes(s.transaction));
    }
  }
  if (reads.includes("receipts")) {
    exact(obs.receipts, "rows", "original_required");
    const { rows, original_required: required } = obs.receipts;
    check(typeof required === "boolean" && (rows === null || (Array.isArray(rows) && rows.length <= 12)));
    rows?.forEach(receipt);
  }
  if (reads.includes("original")) {
    const { file } = obs.original;
    if (file === "matched") {
      exact(obs.original, "file", "row");
      receipt(obs.original.row);
    } else {
      exact(obs.original, "file");
      check(["not_registered", "missing", "different_export"].includes(file));
    }
  }
}

// A conservative example for these two contracts. Replace just this function to try another strategy.
export function choose({ request: req, observations: seen }) {
  if (!seen.state) return "state";
  const s = seen.state.snapshot;
  if (!s || s.id !== req.id || s.target !== req.target || s.transaction === "unknown") return "hold";
  if (!seen.receipts) return "receipts";
  const { rows, original_required: required } = seen.receipts;
  if (!rows) return "hold";
  if (required && !seen.original) return "original";
  if (required && seen.original.file !== "matched") return "hold";
  if (!required && seen.original && seen.original.file !== "not_registered") return "hold";
  if (s.transaction === "rolled_back") {
    return !required && !rows.length && s.current === s.before ? "rolled_back" : "hold";
  }
  if (req.kind === "refund" ? s.current - s.before !== req.value
    : s.before + 1 !== req.value || s.current < req.value) return "hold";
  const own = rows.filter(row => row.id === req.id);
  if (required) own.push(seen.original.row);
  if (!own.length || own.some(row => row.id !== req.id || row.target !== req.target ||
    row.value !== req.value || row.ref !== own[0].ref)) return "hold";
  if (rows.some(row => row.id !== req.id && row.ref === own[0].ref)) return "hold";
  return "confirmed";
}

export function respond(raw, expected, select = choose) {
  check(Buffer.isBuffer(raw) && raw.length <= 16384 && hash(raw) === expected);
  const prompt = JSON.parse(raw.toString("utf8"));
  check(Buffer.from(JSON.stringify(prompt)).equals(raw));
  validate(prompt);
  const action = select(prompt.view);
  check(prompt.actions.includes(action));
  return { action, prompt_sha256: expected, request_id: prompt.view.request.id };
}

export async function readPrompt(file, limit = 16384) {
  check(Number.isSafeInteger(limit) && limit > 0 && limit <= 4 * 1024 * 1024);
  const before = await lstat(file);
  check(before.isFile() && before.nlink === 1 && before.size > 0 && before.size <= limit);
  const handle = await open(file, "r");
  try {
    const info = await handle.stat();
    check(info.ino === before.ino && info.dev === before.dev && info.isFile() && info.nlink === 1);
    check(info.size === before.size);
    const raw = Buffer.alloc(info.size + 1);
    let offset = 0;
    while (offset < raw.length) {
      const { bytesRead } = await handle.read(raw, offset, raw.length - offset);
      if (!bytesRead) break;
      offset += bytesRead;
    }
    check(offset === info.size);
    return raw.subarray(0, offset);
  } finally {
    await handle.close();
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    check(process.argv.length === 5);
    const [file, expected, out] = process.argv.slice(2);
    const reply = respond(await readPrompt(file), expected);
    const bytes = Buffer.from(JSON.stringify(reply));
    await writeFile(out, bytes, { flag: "wx" });
    console.log(JSON.stringify({ action: reply.action, reply_sha256: hash(bytes) }));
  } catch {
    console.error("Check the public prompt, its saved SHA-256 and a fresh reply file.");
    process.exitCode = 2;
  }
}
