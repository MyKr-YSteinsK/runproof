import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { refundCaseFixture } from "./refund_case_browser.mjs";

export async function checkRefundDesk(t, context) {
  const { filed, root, python, scratch, open, until, runRelay } = context;
  const entry = refundCaseFixture(context);
  const original = [entry.folder, entry.case_sha256];
  const args = ["-E", "-S", "-B", "-X", "utf8", "-m", "ci.test_refund_case", "--walk",
    ...original, "desk", "--out", join(scratch, "交件记录")];
  if (filed) args.push("--sample-archive");
  const child = spawn(python, args, { cwd: root, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
  const replies = [];
  let errors = "";
  child.stderr.on("data", b => { errors += b.toString(); });
  const lines = createInterface({ input: child.stdout });
  lines.on("line", line => replies.push(line));
  const exit = new Promise(resolve => {
    child.on("close", resolve);
    child.on("error", e => { errors += e.message; resolve(-1); });
  });
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) child.kill();
    await exit;
    lines.close();
  });
  await until("desk startup", () => replies.length || child.exitCode !== null, 30000);
  assert.ok(replies.length, errors);
  const ready = JSON.parse(replies[0]);
  assert.equal(ready.status, "DESK_READY");
  assert.equal(ready.case_sha256, entry.case_sha256);
  assert.equal(ready.attempts, 0);
  const { origin, hostname } = new URL(ready.url);
  assert.equal(hostname, "127.0.0.1");
  const { visit, evaluate, download, click, copy, page, events } = await open(origin);
  const text = id => evaluate("document.getElementById(" + JSON.stringify(id) + ")?.textContent");
  const label = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText.trim()");
  const at = async old => until("the checked desk position", async () => {
    const next = await text("pin");
    return next && next !== old && await evaluate("document.getElementById('busy').hidden") && next;
  });
  const move = async selector => {
    const previous = await text("pin");
    await click(selector, await label(selector));
    return at(previous);
  };
  const save = async (turn, pin, number) => {
    const name = "refund-" + turn + "-" + pin.slice(0, 12) + ".json";
    const file = await download("下载这份记录", name, pin, 0, name, "#download");
    const bytes = await readFile(file);
    assert.deepEqual(bytes, await readFile(join(ready.records, number + ".json")));
    return [file, JSON.parse(bytes)];
  };
  await visit(ready.url);
  assert.equal(await at(null), ready.record_sha256);
  assert.match(await text("stage"), /第 3 笔/);
  assert.match(await text("activity"), /本轮新执行 1 步，openJiuwen 新调用工具 0 次/);
  if (filed) {
    assert.equal(ready.archive.setup_reads, 6);
    assert.ok(!await evaluate("document.querySelector('[data-item]')"));
    assert.match(await text("filed"), /读回核对了 6 份文件/);
    await click("#switch", "换一笔或换材料");
    await evaluate("document.getElementById('turn').value = '2'; document.getElementById('start').value = 'none'");
    await move("#begin");
    await move("#collect");
    assert.match(await text("stage"), /已回滚/);
    assert.match(await text("filed"), /本轮读取候选 2 份/);
    assert.match(await text("filed"), /发起人.*维护者/s);
    assert.match(await text("alternates"), /重发提议被拦/);
    assert.ok(!(await text("actions")).includes(ready.archive.sha256));
    assert.equal(await evaluate("document.querySelectorAll('#filed details').length"), 2);
    assert.ok(!await evaluate("document.querySelector('#collect')"));
    const pin = await text("pin");
    await click("#refresh", "核对最新进度");
    await until("same saved receipts", async () => (await text("notice")).includes("本机保存的进度"));
    assert.equal(await text("pin"), pin);
    await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 840, deviceScaleFactor: 1, mobile: false });
    await click("#lang", "English");
    assert.match(await text("filed"), /Candidate files read · 2/);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
    await click("#stop", "End");
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, pin);
    assert.equal(end.refund_retries, 0);
    assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
    console.log("RPF-646 live collection · two requested originals and zero retries");
    return;
  }
  // The host saves the delivery, but the tab never receives the new bytes.
  await evaluate(`(() => {
    const send = window.fetch;
    window.deskActions = [];
    window.fetch = async (url, options) => {
      const op = JSON.parse(options.body).op;
      window.deskActions.push(op);
      const response = await send(url, options);
      if (op === "deliver" && response.ok && window.deskActions.length === 1) {
        await response.arrayBuffer();
        throw Error("DROP_FIRST_REPLY");
      }
      return response;
    };
    return true;
  })()`);
  await click('[data-item="1"]', await label('[data-item="1"]'));
  await until("hide stale commands", () => evaluate(`!document.getElementById('lost').hidden &&
    !document.getElementById('readback').disabled && document.querySelector('main').hidden`));
  assert.equal(await text("commands"), "");
  assert.equal(await text("pin"), "");
  assert.ok(await evaluate("document.getElementById('download').disabled"));
  await click("#readback", "只读核对进度");
  const afterWrong = await at(ready.record_sha256);
  assert.match(await text("notice"), /记录有变化/);
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync"]);
  assert.match(await text("commands"), new RegExp(afterWrong));
  assert.ok(!(await text("commands")).includes(ready.record_sha256));
  await click("#refresh", "核对最新进度");
  await until("repeat sync without changes", async () => (await text("notice")).includes("本机保存的进度"));
  assert.equal(await text("pin"), afterWrong);
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync", "sync"]);
  console.log("RPF-644 lost reply · one delivery, two readbacks, same saved record");
  const [record, partial] = await save(3, afterWrong, "round-001-1");
  assert.equal(partial.waiting.to, "operator");
  assert.equal(partial.original, null);
  assert.match(await text("actions"), /登记 [a-f0-9]{12} ≠ 实收 [a-f0-9]{12}/);
  assert.deepEqual(partial.observed.reads, []);
  const sent = runRelay(0, "-m", "ci.test_refund_case", "--walk", ...original, "desk-send", record, afterWrong,
    "--out", join(scratch, "desk-transfer.json"));
  assert.equal(sent.record_sha256, afterWrong);
  assert.equal(sent.status, "DESK_SENT");
  assert.ok(!(await text("transferReceipt")));
  const name = "refund-desk-3-" + sent.sha256.slice(0, 12) + ".json";
  const packet = await download("下载完整交接", name, await readFile(sent.file), 0, name, "#bundle");
  assert.equal(await text("handoffPin"), sent.sha256);
  assert.deepEqual(JSON.parse(await readFile(packet, "utf8")).record, partial);
  assert.equal(await text("pin"), afterWrong);
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync", "sync", "handoff"]);
  assert.match(await text("transferReceipt"), /desk --handoff/);
  await click("#lang", "English");
  assert.equal(await text("handoffPin"), sent.sha256);
  assert.match(await text("transferScope"), /all 3 synthetic requests/);
  assert.match(await text("transferReceipt"), /desk-check/);
  assert.equal(await copy("Copy handoff digest", "#transferReceipt .copy"), sent.sha256);
  assert.equal(await copy("Copy check command", "#transferReceipt .copy"), await label("#transferReceipt pre"));
  await click("#refresh", "Check latest");
  await until("retain the same verified digest", async () => await text("handoffPin") === sent.sha256 &&
    await evaluate("document.getElementById('busy').hidden"));
  console.log("RPF-645 full handoff · browser and terminal bytes match at question two");
  await page("Page.reload", { ignoreCache: true });
  await until("the same waiting record", async () => await text("pin") === afterWrong);
  await move('[data-item="3"]');
  assert.equal(await text("transferReceipt"), "");
  assert.match(await text("stage"), /当时仍查不到交易状态/);
  assert.match(await text("difference"), /少读一次/);
  assert.match(await text("stage"), /事后再查已有一张退款回执/);
  assert.match(await text("observed"), /交易查不到退款回执未查/);
  await click("#switch", "换一笔或换材料");
  await evaluate("document.getElementById('turn').value = '2'");
  await move("#begin");
  const final = await move('[data-item="2"]');
  assert.match(await text("stage"), /已回滚/);
  assert.match(await text("observed"), /退款回执0 张/);
  assert.match(await text("alternates"), /重发提议被拦/);
  const [file, completed] = await save(2, final, "round-002-1");
  assert.equal(completed.controls[1].result.reason, "RETRY_FORBIDDEN");
  assert.equal(completed.refund_attempts, 0);
  await page("Emulation.setDeviceMetricsOverride", { width: 360, height: 810, deviceScaleFactor: 1, mobile: false });
  await click("#lang", "English");
  assert.match(await text("stage"), /Rolled back/);
  assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  await click("#stop", "End");
  assert.equal(await exit, 0, errors);
  const end = JSON.parse(replies[1]);
  assert.equal(end.reason, "CLOSED");
  assert.equal(end.record_sha256, final);
  const checked = runRelay(0, "-m", "ci.test_refund_case", "--walk", ...original, "desk-check", file, final);
  assert.equal(checked.record_sha256, final);
  assert.deepEqual(checked.controls, completed.controls);
  assert.equal(checked.new_refund_attempts, 0);
  assert.equal(checked.provider_requests, 0);
  assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
  console.log("RPF-642 live desk", JSON.stringify({ sameCase: true, resumed: true, blocked: 1,
    downloads: 2, actualRetries: end.refund_retries, provider: checked.provider_requests }));
}
