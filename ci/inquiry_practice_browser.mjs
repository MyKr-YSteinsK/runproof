import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile } from "node:fs/promises";
import { join } from "node:path";

const digest = raw => createHash("sha256").update(raw).digest("hex");

export async function checkEvidenceChoice(t, { scratch, tab, until, runPython }) {
  const run = (...args) => runPython(2, "-m", "demo.evidence_choice", ...args, "--json");
  const exercise = run("practice", "--out", join(scratch, "one read"));
  assert.equal(exercise.reference_record, true);
  assert.equal(exercise.provider_requests, 0);
  const { page, events, visit, evaluate, click, download, browser } = tab;
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText.trim()");
  const width = async value => {
    await page("Emulation.setDeviceMetricsOverride", { width: value, height: 820, mobile: false, deviceScaleFactor: 1 });
    assert.equal(await evaluate("innerWidth"), value);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  };
  await page("Network.enable");
  await visit(exercise.page);
  await until("three available descriptions", () => evaluate("document.querySelectorAll('.choice').length === 3"));
  await width(320);
  assert.ok(await evaluate("document.querySelector('#result').hidden"));
  await click(".choice", await text(".choice"));
  assert.equal(await text("#outcome"), "取对了，原件已补齐");
  await click("#replace", "调换文件内容");
  assert.equal(await text("#outcome"), "内容不符，仍缺原件");
  const bytes = Buffer.from(JSON.stringify({
    number: 1, position: 1, replaced: true, report_sha256: exercise.report_sha256,
    schema: "runproof-evidence-choice-receipt/v1", status: "WRONG_FILE"
  }));
  const pin = digest(bytes), name = "choice-1-" + pin.slice(0, 10) + ".json";
  const receipt = await download("保存这次选择", name, bytes, 0, name, "#download");
  assert.equal(await text("#saved"), pin);
  assert.equal(await text("#command"), "python -E -S -B -X utf8 -m demo.evidence_choice verify-choice .local/" + name + " " + pin);
  const checked = run("verify-choice", receipt, pin);
  assert.equal(checked.choice.status, "WRONG_FILE");
  assert.equal(checked.choice.missing, 1);
  assert.equal(checked.provider_requests, 0);
  await click("#language", "English");
  assert.equal(await text("#outcome"), "Mismatch · Original still missing");
  await click("#replace", "Restore file");
  assert.equal(await text("#outcome"), "Match · Original recovered");
  await click("#scores > summary", "Compare all 40 decisions and 8 file substitutions");
  await click("#pair", "Try the changed choice");
  assert.equal(await evaluate("document.querySelector('#round').value"), "13");
  assert.ok(await evaluate("document.querySelector('#empty').offsetWidth > 0"));
  await click("#skip", "Pass · ask for clarification");
  assert.match(await text("#contrast"), /The choice changed/);
  await click("#requests", "Change request · 8");
  assert.equal(await evaluate("document.querySelector('#round').value"), "2");
  const notes = await text("#choices");
  assert.ok(await evaluate("document.querySelector('#result').hidden && document.querySelector('#replace').hidden"));
  const third = "#choices button:nth-child(3)";
  await click(third, await text(third));
  assert.equal(await text("#outcome"), "Mismatch · Original still missing");
  assert.match(await text("#contrast"), /chose C twice/);
  assert.ok(await evaluate("document.querySelector('.choice.wrong') && !document.querySelector('#example')"));
  const menuBytes = Buffer.from(JSON.stringify({
    number: 3, position: 3, question_sha256: "93e90ae4cbb9abb2cadb874959dcb6af4d64b1099d4867a18d213f851f41070d",
    replaced: false, report_sha256: exercise.report_sha256, schema: "runproof-evidence-menu-receipt/v1", status: "WRONG_FILE"
  }));
  const filePin = digest(menuBytes), filename = "request-3-" + filePin.slice(0, 10) + ".json";
  const wrong = await download("Save my choice", filename, menuBytes, 0, filename, "#download");
  const replay = run("verify-choice", wrong, filePin);
  assert.equal(replay.choice.slot, "snapshot");
  assert.equal(replay.choice.status, "WRONG_FILE");
  assert.equal(replay.choice.missing, 1);
  assert.equal(replay.provider_requests, 0);
  assert.match(await text("#command"), /verify-choice .local\/request-3-/);
  await click("#again", "Try C on request 4 · Config · Receipt");
  assert.equal(await text("#choices"), notes);
  assert.equal(await text("#outcome"), "Match · Original recovered");
  assert.equal(await text("#saved"), "");
  assert.equal(await text("#command"), "");
  assert.equal(await evaluate("document.querySelector('#round').value"), "3");
  assert.ok(!await evaluate("!!document.querySelector('.choice.wrong')"));
  const example = await evaluate("document.querySelector('#example').textContent");
  assert.equal(digest(Buffer.from(example)), "7fff828e462e555c4e8b6cd729da1ea090d45674547be6cf45192ba3d3fa9db2");
  await click("#replace", "Substitute file");
  assert.ok(await evaluate("document.querySelector('#again').hidden && !document.querySelector('#example')"));
  assert.equal(await text("#outcome"), "Mismatch · Original still missing");
  await click("#scores > summary", "Compare 8 requests and 6 file substitutions");
  assert.equal(await evaluate("document.querySelectorAll('#stats tr').length"), 5);
  await width(320);
  await width(1280);
  await click("#reset", "New reviewer");
  assert.ok(await evaluate("document.querySelector('#result').hidden && !document.querySelector('details[open], [aria-pressed=true]')"));
  for (const selector of ["#command", "#saved", "#trace", "#peers", "#again", "#checked"]) {
    assert.equal(await text(selector), "");
  }
  assert.equal(await evaluate("document.querySelector('#orders').getAttribute('aria-current')"), "true");
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  t.diagnostic("RPF-639 one read · substitution rejected, download independently checked, reviewer reset, offline");
  t.diagnostic("RPF-639 same files · receipt rejected for snapshot, accepted for receipt, original hash checked");
}

// This recipient gets a standalone example and prompt.json only. Never pass the host path as an argument.
async function clientRoute(root, scratch, run) {
  const receiver = join(scratch, "external");
  await mkdir(receiver);
  await copyFile(join(root, "community/openjiuwen/examples/inquiry_turn.mjs"), join(receiver, "choose.mjs"));
  let args = ["--trial", "7"];
  for (let n = 0; n <= 4; n++) {
    const folder = join(scratch, "step-" + n);
    const issued = run("turn", ...args, "--out", folder);
    if (n === 4) {
      assert.equal(issued.status, "PROPOSAL_RECORDED");
      assert.deepEqual(issued.actions, ["state", "receipts", "original", "confirmed"]);
      const raw = await readFile(join(folder, "route.json"));
      assert.equal(digest(raw), issued.files["route.json"]);
      return raw;
    }
    const prompt = "prompt-" + n + ".json", reply = "reply-" + n + ".json";
    await copyFile(join(folder, "prompt.json"), join(receiver, prompt));
    const expected = issued.files["prompt.json"];
    const output = execFileSync(process.execPath, ["choose.mjs", prompt, expected, reply], {
      cwd: receiver, env: process.platform === "win32" ? { SystemRoot: process.env.SystemRoot } : {},
      encoding: "utf8", timeout: 10000, windowsHide: true
    });
    const path = join(receiver, reply);
    assert.equal(digest(await readFile(path)), JSON.parse(output).reply_sha256);
    args = ["--resume", folder, issued.files["private.json"], "--reply", path, JSON.parse(output).reply_sha256];
  }
}

export async function checkInquiryPractice(t, { root, scratch, tab, until, runPython }) {
  const run = (...args) => runPython(0, "-m", "demo.compare_inquiries", ...args);
  const original = await clientRoute(root, scratch, run);
  const built = run("practice", "--json", "--out", join(scratch, "practice"));
  assert.equal(built.sdk_trace_sha256, null);
  const { page, events, visit, evaluate, click, download, browser } = tab;
  const see = (selector, text) => until(text, () => evaluate(
    "document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(text) + ")"));
  const hit = async selector => click(selector,
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText.trim()"));
  const tool = key => hit('[data-read="' + key + '"]');
  const size = async width => {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, mobile: false, deviceScaleFactor: 1 });
    assert.equal(await evaluate("innerWidth"), width);
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  };
  async function exportCheck(number, expected) {
    await hit("#submit");
    await until("route digest", () => evaluate("!!document.querySelector('#save:enabled')"));
    const command = await evaluate("document.getElementById('verify-command').textContent");
    const pin = command.split(" ").at(-1);
    assert.match(pin, /^[a-f0-9]{64}$/u);
    const name = "route-" + number + "-" + pin.slice(0, 12) + ".json";
    assert.equal(command, "python -E -S -B -X utf8 -m demo.compare_inquiries recheck .local/" + name + " " + pin);
    const path = await download(await evaluate("document.getElementById('save').innerText.trim()"),
      name, expected ?? pin, 0, name, "#save");
    const checked = run("recheck", path, pin);
    assert.equal(checked.status, "ROUTE_VERIFIED");
    assert.equal(checked.writes_authorized, false);
    return checked;
  }
  await page("Network.enable");
  await visit(built.url);
  await see("main", "尚未取证");
  await size(320);
  assert.ok(await evaluate("!document.querySelector('#comparison, #contrast, #save, .evidence')"));
  assert.equal(await evaluate("document.getElementById('submit').disabled"), true);
  await click(".option b", "已记账");
  await tool("state");
  assert.equal(await evaluate("document.getElementById('submit').disabled"), true);
  await see("#evidence", "¥15.39");
  // The first remaining tool gets keyboard focus. Enter must fetch a receipt without submitting.
  assert.equal(await evaluate("document.activeElement.dataset.read"), "receipts");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  await see("#evidence", "其他请求");
  assert.ok(await evaluate("!document.querySelector('#original, [data-fact=original]')"));
  await click(".option b", "已记账");
  const early = await exportCheck("07");
  assert.deepEqual(early.missed, ["original"]);
  assert.equal(early.assessment.reason, "INCOMPLETE_INQUIRY");
  await see("#comparison", "未启动 SDK");
  await see("#contrast", "3 个情形");
  assert.deepEqual(await evaluate("Array.from(document.querySelectorAll('[data-case]'), b => b.dataset.case)"), ["9", "15"]);
  await click("#reset", "重来");
  assert.ok(await evaluate("!document.querySelector('#save, .evidence, input:checked')"));
  for (const key of ["state", "receipts", "original"]) await tool(key);
  await click(".option b", "已记账");
  const confirmed = await exportCheck("07", original);
  assert.equal(confirmed.assessment.decision, "confirmed");
  await hit('[data-case="9"]');
  assert.ok(await evaluate("!document.querySelector('#result, #save, #contrast, .evidence, input:checked')"));
  await tool("original");
  await click("#lang", "English");
  await see("#evidence", "Different export");
  await tool("receipts");
  await tool("state");
  await click(".option b", "Booked");
  const wrong = await exportCheck("09");
  assert.deepEqual(wrong.actions, ["original", "receipts", "state", "confirmed"]);
  assert.equal(wrong.assessment.reason, "UNSUPPORTED_PROPOSAL");
  assert.equal(wrong.assessment.decision, "hold");
  await size(320);
  await size(1280);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  t.diagnostic("RPF-628 ordered inquiry · 3 downloads rechecked, one exact external match, 0 writes, offline");
}
