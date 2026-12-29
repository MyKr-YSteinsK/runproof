import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

function controls(tab, runPython) {
  const run = (...args) => runPython(2, "-m", "demo.evidence_choice", ...args, "--json");
  const { page, evaluate, click } = tab;
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText.trim()");
  const press = async selector => click(selector, await text(selector));
  const width = async value => {
    await page("Emulation.setDeviceMetricsOverride", { width: value, height: 840, mobile: false, deviceScaleFactor: 1 });
    assert.equal(await evaluate("innerWidth"), value);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  };
  return { run, text, press, width };
}

export async function checkReadingExercise(t, { scratch, tab, until, runPython }) {
  const { run, text, press, width } = controls(tab, runPython);
  const trial = run("practice", "--review", "--out", join(scratch, "independent reading"));
  assert.equal(trial.provider_requests, 0);
  assert.equal(trial.recorded_requests, 36);
  const report = JSON.parse(await readFile(join(trial.folder, "report.json")));
  const { page, events, visit, evaluate, click, download, browser } = tab;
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

export async function checkCitations(t, { scratch, tab, until, runPython }) {
  const { run, text, press, width } = controls(tab, runPython);
  const { page, events, visit, evaluate, download, browser } = tab;
  const trial = run("practice", "--cite", "--out", join(scratch, "review by passage"));
  assert.equal(trial.provider_requests, 0);
  assert.equal(trial.recorded_requests, 32);
  const report = JSON.parse(await readFile(join(trial.folder, "report.json")));
  const row = report.rows[9];
  await page("Network.enable");
  await visit(trial.page);
  await until("choose a passage", () => evaluate("document.querySelector('#case')?.value === '10'"));
  assert.ok(await evaluate("document.querySelector('#readings').hidden && !document.querySelector('blockquote')"));
  await press("#C2");
  assert.match(await text("#yourClue"), /缺少关键词/);
  await press("#C1");
  assert.match(await text("#facts"), /读取 1\/1 · 缺件 0 · MATCH/);
  await press('#methods [data-value="source"]');
  assert.match(await text("#why"), /现场封存.*A1.*另一次退款/);
  assert.match(await text("#facts"), /读取 0\/1 · 缺件 1 · SKIPPED/);
  const selection = [trial.report_sha256, row.readings.quote.wire, row.readings.source.wire, "C1", "source", 3];
  const bytes = Buffer.from(JSON.stringify({
    at: 3, marked_clue: true, marks: row.readings.source.marks, method: "source", number: 10,
    outcome: "missed", proposal: "C1", reason: "COMPETING_CLAIMS", report_sha256: trial.report_sha256,
    result: row.worlds[0].options[0], schema: "runproof-citation-receipt/v1",
    selection_sha256: createHash("sha256").update(JSON.stringify(selection)).digest("hex")
  }));
  const pin = createHash("sha256").update(bytes).digest("hex");
  const name = "cite-10-source-" + pin.slice(0, 12) + ".json";
  const receipt = await download("下载选择记录", name, bytes, 0, name, "#save");
  assert.equal(await text("#pin"), pin);
  assert.equal(await text("#cmd"), "python -E -S -B -X utf8 -m demo.evidence_choice verify-choice .local/" + name + " " + pin);
  assert.equal(run("verify-choice", receipt, pin).choice.outcome, "missed");
  await press('#methods [data-value="fact"]');
  assert.equal(await text("#cmd"), "");
  assert.match(await text("#prompt"), /A 的申请号.*RF-08/);
  assert.ok(await evaluate("document.querySelector('#save').hidden && document.querySelector('#files').hidden"));
  await press('#replies [data-value="copied"]');
  assert.match(await text("#facts"), /补问 1 次.*读取 0.*SKIPPED/);
  await press('#replies [data-value="record"]');
  assert.match(await text("#why"), /RF-03.*排除了 A/);
  assert.match(await text("#decision"), /只打开 C/);
  const audit = await evaluate("JSON.parse(document.querySelector('#data').textContent).disputes.rows[9][3][0]");
  assert.equal(audit.queries, 1);
  assert.deepEqual(audit.steps.map(s => [s.action, s.position]), [["ask", 0], ["pick", 3]]);
  assert.equal(audit.steps[0].candidate, 1);
  const joint = [trial.report_sha256, row.readings.quote.wire, row.readings.source.wire, "C1", "fact", 3, audit];
  const documentBytes = Buffer.from(JSON.stringify({
    at: 3, audit, method: "fact", number: 10, outcome: "matched", proposal: "C1", reason: "CORROBORATED",
    report_sha256: trial.report_sha256, result: row.worlds[0].options[3], schema: "runproof-dispute-receipt/v1",
    selection_sha256: createHash("sha256").update(JSON.stringify(joint)).digest("hex")
  }));
  const seal = createHash("sha256").update(documentBytes).digest("hex");
  const file = "cite-10-fact-" + seal.slice(0, 12) + ".json";
  const picked = await download("下载选择记录", file, documentBytes, 0, file, "#save");
  assert.equal(await text("#pin"), seal);
  const verified = run("verify-choice", picked, seal).choice;
  assert.deepEqual(verified.audit, audit);
  assert.equal(verified.status, "MATCH");
  await press('#locations [data-value="0"]');
  assert.match(await text("#facts"), /读取 1.*WRONG_FILE/);
  assert.equal(await text("#cmd"), "");
  await press('#replies [data-value="contrary"]');
  assert.match(await text("#facts"), /读取 0.*SKIPPED/);
  await press("#next");
  assert.equal(await text("#prompt"), "");
  await press("#joint");
  await press("#A2");
  assert.match(await text("#prompt"), /C 的留存时点/);
  await width(320);
  await press("#language");
  await press('#replies [data-value="record"]');
  assert.match(await text("#why"), /Before commit/);
  assert.match(await text("#facts"), /Lookups 1.*Reads 1.*MATCH/);
  await width(1024);
  await press("#language");
  await press("#reset");
  await press("#C1");
  await press('#methods [data-value="quote"]');
  assert.equal(await text("#cmd"), "");
  await press('#locations [data-value="0"]');
  assert.match(await text("#outcome"), /拒收/);
  await press("#flip");
  assert.equal(await text("#changeInfo"), "只有 B 的说明改了，请重新选。");
  assert.equal(await text("#decision"), "");
  await press("#C1");
  assert.match(await text("#facts"), /SKIPPED/);
  await press('#methods [data-value="off"]');
  assert.match(await text("#outcome"), /碰巧/);
  await press('#locations [data-value="2"]');
  assert.match(await text("#facts"), /WRONG_FILE/);
  await width(390);
  await press("#language");
  assert.equal(await evaluate("document.querySelectorAll('.note small').length"), 6);
  await press("#studyName");
  await width(320);
  await press("#reset");
  assert.ok(await evaluate("document.querySelector('#result').hidden && !document.querySelector('details[open], blockquote')"));
  assert.equal(await text("#count"), "0 of 16 tried");
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  t.diagnostic("RPF-650 · same notes, different reasons, exact file and offline replay");
  t.diagnostic("RPF-653 · one disputed field, one separate register, no automatic switch");
}
