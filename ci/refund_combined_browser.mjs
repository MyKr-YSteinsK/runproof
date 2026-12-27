import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

export async function checkCombinedRefunds(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, visit, click, events } = tab;
  const tool = join(root, "community/openjiuwen/review_cutoff.py");
  const run = (name, code) => runPython(code, tool, "split-example", "--scenario", name, "--out", join(scratch, name));
  const result = run("swapped", 2);
  const verification = ["verify-combined", "--folder", result.folder, "--expect-start-sha256", result.start_sha256,
    "--expect-home-sha256", result.home_sha256, "--expect-partner-sha256", result.partner_sha256,
    "--expect-combined-sha256", result.combined_sha256];
  assert.deepEqual(runPython(2, tool, ...verification), result);
  assert.equal(result.differing_rows, 5);
  assert.deepEqual(result.new_issues, ["PREVIOUS_EXPORT", "CURRENT_EXPORT"]);
  const report = JSON.parse(await readFile(join(result.folder, "combined.json")));
  assert.deepEqual(report.home.issues, []);
  assert.deepEqual(report.partner.issues, []);
  const url = pathToFileURL(result.html).href;
  async function openReport() {
    await visit(url);
    await until("combined refund report", () => evaluate("document.querySelector('h1')?.innerText.includes('5 行请求号不符')"));
  }
  await openReport();
  assert.match(await evaluate("document.body.innerText"), /5 行差异涉及 2 个回执号/);
  assert.equal(await evaluate("document.querySelectorAll('tr.new').length"), 5);
  assert.deepEqual(await evaluate("[...document.querySelectorAll('tbody tr')].map(row=>" +
    "[...row.querySelectorAll('code')].map(el=>el.innerText))"), [["Q2", "Q1"], ["Q1", "Q2"],
    ["Q2", "Q1"], ["Q2", "Q1"], ["Q1", "Q2"]]);
  await evaluate("document.querySelector('summary').focus()");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  await until("expand both handoff hashes", () => evaluate("document.querySelector('details')?.open"));
  const hashes = await evaluate("[...document.querySelectorAll('dd code')].map(x=>x.innerText)");
  assert.deepEqual(hashes, [result.start_sha256, result.home_sha256, result.partner_sha256, result.progress_sha256]);
  for (const width of [1280, 390, 320]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 840, deviceScaleFactor: 1, mobile: false });
    for (const label of ["English", "简体中文"]) {
      await click("header label", label);
      const english = label === "English";
      const body = await evaluate("document.body.innerText");
      assert.match(body, english ? /5 request mismatches/ : /5 行请求号不符/);
      assert.match(body, english ? /linked to Q2 in the export and Q1 in the journal/ : /Q2 名下，流水对应的却是 Q1/);
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
    }
  }
  for (const [selector, name, end, marker] of [
    [".sources a", "甲方原记录", "/home/index.html", "还缺 1 份原件"],
    [".sources a", "乙方原记录", "/partner/index.html", "还缺 2 份原件"],
    ["article a", "查看接收进度和原件要求", "/progress/index.html", "原件已收齐，账目仍需核对"],
    ["aside a", "查看两版导出和流水原行", "/progress/step-02/index.html", "R2"],
  ]) {
    await click(selector, name);
    await until(name, () => evaluate("location.href.endsWith(" + JSON.stringify(end) +
      ") && document.body?.innerText.includes(" + JSON.stringify(marker) + ")"));
    await openReport();
  }
  const control = run("same", 0);
  assert.equal(control.differing_rows, 0);
  assert.equal(control.writes_authorized, false);
  const journal = task => readFile(join(task.folder, "partner/step-01/journal.json"));
  assert.deepEqual(await journal(result), await journal(control));
  await visit(pathToFileURL(control.html).href);
  await until("unchanged scope", () => evaluate("document.querySelector('h1')?.innerText.includes('核对范围内未见差异')"));
  assert.match(await evaluate("document.body.innerText"), /客户是否到账仍须另查/);
  assert.equal(await evaluate("document.querySelectorAll('tr.new').length"), 0);
  // A result page alone is insufficient when one of the received histories is edited.
  await writeFile(join(result.folder, "partner/index.html"), "OK");
  assert.equal(runPython(3, tool, ...verification).reason, "PARTNER_PROGRESS_PAGE");
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-619 two histories, five changed rows, clean control, rejected edit, 1280/390/320, network 0");
}
