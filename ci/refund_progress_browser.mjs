import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

export async function checkRefundProgress(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, visit, click, events } = tab;
  const tool = join(root, "community/openjiuwen/review_cutoff.py");
  const prepare = cap => runPython(2, tool, "practice", "--approved-minor", String(cap), "--out", join(scratch, "cap" + cap));
  const initial = prepare(4999), other = prepare(5000);
  const anchor = ["--expect-start-sha256", initial.start_sha256];
  const first = ["--folder", initial.folder, ...anchor];
  const latest = receipt => ["--folder", receipt.folder, ...anchor, "--expect-progress-sha256", receipt.progress_sha256];
  const supply = (name, source = initial) => ["--original", join(source.originals, name + ".json")];
  const previous = supply("previous"), current = supply("current");
  const prior = await readFile(join(initial.folder, "audit.json"));
  const rejected = join(scratch, "rejected");
  const mixed = runPython(3, tool, "resume", ...first, ...previous, ...supply("journal", other), "--out", rejected);
  assert.equal(mixed.reason, "UNREQUESTED_ORIGINAL");
  assert.equal(mixed.input_number, 2);
  await assert.rejects(readFile(rejected), { code: "ENOENT" });

  const partial = runPython(2, tool, "resume", ...first, ...previous, ...current, "--out", join(scratch, "two"));
  assert.deepEqual(partial.remaining, { journal: initial.journal_sha256 });
  assert.deepEqual(partial.issues, []);
  const saved = await readFile(join(partial.folder, "progress.json"));
  await visit(pathToFileURL(partial.html).href);
  await until("exact remaining journal", () => evaluate("document.querySelector('aside .notice code')?.innerText")
    .then(text => text === initial.journal_sha256));
  assert.match(await evaluate("document.body.innerText"), /财务流水保管人/);
  assert.match(await evaluate("document.querySelector('h1').innerText"), /还缺 1 份原件/);
  await evaluate("document.querySelector('#english').focus()");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: " ", code: "Space", windowsVirtualKeyCode: 32 });
  }
  await until("keyboard language switch", () => evaluate("document.querySelector('#english').checked"));
  assert.match(await evaluate("document.body.innerText"), /Missing originals prevent an all-clear/);
  const missingPin = runPython(3, tool, "resume", "--folder", partial.folder, ...anchor, ...supply("journal"), "--out", rejected);
  assert.equal(missingPin.reason, "PROGRESS_PIN_REQUIRED");
  const final = runPython(2, tool, "resume", ...latest(partial), ...supply("journal"), "--out", join(scratch, "all"));
  assert.deepEqual(final.remaining, {});
  assert.equal(final.over_cap[0].excess_minor, 1);
  assert.deepEqual(Object.keys(final.last_checks).sort(), ["delivery", "journal"]);
  assert.deepEqual(runPython(2, tool, "verify-progress", ...latest(final)), final);
  assert.deepEqual(await readFile(join(initial.folder, "audit.json")), prior);
  assert.deepEqual(await readFile(join(partial.folder, "progress.json")), saved);
  await visit(pathToFileURL(final.html).href);
  await until("still review after receipt", () => evaluate("document.querySelector('h1')?.innerText.includes('原件已收齐')"));
  assert.deepEqual(await evaluate("[...document.querySelectorAll('ol a')].map(a=>a.getAttribute('href'))"),
    ["step-00/index.html", "step-01/index.html", "step-02/index.html"]);
  await click("ol li:last-child summary", "本步核对顺序");
  for (const width of [1280, 390, 320]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 820, deviceScaleFactor: 1, mobile: false });
    for (const label of ["English", "简体中文"]) {
      await click("header label", label);
      const english = label === "English";
      assert.match(await evaluate("document.querySelector('h1').innerText"), english ? /review still needed/ : /账目仍需核对/);
      assert.match(await evaluate("document.body.innerText"), english ? /Excess ¥0\.01/ : /超出 ¥0\.01/);
      assert.match(await evaluate("document.querySelector('ol li:last-child details').innerText"), /rp_evi_reconcile/);
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
    }
  }
  await click("article a", "打开最新调查和原行");
  await until("inspect original rows", () => evaluate("location.href.endsWith('/step-02/index.html') && document.body?.innerText.includes('ORDER7')"));
  await click("aside a", "查看原调查和原始行号");
  await until("original double-export review", () => evaluate("location.href.endsWith('/step-02/registered/index.html') && document.body?.innerText.includes('R1')"));
  const clean = runPython(0, tool, "resume", "--folder", other.folder, "--expect-start-sha256", other.start_sha256,
    ...supply("journal", other), ...previous, ...current, "--out", join(scratch, "consistent"));
  assert.equal(clean.writes_authorized, false);
  await visit(pathToFileURL(clean.html).href);
  await until("unchanged cap control", () => evaluate("document.querySelector('h1')?.innerText.includes('核对范围内未见差异')"));
  assert.match(await evaluate("document.body.innerText"), /客户是否到账仍须另查/);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-618 retained journal request, mixed rejection, one cent held, exact cap, keyboard, 1280/390/320, network 0");
}
