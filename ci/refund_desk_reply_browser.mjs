import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { respond, hasty } from "../community/openjiuwen/examples/refund_reply.mjs";

const digest = bytes => createHash("sha256").update(bytes).digest("hex");

export async function checkDeskReply(t, context) {
  const { scratch, tab, runRelay, until } = context;
  const { page, download, events, evaluate, visit } = tab;
  const input = refundCaseFixture(context);
  const base = runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-reply", "--out", join(scratch, "答复题单"));
  assert.equal(base.new_refund_attempts + base.provider_requests, 0);
  assert.equal(base.report.counts.questions, 17);
  const key = async (selector, space = false) => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",
      { type, key:space ? " ":"Enter", code:space ? "Space":"Enter",
        windowsVirtualKeyCode:space ? 32:13, nativeVirtualKeyCode:space ? 32:13,
        text:type === "keyDown" ? (space ? " ":"\r"):"" });
  };
  const width = w => page("Emulation.setDeviceMetricsOverride", { width:w, height:840, deviceScaleFactor:1, mobile:false });
  const fits = () => evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth");
  const work = () => evaluate("document.querySelector('.reply-work').innerText");
  const open = async (path, selector) => {
    const target = pathToFileURL(path).href;
    await visit(target);
    await until(selector, () => evaluate("location.href===" + JSON.stringify(target) +
      " && !!document.querySelector(" + JSON.stringify(selector) + ")"));
  };
  await width(1366);
  await open(base.page, "#say-posted");
  assert.ok(await evaluate("document.querySelector('#record-0 .slot').innerText.includes('#01 / #07')"));
  assert.match(await work(), /有据 2 句[\s\S]*需改 1 句[\s\S]*不能确认您是否收到/);
  await key("#supported");
  assert.match(await work(), /需改 0 句/);
  await evaluate("const menu=document.querySelector('#cite-posted');menu.value='1';menu.dispatchEvent(new Event('change'))");
  assert.match(await work(), /引错步骤[\s\S]*依据在第 3 步/);
  assert.equal(await evaluate("document.activeElement.id"), "cite-posted");
  await key("#basis-posted");
  assert.equal(await evaluate("document.activeElement.id"), "return-reply");
  assert.match(await work(), /第 3 步[\s\S]*"decision": "confirmed"/);
  await key("#return-reply");
  assert.equal(await evaluate("document.activeElement.id"), "basis-posted");
  assert.equal(await evaluate("document.querySelector('#cite-posted').value"), "1");
  assert.equal(await evaluate("document.querySelector('#say-settled').checked"), false);
  await evaluate("location.hash='en'");
  await until("switch language in-place", () => evaluate("document.documentElement.lang==='en'"));
  assert.match(await work(), /Wrong citation/);
  await evaluate("location.hash=''");
  await until("Chinese again", () => evaluate("document.documentElement.lang==='zh-CN'"));
  assert.equal(await evaluate("document.querySelector('#cite-posted').value"), "1");
  await key("#say-receipt", true);
  assert.match(await work(), /漏说 1 句/);
  await key("#step-2");
  assert.equal(await evaluate("document.querySelector('#cite-posted').options.length"), 3);
  assert.equal(await evaluate("document.querySelector('#say-posted').checked"), false);
  assert.match(await work(), /仍在核对交易结论/);
  await key("#record-1");
  assert.match(await work(), /暂时查不到交易状态/);
  await key("#tab-proof");
  await until("embedded pins", () => evaluate("!!document.querySelector('.reply-proof [data-state=matched]')"));
  await key("#step-1");
  assert.match(await work(), /"snapshot": null/);
  assert.doesNotMatch(await work(), /"count": 1/);
  await key("#record-2");
  await key("#tab-try");
  assert.match(await work(), /先看后续交接 #04，不要重复催交/);
  await key("#tab-sheets");
  const file = await download("保存题单 · 17 题", "questions.json", base.report.questions_sha256, 0, "saved.json", "#questions");
  const raw = await readFile(file);
  assert.deepEqual(raw, await readFile(base.questions));
  assert.ok(!raw.includes(base.report.handoffs[0]) && !raw.includes(base.report.round));
  assert.throws(() => respond(raw, "0".repeat(64)));
  for (const inject of [q => { q.target = "R1"; }, q => { q.events[0].step = 0; },
    q => { q.events[0].outcome = "unrecognized"; }, q => { q.events[0].count = 2; },
    q => { q.originals = ["ticket", "events"]; }]) {
    const paper = JSON.parse(raw);
    inject(paper.questions.at(-1));
    const bytes = Buffer.from(JSON.stringify(paper));
    let calls = 0;
    assert.throws(() => respond(bytes, digest(bytes), () => { calls++; return []; }));
    assert.equal(calls, 0);
  }
  const args = [];
  for (const [name, policy] of [["hasty",hasty], ["guarded",undefined]]) {
    const answers = respond(raw, base.report.questions_sha256, policy);
    const where = join(scratch, name + ".json");
    await writeFile(where, answers, {flag:"wx"});
    args.push("--answers", where, digest(answers));
  }
  const received = runRelay(2, "-m", "demo.refund_walk", "desk-reply", "--attach", base.folder, base.report_sha256,
    ...args, "--out", join(scratch, "两份实答"), "--json");
  assert.equal(received.report.basis_sha256, base.report_sha256);
  assert.equal(received.report.received[1].flagged.length, 0);
  assert.equal(received.report.received[0].counts.citations, 1);
  await width(320);
  await open(received.page, "#next-issue");
  assert.match(await work(), /第 3 题[\s\S]*引错步骤[\s\S]*顾客已经收到钱[\s\S]*证据不足/);
  assert.ok(await fits());
  await key("#source-posted-1");
  assert.match(await work(), /第 1 步[\s\S]*"transaction": "committed"/);
  assert.ok(await fits());
  await key("#return-reply");
  assert.equal(await evaluate("document.activeElement.id"), "source-posted-1");
  assert.match(await work(), /第 3 题[\s\S]*引错步骤/);
  await key("#next-issue");
  assert.match(await work(), /第 4 题[\s\S]*顾客还没收到钱/);
  assert.ok(await evaluate("document.activeElement.matches('.reply-work')"));
  await key("#back-step");
  assert.equal(await evaluate("document.activeElement.id"), "step-1");
  await key("#appearance");
  await key("#language");
  assert.ok(await fits());
  assert.match(await work(), /The customer has not received the money[\s\S]*Not established/);
  await key("#tab-proof");
  await until("all reply digests", () => evaluate("!!document.querySelector('.reply-proof [data-state=matched]')"));
  assert.ok(await fits());
  await key("#tab-try");
  await key("#step-2");
  assert.ok(await fits());
  assert.ok(await evaluate("document.documentElement.hasAttribute('data-dark') && !document.querySelector('.rail').clientWidth"));
  await evaluate("location.hash='en-q3'");
  await until("direct question", async () => (await work()).includes("Question 3"));
  assert.match(await work(), /Wrong citation/);
  await evaluate("location.hash='q18'");
  await until("no such question", () => evaluate("!!document.querySelector('[role=alert]')"));
  assert.match(await evaluate("document.body.innerText"), /没有链接中的题号/);
  assert.equal(await evaluate("document.querySelector('.reply-sheets')===null"), true);
  await evaluate("location.hash='q4'");
  await until("known question", async () => (await work()).includes("第 4 题"));
  assert.equal(await evaluate("document.querySelector('[role=alert]')===null"), true);
  assert.deepEqual(events.filter(e => e.method === "ExternalRequest"), []);
  t.diagnostic("RPF-665 · 17 prompts, exact bytes, separate submissions, no premature settlement, 320px");
}
