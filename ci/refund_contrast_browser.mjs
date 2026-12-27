import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { respond } from "../community/openjiuwen/examples/refund_consult.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

export async function checkRefundContrast(t, context) {
  const { tab, until, runRelay } = context;
  const entry = refundCaseFixture(context);
  const { page, evaluate, events, visit, click, download } = tab;
  const result = runRelay(2, "-m", "ci.test_refund_case", "--contrast", entry.folder, entry.case_sha256);
  assert.equal(result.status, "CONTRAST_SAVED");
  assert.equal(hash(await readFile(join(result.folder, "contrast.json"))), result.contrast_sha256);
  const current = result.comparison;
  assert.deepEqual(current.first, { kind: "choice", step: 2 });
  assert.ok(current.same.conditions && current.same.decision && !current.same.relay);
  assert.equal(current.left.checked.state, "not_read");
  assert.equal(current.right.checked.state, "unavailable");
  assert.ok(result.review && !result.writes_authorized && result.refund_attempts === 0);
  const see = (selector, label) => until(label, () => evaluate(
    "document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(label) + ")"));
  await visit(pathToFileURL(result.html).href);
  await see("h1", "第 2 步");
  await see(".kicker", entry.cell);
  await see(".kicker", "CNY 25.00");
  await see(".focus", "停手");
  await see(".focus", "问维护者");
  await click("#prefix", "收起相同步骤");
  assert.equal(await evaluate("document.querySelectorAll('tbody tr[hidden]').length"), 2);
  await click("#language", "English");
  await see("h1", "Step 2");
  await see(".duo", "State · Not read");
  await see(".duo", "State · Unavailable");
  await click("#prefix", "Show earlier steps");
  for (const width of [320, 390, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  }
  const name = "prompt.json";
  const file = await download("Download question 2", name, result.prompt_sha256, 0, "contrast-prompt.json", "#prompt");
  const question = await readFile(file);
  assert.deepEqual(question, await readFile(join(result.folder, name)));
  const shown = JSON.parse(question);
  assert.deepEqual(shown.view.observations, {});
  assert.equal(shown.view.answers.length, 1);
  assert.equal(respond(question, result.prompt_sha256).action, "ask_operator");
  for (const side of ["left", "right"]) {
    const original = JSON.parse(await readFile(join(result.folder, side, "consult.json")));
    for (const value of [entry.case_sha256, original.nonce, original.original.request, original.steps[1].prompt.session]) {
      assert.ok(!question.includes(value));
    }
  }
  assert.deepEqual(await evaluate("[...document.querySelectorAll('a.trace')].map(a=>a.getAttribute('href'))"),
    ["left/index.html", "right/index.html"]);
  await click(".trace", "Inspect the left inquiry →");
  await see("#title", "本轮判断");
  await see("#metrics", "1/2");
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-631 same intake, step 2 split, isolated reanswer, original hold, network 0");
}
