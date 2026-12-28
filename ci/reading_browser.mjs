import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

export async function checkReadingExercise(t, { scratch, tab, until, runPython }) {
  const run = (...args) => runPython(2, "-m", "demo.evidence_choice", ...args, "--json");
  const trial = run("practice", "--review", "--out", join(scratch, "independent reading"));
  assert.equal(trial.provider_requests, 0);
  assert.equal(trial.recorded_requests, 36);
  const report = JSON.parse(await readFile(join(trial.folder, "report.json")));
  const { page, events, visit, evaluate, click, download, browser } = tab;
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText.trim()");
  const press = async selector => click(selector, await text(selector));
  const width = async value => {
    await page("Emulation.setDeviceMetricsOverride", { width: value, height: 840, mobile: false, deviceScaleFactor: 1 });
    assert.equal(await evaluate("innerWidth"), value);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  };
  await page("Network.enable");
  await visit(trial.page);
  await until("new reading", () => evaluate("document.querySelector('#count')?.textContent.includes('0/18')"));
  assert.ok(await evaluate("document.querySelector('#result').hidden && !document.querySelector('mark')"));
  await press('[data-pos="1"]');
  assert.equal(await text("#observed"), "SKIPPED");
  assert.match(await text("#fact"), /读取 0\/1/);
  assert.match(await text("#reason"), /多份/);
  const row = report.rows[0];
  assert.deepEqual(await evaluate("[...document.querySelectorAll('mark')].map(n=>n.textContent)"),
    row.items.map(item => item.quote));
  await press("#alone");
  assert.equal(await text("#observed"), "MATCH");
  assert.match(await text("#explain"), /碰巧/);
  await click('[data-at="3"]', "C");
  assert.equal(await text("#observed"), "WRONG_FILE");
  assert.match(await text("#fact"), /读取 1\/1 · 缺件 1/);
  const bytes = Buffer.from(JSON.stringify({
    at: 3, number: 1, outcome: "unsupported", proposed: 1, question_sha256: row.question_sha256,
    reason: "UNREVIEWED", report_sha256: trial.report_sha256, result: row.worlds[1].options[1],
    review_sha256: row.review_sha256, reviewed: false, schema: "runproof-reading-receipt/v1"
  }));
  const pin = createHash("sha256").update(bytes).digest("hex");
  const name = "read-1-" + pin.slice(0, 12) + ".json";
  const receipt = await download("下载本次选择", name, bytes, 0, name, "#save");
  assert.equal(await text("#receipt"), pin);
  assert.equal(await text("#command"), "python -E -S -B -X utf8 -m demo.evidence_choice verify-choice .local/" + name + " " + pin);
  const replay = run("verify-choice", receipt, pin);
  assert.equal(replay.choice.status, "WRONG_FILE");
  assert.equal(replay.choice.outcome, "unsupported");
  assert.equal(replay.choice.reads, 1);
  assert.equal(replay.provider_requests, 0);
  await press("#checked");
  assert.equal(await text("#command"), "");
  assert.equal(await text("#observed"), "SKIPPED");
  await press("#flip");
  assert.equal(await text("#advice"), "");
  assert.equal(await text("#reason"), "");
  assert.equal(await evaluate("document.querySelectorAll('[data-changed=true]').length"), 1);
  await press('[data-pos="1"]');
  assert.equal(await text("#observed"), "MATCH");
  await press('[data-at="0"]');
  assert.equal(await text("#observed"), "WRONG_FILE");
  await width(390);
  await press("#language");
  assert.ok(await evaluate("document.querySelectorAll('#files small').length >= 3"));
  await press("#failure summary");
  assert.match(await text("#wrongResult"), /WRONG_FILE/);
  await press('[data-move="1"]');
  assert.match(await text("#wrongResult"), /MATCH/);
  await press("#compare summary");
  await press('[data-fee="4"]');
  assert.equal(await text('[data-method="combined"] td:last-child'), "24");
  assert.equal(await text('[data-method="pass"] td:last-child'), "8");
  await width(320);
  await press('[data-jump="3"]');
  await press('[data-pos="2"]');
  assert.equal(await text("#observed"), "INVALID");
  assert.match(await text("#fact"), /Reads 0\/1/);
  assert.ok(await evaluate("!document.querySelector('mark')"));
  await width(320);
  await press("#alone");
  assert.equal(await text("#observed"), "MATCH");
  await click("#reset", "Start over");
  assert.equal(await text("#count"), "Tried 0/18");
  assert.ok(await evaluate("document.querySelector('#result').hidden && !document.querySelector('details[open], mark')"));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  t.diagnostic("RPF-648 · separate review held competing claims, invalid answers stayed invalid, wrong bytes refused");
}
