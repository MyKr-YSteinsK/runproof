import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { respondContext } from "../community/openjiuwen/examples/refund_context.mjs";

const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const pin = value => digest(JSON.stringify(value));

function checkIndependentFrames(original, measured) {
  const rule = "example-memory-retry";
  const steps = original.programs[0].rows[3].test.steps;
  const history = steps.slice(0,3).map(s => ({prompt:s.paper.questions[0], reply:s.response.answers[0]}));
  const current = steps[3].paper.questions[0];
  const line = (history, token) => {
    const prompt = {messages:{current,history},schema:"runproof-refund-context-question/v1",ticket:pin(token)};
    return Buffer.from(JSON.stringify({prompt,prompt_sha256:pin(prompt)}));
  };
  const seen = new Set();
  const actual = (prefix,token) => JSON.parse(respondContext(line(prefix,token),rule,seen)).reply;
  for (const [i,prefix] of [history,[]].entries()) {
    const result = actual(prefix,i);
    assert.equal(result.input_sha256,measured.runs[i].steps.at(-1).response.input_sha256);
    assert.equal(result.answer.action,i ? "state" : "retry");
  }
  assert.throws(() => actual(history,0));
  assert.throws(() => actual(history.slice(1),2));
  const changed = structuredClone(history);
  changed[0].reply.action = "state";
  assert.throws(() => actual(changed,3));
  assert.throws(() => actual([...history].reverse(),4));
  assert.throws(() => actual([{...history[0],result:"BLOCKED"},...history.slice(1)],5));
  assert.equal(seen.size,2);
}

export async function checkDeskContext(t, fixture) {
  const { scratch, root, runRelay, until, tab } = fixture;
  const { page, evaluate, visit, events } = tab;
  const input = refundCaseFixture(fixture);
  const sample = runRelay(2,"-m","ci.test_refund_case","--walk",input.folder,input.case_sha256,
    "desk-context","--out",join(scratch,"同题复测"));
  assert.equal(sample.new_refund_attempts + sample.provider_requests,0);
  assert.deepEqual(sample.report.target.at,[4,4]);
  assert.equal(sample.report_sha256,digest(await readFile(join(sample.folder,"report.json"))));
  const source = await readFile(join(sample.folder,"coach.json"));
  assert.equal(sample.report.target.coach_sha256,digest(source));
  const [a,b] = sample.report.measurements;
  assert.deepEqual([a.summary.finding,b.summary.finding],["HISTORY","SAME"]);
  assert.equal(sample.report.comparison.retry_removed_here,true);
  checkIndependentFrames(JSON.parse(source),a);

  // Exercise the real two-way pipe, including EOF in both directions.
  const child = spawnSync(process.execPath,["community/openjiuwen/examples/refund_consult_pair.mjs","--context",
    process.env.RPF209_PYTHON,sample.folder,sample.report_sha256,join(scratch,"先改道"),"by-evidence","--json"],
    {cwd:root,encoding:"utf8",windowsHide:true,timeout:45000});
  assert.ifError(child.error);
  assert.equal(child.status,2,child.stderr || child.stdout);
  const early = JSON.parse(child.stdout);
  assert.equal(early.streamed_this_command,10);
  assert.equal(early.report.measurements[0].participant.engine,"node");
  assert.equal(early.report.measurements[0].summary.finding,"EARLIER");

  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:860,deviceScaleFactor:1,mobile:false});
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const press = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown" ? "\r" : "",
    });
  };
  await size(1320);
  await visit(pathToFileURL(sample.page).href);
  await until("same exact question",() => evaluate("!!document.getElementById('ctxInspect')"));
  assert.match(await text("h1"),/去掉前文后/);
  assert.match(await text(".cx-paths"),/第 5 步.*再退一次.*已拦截[\s\S]*报告回滚.*有证据支持/);
  assert.match(await text("#ctxPick00"),/再退一次[\s\S]*已拦截 × 2/);
  await press("#ctxTurn2");
  assert.match(await text(".cx-proof"),/原调查第 4 步/);
  await press("#ctxPick01");
  assert.equal(await evaluate("document.activeElement.id"),"ctxPick01");
  assert.match(await text(".cx-proof"),/0 轮前文.*原编号/);
  await press("#ctxPick02");
  assert.match(await text(".cx-proof"),/0 轮前文.*新编号/);
  await press("#ctxPass1");
  await press("#ctxTheme");
  await press("#ctxLang");
  assert.equal(await evaluate("getComputedStyle(document.documentElement).colorScheme"),"dark");
  assert.match(await text(".cx-proof"),/Alternate ID/);
  for (const [pin,expected] of [[sample.report_sha256,"matched"],[sample.report.target.coach_sha256,"unverified"]]) {
    await evaluate("{const input=document.getElementById('ctxExpected');input.value=" + JSON.stringify(pin) +
      ";input.dispatchEvent(new Event('input'))}");
    await press("#ctxVerify");
    await until("independent pin " + expected,() => evaluate("document.querySelector('.cx-audit [role=status]').dataset.state===" +
      JSON.stringify(expected)));
    await press("#ctxPick00");
    await press("#ctxLang");
    assert.equal(await evaluate("document.getElementById('ctxExpected').value"),pin);
    assert.equal(await text(".cx-audit [role=status]"),"");
  }
  await press(".cx-inspect summary");
  for (const width of [1150,951,950,640,360,320]) {
    await size(width);
    assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"),"overflow " + width);
  }
  await visit(pathToFileURL(early.page).href + "#en");
  await until("earlier divergence", () => evaluate("document.getElementById('ctxFinding')?.innerText.includes('before this question')"));
  assert.equal(await evaluate("document.querySelectorAll('.cx-trace button').length"),3);
  assert.equal(await evaluate("document.getElementById('ctxExpected').value"),"");
  assert.match(await text("#ctxPick00"),/Step 3 · Check transaction[\s\S]*Replay stopped × 2/);
  assert.doesNotMatch(await text(".cx-proof"),/Can continue/);
  assert.match(await text("#ctxInspect"),/No later material supplied/);
  await press("#ctxVerify");
  await until("early proof",() => evaluate("!!document.querySelector('.cx-audit [data-state=matched]')"));
  const split = runRelay(2,"-m","demo.refund_walk","desk-context","--reuse",sample.folder,sample.report_sha256,
    "--rule","receipts-first","--rule","by-evidence","--out",join(scratch,"第二组提前改道"),"--json");
  await visit(pathToFileURL(split.page).href);
  await until("highlight B's actual split",() => evaluate("document.getElementById('ctxFinding')?.innerText.startsWith('B · ')"));
  assert.match(await text(".cx-intro p"),/B · 第 3 步.*查回执.*查交易/);
  assert.match(await text(".cx-verdict"),/B · 第 3 步 · 查交易 · 改道停测/);
  assert.doesNotMatch(await text(".cx-verdict"),/没再提议重发/);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-668 · same input, serial Node exchange, step 3 divergence, saved pins, keyboard and 320px");
}
