import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";

export async function checkDeskFollow(t, fixture) {
  const { scratch, tab, until, runRelay } = fixture;
  const { page, evaluate, visit, events } = tab;
  const input = refundCaseFixture(fixture);
  const walk = (where, ...args) => runRelay(2, "-m", "demo.refund_walk", "desk-shift", ...args,
    "--out", join(scratch, where), "--json");
  const event = runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-shift", "--sample-archive", "--out", join(scratch, "event"));
  const ticket = walk("ticket", "--next", join(event.folder,"before"), event.report.before_sha256,
    "--select", "1", "--sample-archive");
  // One report handed over twice. Only the ticket is known when the second colleague takes over.
  const pair = ["--join", ticket.folder, ticket.report_sha256];
  const initial = walk("team", ...pair, ...pair);
  assert.equal(initial.report.outlook.priority.proposal, "TIE");
  const late = ["--received", join(event.folder,"after.json"), event.report.after.handoff_sha256];
  const first = walk("first", "--next", initial.folder, initial.report_sha256, ...late);
  const result = walk("follow", "--next", first.folder, first.report_sha256, ...late);
  const { report } = result;
  assert.equal(result.status, "FOLLOW_SAVED");
  assert.deepEqual(report.timeline.map(row => row.previous_sha256), [initial.report_sha256, first.report_sha256]);
  assert.deepEqual(report.timeline.map(row => row.answered_slots), [[4],[]]);
  assert.equal(report.timeline[1].relation, "COPY");
  assert.equal(report.timeline[0].slot, report.timeline[1].slot);
  assert.equal(report.outlook.suggestion.turn, 1);
  assert.equal(report.outlook.suggestion.step, 2);
  const check = runRelay(2, "-m", "demo.refund_walk", "desk-shift", "--check", result.folder, result.report_sha256, "--json");
  assert.deepEqual(check.report, report);
  assert.equal(check.holder_this_command, null);
  assert.equal(check.sdk_this_command, null);
  assert.equal(check.provider_requests + check.new_refund_attempts, 0);
  assert.equal(createHash("sha256").update(await readFile(join(result.folder,"report.json"))).digest("hex"),
    result.report_sha256);

  const size = width => page("Emulation.setDeviceMetricsOverride", {width,height:850,deviceScaleFactor:1,mobile:false});
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const press = async (selector, key="Enter", code=13) => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent", {
      type,key,code:key,windowsVirtualKeyCode:code,nativeVirtualKeyCode:code,
      text:type==="keyDown" && key==="Enter" ? "\r" : "",
    });
  };
  const fits = () => evaluate("document.documentElement.scrollWidth<=innerWidth && " +
    "['.sh-top','.fl-overview','.fl-next','.fl-grid','.fl-remaining','.fl-end']" +
    ".map(s=>document.querySelector(s).getBoundingClientRect()).every((r,i,a)=>!i||r.top>=a[i-1].bottom-1) && " +
    "[...document.querySelectorAll('main,button,.fl-nav,.fl-panel,.fl-request,.fl-trace,.fl-fact,.fl-answer,.fl-command,details[open]')]" +
    ".every(e=>e.scrollWidth<=e.clientWidth+1) && " +
    "document.querySelector('main').clientWidth - document.querySelector('.sh-top').clientWidth < 120 && " +
    "document.querySelector('#receipt-1').getBoundingClientRect().top >= " +
    "document.querySelector('#receipt-0').getBoundingClientRect().bottom");
  await size(1280);
  await visit(pathToFileURL(result.page).href);
  await until("latest receipt",()=>evaluate("!!document.querySelector('#impact')"));
  assert.equal(await fits(),true,"Desktop layout");
  assert.match(await text("h1"),/重复交件/);
  assert.match(await text(".fl-next"),/申请 01 · 第 2 步/);
  assert.match(await text("#impact"),/原问仍待答/);
  assert.match(await text(".fl-trace"),/来件不符[\s\S]*账上变化 ¥0\.00[\s\S]*本单退款回执 0 张/);
  assert.match(await text(".fl-remaining"),/申请金额 ¥25\.00/);
  assert.equal(await text(".fl-command code"),result.check);
  assert.equal(await evaluate("document.querySelector('.fl-end a').getAttribute('href')"),"before/index.html");
  assert.match(await text(".fl-remaining"),/原问仍待答[\s\S]*交易状态读不到[\s\S]*商家交易已回滚/);
  const queue = await text(".fl-remaining");
  await press("#receipt-1","Home",36);
  assert.equal(await evaluate("document.activeElement.id"),"receipt-0");
  assert.match(await text("#impact"),/交件相符[\s\S]*接上待答问题[\s\S]*#04/);
  assert.equal(await text(".fl-remaining"),queue);
  await press("#source-0 summary");
  const evidence = await text("#source-0");
  const reply = report.rows.find(r => r.slots.includes(report.timeline[0].slot));
  for (const pin of [initial.report_sha256, first.report_sha256, event.report.after.handoff_sha256,
    reply.record_sha256, ...reply.evidence.map(e=>e.prompt_sha256)])
    assert.ok(evidence.includes(pin));
  await press("#proof-0 summary");
  for (const lang of ["zh-CN","en"]) {
    if (lang === "en") await press("#language");
    assert.equal(await evaluate("document.documentElement.lang"),lang);
    assert.equal(await evaluate("document.querySelector('#receipt-0').getAttribute('aria-pressed')"),"true");
    assert.equal(await evaluate("document.getElementById('source-0').open"),true);
    for (const width of [320,390,411,560,561,768,850,851,1120,1440]) {
      await size(width);
      assert.equal(await fits(),true,lang + " · " + width);
    }
  }
  assert.match(await text("#impact"),/Matching file/);
  assert.match(await text(".fl-trace"),/Ledger change ¥0\.00[\s\S]*Matching receipts at the time · 0/);
  assert.equal(await text(".fl-command code"),result.check + " --en");
  assert.equal(await evaluate("document.querySelector('.fl-end a').getAttribute('href')"),"before/index.html#en");
  assert.match(await text(".fl-remaining"),/Still awaiting reply[\s\S]*State was unavailable/);
  await press("#receipt-0","ArrowDown",40);
  assert.equal(await evaluate("document.activeElement.id"),"receipt-1");
  assert.match(await text("#impact"),/Duplicate[\s\S]*Still awaiting reply/);
  await press("#tone");
  assert.equal(await fits(),true);
  const original = await readFile(result.page,"utf8");
  const tampered = original.replace(first.report_sha256, "0".repeat(64));
  assert.notEqual(tampered,original);
  const fake = join(scratch,"edited.html");
  await writeFile(fake,tampered,{flag:"wx"});
  await visit(pathToFileURL(fake).href+"#en");
  await until("invalid prior report",()=>evaluate("document.querySelector('#follow')?.innerText.includes('Cannot verify')"));
  assert.equal(await evaluate("document.querySelectorAll('main,button,a').length"),0);
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  t.diagnostic("RPF-676 · answered question, duplicate, stable current queue, change of language, keyboard and tamper stop");
}
