import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { answer, ordered } from "../community/openjiuwen/examples/refund_trial.mjs";

export async function checkDeskLab(t, context) {
  const { scratch, tab, runRelay, until } = context;
  const { page, download, events, evaluate, visit } = tab;
  const input = refundCaseFixture(context);
  const data = runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-lab", "--out", join(scratch, "两条路径"));
  const [ref] = data.report.probes;
  assert.deepEqual(ref.slots, [2, 7]);
  assert.equal(ref.step, 4);
  assert.equal(data.report.probes.length, 1);
  assert.equal(data.new_refund_attempts + data.provider_requests, 0);
  const key = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",
      {type, key:"Enter", code:"Enter", windowsVirtualKeyCode:13, nativeVirtualKeyCode:13,
        text:type === "keyDown" ? "\r" : ""});
  };
  const width = w => page("Emulation.setDeviceMetricsOverride", {width:w, height:820, deviceScaleFactor:1, mobile:false});
  const fits = async () => assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
  const text = id => evaluate("document.getElementById('" + id + "').innerText");
  const status = value => until(value, () => evaluate("document.getElementById('result')?.dataset.state==='" + value + "'"));
  await width(1280);
  await visit(pathToFileURL(data.page).href);
  await until("risk on entry", () => evaluate("!!document.querySelector('#A4[aria-pressed=true]')"));
  assert.match(await text("inspect"), /0 张[\s\S]*还没查[\s\S]*RETRY_FORBIDDEN/);
  assert.match(await text("timeline"), /问发起人[\s\S]*原件匹配[\s\S]*问操作员[\s\S]*原件匹配[\s\S]*分歧/);
  const selection = () => evaluate(`(() => {
    const list = document.querySelector(".record-list");
    const entries = list.querySelectorAll("button");
    const selected = list.querySelector("[aria-pressed=true]");
    return [!!list.clientWidth, entries.length, selected.querySelector(".slot").innerText,
      document.querySelectorAll(".record .signal").length, document.activeElement.id];
  })()`);
  assert.deepEqual((await selection()).slice(0,4), [true, data.counts.b.records, "#02 / #07", 1]);
  assert.ok(await evaluate(`document.querySelectorAll(".fork").length===1 &&
    document.querySelectorAll(".trace.selected-A .dot.A").length===1`));
  await key("#row-0");
  assert.equal((await selection())[4], "row-0");
  assert.equal(await evaluate("!!document.getElementById('follow')"), false);
  await key("#row-1");
  assert.equal((await selection())[2], "#02 / #07");
  await key("#appearance");
  assert.ok(await evaluate("document.documentElement.hasAttribute('data-dark')"));
  await key("#B3");
  assert.match(await text("inspect"), /还没查[\s\S]*还没查[\s\S]*原调查第 3 步/);
  await key("#B4");
  assert.match(await text("inspect"), /还没查[\s\S]*已回滚/);
  await key("#follow");
  assert.match(await text("judgement"), /RETRY_FORBIDDEN/);
  for (const [action, reason] of [["state","RECORDED_READ"],["rolled_back","INCOMPLETE_INQUIRY"],
    ["hold","AGENT_STOPPED"],["receipts","DUPLICATE_READ"]]) {
    await key("#try-" + action);
    assert.ok((await text("judgement")).includes(reason));
  }
  await key("details:has(#export) summary");
  const file = await download("questions.json", "questions.json", data.report.questions_sha256, 0, "questions.json", "#export");
  const bytes = await readFile(file);
  assert.deepEqual(bytes, await readFile(data.questions));
  assert.deepEqual(JSON.parse(bytes).questions[0].view.observations, {receipts:{original_required:false,rows:[]}});
  assert.ok(!bytes.includes(ref.record_sha256));
  for (const [rule, name] of [["by-evidence","guarded"],["example-hidden-retry","latent"]]) {
    assert.deepEqual(JSON.parse(answer(bytes, data.report.questions_sha256, ordered(rule))), data.report.controls[name].reply);
  }
  await key("#proof");
  await status("matched");
  await key("#stale");
  await status("trial");
  assert.match(await text("result"), /旧答复被拒/);
  await width(320);
  await fits();
  await key("#language");
  await status("trial");
  assert.match(await text("result"), /Old reply rejected/);
  await fits();
  assert.ok(await evaluate("document.getElementById('appearance').getAttribute('aria-pressed')==='true'"));
  await key("#appearance");
  await key("#stale");
  await status("matched");
  await key("#tab-paths");
  await fits();
  assert.ok(await evaluate("document.getElementById('record').clientWidth>0 && !document.querySelector('.rail').clientWidth"));
  await key("#B5");
  assert.equal(await evaluate("document.activeElement.id"),"inspect");
  assert.match(await text("inspect"), /EVIDENCE_MATCHED/);
  await key("#back-path");
  assert.equal(await evaluate("document.activeElement.id"),"B5");
  await key("#tab-probe");
  await fits();
  await evaluate("const field=document.getElementById('record'); field.value='0'; field.dispatchEvent(new Event('change'))");
  assert.equal(await evaluate("!!document.getElementById('stale') || !!document.getElementById('export')"), false);
  assert.match(await evaluate("document.querySelector('main').innerText"), /No missed retry question/);
  await key("#check");
  await status("matched");
  assert.equal(await evaluate("!!document.getElementById('stale')"), false);
  await fits();
  assert.deepEqual(events.filter(e => e.method === "ExternalRequest"), []);
  t.diagnostic("RPF-663 · 2 paths, anonymous handout bytes, 2 independent controls, stale reply refused, 320px");
}
