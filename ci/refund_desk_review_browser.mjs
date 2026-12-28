import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";

export async function checkDeskReview(t, context) {
  const { scratch, tab, runRelay, until } = context;
  const { visit, evaluate, page, events } = tab;
  const item = refundCaseFixture(context);
  const folder = join(scratch, "收到的交接");
  const data = runRelay(2, "-m", "ci.test_refund_case", "--walk", item.folder, item.case_sha256,
    "desk-review", "--out", folder);
  assert.equal(data.new_refund_attempts, 0);
  assert.equal(data.rebuilt, 1);
  const report = JSON.parse(await readFile(join(folder, "review.json"), "utf8"));
  assert.deepEqual(data.report, report);
  assert.equal(report.counts.differences, 1);
  assert.equal(report.counts.needs_review, 2);
  assert.equal(report.entries[6].copy_of, 2);
  assert.equal(report.schema, "runproof-desk-review/v2");
  assert.equal(report.claims[report.entries[2].path].posted.verdict, "UNKNOWN");
  assert.equal(report.claims[report.entries[1].path].rolled_back.verdict, "SUPPORTED");
  assert.equal(data.customer_settlement_verified, false);

  const key = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
        nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
    }
  };
  const fits = () => evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth");
  for (const [file, width, terms] of [
    ["index.html", 320, ["同一问收到不同答复", "拒绝提供", "#07 副本", "已回滚", "尚未查账"]],
    ["english.html", 1280, ["One question, different answers", "Declined", "#07 copy", "Rolled back", "No ledger check"]],
  ]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    await visit(pathToFileURL(join(folder, file)).href);
    await until("desk review " + file, () => evaluate("!!document.getElementById('p7')"));
    const text = await evaluate("document.body.innerText");
    for (const term of terms) assert.ok(text.includes(term), term);
    assert.ok(await fits());
    assert.equal(await evaluate("document.querySelectorAll('.route.hold').length"), 2);
    assert.equal(await evaluate("document.querySelectorAll('.route.past').length"), 3);
    await key('.answers a[href="#p3"]');
    await until("decline position", () => evaluate("location.hash==='#p3'"));
    const route = ".route.hold:has(#p3)";
    await key(route + " details:has(> ul) summary");
    const claims = await evaluate("Array.from(document.querySelectorAll('" + route +
      " details[open] li'), row => row.innerText)");
    assert.equal(claims.length, 6);
    assert.equal(claims.filter(line => /证据不足|Not established/.test(line)).length, 5);
    assert.ok(claims.some(line => /没有这项授权|Not authorized/.test(line)));
    assert.ok(await fits());
    await key(route + " details:has(> .steps) summary");
    assert.ok(await evaluate("document.body.innerText.includes(" + JSON.stringify(report.entries[2].handoff_sha256) + ")"));
    assert.ok(await evaluate("document.body.innerText.includes('--select 3')"));
    assert.ok(await fits());
  }
  assert.deepEqual(events.filter(e => e.method === "ExternalRequest"), []);
  t.diagnostic("RPF-647 same question · one disagreement, two pending paths and one copy");
}
