import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

export async function checkConfigInbox(t, { scratch, tab, until, runPython }) {
  const run = (code, ...args) => runPython(code, "-m", "demo.config_inbox", ...args, "--json");
  const saved = run(2, "practice", "--out", join(scratch, "two deliveries"));
  const check = run(2, "verify", saved.received, saved.report_sha256);
  assert.equal(check.checked_only, true);
  assert.deepEqual([check.confirmed, check.pending, check.missing, check.copies], [2, 2, 0, 1]);
  const file = name => readFile(join(check.folder, name));
  const report = await file("report.json");
  const [first, last] = JSON.parse(report).rounds;
  assert.deepEqual([first.queried, last.queried], [[1], [3]]);
  const { page, click, visit, evaluate, download, events, browser } = tab;
  const see = (id, text) => until(text, () => evaluate(
    "document.getElementById(" + JSON.stringify(id) + ")?.innerText.includes(" + JSON.stringify(text) + ")"));
  const choose = n => click("#rows button .num", n);
  async function size(width) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
    assert.ok(await evaluate("[...document.querySelectorAll('button,code,section')].every(n=>!n.clientWidth||n.scrollWidth<=n.clientWidth+1)"));
  }
  await visit(check.html);
  await see("hash", check.report_sha256);
  await see("takeaway", "登记文件已经收齐");
  await see("detail", "来件 2 · 单看此件，原回执和历史一致");
  await see("detail", "来件 4 · 与原快照在 v3 冲突");
  assert.ok(await evaluate("!document.getElementById('ticket')"));
  await size(1280);
  await click("#stages button", "首批到件");
  await see("detail", "有 1 份已登记的快照未收到");
  await see("detail", "补件后的判断为同版内容冲突");
  await size(320);
  await choose("01");
  await see("detail", "原请求的第 2 版已提交");
  await see("detail", "相同副本只算一件");
  const original = await file("ticket-01.json");
  await download("下载两次判断的工单", "ticket-01.json", original, 0, "first.json", "#ticket");
  await click("#stages button", "补件后");
  await see("detail", "沿用上批调查");
  await download("下载两次判断的工单", "ticket-01.json", original, 0, "same.json", "#ticket");
  await click("#language", "English");
  await choose("03");
  await see("detail", "matches the starting state");
  await click("#detail summary", "Compare files and digests");
  await see("detail", last.rows[2].original);
  await click("#path summary", "Tools used in this round");
  await see("path", "rp_evi_reconcile");
  await size(320);
  await download("Download both decisions", "ticket-03.json", await file("ticket-03.json"), 0, "third.json", "#ticket");
  await click("#filter", "Pending only");
  assert.equal(await evaluate("document.querySelectorAll('#rows button').length"), 2);
  await choose("04");
  await see("detail", "authorized custodian");
  await size(390);
  await download("Download full report", "report.json", report, 0, "report.json", "#download");

  // A late unlisted capture must invalidate the earlier download even in the history view.
  const single = join(saved.received, "case-02");
  const args = ["--case", single, JSON.parse(report).case_pins[1]];
  const query = run(0, "ask", ...args, "--out", join(scratch, "one"));
  const good = join(saved.received, "file-02", "snapshot.json");
  const late = join(saved.received, "file-04", "snapshot.json");
  const pin = createHash("sha256").update(await readFile(good)).digest("hex");
  const offer = run(0, "offer", "--request", join(query.folder, "request.json"), query.request_sha256,
    "--allow-row", "1", "--candidate", good, pin, "--out", join(scratch, "reply"));
  const changed = run(2, "review", ...args, "--register", join(offer.folder, "register.json"),
    offer.register_sha256, "--file", good, "--later", late, "--out", join(scratch, "changed"));
  await visit(changed.html);
  await see("detail", "先核对补件清单");
  await click("#stages button", "首批到件");
  await see("takeaway", "现已转为待查 01");
  await see("rows", "补件后须停手");
  await see("detail", "当前须停手");
  assert.ok(await evaluate("!document.querySelector('#ticket, .tag.done')"));
  await size(320);
  await click("#language", "English");
  await see("detail", "On hold now");
  await size(320);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  t.diagnostic("RPF-627 config inbox · 2 deliveries, 1 copy, 2 holds, 4 exact downloads, offline");
}
