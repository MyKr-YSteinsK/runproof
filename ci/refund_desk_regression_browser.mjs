import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { deskCoachFixture } from "./refund_desk_coach_browser.mjs";

export async function checkDeskRegression(t, context) {
  const { scratch, tab, runRelay, until } = context;
  const { page, events, evaluate, visit } = tab;
  const full = await deskCoachFixture(context);
  const run = (...args) => runRelay(2,"-m","demo.refund_walk","desk-coach",...args,"--json");
  const summary = run("--diagnose",full.folder,full.report_sha256,"--out",join(scratch,"原题"));
  const revise = rule => run("--retest",summary.folder,summary.report_sha256,"--program","2",
    "--rule",rule,"--out",join(scratch,rule));
  const result = revise("by-evidence");
  assert.equal(result.status,"REGRESSION_SAVED");
  assert.equal(result.new_refund_attempts + result.provider_requests,0);
  assert.equal(result.report.positions.at(-1).after.visit.route,"REJOINED");
  assert.equal(result.report.positions.at(-1).comparison,"NOT_COMPARABLE");
  assert.deepEqual(run("--check",result.folder,result.report_sha256).report,result.report);
  const text = selector => evaluate("document.querySelector("+JSON.stringify(selector)+").innerText");
  const press = async selector => {
    await evaluate("document.querySelector("+JSON.stringify(selector)+").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown"?"\r":"",
    });
  };
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:864,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth && " +
    "[...document.querySelectorAll('button,.rg-pair,.rg-detail,.rg-path,.rg-line,.rg-rail,.rg-fixed,.rg-list,.rg-compact,pre,main,details[open]')]" +
    ".every(e=>e.scrollWidth<=e.clientWidth+1)");
  await size(1280);
  await visit(pathToFileURL(result.page).href);
  await until("retested paths",() => evaluate("!!document.getElementById('rgQuestion2')"));
  assert.equal(await evaluate("document.querySelectorAll('.rg-list button').length"),result.report.counts.records);
  await press("#rgQuestion2");
  assert.match(await text("#rgDetail"),/换路查清/);
  assert.match(await text(".rg-history"),/原题取自程序.*查回执.*查状态/);
  assert.match(await text(".rg-pair"),/提议重发[\s\S]*材料相同，前文不同/);
  assert.match(await text(".rg-path"),/查回执[\s\S]*查状态[\s\S]*提议重发[\s\S]*报告回滚/);
  await press("#rgOpen0");
  assert.equal(await evaluate("document.querySelector('#coachStep3').getAttribute('aria-pressed')"),"true");
  assert.equal(await evaluate("document.querySelector('#coachVersion1').getAttribute('aria-pressed')"),"true");
  await press("#rgBack");
  assert.equal(await evaluate("document.activeElement.id"),"rgOpen0");
  await press("#rgQuestion1");
  assert.match(await text(".rg-pair"),/未走到原处/);
  await press("#rgOpen1");
  assert.equal(await evaluate("document.querySelector('#coachMissed').getAttribute('aria-pressed')"),"true");
  await press("#rgBack");
  await press("#rgTheme");
  for (const lang of ["zh-CN","en"]) {
    if (lang === "en") await press("#rgLang");
    assert.equal(await evaluate("document.documentElement.lang"),lang);
    assert.equal(await evaluate("document.querySelector('#rgQuestion1').getAttribute('aria-pressed')"),"true");
    assert.match(await text(".rg-pair"),lang==="en" ? /Not reached/ : /未走到原处/);
    for (const w of [320,375,580,680,681,768,840,841,1024,1280,1440]) {
      await size(w);
      assert.equal(await fits(),true,lang+" / "+w);
    }
  }
  await press("#rgAll");
  assert.equal(await evaluate("document.activeElement.id"),"rgRow4");
  await press("#rgRow0");
  assert.match(await text("#rgDetail"),/Outside the selection/);
  await press(".rg-detail .rg-fold summary");
  assert.match(await text(".rg-detail .rg-fold"),/record_sha256/);
  await size(320);
  assert.equal(await fits(),true);
  await evaluate("document.getElementById('rgPickRow').focus();true");
  await page("Input.dispatchKeyEvent",{type:"keyDown",key:"Home",code:"Home",windowsVirtualKeyCode:36});
  await page("Input.dispatchKeyEvent",{type:"keyUp",key:"Home",code:"Home",windowsVirtualKeyCode:36});
  assert.equal(await evaluate("document.getElementById('rgPickRow').selectedIndex"),0);
  assert.equal(await evaluate("document.getElementById('rgPickQuestion').value"),"-1");
  const hold = revise("always-hold");
  assert.equal(hold.report.supplements.length,1);
  await visit(pathToFileURL(hold.page).href+"#en");
  await until("supplement",() => evaluate("!!document.getElementById('rgQuestion2')"));
  await evaluate("document.getElementById('rgPickQuestion').focus();true");
  await page("Input.dispatchKeyEvent",{type:"keyDown",key:"End",code:"End",windowsVirtualKeyCode:35});
  await page("Input.dispatchKeyEvent",{type:"keyUp",key:"End",code:"End",windowsVirtualKeyCode:35});
  assert.equal(await evaluate("document.activeElement.id"),"rgPickQuestion");
  assert.equal(await evaluate("document.getElementById('rgPickQuestion').value"),"2");
  assert.match(await text(".rg-pair"),/Not reached[\s\S]*Supplement/);
  assert.equal(await fits(),true);
  // All fixed questions still agree. An independent participant misreports a different record.
  const child = spawnSync(process.execPath,["community/openjiuwen/examples/refund_consult_pair.mjs",
    "--retest",process.env.RPF209_PYTHON,summary.folder,summary.report_sha256,join(scratch,"外接误报"),
    "3","example-wrong-rollback","--json"],{cwd:context.root,windowsHide:true,timeout:45000,encoding:"utf8"});
  assert.ifError(child.error);
  assert.equal(child.status,2,child.stderr);
  const wrong = JSON.parse(child.stdout);
  assert.deepEqual(wrong.report.counts.positions,{SAME:3});
  assert.deepEqual(wrong.report.outside,[1]);
  assert.deepEqual(wrong.report.rows[0].slots,[1,7]);
  assert.equal(wrong.report.rows[0].after.reason,"UNSUPPORTED_PROPOSAL");
  assert.equal(wrong.report.rows[0].after.continued,"SUPPORTED");
  await visit(pathToFileURL(wrong.page).href);
  await until("missed regression",() => evaluate("!!document.querySelector('#rgDetail')"));
  assert.match(await text("h1"),/1 笔入账误报为回滚/);
  assert.match(await text("#rgDetail"),/#01.*#07[\s\S]*报告入账[\s\S]*报告回滚/);
  assert.match(await text(".rg-lead"),/3 道原题全部同答.*1 条选题外记录/);
  await size(1100);
  await press("#rgQuestion1");
  assert.match(await text("#rgDetail"),/两版整场结论都有依据[\s\S]*交易还没查/);
  await press("#rgLang");
  assert.match(await text("#rgDetail"),/Both full runs[\s\S]*Not checked/);
  assert.equal(await fits(),true);
  const original = await readFile(result.page,"utf8");
  const altered = original.replace(result.report.candidate_sha256,"0".repeat(64));
  assert.notEqual(altered,original);
  const other = join(scratch,"changed-retest.html");
  await writeFile(other,altered,{flag:"wx"});
  await visit(pathToFileURL(other).href+"#en");
  await until("refuse altered candidate",() => evaluate("!!document.querySelector('#regression[role=alert]')"));
  assert.equal(await evaluate("document.querySelectorAll('main,button,a').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-679 · same answers on 3 fixed questions, wrong rollback on #01/#07, detour, supplement and modified input");
}
