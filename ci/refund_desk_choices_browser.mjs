import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";

export async function checkDeskChoices(t, fixture) {
  const { scratch, runRelay, tab, until } = fixture;
  const { page, evaluate, events, visit } = tab;
  const input = refundCaseFixture(fixture);
  const result = runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-shift", "--what-if", "--out", join(scratch, "one reply"));
  assert.equal(result.status,"CHOICES_SAVED");
  assert.equal(result.holder_this_command,null);
  assert.equal(result.report.forecast.priority.proposal,"TIE");
  assert.deepEqual(result.report.forecast.options.map(row=>row.question.slots),[[1,5],[4],[3]]);
  const check = runRelay(2, "-m", "demo.refund_walk", "desk-shift", "--check", result.folder,
    result.report_sha256, "--json");
  assert.deepEqual(check.report,result.report);
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:850,deviceScaleFactor:1,mobile:false});
  const text = sel => evaluate("document.querySelector(" + JSON.stringify(sel) + ").innerText");
  const press = async (selector,key="Enter",code=13) => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key,code:key,windowsVirtualKeyCode:code,nativeVirtualKeyCode:code,text:type==="keyDown"&&key==="Enter"?"\r":"",
    });
  };
  const fits = () => evaluate("document.documentElement.scrollWidth<=innerWidth && " +
    "['.sh-top','.ch-lead','.ch-main','.ch-evidence','.ch-foot'].map(s=>document.querySelector(s)" +
    ".getBoundingClientRect()).every((r,i,a)=>!i||r.top>=a[i-1].bottom-1) && " +
    "[...document.querySelectorAll('button,main,.ch-matrix,.ch-detail,.ch-command,pre,details[open]')]" +
    ".every(e=>e.scrollWidth<=e.clientWidth+1)");
  await size(1280);
  await visit(pathToFileURL(result.page).href);
  await until("conditional decisions",()=>evaluate("!!document.querySelector('#reply-MATCH')"));
  assert.equal(await fits(),true,"desktop");
  assert.match(await text(".ch-count"),/3 笔能开始查账/);
  await press("#reply-MATCH","ArrowLeft",37);
  assert.equal(await evaluate("document.activeElement.id"),"reply-WAITING");
  assert.match(await text(".ch-count"),/3 笔保持原状/);
  assert.equal(await evaluate("!!document.querySelector('#reveal,#observed')"),false);
  assert.match(await text(".ch-detail"),/不记为拒交/);
  await press("#reply-WAITING","ArrowRight",39);
  assert.doesNotMatch(await text("main"),/商家已入账|商家交易已回滚|查不到交易状态/);
  await press("#reveal");
  assert.match(await text("#observed"),/第一步相符[\s\S]*账上变化 ¥25\.00[\s\S]*回执 1 张/);
  await press("#choose-2");
  assert.equal(await evaluate("!!document.querySelector('#observed')"),false);
  await press("#reveal");
  assert.match(await text("#observed"),/查不到交易状态[\s\S]*商家交易结果未知/);
  await press("#reply-MATCH","ArrowRight",39);
  assert.equal(await evaluate("document.activeElement.id"),"reply-MISMATCH");
  assert.match(await text(".ch-count"),/2 笔仍缺原件 · 1 笔停止追问/);
  assert.match(await text("#choose-0"),/等维护者交事件文件/);
  assert.match(await text("#choose-1"),/停止追问/);
  await press("#choose-1");
  await press("#reveal");
  assert.match(await text("#observed"),/同一份[\s\S]*转人工/);
  await press("#probe-1 summary");
  assert.match(await text("#probe-1"),/rp_desk_if_answered[\s\S]*"events":1,"ticket":0/);
  await press("#evidence summary");
  assert.equal(await text(".ch-command code"),result.check);
  for (const lang of ["zh-CN","en"]) {
    if (lang === "en") await press("#language");
    assert.equal(await evaluate("document.documentElement.lang"),lang);
    assert.equal(await evaluate("document.querySelector('#choose-1').getAttribute('aria-pressed')"),"true");
    assert.equal(await evaluate("document.querySelector('#probe-1').open && document.querySelector('#evidence').open"),true);
    for (const w of [320,375,390,560,640,641,768,980,981,1280,1440]) {
      await size(w);
      assert.equal(await fits(),true,lang+" / "+w);
      assert.match(await text("#choose-1"),lang==="en" ? /Event file/ : /事件文件/);
      if (w<=640) assert.match(await text("#choose-1"),lang==="en" ? /Ask 2 \/ 2/ : /询问 2 \/ 2/);
    }
  }
  assert.equal(await text(".ch-command code"),result.check+" --en");
  await press("#reply-MATCH");
  await press("#reveal");
  assert.match(await text("#observed"),/Ledger change ¥0\.00[\s\S]*Matching receipts at the time · 0/);
  await press("#tone");
  for (const reply of ["DECLINED","UNAVAILABLE"]) {
    await press("#reply-"+reply);
    assert.equal(await evaluate("!!document.querySelector('#observed')"),false);
    await press("#reveal");
    assert.match(await text("#observed"),/Stop asking and escalate/);
  }
  // Handoff 04 actually answered the earlier question in handoff 02 with a wrong file.
  const file = async number => {
    const path = join(result.folder,"before","handoff-0"+number+".json");
    return [path,createHash("sha256").update(await readFile(path)).digest("hex")];
  };
  const walk = (where,...args) => runRelay(2,"-m","demo.refund_walk","desk-shift",...args,
    "--out",join(scratch,where),"--json");
  const before = walk("earlier","--entry",...await file(2));
  assert.equal(before.what_if,before.preview+" --what-if");
  const received = walk("received","--what-if","--next",before.folder,before.report_sha256,"--received",...await file(4));
  assert.equal(received.report.practice,null);
  assert.equal(received.report.received.comparison.kind,"MISMATCH");
  await visit(pathToFileURL(received.page).href);
  await until("compare handoff",()=>evaluate("!!document.querySelector('#locate')"));
  for (const w of [320,768,1280]) {
    await size(w);
    assert.equal(await fits(),true,"Continuation / "+w);
  }
  assert.equal(await evaluate("!!document.querySelector('#reveal')"),false);
  assert.match(await text("#observed"),/交来的实际记录[\s\S]*第一步相符[\s\S]*等维护者交事件文件/);
  await press("#reply-MATCH");
  assert.match(await text(".ch-unseen"),/没有这项假设对应的来件/);
  assert.equal(await evaluate("!!document.querySelector('#observed')"),false);
  await press("#locate");
  assert.equal(await evaluate("document.activeElement.id"),"observed");
  assert.equal(await evaluate("document.querySelector('#reply-MISMATCH').getAttribute('aria-pressed')"),"true");

  const old = await readFile(result.page,"utf8");
  const changed = old.replace(result.report.forecast_sha256,"0".repeat(64));
  assert.notEqual(old,changed);
  const path = join(scratch,"changed.html");
  await writeFile(path,changed,{flag:"wx"});
  await visit(pathToFileURL(path).href+"#en");
  await until("reject modified forecast",()=>evaluate("document.querySelector('#choices')?.innerText.includes('Cannot verify')"));
  assert.equal(await evaluate("document.querySelectorAll('main,button,a').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-677 · four conditions, first vs last ask, unavailable state, keyboard, two languages, tamper stop");
}
