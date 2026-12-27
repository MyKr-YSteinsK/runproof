// Local caller for the seven-file host. Use only a trusted interpreter, command and register.
import { execFile } from "node:child_process";
import { mkdir } from "node:fs/promises";
import { isAbsolute, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { example } from "./register_evidence.mjs";

const run = promisify(execFile);
const pin = value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);

async function check(python, sender, mode, flags) {
  const script = sender ? "../reply_evidence.py" : "../review_evidence.py";
  const command = fileURLToPath(new URL(script, import.meta.url));
  const args = ["-I", "-S", "-B", "-X", "utf8", command, mode, ...flags];
  const env = {};
  for (const name of ["SystemRoot", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG"]) {
    if (process.env[name]) env[name] = process.env[name];
  }
  let code = 0, stdout;
  try {
    ({ stdout } = await run(python, args, { encoding: "utf8", timeout: 60000, windowsHide: true, env }));
  } catch (error) {
    if (![2, 3].includes(error.code) || !error.stdout) throw new Error("Local check did not finish");
    ({ code, stdout } = error);
  }
  const result = JSON.parse(stdout);
  const statuses = sender ? [["READY"], [], ["PARTIAL", "NONE_AVAILABLE"], ["INVALID"]]
    : [["CHECKED"], [], ["REVIEW_REQUIRED"], ["INVALID"]];
  if (result.writes_authorized !== false || result.provider_requests !== 0 || !statuses[code].includes(result.status) ||
      (code !== 3 && result.operation !== mode)) throw new Error("Unexpected local response");
  return result;
}

// The caller supplies its own verified identity, register, allowed slots and local file choices.
// The incoming request is never used as options or a source of paths.
export async function answerRequest(python, options) {
  const { mode, register, registerPin, owner, allowed, request, reference, files, selectionPin, out } = options;
  if (Object.keys(options).some(k => !["mode", "register", "registerPin", "owner", "allowed", "request",
    "reference", "files", "selectionPin", "out"].includes(k))) throw new TypeError("Unknown option");
  if (!isAbsolute(python) || !["check", "prepare"].includes(mode) || !pin(registerPin) ||
      typeof owner !== "string" || typeof reference !== "string" || !Array.isArray(allowed) ||
      !allowed.length || allowed.length > 16 || !allowed.every(x => typeof x === "string") ||
      !Array.isArray(files) || files.length > 32 ||
      (mode === "check" ? selectionPin !== undefined || out !== undefined : !pin(selectionPin) || !out)) {
    throw new TypeError("Check custodian, selection and file lists");
  }
  const args = ["--register", resolve(register), "--expect-register-sha256", registerPin, "--owner", owner,
    "--request", resolve(request), "--reference", reference];
  for (const slot of allowed) args.push("--allow-slot", slot);
  for (const file of files) args.push("--file", resolve(file));
  if (mode === "prepare") args.push("--expect-selection-sha256", selectionPin, "--out", resolve(out));
  const result = await check(python, true, mode, args);
  if (result.status !== "INVALID" && (result.sent !== false || result.owner !== owner || !pin(result.selection_sha256) ||
      (mode === "prepare" && (!pin(result.reply_sha256) || result.selection_sha256 !== selectionPin)))) {
    throw new Error("Unexpected custodian response");
  }
  return result;
}

// Keep the register digest and the preceding report digest separate from the attachments.
// "files" always lists earlier originals in their original order. Only "reply" adds a batch.
export async function reviewOriginals(python, options) {
  const { mode, register, registerPin, slots, files, folder, reportPin, reply = [], parcels = [], out } = options;
  if (Object.keys(options).some(k => !["mode", "register", "registerPin", "slots", "files",
    "folder", "reportPin", "reply", "parcels", "out"].includes(k))) throw new TypeError("Unknown option");
  if (!isAbsolute(python) || !["inspect", "add", "verify"].includes(mode) || !pin(registerPin) ||
      !Array.isArray(slots) || !slots.length || slots.length > 16 || !Array.isArray(files) ||
      !Array.isArray(reply) || files.length + reply.length > 32 || !Array.isArray(parcels) || parcels.length > 16 ||
      (reply.length && parcels.length) || (mode === "add") !== (reply.length + parcels.length > 0) ||
      (mode === "verify") !== (out === undefined) ||
      (mode === "inspect" ? folder !== undefined || reportPin !== undefined : !folder || !pin(reportPin))) {
    throw new TypeError("Check mode, trusted references and file lists");
  }
  const args = ["--register", resolve(register), "--expect-register-sha256", registerPin];
  for (const name of slots) {
    if (typeof name !== "string") throw new TypeError("Expected a slot name");
    args.push("--slot", name);
  }
  for (const file of files) args.push("--file", resolve(file));
  if (mode !== "inspect") args.push("--folder", resolve(folder), "--expect-report-sha256", reportPin);
  for (const file of reply) args.push("--reply", resolve(file));
  for (const pair of parcels) {
    if (!Array.isArray(pair) || pair.length !== 2 || !pin(pair[1])) throw new TypeError("Check parcel and digest");
    args.push("--parcel", resolve(pair[0]), pair[1]);
  }
  if (mode !== "verify") args.push("--out", resolve(out));
  const result = await check(python, false, mode, args);
  if (result.status !== "INVALID" && (result.register_sha256 !== registerPin || !pin(result.report_sha256) ||
        (mode === "verify" && result.report_sha256 !== reportPin) ||
        (mode === "add" && result.previous_sha256 !== reportPin) ||
        (parcels.length && (result.parcels?.length !== parcels.length ||
          parcels.some(([, sha], i) => result.parcels[i].reply_sha256 !== sha))))) {
    throw new Error("Unexpected local response");
  }
  return result;
}

async function walkthrough(python, root) {
  if (!isAbsolute(python)) throw new TypeError("Provide the full path to CPython");
  await mkdir(root);
  const producer = await example(join(root, "source"));
  const source = file => join(producer.folder, file);
  const scope = { register: source("register.json"), registerPin: producer.register_sha256, slots: producer.slots };
  const files = ["inbox/request.json", "inbox/copy.dat", "inbox/state.json"].map(source);
  const replies = [[], ["config/state.json", "config/approval.bin"], ["operator/receipt.bin"]];
  const rounds = [];
  let prior = {};
  for (const [i, paths] of replies.entries()) {
    const reply = paths.map(source);
    const item = await reviewOriginals(python, { mode: i ? "add" : "inspect", ...scope, ...prior,
      files, reply, out: join(root, "round-" + (i + 1)) });
    if (item.status !== "REVIEW_REQUIRED" || item.missing !== [3, 1, 0][i] || item.omitted !== 1 ||
        item.outside !== 1 || item.complete !== (i === 2)) throw new Error("Unexpected example outcome");
    files.push(...reply);
    prior = { folder: item.folder, reportPin: item.report_sha256 };
    rounds.push({ missing: item.missing, omitted: item.omitted, report_sha256: item.report_sha256, html: item.html });
  }
  const final = await reviewOriginals(python, { mode: "verify", ...scope, ...prior, files });
  if (final.status !== "REVIEW_REQUIRED" || !final.complete || final.omitted !== 1) throw new Error("Recheck failed");
  return { synthetic: true, register_sha256: scope.registerPin, rounds, verified: true,
    status: final.status, writes_authorized: false };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [python, output, ...extra] = process.argv.slice(2);
  if (!python || !output || extra.length || !isAbsolute(python)) {
    console.error("Usage: node receive_evidence.mjs ABSOLUTE_PYTHON_PATH NEW_DIRECTORY");
    process.exitCode = 3;
  } else {
    try {
      console.log(JSON.stringify(await walkthrough(python, resolve(output)), null, 2));
    } catch {
      console.error("Check the interpreter and existing parent. Preserve any previous output and use a new directory.");
      process.exitCode = 3;
    }
  }
}
