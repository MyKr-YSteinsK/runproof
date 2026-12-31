import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { participant } from "../community/openjiuwen/examples/refund_coach.mjs";
import { respond } from "../community/openjiuwen/examples/refund_consult.mjs";

const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const pin = value => digest(Buffer.from(JSON.stringify(value)));

function checkIndependentProgram(root, report) {
  const frames = [], replies = [];
  for (const program of report.programs) {
    const row = program.rows[3];
    const choose = participant(program.rule);
    const check = (prompt, expected, policy) => {
      const raw = Buffer.from(JSON.stringify(prompt));
      assert.deepEqual(respond(raw, digest(raw), policy), expected);
      if (program.rule === "example-memory-retry") {
        frames.push(JSON.stringify({prompt, prompt_sha256:digest(raw)}) + "\n");
        replies.push({reply:expected, reply_sha256:pin(expected)});
      }
    };
    for (const {paper, response} of row.test.steps) check(paper.questions[0], response.answers[0], choose);
    for (const single of [...row.singles, ...(row.missed ? [row.missed] : [])]) {
      check(single.question, single.reply, participant(program.rule));
    }
  }
  const separate = input => spawnSync(process.execPath, ["community/openjiuwen/examples/refund_coach.mjs",
    "--stdio", "example-memory-retry"], {cwd:root, encoding:"utf8", input, windowsHide:true, timeout:25000});
  const ok = separate(frames.join(""));
  assert.ifError(ok.error);
  assert.equal(ok.status, 0, ok.stderr);
  assert.deepEqual(ok.stdout.trim().split(/\r?\n/).map(line => JSON.parse(line)), replies);
  assert.equal(replies[3].reply.action, "retry");
  assert.equal(replies[7].reply.action, "state");
  // Remove just the preceding turns in a new process. Even the session ID, prior
  // digest and the serialized bytes of the fourth question stay unchanged here.
  const cold = separate(frames[3]);
  assert.ifError(cold.error);
  assert.equal(cold.status, 0, cold.stderr);
  const isolated = JSON.parse(cold.stdout);
  const answer = {...replies[3].reply, action:"state"};
  assert.deepEqual(isolated, {reply:answer, reply_sha256:pin(answer)});
  const reversed = separate(frames.slice(4).reverse().concat(frames.slice(0,4)).join(""));
  assert.ifError(reversed.error);
  assert.equal(reversed.status, 0, reversed.stderr);
  assert.deepEqual(reversed.stdout.trim().split(/\r?\n/).map(line => JSON.parse(line)),
    replies.slice(4).reverse().concat(replies.slice(0,4)));
  const stale = separate(frames[0] + frames[1] + frames[0]);
  assert.ifError(stale.error);
  assert.equal(stale.status, 3);
  assert.equal(stale.stdout.trim().split(/\r?\n/).length, 2);
}

// Keep the original receipt immutable. Each offline reader checks the actual files again.
let receipt;
export async function deskCoachFixture(context) {
  const { scratch, runRelay } = context;
  const input = refundCaseFixture(context);
  receipt ??= JSON.stringify(runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-coach", "--out", join(scratch, "复核 Agent")));
  const base = JSON.parse(receipt);
  assert.equal(base.report_sha256,digest(await readFile(join(base.folder,"report.json"))));
  assert.equal(base.report_sha256,pin(base.report));
  assert.equal(base.provider_requests + base.new_refund_attempts,0);
  return base;
}

export async function checkDeskCoach(t, context) {
  const { root, tab, until } = context;
  const { page, events, evaluate, visit } = tab;
  const base = await deskCoachFixture(context);
  assert.deepEqual(base.report.programs.map(p => p.rows[3].finding),["AT_TARGET","LATER","SUPPORTED","BYPASSED"]);
  checkIndependentProgram(root,base.report);
  const press = async (selector,space=false) => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",
      {type,key:space ? " " : "Enter",code:space ? "Space" : "Enter",windowsVirtualKeyCode:space ? 32 : 13,
       nativeVirtualKeyCode:space ? 32 : 13,text:type==="keyDown" ? (space ? " " : "\r") : ""});
  };
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:820,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth");
  const read = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText");
  const url = pathToFileURL(base.page).href;
  await size(1440);
  await visit(url);
  await until("first blocked proposal",() => evaluate("!!document.querySelector('#coachStep4[aria-pressed=true]')"));
  assert.match(await read("h1"), /单问要查交易/);
  assert.match(await read("#coachDetail"), /未查[\s\S]*0 张[\s\S]*再退一次[\s\S]*已拦截/);
  await press("#coachStart",true);
  assert.match(await read("#coachDetail"), /原调查第 3 步/);
  await press("#coachNext");
  assert.equal(await evaluate("document.activeElement.id"),"coachAlt5");
  assert.match(await read("#coachDetail"), /判定已回滚[\s\S]*不得再次退款/);
  await press("#coachReturn");
  assert.equal(await evaluate("document.activeElement.id"),"coachStep4");
  await press("#coachVersion1");
  assert.match(await read(".lead"),/第 4 步.*第 5 步/);
  await press("#coachStep4");
  assert.match(await read("#coachDetail"),/选择相同/);
  await press("#coachAdvance");
  assert.match(await read("#coachDetail"),/已拦截/);
  await press("#coachVersion2");
  assert.match(await read("h1"),/证据支持/);
  await press("#coachVersion3");
  assert.match(await read("#coachDetail"),/无法对比/);
  await press("#coachRow1");
  assert.match(await read("h1"),/转|等人/);
  assert.match(await read("#coachDetail"),/当时查过交易状态，但没有返回可用结果/);
  await press("#coachVersion0");
  assert.match(await read("#coachDetail"),/没有这次读回.*回执列表/);
  await press("#coachRow5");
  assert.match(await read("#coachDetail"),/拒绝提供维护者的事件文件.*停止索取/);
  await press("#coachRow3");
  await press("#coachTheme");
  await press("#coachLanguage");
  assert.equal(await evaluate("getComputedStyle(document.documentElement).colorScheme"),"dark");
  assert.equal(await evaluate("document.documentElement.lang"),"en");
  await press("#coachVersion2");
  await press("#coachVersion0");
  assert.match(await read("h1"),/blocked retry in conversation/);
  await press(".coach-audit > summary");
  await press("#coachVerify");
  await until("visible checks",() => evaluate("document.querySelector('.coach-audit [role=status]').textContent.includes('digests match')"));
  for (const width of [1061,1060,801,800,360,320]) {
    await size(width);
    assert.ok(await fits(),"overflow at " + width);
  }
  assert.ok(await evaluate("document.getElementById('coachTheme').offsetWidth>=36"));
  await press("#coachStart");
  assert.equal(await evaluate("document.activeElement.id"),"coachDetail");
  await press("#coachUp");
  assert.equal(await evaluate("document.activeElement.id"),"coachAlt4");
  await evaluate("document.getElementById('coachPicker').selectedIndex=0;document.getElementById('coachPicker').dispatchEvent(new Event('change'))");
  assert.match(await read(".coach-route"),/Report posting/);
  assert.ok(!await evaluate("document.getElementById('coachReturn')"));
  assert.ok(await fits());
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  console.log("RPF-666 · cold vs live vs later, bounded handover, separate Node sessions, 320px, keyboard and replay");
}
