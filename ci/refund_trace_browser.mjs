import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

export async function checkRefundTrace(t, { scratch, tab, until, runPython }) {
  const { page, evaluate, events, visit, click } = tab;
  const entry = runPython(0, "-m", "ci.test_refund_trace", "--browser", join(scratch, "原单与流水"));
  const check = JSON.parse(await readFile(join(entry.folder, "trace.json"), "utf8"));
  assert.equal(entry.status, "REVIEW_REQUIRED");
  assert.equal(entry.writes_authorized, false);
  assert.equal(entry.original_hold, true);
  const own = check.after_close[0], other = check.records.substituted.disputed_ids[0];
  assert.notEqual(own, other);
  const show = async () => {
    await visit(pathToFileURL(entry.html).href);
    await until("refund source check", () => evaluate("document.querySelector('#substituted') && !!document.querySelector('#short')"));
  };
  const body = () => evaluate("document.body.innerText");
  await show();
  assert.match(await body(), /查的是第 2 笔，三份材料却都用了第 1 笔的回执/);
  assert.deepEqual(await evaluate("[...document.querySelectorAll('article .status')].map(e=>e.innerText)"),
    ["事后核对相符", "需复核", "需复核"]);
  assert.deepEqual(await evaluate("[...document.querySelectorAll('.compare code')].map(e=>e.innerText)"), [other, own]);
  for (const text of ["当时查不到，停手转人工", "控制器拦下配置写入提议", "重试 0 次",
    "上次导出 第 1 行", "本期导出 第 1, 2 行", "财务流水 第 1, 2 行", "5 行涉及 1 个回执号",
    "审批 ¥24.99", "核算 ¥25.00", "超出 ¥0.01"]) assert.ok((await body()).includes(text), text);
  await evaluate("document.querySelector('summary').focus()");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, code: "Enter", key: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  await until("expand original references", () => evaluate("document.querySelector('details')?.open"));
  for (const value of [check.decision.manifest_sha256, check.decision.events_sha256, "UNKNOWN_PENDING",
    ...Object.values(check.records).map(item => item.anchors.combined)]) assert.ok((await body()).includes(value));
  for (const width of [1280, 390, 320]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    for (const language of ["English", "简体中文"]) {
      await click("header label", language);
      const text = await body();
      for (const line of language === "English"
        ? ["Checking turn 2", "Flagged rows · 5", "Finance journal rows 1, 2", "Over ¥0.01", "original hold"]
        : ["查的是第 2 笔", "流水 第 1, 2 行", "仍须转人工", "超出 ¥0.01"]) assert.ok(text.includes(line), line);
      for (const value of [own, other]) assert.ok(text.includes(value));
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
    }
  }
  for (const [target, label, path, value] of [
    ["substituted", "查导出原行", "progress/step-02/registered/index.html", other],
    ["substituted", "查流水与审批", "progress/step-02/index.html", other],
    ["substituted", "查两份交接", "index.html", "甲方原记录"],
    ["short", "查流水与审批", "progress/step-02/index.html", "¥24.99"],
    ["matched", "查导出原行", "progress/step-02/registered/index.html", own],
  ]) {
    await click("#" + target + " a", label);
    await until("open trace " + target + "/" + path, () => evaluate("location.href.endsWith(" +
      JSON.stringify("/" + target + "/" + path) + ") && document.body?.innerText.includes(" + JSON.stringify(value) + ")"));
    await show();
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-620 shared receipt, approval, original decision, 5 evidence links, 1280/390/320, network 0");
}
