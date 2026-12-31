import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { deskRescueFixture } from "./refund_desk_rescue_browser.mjs";

export async function checkRescueReplies(t, fixture) {
  const { scratch, tab, runRelay, until } = fixture;
  const { page, evaluate, visit, events } = tab;
  const { after } = await deskRescueFixture(fixture);
  const exercise = reviewer => runRelay(2,"-m","demo.refund_walk","desk-reply","--rescue",
    after.folder,after.report_sha256,...(reviewer ? ["--reviewer"] : []),
    "--out",join(scratch,reviewer ? "接手答复" : "原答复"),"--json");
  const before = exercise(false), reviewed = exercise(true);
  assert.equal(before.report.counts.questions,3);
  assert.equal(reviewed.report.counts.questions,2);
  assert.equal(reviewed.report.counts.shared,3);
  assert.deepEqual(before.notes[0].drafts,reviewed.notes[0].drafts.slice(0,3));
  assert.equal(reviewed.report.original_complete,false);
  assert.equal(reviewed.provider_requests+reviewed.new_refund_attempts,0);
  const press = async id => {
    await evaluate("document.getElementById(" + JSON.stringify(id) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown" ? "\r" : "",
    });
  };
  const text = id => evaluate("document.querySelector(" + JSON.stringify(id) + ").innerText");
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:800,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth<=innerWidth && " +
    "[...document.querySelectorAll('.reply-advice,.reply-path button')].every(x=>x.scrollWidth<=x.clientWidth+1)");
  const ready = title => until(title,()=>evaluate("!!document.getElementById('wording')"));
  await size(1280);
  await visit(pathToFileURL(before.page).href);
  await ready("original draft");
  assert.match(await text("#wording"),/没有找到匹配/);
  assert.doesNotMatch(await text("#wording"),/已回滚|已到账/);
  assert.equal(await evaluate("document.querySelectorAll('.reply-path button').length"),3);
  assert.match(await text(".reply-boundary"),/原程序.*未答/);
  await visit(pathToFileURL(reviewed.page).href);
  await ready("reviewer draft");
  assert.match(await text("#wording"),/已回滚/);
  assert.match(await text(".reply-break"),/未答/);
  assert.equal(await fits(),true);
  await press("draft-source-3");
  await until("read and draft fingerprints",()=>evaluate("!!document.querySelector('.reply-proof [data-state=matched]')"));
  assert.match(await text(".reply-work"),/来自原调查第 4 步/);
  assert.match(await text(".reply-work details[open]"),/"rows": \[\]/);
  await press("return-reply");
  assert.equal(await evaluate("document.activeElement.id"),"draft-source-3");
  assert.match(await text("#wording"),/已回滚/);
  await press("step-4");
  assert.match(await text("#wording"),/已查到交易记录/);
  assert.doesNotMatch(await text("#wording"),/已回滚/);
  await press("step-3");
  assert.match(await text("#wording"),/没有找到匹配/);
  assert.equal(await evaluate("!!document.getElementById('supported')"),false);
  await size(320);
  await press("appearance");
  await press("language");
  assert.match(await text("#wording"),/no matching refund receipt/);
  await press("step-5");
  assert.match(await text("#wording"),/rolled back/);
  assert.equal(await evaluate("document.documentElement.hasAttribute('data-dark')"),true);
  assert.equal(await fits(),true);
  const html = await readFile(reviewed.page,"utf8");
  const forged = html.replace("The refund transaction rolled back.","Payment received.");
  assert.notEqual(html,forged);
  const file = join(scratch,"changed-draft.html");
  await writeFile(file,forged,{flag:"wx"});
  await visit(pathToFileURL(file).href);
  await until("reject changed wording",()=>evaluate("document.getElementById('reply')?.innerText.includes('Page check failed')"));
  assert.equal(await evaluate("document.querySelectorAll('#wording, .reply-advice, .reply-path').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-670 · 3 original steps, 2 reviewer steps, separate drafts, citations and changed wording rejected");
}
