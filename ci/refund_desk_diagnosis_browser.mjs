import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { deskCoachFixture } from "./refund_desk_coach_browser.mjs";

export async function checkDeskDiagnosis(t, context) {
  const { scratch, tab, runRelay, until } = context;
  const { page, events, evaluate, visit } = tab;
  const full = await deskCoachFixture(context);
  const result = runRelay(2,"-m","demo.refund_walk","desk-coach","--diagnose",full.folder,full.report_sha256,
    "--out",join(scratch,"先看分歧"),"--json");
  assert.equal(result.status,"DIAGNOSIS_SAVED");
  assert.equal(result.new_refund_attempts + result.provider_requests,0);
  assert.deepEqual(result.report.counts,{CONVERSATION:6});
  assert.equal(result.report.plan.questions,3);
  const checked = runRelay(2,"-m","demo.refund_walk","desk-coach","--check",result.folder,result.report_sha256,"--json");
  assert.deepEqual(checked.report,result.report);
  const text = selector => evaluate("document.querySelector("+JSON.stringify(selector)+").innerText");
  const press = async selector => {
    await evaluate("document.querySelector("+JSON.stringify(selector)+").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":"",
    });
  };
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:864,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth && " +
    "[...document.querySelectorAll('button,.dx-lane,.dx-rail,.dx-case,pre,main,details[open]')]" +
    ".every(e=>e.scrollWidth<=e.clientWidth+1)");
  await size(1280);
  await visit(pathToFileURL(result.page).href);
  await until("shortest review",() => evaluate("!!document.querySelector('#dxLater')"));
  assert.match(await text("h1"),/3 道题.*6 对/);
  assert.match(await text("#dxPosition"),/#05.*第 2 步/);
  assert.match(await text(".dx-facts"),/0 张[\s\S]*未查/);
  assert.match(await text(".dx-lanes"),/提议重发[\s\S]*查状态/);
  assert.equal(await evaluate("!!document.querySelector('.dx-finding')"),false);
  await press("#dxLater");
  assert.match(await text(".dx-finding"),/推迟/);
  assert.equal(await evaluate("document.activeElement.id"),"dxLater");
  assert.match(await text(".dx-lane:last-child .dx-flow"),/03[\s\S]*提议重发/);
  await press("#dxOriginal2");
  assert.equal(await evaluate("document.querySelector('#coachStep2').getAttribute('aria-pressed')"),"true");
  assert.equal(await evaluate("document.querySelector('#coachVersion1').getAttribute('aria-pressed')"),"true");
  await press("#dxClose");
  assert.equal(await evaluate("document.activeElement.id"),"dxOriginal2");
  await press("#dxQ3");
  assert.match(await text("#dxPosition"),/#05.*第 3 步/);
  assert.equal(await evaluate("!!document.querySelector('.dx-finding')"),false);
  await press("#dxLater");
  await press("#dxTheme");
  for (const lang of ["zh-CN","en"]) {
    if (lang === "en") await press("#dxLang");
    assert.equal(await evaluate("document.documentElement.lang"),lang);
    assert.equal(await evaluate("document.querySelector('#dxQ3').getAttribute('aria-pressed')"),"true");
    assert.match(await text(".dx-finding"),lang==="en" ? /resolved it/ : /查清/);
    for (const w of [320,375,580,581,768,870,871,1024,1280,1440]) {
      await size(w);
      assert.equal(await fits(),true,lang+" / "+w);
    }
  }
  await press("#dxRow0");
  assert.match(await text(".dx-summary"),/Retry proposals in isolation/);
  assert.equal(await evaluate("document.activeElement.id"),"dxQuestion");
  await press(".dx-why summary");
  assert.match(await text(".dx-why"),/Records selected 1/);
  assert.match(await text("#dxPosition"),/#01.*#07/);
  await evaluate("const s=document.querySelector('#dxPair');s.selectedIndex=0;s.dispatchEvent(new Event('change'));true");
  assert.match(await text("#dxPosition"),/#05.*Step 2/);
  await press("#dxQ1");
  await press("#dxChoice5");
  assert.match(await text(".dx-lanes"),/Program 2[\s\S]*Program 4/);
  await press("#dxSingle1");
  assert.match(await text("#dxPosition"),/#05.*Step 3/);
  assert.match(await text(".dx-lanes"),/Propose retry[\s\S]*Report rollback/);
  await press("#dxLive");
  assert.match(await text("#dxPosition"),/#05.*Step 1/);
  const entry = join(full.folder,"review","handoff-03.json");
  const pin = createHash("sha256").update(await readFile(entry)).digest("hex");
  const one = runRelay(2,"-m","demo.refund_walk","desk-coach","--entry",entry,pin,
    "--out",join(scratch,"同样缺证"),"--json");
  const missing = runRelay(2,"-m","demo.refund_walk","desk-coach","--diagnose",one.folder,one.report_sha256,
    "--out",join(scratch,"没有分歧题"),"--json");
  assert.deepEqual(missing.report.counts,{INCOMPLETE:6});
  await visit(pathToFileURL(missing.page).href);
  await until("no distinguishing question",() => evaluate("!!document.getElementById('dxNoSplit')"));
  assert.equal(await evaluate("!!document.querySelector('.dx-menu,.dx-why summary')"),false);
  assert.match(await text("#dxNoSplit"),/仍缺当时的记录/);
  await press("#dxLang");
  assert.match(await text("#dxNoSplit"),/Missing records/);
  await size(320);
  assert.equal(await fits(),true);
  const old = await readFile(result.page,"utf8");
  const altered = old.replace(result.report_sha256,"0".repeat(64));
  assert.notEqual(altered,old);
  const other = join(scratch,"changed-diagnosis.html");
  await writeFile(other,altered,{flag:"wx"});
  await visit(pathToFileURL(other).href+"#en");
  await until("reject modified comparison",() => evaluate("document.querySelector('#diagnosis')?.innerText.includes('Unable to verify')"));
  assert.equal(await evaluate("document.querySelectorAll('main,button,a').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-678 · three distinguishing questions, later retry, full replay, two languages and changed report");
}
