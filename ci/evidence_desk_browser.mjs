import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { registerEvidence } from "../community/openjiuwen/examples/register_evidence.mjs";
import { answerRequest, reviewOriginals } from "../community/openjiuwen/examples/receive_evidence.mjs";

export async function checkEvidenceDesk(t, { root, scratch, tab, until, runPython }) {
  const { page, events, evaluate, click, visit, download } = tab;
  const lib = join(root, "community/openjiuwen");
  const src = join(scratch, "外部登记 register");
  const sample = JSON.parse(execFileSync(process.execPath, [join(lib, "examples/register_evidence.mjs"), src],
    { timeout: 5000, encoding: "utf8" }));
  const input = paths => paths.map(p => join(src, p));
  const [request, duplicate, unrelated, state, approval, receipt] = input([
    "inbox/request.json", "inbox/copy.dat", "inbox/state.json", "config/state.json",
    "config/approval.bin", "operator/receipt.bin",
  ]);
  const command = join(lib, "review_evidence.py");
  const scope = ["--register", join(src, "register.json"), "--expect-register-sha256", sample.register_sha256];
  const args = [...scope, ...sample.slots.flatMap(name => ["--slot", name]),
    ...[request, duplicate, unrelated].flatMap(name => ["--file", name])];
  const inputScope = { register: join(src, "register.json"), registerPin: sample.register_sha256,
    slots: sample.slots, files: [request, duplicate, unrelated] };
  const initial = await reviewOriginals(process.env.RPF209_PYTHON, { mode: "inspect", ...inputScope,
    out: join(scratch, "first") });
  assert.equal(initial.status, "REVIEW_REQUIRED");
  const bad = await reviewOriginals(process.env.RPF209_PYTHON, { mode: "inspect", ...inputScope,
    registerPin: "0".repeat(64), out: join(scratch, "must-not-exist") });
  assert.equal(bad.reason, "WRONG_REGISTER");
  assert.deepEqual(initial.calls, ["rp_evi_request", "rp_evi_changes"]);
  assert.deepEqual([initial.missing, initial.outside, initial.copies], [3, 1, 1]);
  const key = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
        nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
    }
  };
  const supply = async (file, text) => {
    const doc = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: doc.root.nodeId, selector: "#original" });
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await until(text, () => evaluate("document.getElementById('result').textContent.includes(" + JSON.stringify(text) + ")"));
  };
  async function show(entry, text) {
    await visit(pathToFileURL(join(entry.folder, "index.html")).href);
    await until(text, () => evaluate("document.querySelector('h1')?.textContent===" + JSON.stringify(text)));
    assert.equal(await evaluate("document.getElementById('reportPin').textContent"), entry.report_sha256);
  }
  await show(initial, "还缺 3 份原件");
  const saved = new Map();
  assert.ok(await evaluate("document.querySelector('#exceptions').innerText.endsWith('3')"));
  for (const width of [320, 390, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    await key("#exceptions");
    assert.ok(await evaluate("document.getElementById('items').innerText.includes('登记行 6')"));
    await key("#lookup");
    await supply(request, "来件位置 1, 2");
    await supply(unrelated, "不相符");
    await supply(state, "登记行 2, 4");
    await key("#lang");
    assert.ok(await evaluate("document.documentElement.lang === 'en' && !document.querySelector('#original').value"));
    await supply(approval, "Missing original found");
    await click("#clear", "Clear");
    assert.ok(await evaluate("!document.querySelector('output').textContent"));
    assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
    await key("#lang");
    assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
    for (const [i, name] of initial.requests.entries()) {
      const selector = "a[download='" + name + "']";
      const path = await download("保存补件单", name, await readFile(join(initial.folder, name)),
        0, width + "-" + name, selector, () => key(selector));
      const sent = JSON.parse(await readFile(path, "utf8"));
      if (width === 390) saved.set(sent.to, path);
      assert.deepEqual(Object.keys(sent).sort(), ["schema", "sha256", "to", "writes_authorized"]);
      assert.equal(sent.to, ["config", "operator"][i]);
      assert.equal(sent.sha256.length, 2 - i);
      assert.equal(sent.writes_authorized, false);
      assert.equal(await evaluate("document.getElementById('reportPin').textContent"), initial.report_sha256);
    }
  }
  await evaluate("window.oldRead=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){"+
    "return new Promise(done=>{window.releaseFile=async()=>done(await oldRead.call(this))})}");
  await supply(receipt, "核对中");
  await key("#clear");
  await evaluate("File.prototype.arrayBuffer=oldRead;releaseFile().then(()=>crypto.subtle.digest('SHA-256',new Uint8Array()))"+
    ".then(()=>{window.readReturned=true})");
  await until("late lookup", () => evaluate("!!window.readReturned"));
  assert.ok(await evaluate("!document.getElementById('result').textContent"));
  const added = runPython(2, command, "add", ...args, "--folder", initial.folder,
    "--expect-report-sha256", initial.report_sha256, "--reply", state, "--reply", approval,
    "--reply", receipt, "--out", join(scratch, "received"));
  await show(added, "原件已齐，仍需复核");
  assert.ok(await evaluate("document.getElementById('omitted').innerText.includes('已持有，仍漏列')"));
  assert.equal(await evaluate("document.querySelectorAll('a[download]').length"), 0);
  const parcels = [];
  for (const [owner, allowed, files, positions] of [
    ["config", ["snapshot", "approval", "review"], [receipt, unrelated, approval, state, state], [4, 3]],
    ["operator", ["receipt"], [approval, receipt], [2]],
  ]) {
    const issued = initial.issued.find(item => item.to === owner);
    const grant = { owner, allowed, files, register: inputScope.register, registerPin: inputScope.registerPin,
      request: saved.get(owner), reference: issued.reference };
    const checked = await answerRequest(process.env.RPF209_PYTHON, { ...grant, mode: "check" });
    assert.deepEqual(checked.selected.map(row => row.file), positions);
    const out = join(scratch, owner);
    const prepared = await answerRequest(process.env.RPF209_PYTHON, { ...grant, mode: "prepare",
      selectionPin: checked.selection_sha256, out });
    assert.equal(prepared.sent, false);
    parcels.push([out, prepared.reply_sha256]);
  }
  const matched = await reviewOriginals(process.env.RPF209_PYTHON, { ...inputScope, mode: "add",
    folder: initial.folder, reportPin: initial.report_sha256, parcels, out: join(scratch, "by-request") });
  assert.equal(matched.report_sha256, added.report_sha256);
  await show(matched, "原件已齐，仍需复核");
  assert.ok(await evaluate("document.getElementById('omitted').innerText.includes('已持有，仍漏列')"));
  const clean = await reviewOriginals(process.env.RPF209_PYTHON, { mode: "inspect", ...inputScope,
    slots: ["snapshot"], files: [state], out: join(scratch, "snapshot") });
  assert.equal(clean.status, "CHECKED");
  await show(clean, "选定的原件已齐");
  await supply(state, "来件位置 1");
  assert.equal(clean.writes_authorized, false);
  assert.throws(() => registerEvidence([["dup", "team", [], []]]));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-623 independent register, 2 owners, 6 downloads, omitted after receipt, 320/390/1280, network 0");
  t.diagnostic("RPF-624 answered both saved requests, 3 exact files, same verified report, sent 0");
}
