import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { deskCoachFixture } from "./refund_desk_coach_browser.mjs";

const digest = bytes => createHash("sha256").update(bytes).digest("hex");

let receipt;
export async function deskRescueFixture(fixture) {
  if (!receipt) receipt = JSON.stringify(await prepareInterruption(fixture));
  const result = JSON.parse(receipt);
  for (const source of [result.before, result.after]) {
    assert.equal(digest(await readFile(join(source.folder, "report.json"))),source.report_sha256);
  }
  return result;
}

async function prepareInterruption(fixture) {
  const { scratch, root, runRelay } = fixture;
  const original = await deskCoachFixture(fixture);
  const folder = join(original.folder,"review");
  const review = await readFile(join(folder,"review.json"));
  assert.equal(digest(review),original.report.origin.inputs.review);
  const entry = JSON.parse(review).entries[3];
  const file = join(folder,"handoff-04.json");
  assert.equal(digest(await readFile(file)),entry.handoff_sha256);
  const interrupted = join(scratch,"接手之前");
  const child = spawnSync(process.execPath, ["community/openjiuwen/examples/refund_consult_pair.mjs",
    "--disconnect",process.env.RPF209_PYTHON,file,entry.handoff_sha256,interrupted,"--json"],
    {cwd:root,encoding:"utf8",windowsHide:true,timeout:45000});
  assert.ifError(child.error);
  assert.equal(child.status,3,child.stderr || child.stdout);
  const saved = JSON.parse(child.stdout);
  assert.equal(saved.next,"REVIEW_INTERRUPTION");
  assert.equal(saved.reason,"ANSWER_STREAM_ENDED");
  assert.equal(saved.interruption.answered,3);
  const pin = saved.interruption.report_sha256;
  const raw = await readFile(join(interrupted,"report.json"));
  assert.equal(digest(raw),pin);
  const before = JSON.parse(raw);
  assert.deepEqual(before.accepted.map(e=>e.reply.action),["ask_operator","ask_operator","receipts"]);
  assert.equal(before.reviewer,null);
  assert.equal(before.pending.question.turn,4);
  assert.equal(before.pending.reply,undefined);
  const after = runRelay(2,"-m","demo.refund_walk","desk-rescue","--take-over",interrupted,pin,
    "--out",join(scratch,"另一次复核"),"--json");
  assert.equal(after.report.parent_sha256,pin);
  assert.equal(after.provider_requests+after.new_refund_attempts,0);
  assert.equal(after.report.original_complete,false);
  assert.equal(after.report_sha256,digest(await readFile(join(after.folder,"report.json"))));
  assert.deepEqual({...after.report,parent_sha256:null,reviewer:null},before);
  assert.deepEqual(await readFile(join(interrupted,"report.json")),raw);
  const {steps} = after.report.reviewer.route;
  assert.notEqual(steps[0].question.session,before.pending.question.session);
  assert.deepEqual(steps[0].question.view,before.pending.question.view);
  assert.deepEqual(steps.map(step=>step.reply.action),["state","rolled_back"]);
  return {before:saved.interruption, after};
}

export async function checkDeskRescue(t, fixture) {
  const { scratch, until, tab } = fixture;
  const { page, evaluate, visit, events } = tab;
  const {before, after} = await deskRescueFixture(fixture);
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:820,deviceScaleFactor:1,mobile:false});
  const press = async (id, key="Enter", num=13) => {
    if (id) await evaluate("document.getElementById(" + JSON.stringify(id) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",{
      type,key,code:key,windowsVirtualKeyCode:num,nativeVirtualKeyCode:num,text:key==="Enter" && type==="keyDown" ? "\r" : "",
    });
  };
  const fits = () => evaluate(`document.documentElement.scrollWidth<=innerWidth &&
    Array.from(document.querySelectorAll('.facts dd,.item')).every(el=>el.scrollWidth<=el.clientWidth+1) &&
    document.querySelector('.facts dd').getBoundingClientRect().height < 48`);
  await size(1280);
  await visit(pathToFileURL(before.page).href);
  await until("pending prompt",() => evaluate("!!document.querySelector('.item.pending')"));
  assert.equal(await evaluate("document.querySelectorAll('[data-role=review]').length"),0);
  assert.match(await text("#known"),/0 张回执[\s\S]*未查[\s\S]*未收到答复字节/);
  assert.doesNotMatch(await text("main"),/交易已回滚/);
  await visit(pathToFileURL(after.page).href);
  await until("review received",() => evaluate("!!document.querySelector('[data-role=review]')"));
  assert.equal(await text("h1"),"接手查到交易已回滚");
  assert.match(await text("#known"),/未查[\s\S]*已回滚[\s\S]*账面变化 ¥0\.00[\s\S]*原调查第 3 步[\s\S]*rp_desk_state/);
  assert.equal(await evaluate("document.querySelector('.split').offsetWidth > innerWidth * .75"),true);
  assert.equal(await fits(),true);
  await press("event-2");
  assert.match(await text(".receipt"),/原调查第 4 步[\s\S]*单凭这一点/);
  await press(null,"ArrowDown",40);
  assert.equal(await evaluate("document.activeElement.dataset.role"),"stop");
  assert.match(await text("#known"),/未收到答复字节/);
  await press(null,"End",35);
  assert.equal(await evaluate("document.activeElement.dataset.role"),"review");
  assert.match(await text("#known"),/已回滚[\s\S]*报告回滚/);
  await size(320);
  await press("theme");
  await press("language");
  assert.equal(await evaluate("document.documentElement.hasAttribute('data-dark')"),true);
  assert.equal(await text("h1"),"Reviewer confirmed rollback");
  assert.match(await text("#known"),/Reviewer · Step 5/);
  assert.equal(await fits(),true);
  await press("jump");
  assert.equal(await evaluate("document.activeElement.closest('#known')?.id"),"known");
  await press("return");
  assert.equal(await evaluate("document.activeElement.id"),"event-5");

  // Change only a displayed readback, leaving the report and its digest intact.
  const html = await readFile(after.page,"utf8");
  const forged = html.replace('"observations":[{"action":"ask_operator"', '"observations":[{"action":"ask_initiator"');
  assert.notEqual(forged,html);
  const altered = join(scratch,"changed.html");
  await writeFile(altered,forged,{flag:"wx"});
  await visit(pathToFileURL(altered).href);
  await until("altered answer rejected",() => evaluate("!!document.getElementById('rescue')?.innerText.includes('Page check failed')"));
  assert.equal(await evaluate("document.querySelectorAll('.item').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-669 · pipe closed at step 4, reviewer stayed separate, no retry, 320px and modified evidence rejected");
}
