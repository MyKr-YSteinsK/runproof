import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";

export async function checkDeskPickup(t, fixture) {
  const { scratch, tab, until, runRelay } = fixture;
  const { page, evaluate, visit, events } = tab;
  const input = refundCaseFixture(fixture);
  const result = runRelay(2,"-m","ci.test_refund_case","--walk",input.folder,input.case_sha256,
    "desk-shift","--sample-archive","--out",join(scratch,"补件 01"));
  assert.equal(result.provider_requests + result.new_refund_attempts,0);
  const { choice, after, unresolved, follow_requests } = result.report;
  assert.deepEqual([choice.suggested, choice.selected.slot, unresolved, follow_requests],[4,4,2,3]);
  assert.deepEqual(after.reads,["state","receipts"]);
  assert.equal(result.holder_this_command.collection.reads,1);
  const original = await readFile(join(result.folder,"report.json"));
  assert.equal(createHash("sha256").update(original).digest("hex"),result.report_sha256);

  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:840,deviceScaleFactor:1,mobile:false});
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const press = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown" ? "\r" : "",
    });
  };
  const fits = () => evaluate("document.documentElement.scrollWidth <= innerWidth && " +
    "[...document.querySelectorAll('.pk-part,.pk-request,.pk-step,main,.pk-command')].every(e=>e.scrollWidth<=e.clientWidth+1) && "+
    "[...document.querySelectorAll('.pk-request')].every(e=>e.clientWidth >= 104)");
  await size(1280);
  await visit(pathToFileURL(result.page).href);
  await until("one original",()=>evaluate("!!document.querySelector('#current')"));
  assert.equal(await fits(),true);
  assert.match(await text("h1"),/申请 02 · 商家交易已回滚/);
  assert.match(await text("main"),/#04[\s\S]*事件文件[\s\S]*此前进度 #02[\s\S]*交错文件[\s\S]*回滚记录[\s\S]*匹配回执 0 张/);
  await press("#request-pin summary");
  assert.ok((await text("#request-pin")).includes(after.delivery.contact.file));
  await press("#after-pin summary");
  assert.ok((await text("#after-pin")).includes(after.handoff_sha256));
  await press("#copy");
  assert.equal(await evaluate("handoffCopies.at(-1)"),result.check);
  await press("#pick-0");
  assert.equal(await evaluate("document.activeElement.id"),"pick-0");
  assert.match(await text("main"),/仍不能查[\s\S]*合计一个问题[\s\S]*--select 1/);
  assert.doesNotMatch(await text("main"),/商家交易已回滚|匹配回执/);
  await size(320);
  await press("#pick-2");
  assert.equal(await evaluate("document.activeElement.id"),"current");
  assert.match(await text("main"),/不在取件范围内[\s\S]*交易状态读不到/);
  assert.doesNotMatch(await text("main"),/--select/);
  const dark = "document.documentElement.hasAttribute('data-dark')";
  const originalTheme = await evaluate(dark);
  await press("#tone");
  assert.equal(await evaluate(dark),!originalTheme);
  if (originalTheme) await press("#tone");
  await press("#language");
  assert.ok(await evaluate("document.documentElement.hasAttribute('data-dark')&&document.documentElement.lang==='en'"));
  assert.match(await text("main"),/State was unavailable/);
  for (const width of [320,375,412,540,561,760]) {
    await size(width);
    assert.equal(await fits(),true);
    assert.ok(await evaluate("[...document.querySelectorAll('.sh-logo,.sh-top button')].every(e => {" +
      "const r = document.createRange(); r.selectNodeContents(e.lastChild); return r.getClientRects().length === 1; })"));
  }
  await size(320);
  await press("#pick-1");
  await press("#after-pin summary");
  assert.match(await text("main"),/Rollback observed[\s\S]*0 matching receipt/);
  assert.equal(await fits(),true);
  await evaluate("navigator.clipboard.writeText=async()=>{throw Error('denied')};true");
  await press("#copy");
  await until("manual selection",async()=>await evaluate("getSelection().toString()")===result.check + " --en");
  await press(".pk-bound a");
  await until("original shift",()=>evaluate("!!document.getElementById('shCase')"));
  assert.equal(await evaluate("location.href"),pathToFileURL(join(result.folder,"before","index.html")).href+"#en");
  assert.match(await text("h1"),/3 requests/);
  const handoff = runRelay(2,"-m","demo.refund_walk","desk-shift","--next",join(result.folder,"before"),
    result.report.before_sha256,"--received",join(result.folder,"after.json"),after.handoff_sha256,
    "--out",join(scratch,"收到交接"),"--json");
  assert.equal(handoff.holder_this_command,null);
  assert.deepEqual(handoff.report.arrival.answered_slots,[4]);
  const verified = runRelay(2,"-m","demo.refund_walk","desk-shift","--check",handoff.folder,
    handoff.report_sha256,"--json");
  assert.deepEqual(verified.report,handoff.report);
  await visit(pathToFileURL(handoff.page).href);
  await until("continuation",()=>evaluate("!!document.querySelector('.pk-proof-path')"));
  assert.match(await text("main"),/同一调查的后续[\s\S]*补上了原交接的待答问题 #04[\s\S]*第 5 步/);
  assert.equal(await fits(),true);
  const saved = await readFile(result.page,"utf8");
  const altered = saved.replace('"suggested":4','"suggested":1');
  assert.notEqual(altered,saved);
  const fake = join(scratch,"altered.html");
  await writeFile(fake,altered,{flag:"wx"});
  await visit(pathToFileURL(fake).href+"#en");
  await until("changed choice refused",()=>evaluate("document.getElementById('pickup')?.innerText.includes('Cannot verify')"));
  assert.equal(await evaluate("document.querySelectorAll('.pk-request').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-673 · one matching file, earlier and duplicate records, unavailable state, commands, 320px and tampering");
}
