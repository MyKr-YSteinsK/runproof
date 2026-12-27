import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

// Reuse the already issued synthetic comparison. Creating another refund is never part of handover.
export async function checkRefundRelay(t, { tab, until, runRelay }, issued) {
  const { page, evaluate, events, visit, click, download } = tab;
  const relay = runRelay(2, "-m", "ci.test_refund_case", "--relay", issued.folder, issued.case_sha256);
  assert.equal(relay.batches, 3);
  assert.equal(relay.refund_attempts, 0);
  assert.equal(relay.selected.decision, "hold");
  assert.ok(relay.review && relay.complete);
  assert.deepEqual(relay.excluded, [2]);
  const see = (selector, label) => until(label, () => evaluate(
    "document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(label) + ")"));
  const enter = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
        nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
    }
  };
  const size = async width => {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, mobile: false, deviceScaleFactor: 1 });
    assert.equal(await evaluate("innerWidth"), width);
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  };
  await visit(pathToFileURL(relay.html).href);
  await see("#headline", "停手");
  await see("#batch", "第 3 批");
  await size(320);
  await click("#language", "English");
  await see("#decision", "hold");
  await size(390);
  await enter("#batches button:nth-child(2)");
  await see("#items", "Different refund");
  assert.equal(await evaluate("document.querySelectorAll('#slots a').length"), 1);
  assert.equal(await evaluate("document.querySelectorAll('#request a').length"), 0);
  await enter("#batches button:first-child");
  await see("#items", "Original ticket");
  await enter("#batches button:last-child");
  await see("#explain", "batch 2");
  await size(1280);
  for (const file of ["ticket.json", "events.jsonl"]) {
    const payload = await readFile(join(issued.folder, "matched", file));
    await download("Download " + file, file, payload, 0, "relay-" + file, "#slots a");
  }
  const request = join(relay.folder, "..", "request");
  await visit(pathToFileURL(join(request, "index.html")).href);
  await see("#request", "运行保管人");
  assert.equal(await evaluate("document.querySelectorAll('#request a').length"), 1);
  await download("运行保管人 · request-01.json", "request-01.json",
    await readFile(join(request, "desk", "request-01.json")), 0, "ask.json", "#request a");
  assert.deepEqual(events.filter(item => ["ExternalRequest", "Runtime.exceptionThrown"].includes(item.method)), []);
  t.diagnostic("RPF-629 same refund, wrong batch retained, 3 downloads, original hold, network 0");
}
