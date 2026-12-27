import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { checkRefundRelay } from "./refund_relay_browser.mjs";
import { checkRefundConsult } from "./refund_consult_browser.mjs";

// Either test can run first. Share only the immutable input location and independent case digest.
// The browser harness retains its scratch directory. Every consumer rechecks the original files.
let sample;
export function refundCaseFixture({ scratch, runPython }) {
  sample ??= Object.freeze(runPython(0, "-m", "ci.test_refund_case", "--browser", join(scratch, "同一笔 交接")));
  return sample;
}

export async function checkRefundCase(t, context) {
  const { tab, until } = context;
  const { page, evaluate, events, visit, click, download } = tab;
  const entry = refundCaseFixture(context);
  const report = JSON.parse(await readFile(join(entry.folder, "case.json"), "utf8"));
  assert.equal(entry.cell, "C-follow");
  assert.equal(entry.engine, "reference");
  const original = report.after_close[0], other = report.finance.records.substituted.disputed_ids[0];
  assert.notEqual(original, other);
  const body = () => evaluate("document.body.innerText");
  const matches = async (...terms) => {
    const text = await body();
    for (const term of terms) assert.ok(text.includes(term), term);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
  };
  const key = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
        nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
    }
  };
  const setFile = async (file, expected) => {
    const { root } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: root.nodeId, selector: "#candidate" });
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await until(expected, () => evaluate("document.querySelector('#received h3').textContent.includes(" +
      JSON.stringify(expected) + ")"));
    assert.ok(await evaluate("document.querySelector('#record').hidden"));
  };
  await visit(pathToFileURL(entry.html).href);
  await until("case", () => evaluate("!!document.getElementById('candidate')"));
  for (const width of [320, 390, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    await matches("退款超时了，怎么办", "先停手，转人工", report.after_close[1]);
    assert.ok(!(await body()).includes("关单后才取得的收据"));
    assert.ok(await evaluate("document.querySelector('#toFinance').disabled && !document.querySelector('#candidate').value"));
    await key("#reveal");
    assert.equal(await evaluate("document.activeElement.id"), "later");
    await matches("关单后才取得的收据", "保留当时的停手决定");
    await click("#toFiles", "接手两份原件 →");
    await matches("还缺事件文件", report.decision.events_sha256);
    await key("#another");
    await matches("来自另一笔 · A-follow");
    assert.ok(await evaluate("document.querySelector('#toFinance').disabled"));
    await key("#own");
    await matches("两份原件已齐");
    await click("#language", "English");
    await matches("Both originals found", "Refund timeout. What next?");
    await click("#toFinance", "Check the booking →");
    await matches("Receipt from another request", "All five rows", other, original, "Keep the hold");
    await click("[data-sheet=matched]", "Use own");
    await matches("Count the amount only once", original);
    assert.ok(!(await body()).includes(other));
    await click("[data-sheet=short]", "Cut limit by ¥0.01");
    await matches("One fen over approval", "¥24.99", "¥25.00");
    await key("summary");
    await matches(entry.case_sha256, entry.source_sha256);
    assert.equal(await evaluate("document.querySelectorAll('.matrix li').length"), 3);
    assert.equal(await evaluate("document.querySelector('.matrix [aria-current] b').innerText"), entry.cell);
    await click("#reset", "↺ Reset");
    assert.ok(await evaluate("!document.getElementById('proof').open && document.querySelector('#later').hidden"));
  }
  await key("summary");
  await download("保存调查记录", "case.json", entry.case_sha256, 0, "record.json", "#proof a");
  const log = await download("本笔事件文件", "events.jsonl", report.decision.events_sha256, 0, "renamed.txt", "#proof a");
  for (const item of report.cells) {
    const selector = '[download="' + item.cell + '.events.jsonl"]';
    await download(await evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText.trim()"),
      item.cell + ".events.jsonl", item.events_sha256, 0, item.cell + ".jsonl", selector);
  }
  await key("#reveal");
  await key("#toFiles");
  const ticket = await download("保存练习工单", "ticket.json", await readFile(join(entry.folder, "missing", "ticket.json")),
    0, "copied.json", "#receipt a");
  await setFile(join(entry.folder, "source", "run", "cells", "B-follow", "events.jsonl"), "另一笔 · B-follow");
  await setFile(log, "两份原件已齐");
  await setFile(ticket, "本场找不到");
  assert.ok(await evaluate("document.getElementById('toFinance').disabled"));
  // A correct file that finishes late may not unlock finance for the next visitor.
  await evaluate(`window.readFile = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = function() {
      return new Promise(resolve => { window.releaseRead = async () => resolve(await window.readFile.call(this)); });
    };`);
  await setFile(log, "正在核对");
  await key("#reset");
  await evaluate(`File.prototype.arrayBuffer = window.readFile;
    window.releaseRead().then(() => crypto.subtle.digest('SHA-256',new Uint8Array())).then(() => {window.returned = true});`);
  await until("file returned after reset", () => evaluate("!!window.returned"));
  await key("#reveal");
  await key("#toFiles");
  await matches("还缺事件文件");
  assert.ok(await evaluate("!document.getElementById('candidate').value && document.getElementById('toFinance').disabled"));
  await setFile(log, "两份原件已齐");
  await key("#toFinance");
  await matches("回执属于另一笔", "涉及 5 行", "保留当时的停手决定");
  const rows = "#substituted a[href$='/registered/index.html']";
  const label = await evaluate("document.querySelector(" + JSON.stringify(rows) + ").innerText.trim()");
  assert.match(label, /查上次和本期原行/);
  await click(rows, label);
  await until("cross-check receipt on original rows", () => evaluate("location.href.endsWith(" +
    "'/finance/substituted/progress/step-02/registered/index.html') && document.body?.innerText.includes(" +
    JSON.stringify(other) + ")"));
  for (const stage of ["missing", "other", "matched"]) {
    const url = pathToFileURL(join(entry.folder, stage, "index.html")).href;
    await visit(url);
    await until("open " + stage, () => evaluate("location.href===" + JSON.stringify(url) +
      " && !!document.querySelector('.pair a[download]')"));
    const files = stage === "matched" ? ["ticket.json", "events.jsonl"] : ["ticket.json"];
    assert.equal(await evaluate("document.querySelectorAll('a[download]').length"), files.length);
    for (const file of files) {
      await download(file, file, await readFile(join(entry.folder, stage, file)), 0, stage + "-" + file, ".pair a");
      assert.equal(await evaluate("location.href"), url);
    }
  }
  assert.deepEqual(events.filter(item => ["ExternalRequest", "Runtime.exceptionThrown"].includes(item.method)), []);
  t.diagnostic("RPF-622 same case, swapped receipt, one fen, late file, 10 downloads, 320/390/1280, network 0");
}

export async function checkRefundHandoff(t, context) {
  const entry = refundCaseFixture(context);
  await checkRefundRelay(t, context, entry);
  await checkRefundConsult(t, context, entry);
}
