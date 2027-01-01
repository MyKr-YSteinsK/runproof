import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";

export async function checkDeskJoin(t, fixture) {
  const { scratch, tab, until, runRelay } = fixture;
  const { page, evaluate, visit, events } = tab;
  const input = refundCaseFixture(fixture);
  const walk = (...args) => runRelay(2, "-m", "demo.refund_walk", "desk-shift", ...args, "--json");
  const a = runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-shift", "--sample-archive", "--out", join(scratch, "event"));
  const b = walk("--next", join(a.folder, "before"), a.report.before_sha256, "--select", "1", "--sample-archive",
    "--out", join(scratch, "ticket"));
  const result = walk("--join", a.folder, a.report_sha256, "--join", b.folder, b.report_sha256,
    "--out", join(scratch, "合并 01"));
  const { report } = result;
  const checked = walk("--check", result.folder, result.report_sha256);
  assert.deepEqual(checked.report, report);
  assert.equal(result.holder_this_command, null);
  assert.equal(result.provider_requests + result.new_refund_attempts, 0);
  assert.equal(createHash("sha256").update(await readFile(join(result.folder, "report.json"))).digest("hex"),
    result.report_sha256);
  assert.deepEqual([report.original.suggestion.turn, report.outlook.suggestion.turn], [2, 1]);
  assert.deepEqual([report.original.unresolved, report.outlook.unresolved], [3, 2]);
  const index = doc => report.receipts.findIndex(p=>p.report_sha256 === doc.report_sha256) + 1;
  const omit = doc => "#omit-" + index(doc);
  const size = width => page("Emulation.setDeviceMetricsOverride", {width,height:840,deviceScaleFactor:1,mobile:false});
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const press = async selector => {
    assert.ok(await evaluate("!!document.querySelector(" + JSON.stringify(selector) + ")"),selector);
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent", {
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown" ? "\r" : "",
    });
  };
  const fits = () => evaluate("document.documentElement.scrollWidth<=innerWidth && " +
    "['.sh-top','.sh-lead','.jn-strip','.jn-study','.jn-title','.jn-request','.jn-check']" +
    ".map(s=>document.querySelector(s).getBoundingClientRect()).every((r,i,all)=>!i||r.top>=all[i-1].bottom-1) && " +
    "[...document.querySelectorAll('main,button,.jn-menu,.jn-id,.jn-event,.jn-col,.jn-command,.jn-detail,.jn-path')]" +
    ".every(e=>e.scrollWidth <= e.clientWidth+1)");
  await size(1280);
  await visit(pathToFileURL(result.page).href);
  await until("combined decision", ()=>evaluate("!!document.querySelector('#comparison')"));
  const title = await text("h1");
  assert.match(title,/申请 01 · 核对事件文件/);
  assert.match(await text(".jn-change"),/3 → 2/);
  assert.match(await text(".test"),/申请 02/);
  assert.match(await text(".full"),/申请 01/);
  assert.match(await text("main"),/交易状态读不到[\s\S]*商家交易已回滚[\s\S]*隔离错件/);
  assert.equal(await fits(),true);
  await press(omit(a));
  assert.equal(await evaluate("document.activeElement.id"),omit(a).slice(1));
  assert.match(await text(".test"),/无法唯一推荐/);
  assert.match(await text(".jn-why"),/申请 02[\s\S]*补答了 #04/);
  assert.match(await text(".jn-effect"),/缺事件文件[\s\S]*商家交易已回滚/);
  await press(omit(b));
  assert.match(await text(".test"),/一次补件还不够查账/);
  assert.match(await text(".jn-why"),/申请 01[\s\S]*#01 · #05/);
  assert.match(await text(".jn-effect"),/缺事件文件和工单[\s\S]*「缺事件文件」/);
  assert.equal(await text("h1"),title);
  assert.match(await text(".full"),/申请 01/);
  await press("#record-2 summary");
  assert.match(await text("#record-2"),/错件已隔离[\s\S]*读到回滚记录[\s\S]*账面变化 ¥0\.00[\s\S]*匹配回执 0 张/);
  await press("#pins summary");
  const pins = await text("#pins");
  for (const pin of [a.report_sha256,b.report_sha256,report.before_sha256,report.outlook.suggestion.prompt_sha256])
    assert.ok(pins.includes(pin));
  await press("#copy");
  assert.equal(await evaluate("handoffCopies.at(-1)"),result.check);
  const dark = "document.documentElement.hasAttribute('data-dark')";
  const initial = await evaluate(dark);
  await press("#tone");
  assert.equal(await evaluate(dark),!initial);
  if (initial) await press("#tone");
  for (const lang of ["zh-CN","en"]) {
    if (lang==="en") await press("#language");
    assert.equal(await evaluate("document.documentElement.lang"),lang);
    assert.equal(await evaluate(dark),true);
    assert.equal(await evaluate("document.querySelectorAll('details[open]').length"),2);
    assert.equal(await evaluate(`document.querySelector('${omit(b)}').getAttribute('aria-pressed')`),"true");
    for (const width of [320,375,411,540,561,780,781,920,1160,1440]) {
      await size(width);
      assert.equal(await fits(),true,lang + " · " + width);
    }
  }
  await size(320);
  assert.match(await text("h1"),/Request 01 · Check the event log/);
  assert.match(await text(".test"),/One file cannot unlock/);
  await press(omit(a));
  assert.match(await text(".test"),/No unique choice/);
  assert.match(await text(".full"),/Request 01/);
  await evaluate("navigator.clipboard.writeText=async()=>{throw Error('denied')};true");
  await press("#copy");
  await until("manual selection",async()=>await evaluate("getSelection().toString()")===result.check + " --en");
  await press(".jn-strip a");
  await until("original shift",()=>evaluate("!!document.getElementById('shCase')"));
  assert.equal(await evaluate("location.href"),pathToFileURL(join(result.folder,"before","index.html")).href+"#en");
  assert.match(await text("h1"),/3 requests/);
  const saved = await readFile(result.page,"utf8");
  const altered = saved.replace('"suggested_slot":' + report.suggested_slot,'"suggested_slot":4');
  assert.notEqual(altered,saved);
  const fake = join(scratch,"altered.html");
  await writeFile(fake,altered,{flag:"wx"});
  await visit(pathToFileURL(fake).href+"#en");
  await until("changed recommendation stopped",()=>evaluate("document.getElementById('join')?.innerText.includes('Cannot verify')"));
  assert.equal(await evaluate("document.querySelectorAll('button,main,a').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-675 · combined shift, two omissions, read-only evidence, bilingual 320px and tampering");
}
