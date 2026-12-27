import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile } from "node:fs/promises";
import { join } from "node:path";

const digest = raw => createHash("sha256").update(raw).digest("hex");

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
