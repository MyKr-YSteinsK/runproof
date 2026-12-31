import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { hasty, respond, respondLine } from "../community/openjiuwen/examples/refund_reply.mjs";

const digest = bytes => createHash("sha256").update(bytes).digest("hex");

async function checkLineProtocol(root, exercise) {
  const raw = await readFile(exercise.questions);
  const {questions} = JSON.parse(raw);
  const {answers} = JSON.parse(respond(raw, exercise.report.questions_sha256));
  const line = value => JSON.stringify(value) + "\n";
  const frames = questions.map((prompt, i) => {
    const frame = {prompt, prompt_sha256:digest(JSON.stringify(prompt))};
    const output = JSON.parse(respondLine(Buffer.from(JSON.stringify(frame))));
    assert.deepEqual(output, {reply:answers[i],reply_sha256:digest(JSON.stringify(answers[i]))});
    assert.throws(() => respondLine(Buffer.from(JSON.stringify({...frame,private:true}))));
    return line(frame);
  });
  const client = input => spawnSync(process.execPath, ["community/openjiuwen/examples/refund_reply.mjs","--stdio"],
    {cwd:root, encoding:"utf8", input, windowsHide:true, timeout:18000});
  const ok = client(frames.join(""));
  assert.ifError(ok.error);
  assert.equal(ok.status,0,ok.stderr);
  assert.deepEqual(ok.stdout.trim().split(/\r?\n/).map(s => JSON.parse(s).reply),answers);
  for (const bad of [frames[0], frames[1].trimEnd(), "X".repeat(4097)+"\n", frameWithWrongPin()]) {
    const stopped = client(frames[0]+bad);
    assert.ifError(stopped.error);
    assert.equal(stopped.status,3);
    assert.equal(stopped.stdout,ok.stdout.split("\n")[0]+"\n");
  }
  function frameWithWrongPin() {
    return line({prompt:questions[1],prompt_sha256:digest(JSON.stringify(questions[0]))});
  }
}

export async function checkDeskReplyPath(t, context) {
  const { scratch, root, runRelay, until } = context;
  const { page, evaluate, visit, events } = context.tab;
  const input = refundCaseFixture(context);
  const coach = runRelay(2, "-m", "ci.test_refund_case", "--walk", input.folder, input.case_sha256,
    "desk-coach", "--out", join(scratch,"整场"));
  const route = (name, ...args) => runRelay(2, "-m", "demo.refund_walk", "desk-reply", "--coach",
    coach.folder, coach.report_sha256, "--program", ...args, "--out", join(scratch,name), "--json");
  const base = route("先查回执","3");
  assert.equal(base.report.route.coach_sha256,coach.report_sha256);
  assert.equal(base.report.counts.copy_flags,3);
  assert.equal(base.report_sha256,digest(await readFile(join(base.folder,"report.json"))));
  await checkLineProtocol(root,base);
  const size = width => page("Emulation.setDeviceMetricsOverride",{width,height:820,deviceScaleFactor:1,mobile:false});
  const fits = () => evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth");
  const text = selector => evaluate("document.querySelector("+JSON.stringify(selector)+").innerText");
  const press = async selector => {
    await evaluate("document.querySelector("+JSON.stringify(selector)+").focus()");
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent", {
      type,key:"Enter",code:"Enter",windowsVirtualKeyCode:13,nativeVirtualKeyCode:13,text:type==="keyDown" ? "\r" : "",
    });
  };
  const open = async (file, hash = "") => {
    const href = pathToFileURL(file).href + hash;
    await visit(href);
    await until("reply page for this route", () => evaluate("location.href==="+JSON.stringify(href)+
      " && !!document.querySelector('.reply-route')"));
  };
  const matched = () => until("verified replay, records and prompts", () =>
    evaluate("!!document.querySelector('.reply-proof [data-state=matched]')"));
  await size(1440);
  await open(base.page);
  assert.match(await text(".reply-copied"), /原稿引第 2 步.*这次依据在第 1 步/);
  assert.match(await text("#finding-receipt"), /引错步骤/);
  await press("#basis-receipt");
  assert.equal(await evaluate("document.activeElement.id"),"return-reply");
  await matched();
  assert.match(await text("h1"), /实际查到了什么/);
  assert.match(await text(".kicker"), /第 1 步/);
  assert.match(await text(".reply-work"), /来自原调查第 2 步[\s\S]*"rows"/);
  assert.doesNotMatch(await text(".reply-work"), /"snapshot"/);
  await press("#return-reply");
  assert.equal(await evaluate("document.activeElement.id"),"basis-receipt");
  await press("#supported");
  assert.match(await text("#summary"), /有据 2 句[\s\S]*需改 0 句/);
  assert.equal(await evaluate("document.getElementById('cite-receipt').value"),"1");
  await press("#step-1");
  assert.doesNotMatch(await text(".kicker"), /已核实/);
  assert.match(await text(".reply-copied"), /漏说/);
  assert.match(await text(".reply-advice"), /一张匹配.*仍在核对/);
  assert.equal(await evaluate("document.getElementById('cite-receipt').options.length"),2);
  await press("#record-1");
  assert.match(await text(".reply-boundary"), /没有这次查询记录/);
  assert.ok(!await evaluate("document.getElementById('supported')"));
  await press("#record-2");
  assert.match(await text(".reply-forks"), /#04[\s\S]*第 5 步/);
  await press("#follow-3");
  assert.equal(await evaluate("document.getElementById('step-5').getAttribute('aria-pressed')"),"true");
  assert.match(await text(".reply-advice"), /回滚/);
  await press("#appearance");
  await press("#language");
  await press("#record-0");
  assert.equal(await evaluate("getComputedStyle(document.documentElement).colorScheme"),"dark");
  for (const w of [1200,1060,801,800,580,360,320]) {
    await size(w);
    assert.ok(await fits(),"draft overflow at " + w);
  }
  await press("#basis-receipt");
  await matched();
  assert.ok(await fits());
  assert.match(await text("#return-reply"), /Back to draft · Step 3/);
  assert.match(await text(".reply-work"), /From original Step 2/);
  await size(1280);
  const wrong = respond(await readFile(base.questions),base.report.questions_sha256,hasty);
  const candidate = join(scratch,"实际答卷.json");
  await writeFile(candidate,wrong,{flag:"wx"});
  const answered = runRelay(2, "-m", "demo.refund_walk", "desk-reply", "--attach", base.folder, base.report_sha256,
    "--answers",candidate,digest(wrong),"--out",join(scratch,"已收答"),"--json");
  await open(answered.page,"#q3");
  assert.match(await text("h1"),/答卷说了什么/);
  assert.match(await text(".reply-sheets"),/引错步骤[\s\S]*依据在第 3 步[\s\S]*引自第 2 步/);
  await press("#source-posted-1");
  assert.match(await text(".reply-work"),/来自原调查第 1 步[\s\S]*"snapshot"/);
  await matched();
  await press("#return-reply");
  assert.equal(await evaluate("document.activeElement.id"),"source-posted-1");
  const review = route("单独接手","1","--reviewer");
  await open(review.page);
  assert.match(await text(".lead"), /从第 4 步改走只读调查/);
  assert.match(await text(".reply-steps"), /接手前[\s\S]*接手后/);
  await press("#step-3");
  assert.ok(!await evaluate("document.getElementById('say-receipt')"));
  await press("#step-5");
  await press("#tab-proof");
  await matched();
  assert.match(await text(".reply-work"), /被拦提议.*第 4 步/);
  await press("#record-0");
  assert.match(await text("h1"), /没有发生接手/);
  await press("#tab-try");
  await size(320);
  assert.ok(await fits());
  assert.deepEqual(events.filter(e=>e.method==="ExternalRequest"),[]);
  console.log("RPF-667 · actual receipt step, separate handover, per-question Node, keyboard, no network, 320px");
}
