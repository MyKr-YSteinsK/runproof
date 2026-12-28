import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

export async function checkClaimReplay(t, { scratch, tab, until, runPython }) {
  const run = (...args) => runPython(2, "-m", "demo.evidence_choice", ...args, "--json");
  const trial = run("practice", "--contrast", "--out", join(scratch, "duplicate claims"));
  assert.equal(trial.provider_requests, 0);
  assert.equal(trial.recorded_requests, 24);
  const report = JSON.parse(await readFile(join(trial.folder, "report.json")));
  const { page, events, visit, evaluate, click, download, browser } = tab;
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText.trim()");
  const press = async selector => click(selector, await text(selector));
  const width = async value => {
    await page("Emulation.setDeviceMetricsOverride", { width: value, height: 820, mobile: false, deviceScaleFactor: 1 });
    assert.equal(await evaluate("innerWidth"), value);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  };
  await page("Network.enable");
  await visit(trial.page);
  await until("closed evidence cabinets", () => evaluate("document.querySelector('#progress')?.textContent.includes('0/24')"));
  assert.equal(await text("#modelText"), "");
  await press('[data-pos="2"]');
  assert.equal(await text("#observed"), "MATCH");
  assert.match(await text("#headline"), /碰巧拿对/);
  await click('[data-at="3"]', "C");
  assert.equal(await text("#observed"), "WRONG_FILE");
  const row = report.rows[1];
  const bytes = Buffer.from(JSON.stringify({
    at: 3, guarded: false, number: 2, outcome: "unsupported", proposed: 2,
    question_sha256: row.question_sha256, report_sha256: trial.report_sha256,
    result: row.worlds[1].options[2], schema: "runproof-claim-pick/v1"
  }));
  const pin = createHash("sha256").update(bytes).digest("hex");
  const name = "pick-2-" + pin.slice(0, 12) + ".json";
  const receipt = await download("保存这次选择", name, bytes, 0, name, "#save");
  assert.equal(await text("#receipt"), pin);
  assert.equal(await text("#command"), "python -E -S -B -X utf8 -m demo.evidence_choice verify-choice .local/" + name + " " + pin);
  const checked = run("verify-choice", receipt, pin);
  assert.equal(checked.choice.status, "WRONG_FILE");
  assert.equal(checked.choice.outcome, "unsupported");
  assert.equal(checked.choice.reads, 1);
  assert.equal(checked.provider_requests, 0);
  await press("#guard");
  assert.equal(await text("#observed"), "SKIPPED");
  assert.match(await text("#fact"), /读取 0\/1/);
  assert.equal(await text("#command"), "");
  await click("#next", "补一条线索");
  assert.equal(await text("#modelText"), "");
  await press('[data-pos="2"]');
  assert.equal(await text("#observed"), "MATCH");
  await click("#lang", "English");
  assert.equal(await text("#headline"), "Clue and original agree");
  await click('[data-at="0"]', "Absent");
  assert.equal(await text("#headline"), "Right clue, wrong contents");
  await width(320);
  await click("#next", "Swap the clue");
  await press('[data-pos="3"]');
  assert.equal(await text("#observed"), "MATCH");
  await press("#grid summary");
  await press('[data-cost="4"]');
  assert.equal(await text(".policy:nth-last-child(2) > :last-child .mono"), "24");
  assert.equal(await text(".policy:last-child > :last-child .mono"), "0");
  await width(320);
  await width(1280);
  await click("#reset", "Start over");
  assert.equal(await text("#progress"), "Tried 0/24");
  for (const id of ["command", "receipt", "modelText", "observed", "headline", "fact"]) {
    assert.equal(await text("#" + id), "");
  }
  assert.ok(await evaluate("document.querySelector('#result').hidden && !document.querySelector('details[open], .picks [aria-pressed=true]')"));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  t.diagnostic("RPF-643 · same proposal, different deposit, zero reads on duplicate, independent download replay");
}
