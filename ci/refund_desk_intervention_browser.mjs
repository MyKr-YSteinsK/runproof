import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { deskCoachFixture } from "./refund_desk_coach_browser.mjs";

export async function checkDeskIntervention(t, context) {
  const { scratch, tab, runRelay, until } = context;
  const { page, events, evaluate, visit } = tab;
  const full = await deskCoachFixture(context);
  const run = (...args) => runRelay(2,"-m","demo.refund_walk","desk-coach",...args,"--json");
  const summary = run("--diagnose",full.folder,full.report_sha256,"--out",join(scratch,"原题"));
  const revise = rule => run("--retest",summary.folder,summary.report_sha256,"--program","2",
    "--rule",rule,"--trace-context","--out",join(scratch,rule));
  const twice = revise("example-double-retry"), once = revise("example-memory-retry");
  const runA = twice.report.intervention, runB = once.report.intervention;
  assert.deepEqual(run("--check",twice.folder,twice.report_sha256).report,twice.report);
  assert.equal(twice.new_refund_attempts + twice.provider_requests,0);
  assert.ok(runA.counts.branches > 0);
  assert.equal(runA.counts.retry_again,runA.counts.branches);
  assert.equal(runB.counts.outcomes.SUPPORTED,runA.counts.branches);
  const answers = run => run.calls.filter(c => c.kind !== "RESUMED").map(c => [c.kind,c.turn,c.action]);
  assert.deepEqual(answers(runA),answers(runB));
  const index = runA.rows.findLastIndex(row => row.branch);
  const row = runA.rows[index], fork = row.branch, resumed = fork.steps[1].call;
  assert.equal(twice.report.rows[index].after.continued,"SUPPORTED");
  assert.equal(once.report.rows[index].after.status,"BLOCKED");
  const text = selector => evaluate("document.querySelector("+JSON.stringify(selector)+").innerText");
  const press = async selector => {
    await evaluate("document.querySelector("+JSON.stringify(selector)+").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":"",
    });
  };
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:864,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth && " +
    "[...document.querySelectorAll('button,.it-lines,.it-route,.it-proof,.it-hop,.it-sample,.it-selected,.rg-detail,.rg-rail,.rg-list,.it-menu,pre,main,details[open]')]" +
    ".every(e=>e.scrollWidth<=e.clientWidth+1)");
  const open = async (result,lang="") => {
    await visit(pathToFileURL(result.page).href+lang);
    await until("one-step report",() => evaluate("!!document.querySelector('#itDetail')"));
  };
  await size(1280);
  await open(twice);
  assert.match(await text("h1"),/原程序又提议重发/);
  assert.equal(await evaluate("document.querySelectorAll('#itCalls option').length"),runA.counts.calls);
  await press("#itCase"+index);
  assert.match(await text(".it-lines"),/提议重发[\s\S]*查状态[\s\S]*查状态/);
  assert.match(await text(".it-route"),/已拦截[\s\S]*交易已回滚[\s\S]*交还原程序[\s\S]*再次被拦[\s\S]*另请复核人接手/);
  await press("#itStep1");
  assert.match(await text(".it-lines"),/第一步没有前文/);
  await press("#itStep"+fork.turn);
  const readCall = async n => {
    await press("#itRef"+n);
    assert.equal(await evaluate("document.activeElement.id"),"itCalls");
    assert.equal(await evaluate("document.querySelector('#itCalls').value"),String(n));
    await press("#itRaw summary");
    return JSON.parse(await text("#itRaw pre"));
  };
  const point = row.points[fork.turn-1];
  const fullStep = await readCall(point.live), removed = await readCall(point.current);
  assert.deepEqual(fullStep.request.messages.current,removed.request.messages.current);
  assert.deepEqual(removed.request.messages.history,[]);
  assert.equal(fullStep.request.messages.history.length,fork.turn-1);
  const later = await readCall(resumed);
  assert.equal(later.call.kind,"RESUMED");
  assert.equal(later.receipt.answer.action,"retry");
  assert.deepEqual(later.request.messages.history.at(-1).reply,removed.receipt.answer);
  assert.notDeepEqual(later.request.messages.history.at(-1).reply,fullStep.receipt.answer);
  assert.match(await text("#itReceipt"),/这里的前文包含替换后的选择/);
  await size(320);
  assert.equal(await fits(),true);
  await press("#itLocate");
  assert.equal(await evaluate("document.activeElement.id"),"itStep"+fork.turn);
  await press("#itTheme");
  for (const lang of ["zh-CN","en"]) {
    if (lang === "en") await press("#itLang");
    assert.equal(await evaluate("document.documentElement.lang"),lang);
    assert.equal(await evaluate("document.querySelector('#itPick').value"),String(index));
    assert.equal(await evaluate("document.querySelector('#itCalls').value"),String(resumed));
    for (const width of [320,375,580,680,681,768,840,841,1024,1280,1440]) {
      await size(width);
      assert.equal(await fits(),true,lang+" / "+width);
    }
  }
  assert.match(await text(".it-alt"),/Hand back[\s\S]*blocked again/);
  await press(".it-menu a");
  await until("full runs",() => evaluate("!!document.querySelector('#rgDetail')"));
  assert.equal(await evaluate("document.documentElement.lang"),"en");
  await press(".rg-return");
  await until("back to one-step report",() => evaluate("!!document.querySelector('#itDetail')"));
  assert.match(await text("h1"),/same agent proposed another retry/);
  await open(once);
  assert.match(await text("h1"),/原程序能接着查清/);
  assert.match(await text(".it-alt"),/交还原程序[\s\S]*报告回滚[\s\S]*不能承诺顾客到账/);
  await size(320);
  const hold = revise("always-hold");
  assert.equal(hold.report.intervention.counts.roles.CURRENT,0);
  await open(hold,"#en");
  assert.match(await text("h1"),/No later steps/);
  await evaluate("document.getElementById('itPick').focus();true");
  for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",
    {type,key:"End",code:"End",windowsVirtualKeyCode:35});
  assert.equal(await evaluate("document.activeElement.id"),"itPick");
  assert.equal(await evaluate("document.getElementById('itPick').selectedIndex"),runA.rows.length-1);
  assert.equal(await fits(),true);
  const original = await readFile(twice.page,"utf8");
  const altered = original.replace('"kind":"RESUMED"','"kind":"RESUMEX"');
  assert.notEqual(original,altered);
  const other = join(scratch,"changed-handback.html");
  await writeFile(other,altered,{flag:"wx"});
  await visit(pathToFileURL(other).href+"#en");
  await until("changed role refused",() => evaluate("!!document.querySelector('#intervention[role=alert]')"));
  assert.equal(await evaluate("document.querySelectorAll('main,button,a').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-680 one-step handback, changed history, original block, keyboard inspection and tamper refusal");
}
