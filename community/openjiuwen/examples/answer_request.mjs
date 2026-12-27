// A synthetic handover. Each custodian sees one request. Only the receiver holds the history.
import assert from "node:assert/strict";
import { constants, copyFile, mkdir } from "node:fs/promises";
import { isAbsolute, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { example } from "./register_evidence.mjs";
import { answerRequest, reviewOriginals } from "./receive_evidence.mjs";

async function walkthrough(python, root) {
  await mkdir(root);
  const record = await example(join(root, "source"));
  const source = name => join(record.folder, name);
  const registration = { register: source("register.json"), registerPin: record.register_sha256 };
  const files = ["inbox/request.json", "inbox/copy.dat", "inbox/state.json"].map(source);
  const scope = { ...registration, slots: record.slots, files };
  const first = await reviewOriginals(python, { ...scope, mode: "inspect", out: join(root, "first") });
  assert.equal(first.missing, 3);

  async function custodian(owner, allowed) {
    const issued = first.issued.find(item => item.to === owner);
    const request = join(root, owner + ".json");
    await copyFile(join(first.folder, issued.file), request, constants.COPYFILE_EXCL);
    // In practice, confirm the reference separately. Never derive the grant from the request.
    return { ...registration, owner, allowed, request, reference: issued.reference };
  }
  const config = await custodian("config", ["snapshot", "approval", "review"]);
  const operator = await custodian("operator", ["receipt"]);

  async function prepare(name, grant, candidates, expected) {
    const local = { ...grant, files: candidates.map(source) };
    const preview = await answerRequest(python, { ...local, mode: "check" });
    // This fixture has known synthetic originals. A real caller must obtain a local decision here.
    assert.deepEqual(preview.selected.map(x => [x.item, x.file]), expected);
    const folder = join(root, name);
    const reply = await answerRequest(python, { ...local, mode: "prepare", out: folder,
      selectionPin: preview.selection_sha256 });
    assert.equal(reply.sent, false);
    return { name, folder, pin: reply.reply_sha256, selected: reply.selected, missing: reply.missing,
      excluded: reply.excluded, copies: reply.copies };
  }

  // Both custodians prepared replies to the first requests, before the receiver took any delivery.
  const state = await prepare("snapshot", config,
    ["inbox/state.json", "config/state.json", "config/state.json", "operator/receipt.bin"], [[1, 2]]);
  const approval = await prepare("approval", config, ["config/approval.bin"], [[2, 1]]);
  const receipt = await prepare("operator-reply", operator, ["operator/receipt.bin"], [[1, 1]]);
  assert.deepEqual(state.excluded, [{ file: 1, reason: "OTHER_SLOT" }, { file: 4, reason: "OTHER_SLOT" }]);
  assert.deepEqual(state.copies, [{ file: 3, copy_of: 2 }]);

  const rounds = [first];
  async function receive(name, pack) {
    const current = rounds.at(-1);
    const result = await reviewOriginals(python, { ...scope, mode: "add", folder: current.folder,
      reportPin: current.report_sha256, parcels: [[pack.folder, pack.pin]], out: join(root, name) });
    if (result.status === "INVALID") return result;
    const [part] = result.parcels;
    assert.equal(part.requested_in, 1);
    files.push(...part.files.map(file => join(pack.folder, file)));
    rounds.push(result);
    return result;
  }
  assert.equal((await receive("second", state)).missing, 2);
  const repeat = await receive("duplicate", state);
  assert.equal(repeat.reason, "NO_LONGER_REQUESTED");
  assert.equal((await receive("third", approval)).missing, 1);
  const final = await receive("fourth", receipt);
  assert.equal(final.missing, 0);
  const checked = await reviewOriginals(python, { ...scope, mode: "verify", folder: final.folder,
    reportPin: final.report_sha256 });
  assert.deepEqual([checked.status, checked.complete, checked.omitted, checked.outside],
    ["REVIEW_REQUIRED", true, 1, 1]);
  return { synthetic: true, verified: true, sent: false, writes_authorized: false,
    register_sha256: record.register_sha256, replies: [state, approval, receipt], duplicate: repeat.reason,
    rounds: rounds.map(({ missing, omitted, html, report_sha256 }) => ({ missing, omitted, html, report_sha256 })),
    status: checked.status };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [python, output, ...extra] = process.argv.slice(2);
  if (!python || !output || extra.length || !isAbsolute(python)) {
    console.error("Usage: node answer_request.mjs ABSOLUTE_PYTHON_PATH NEW_DIRECTORY");
    process.exitCode = 3;
  } else {
    try {
      console.log(JSON.stringify(await walkthrough(python, resolve(output)), null, 2));
    } catch {
      console.error("Preserve earlier records. Check the interpreter, trusted host and new output directory.");
      process.exitCode = 3;
    }
  }
}
