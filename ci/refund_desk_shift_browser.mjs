import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { deskCoachFixture } from "./refund_desk_coach_browser.mjs";

// Reuse a checked seven-file set. Close the pipe on the first question to
// leave both the pending request and five never-started records in the batch.
export async function checkDeskShift(t, fixture) {
  const { root, scratch, tab, until, runRelay } = fixture;
  const { page, evaluate, visit, events } = tab;
  const lab = await deskCoachFixture(fixture);
  const folder = join(lab.folder,"review"), pin = lab.report.origin.inputs.review;
  const stop = join(scratch,"interrupted");
  const args = ["-E","-S","-B","-X","utf8","-m","demo.refund_walk","desk-bench",
    folder,pin,"--stdio","--on-disconnect",stop,"--json"];
  const result = spawnSync(process.env.RPF209_PYTHON,args,
    {cwd:root,windowsHide:true,encoding:"utf8",timeout:45000,input:""});
  assert.ifError(result.error);
  assert.equal(result.status,3,result.stderr);
  const pending = JSON.parse(result.stderr);
  assert.equal(pending.reason,"ANSWER_STREAM_ENDED");
  assert.equal(pending.interruption.answered,0);
  const original = await readFile(join(stop,"report.json"));
  assert.deepEqual(JSON.parse(original).pending.question,JSON.parse(result.stdout).prompt);
  const receipt = runRelay(2,"-m","demo.refund_walk","desk-shift","--rescue",stop,pending.interruption.report_sha256,
    "--out",join(scratch,"接班"),"--json");
  assert.equal(receipt.report_sha256,createHash("sha256").update(await readFile(join(receipt.folder,"report.json"))).digest("hex"));
  assert.deepEqual(await readFile(join(stop,"report.json")),original);
  const {counts,queue} = receipt.report;
  assert.deepEqual([counts.files,counts.records,counts.requests,counts.unresolved,counts.started,counts.resumed],
    [7,6,3,1,5,1]);
  assert.deepEqual(queue.map(q=>q.slots),[[2],[3,4,5,6],[1,7]]);
  assert.equal(receipt.new_refund_attempts+receipt.provider_requests,0);
  const press = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown" ? "\r" : "",
    });
  };
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:820,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth <= innerWidth && " +
    "document.querySelector('.sh-pick').clientWidth >= 170 && " +
    "[...document.querySelectorAll('.sh-point,.sh-task,.sh-pick')].every(e=>e.scrollWidth <= e.clientWidth+1)");
  await size(1280);
  await visit(pathToFileURL(receipt.page).href);
  await until("shift handover",()=>evaluate("!!document.getElementById('shCase')"));
  assert.match(await text("h1"),/3 笔申请，1 笔商家账待查/);
  assert.match(await text("main"),/交易状态读不到[\s\S]*状态读不到[\s\S]*保留人工复核/);
  assert.equal(await fits(),true);
  await press("#shFilter");
  assert.equal(await evaluate("document.querySelectorAll('.sh-pick').length"),2);
  await press("#shRequest1");
  assert.match(await text(".sh-overview"),/商家交易已回滚[\s\S]*拒绝交件[\s\S]*隔离错件[\s\S]*不同答复/);
  await press(".sh-overview summary");
  assert.match(await text(".sh-overview"),/错件已隔离/);
  await press(".sh-anchors [data-ref='4']");
  assert.equal(await evaluate("document.activeElement.id"),"shTrace");
  assert.match(await text(".sh-seq"),/第 2 步补对[\s\S]*回滚记录[\s\S]*回执 0 张/);
  await press("#shView-agent");
  assert.match(await text(".sh-current"),/核验回滚/);
  await press("#shSlot6");
  assert.match(await text(".sh-current"),/拒绝交件/);
  assert.match(await text(".sh-examine"),/仅凭这份交接无法确认交易/);
  assert.doesNotMatch(await text(".sh-current"),/核验回滚/);
  await press("#shReturn");
  assert.equal(await evaluate("document.getElementById('shFilter').getAttribute('aria-pressed')"),"false");
  assert.match(await text(".sh-seq"),/原程序未答/);
  await press("#shSlot7");
  assert.match(await text(".sh-examine"),/是 #01 的副本/);
  await size(320);
  await press("#shTheme");
  await press("#shLang");
  assert.match(await text(".sh-overview"),/Posted by merchant/);
  assert.match(await text(".sh-examine"),/Copy of #01/);
  assert.equal(await fits(),true);
  await press("#shRequest1");
  assert.equal(await evaluate("document.activeElement.id"),"shCase");
  await press("#shSlot4");
  await press(".sh-current summary");
  assert.match(await text(".sh-current pre"),/rp_desk_request/);
  assert.equal(await fits(),true);
  const originalPage = await readFile(receipt.page,"utf8");
  const fake = originalPage.replace('"unresolved":1','"unresolved":0');
  assert.notEqual(originalPage,fake);
  const path = join(scratch,"altered.html");
  await writeFile(path,fake,{flag:"wx"});
  await visit(pathToFileURL(path).href+"#en");
  await until("altered shift rejected",()=>evaluate("document.getElementById('shift')?.innerText.includes('Cannot verify')"));
  assert.equal(await evaluate("document.querySelectorAll('.sh-pick').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-672 · interrupted batch, three requests, corrected and refused files, keyboard, 320px and tampering");
}
