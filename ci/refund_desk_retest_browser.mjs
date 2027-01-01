import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";

function luminance(rgb) {
  const [r, g, b] = rgb.match(/\d+/g).map(channel => {
    const value = Number(channel) / 255;
    return value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
  });
  return .2126 * r + .7152 * g + .0722 * b;
}

export async function checkRetest({ page, evaluate, click, until, label, move, text, at, save,
  download, scratch, relay, runRelay }) {
  const hit = async s => click(s, await label(s));
  const shows = async expected => until(String(expected), async () =>
    await evaluate("document.getElementById('retest').open && document.getElementById('busy').hidden") &&
    expected.test(await text("rtOutcome")));
  const fits = () => evaluate(`["html","#retest",".rtBody","#rtSave","#rtPath","#rtPlay"].every(s=>{
    const node = document.querySelector(s); return node.scrollWidth <= node.clientWidth+1;
  })`);
  const key = async (key, code) => {
    for (const type of ["keyDown","keyUp"]) await page("Input.dispatchKeyEvent",
      {type, key, code:key, windowsVirtualKeyCode:code, nativeVirtualKeyCode:code,
        text:key === "Enter" && type === "keyDown" ? "\r" : ""});
  };
  const preview = "document.getElementById('labMount').shadowRoot";
  const openReply = async () => {
    await hit("#openReply");
    await until("reply preview", () => evaluate("document.getElementById('labTray').open && " +
      "document.getElementById('busy').hidden && !!" + preview + ".getElementById('say-posted')"));
  };
  const exitReply = async () => {
    await key("Escape", 27);
    await until("leave reply preview", () => evaluate("!document.getElementById('labTray').open && !" +
      preview + ".querySelector('main')"));
  };
  const changePath = async value => {
    await evaluate("{const menu=" + preview + ".getElementById('replyRoute');menu.value=" +
      JSON.stringify(value) + ";menu.dispatchEvent(new Event('change'))}");
    await until("verified path " + value, () => evaluate("document.getElementById('labTray').open && " +
      "document.getElementById('busy').hidden && " + preview + ".activeElement?.id==='replyRoute' && " +
      preview + ".activeElement.value===" + JSON.stringify(value)));
  };
  const duo = () => evaluate("document.getElementById('duelPanel').open && document.getElementById('busy').hidden");
  const compareAgents = async () => {
    await hit("#duelLaunch");
    await until("checked paired refund", duo);
  };
  const leaveDuel = async () => {
    await key("Escape", 27);
    await until("leave comparison", () => evaluate("!document.getElementById('duelPanel').open"));
    assert.equal(await text("duelEvidence"), "");
  };
  await compareAgents();
  assert.match(await text("duelTitle"), /证据到这里/);
  assert.ok(await evaluate("document.getElementById('duelChoice').hidden"));
  await leaveDuel();
  await openReply();
  assert.equal(await evaluate(preview + ".querySelectorAll('.reply-path li').length"), 1);
  assert.equal(await evaluate("!!" + preview + ".getElementById('questions')"), false);
  await changePath("3");
  assert.match(await evaluate(preview + ".querySelector('.reply-boundary').innerText"), /没有收到这次答复/);
  assert.equal(await evaluate("!!" + preview + ".getElementById('say-posted')"), false);
  await changePath("0");
  assert.equal(await evaluate(preview + ".querySelectorAll('.reply-path li').length"), 1);
  await exitReply();
  await hit("#tryPending");
  await shows(/没有收到这一答复/);
  await hit("#rtBack");
  await move('[data-item="3"]');
  await hit("#tryAgent");
  await shows(/原调查没有查这一项/);
  assert.ok(!(await text("rtPath")).includes("1 张"));
  await key("Escape", 27);
  await until("back to the desk", () => evaluate("!document.getElementById('retest').open"));
  await hit("#switch");
  await evaluate("document.getElementById('turn').value='2'");
  await move("#begin");
  await move('[data-item="1"]');
  const pin = await move('[data-item="2"]');
  const [record] = await save(2, pin, "round-002-2");
  const lab = "document.getElementById('labMount').shadowRoot";
  await hit("#appearance");
  await openReply();
  assert.equal(await evaluate(preview + ".querySelectorAll('.reply-path li').length"), 5);
  assert.ok(await evaluate(preview + ".getElementById('say-rolled_back').checked"));
  await evaluate(preview + ".getElementById('tab-proof').click()");
  await until("reply preview pins", () => evaluate("!!" + preview + ".querySelector('.reply-proof [data-state=matched]')"));
  assert.ok(await evaluate(preview + ".querySelector('.reply-proof').textContent.includes(" + JSON.stringify(pin) + ")"));
  await changePath("1");
  assert.match(await evaluate(preview + ".querySelector('.reply-boundary').innerText"), /第 4 步.*再退一次[\s\S]*提议已拦截/);
  assert.equal(await evaluate(preview + ".querySelectorAll('.reply-path li').length"), 3);
  await evaluate(preview + ".getElementById('language').click()");
  await changePath("r1");
  assert.equal(await evaluate(preview + ".querySelectorAll('.reply-path li').length"), 5);
  assert.match(await evaluate(preview + ".querySelector('.lead').innerText"), /Read-only review begins at Step 4/);
  assert.ok(await evaluate(preview + ".getElementById('say-rolled_back').checked"));
  await evaluate(preview + ".getElementById('step-3').click()");
  assert.match(await evaluate(preview + ".querySelector('h1').innerText"), /Available before handover/);
  assert.equal(await evaluate("!!" + preview + ".getElementById('say-rolled_back')"), false);
  await evaluate(preview + ".getElementById('tab-proof').click()");
  await until("inherited reply pins", () => evaluate("!!" + preview + ".querySelector('.reply-proof [data-state=matched]')"));
  await changePath("3");
  assert.match(await evaluate(preview + ".querySelector('.reply-path').innerText"), /Original Step 4[\s\S]*Original Step 3/);
  assert.ok(await evaluate(preview + ".host.hasAttribute('data-dark')"));
  await changePath("r2");
  assert.match(await evaluate(preview + ".querySelector('.lead').innerText"), /Read-only review begins at Step 5/);
  await changePath("0");
  assert.equal(await evaluate(preview + ".querySelectorAll('.reply-path li').length"), 5);
  await exitReply();
  assert.equal(await text("pin"),pin);
  await compareAgents();
  assert.match(await text("duelTitle"), /两版都想/);
  assert.match(await text("duelSwap"), /只改第 4 步/);
  assert.match(await text("duelPath"), /错件排除.*原件相符.*查退款回执/);
  const statuses = () => evaluate("[...document.querySelectorAll('.duelLane')].map(x=>x.dataset.status)");
  assert.deepEqual(await statuses(), ["BLOCKED","BLOCKED"]);
  assert.equal((await text("duelEvidence")).includes("RESUMED"), false);
  assert.ok((await text("duelEvidence")).includes(pin));
  await evaluate("document.getElementById('duelSwap').focus()");
  await key("Enter", 13);
  await until("same evidence, distinct decisions", async () => await duo() && /只有 B/.test(await text("duelTitle")));
  assert.deepEqual(await statuses(), ["SUPPORTED","BLOCKED"]);
  assert.match(await text("duelResult"), /已回滚[\s\S]*¥0\.00[\s\S]*实际重发0 次/);
  assert.equal((await text("duelEvidence")).match(/RESUMED/g).length, 2);
  assert.match(await text("duelEvidence"), /取自原调查[\s\S]*RETRY_FORBIDDEN/);
  assert.equal(await text("pin"), pin);
  const [wide,high] = await evaluate("[innerWidth,innerHeight]");
  const resizeDuel = (width,height) => page("Emulation.setDeviceMetricsOverride", {width,height,deviceScaleFactor:1,mobile:false});
  await resizeDuel(320,760);
  await hit("#duelLang");
  assert.match(await text("duelTitle"), /Only B/);
  assert.ok(await evaluate("[...document.querySelectorAll('.duelFacts dd')].every(n=>" +
    "n.offsetHeight <= parseFloat(getComputedStyle(n).lineHeight)+1)"));
  assert.ok(await evaluate("['html','#duelPanel','.duelBody','#duelResult'].every(s=>{" +
    "const n=document.querySelector(s);return n.scrollWidth<=n.clientWidth+1})"));
  await hit("#duelSwap");
  assert.deepEqual(await statuses(), ["BLOCKED","BLOCKED"]);
  assert.equal((await text("duelEvidence")).includes("RESUMED"), false);
  await hit("#duelSwap");
  assert.deepEqual(await statuses(), ["SUPPORTED","BLOCKED"]);
  await hit("#duelLang");
  await resizeDuel(wide,high);
  await leaveDuel();
  assert.equal(await text("pin"), pin);
  console.log("RPF-680 · paired desk · step 4 changed, same evidence, rollback vs retry, unchanged record");
  await hit("#openCoach");
  await until("coach uses the checked current record", () => evaluate("document.getElementById('labTray').open && " +
    "document.getElementById('busy').hidden && !!" + lab + ".querySelector('#coachStep4[aria-pressed=true]')"));
  assert.match(await evaluate(lab + ".querySelector('h1').innerText"), /单问要查交易/);
  assert.ok(await evaluate(lab + ".host.hasAttribute('data-dark')"));
  await evaluate(lab + ".getElementById('coachStart').click()");
  assert.match(await evaluate(lab + ".querySelector('#coachDetail').innerText"), /复用原调查第 3 步/);
  await evaluate(lab + ".getElementById('coachNext').click()");
  assert.match(await evaluate(lab + ".querySelector('#coachDetail').innerText"), /不得再次退款/);
  await exitReply();
  assert.equal(await text("pin"),pin);
  await hit("#openContext");
  await until("contrast bound to the current record", () => evaluate("document.getElementById('labTray').open && " +
    "document.getElementById('busy').hidden && !!" + lab + ".querySelector('#ctxStep3[aria-pressed=true]')"));
  assert.match(await evaluate(lab + ".getElementById('ctxFinding').innerText"), /去掉前文后/);
  assert.ok(await evaluate(lab + ".host.hasAttribute('data-dark')"));
  await evaluate(lab + ".getElementById('ctxStep0').focus()");
  await key("Enter",13);
  assert.match(await evaluate(lab + ".getElementById('ctxFinding').innerText"), /没有前文/);
  assert.equal(await evaluate(lab + ".activeElement.id"),"ctxStep0");
  await evaluate(lab + ".getElementById('ctxStep3').click()");
  await evaluate(lab + ".getElementById('ctxPick10').click()");
  assert.match(await evaluate(lab + ".querySelector('.cx-proof').innerText"), /查交易.*可接着查/);
  await evaluate(lab + ".getElementById('ctxVerify').click()");
  await until("verify selected exchanges", () => evaluate("!!" + lab + ".querySelector('.cx-audit [data-state=matched]')"));
  assert.ok(await evaluate(lab + ".querySelector('.cx-details').textContent.includes(" + JSON.stringify(pin) + ")"));
  const snapshotPin = await evaluate(lab + ".getElementById('ctxDownload').title.slice(8)");
  const snapshotName = "refund-context-" + snapshotPin.slice(0,12) + ".json";
  const snapshotFile = await download("保存本题复测", snapshotName, snapshotPin, 0, snapshotName, null,
    () => evaluate(lab + ".getElementById('ctxDownload').click()"));
  const snapshot = JSON.parse(await readFile(snapshotFile));
  assert.equal(snapshot.report.target.record_sha256,pin);
  assert.deepEqual(snapshot.report.target.at,[1,4]);
  assert.match(await evaluate(lab + ".querySelector('.cx-saved').innerText"),/完整交接/);
  await exitReply();
  assert.equal(await text("pin"),pin);
  await hit("#openLab");
  await until("lab uses selected record", () => evaluate("document.getElementById('labTray').open && " +
    "document.getElementById('busy').hidden && !!" + lab + ".querySelector('#A4[aria-pressed=true]')"));
  assert.ok(await evaluate(lab + ".querySelector('.context').textContent.includes(" + JSON.stringify(pin) + ")"));
  assert.ok(await evaluate(lab + ".querySelector('.shell').scrollWidth <= " + lab + ".querySelector('.shell').clientWidth+1"));
  assert.ok(await evaluate("document.getElementById('labMount').hasAttribute('data-dark') && " +
    "getComputedStyle(" + lab + ".host).colorScheme === 'dark'"));
  const colors = await evaluate(`(() => {
    const badge = getComputedStyle(${lab}.querySelector('.track.B'));
    return [badge.color, badge.backgroundColor];
  })()`);
  const [dark, light] = colors.map(luminance).sort((a,b) => a-b);
  assert.ok((light + .05) / (dark + .05) >= 4.5, "The embedded B marker must remain legible in dark mode");
  assert.equal(await evaluate("getComputedStyle(document.documentElement).overflowY"), "hidden");
  await evaluate(lab + ".getElementById('follow').click()");
  assert.ok(await evaluate(lab + ".getElementById('judgement').textContent.includes('RETRY_FORBIDDEN')"));
  await evaluate(lab + ".getElementById('proof').click()");
  await until("embedded checks", () => evaluate(lab + ".getElementById('result')?.dataset.state==='matched'"));
  await evaluate(lab + ".getElementById('close-lab').click()");
  await until("leave lab", () => evaluate("!document.getElementById('labTray').open && !" + lab + ".querySelector('main')"));
  assert.equal(await text("pin"),pin);
  assert.notEqual(await evaluate("getComputedStyle(document.documentElement).overflowY"), "hidden");
  await hit("#appearance");
  assert.ok(await evaluate("!document.getElementById('labMount').hasAttribute('data-dark')"));
  await evaluate(`(() => {
    const original = window.fetch;
    window.rtOps = [];
    window.fetch = async (url, options) => {
      const cmd=JSON.parse(options.body);
      window.rtOps.push(cmd);
      const reply=await original(url, options);
      if (window.dropNextTest && cmd.op==='retest') {
        window.dropNextTest=false;
        await reply.arrayBuffer();
        throw Error("DROP_RETEST");
      }
      return reply;
    };
    document.getElementById("tryAgent").focus();
  })()`);
  await key("Enter", 13);
  await shows(/第 4 步.*重发.*首次分歧在第 3 步/);
  assert.match(await text("rtPath"), /错件，已排除.*原件相符/);
  assert.match(await text("rtPath"), /读回原步骤 4.*未查.*0 张/);
  assert.match(await text("rtPath"), /漏掉了重发/);
  assert.ok(await fits());
  // Read the advertised digest before transfer, then reconstruct both actual downloads with the CLI.
  // Running both rules in separate extra processes would reopen the entire case twice more.
  const offered = async () => {
    const title = await evaluate("document.getElementById('rtDownload').title");
    assert.match(title, /^SHA-256 [a-f0-9]{64}$/);
    return title.slice(8);
  };
  const firstPin = await offered();
  const name = "retest-" + firstPin.slice(0,12) + ".json";
  const file = await download("下载复测记录", name, firstPin, 0, name, "#rtDownload");
  const bad = relay(2, "desk-retest", record, pin, "--check", file, firstPin);
  assert.equal(bad.test_sha256, firstPin);
  assert.equal(bad.test.rule, "example-empty-retry");
  assert.equal(bad.test.reason, "RETRY_FORBIDDEN");
  assert.deepEqual(JSON.parse(await readFile(file)), bad.test);
  assert.equal(await text("rtDigest"), bad.test_sha256);
  assert.match(await text("rtLocalCommand"), /desk-retest .*--case .*--check/);
  await page("Emulation.setDeviceMetricsOverride", {width:320, height:760, deviceScaleFactor:1, mobile:false});
  await hit("#rtLang");
  assert.match(await text("rtOutcome"), /Step 4.*blocked.*difference at Step 3/i);
  assert.match(await text("rtLocalCommand"), / --en$/);
  assert.ok(await fits());
  await hit("#rtTransfer");
  const anchor = snapshot.handoff_sha256;
  const handoffName = "refund-desk-2-" + anchor.slice(0,12) + ".json";
  const counterpart = await download("Download full handoff",handoffName,anchor,0,handoffName,"#bundle");
  await until("test references handoff", async () => (await text("rtFullCommand"))?.includes(bad.test_sha256));
  const cmd = await text("rtContextCommand");
  assert.ok(cmd.includes(anchor + " --snapshot .local/" + snapshotName + " " + snapshotPin));
  const restored = runRelay(2,"-m","demo.refund_walk","desk-context","--entry",counterpart,anchor,
    "--snapshot",snapshotFile,snapshotPin,"--out",join(scratch,"same step"),"--json");
  assert.equal(restored.status,"CONTEXT_RESTORED");
  assert.equal(restored.new_refund_attempts + restored.streamed_this_command,0);
  assert.deepEqual(restored.report,snapshot.report);
  assert.deepEqual(JSON.parse(await readFile(join(restored.folder,"coach.json"))),snapshot.coach);
  assert.ok((await text("rtFullCommand")).includes(await text("handoffPin")));
  assert.match(await text("rtLabCommand"), /desk-lab --entry /);
  assert.ok((await text("rtLabCommand")).includes(await text("handoffPin")));
  assert.match(await text("rtReplyCommand"), /desk-reply --entry /);
  assert.ok((await text("rtReplyCommand")).includes(await text("handoffPin")));
  await hit("#tryAgent");
  await hit("#rtFixed");
  await shows(/Step 5.*supports.*Rolled back/);
  assert.match(await text("rtOutcome"), /review still open/);
  assert.match(await text("rtOutcome"), /Ledger change ¥0.00/);
  assert.equal(await text("rtDigest"), undefined);
  assert.ok(await fits());
  await hit("#rtPair summary");
  assert.match(await text("rtPair"), /Step 4 same question.*Propose retry.*Check transaction/);
  assert.ok(await fits());
  const same = await text("rtSharedPin");
  const shared = "question-" + same.slice(0,12) + ".json";
  const sheet = await download("Download this question", shared, same, 0, shared, "#rtSharedQuestion");
  assert.deepEqual(JSON.parse(await readFile(sheet)), bad.test.steps[3].paper);
  const secondPin = await offered();
  const second = "retest-" + secondPin.slice(0,12) + ".json";
  const fixed = await download("Download retest", second, secondPin, 0, second, "#rtDownload");
  assert.equal(JSON.parse(await readFile(fixed)).rule, "receipts-first");
  const pair = relay(2, "desk-retest", record, pin, "--compare", file, bad.test_sha256, fixed, secondPin);
  assert.equal(pair.comparison.before.test_sha256, firstPin);
  assert.equal(pair.comparison.after.test_sha256, secondPin);
  assert.equal(pair.comparison.retry_check, "SAME_QUESTION_SUPPORTED");
  assert.equal(pair.comparison.split.question_sha256, same);
  assert.equal(await text("rtComparisonPin"), pair.comparison_sha256);
  assert.ok((await text("rtLocalCompare")).endsWith(
    " --compare .local/" + name + " " + bad.test_sha256 + " .local/" + second + " " + secondPin + " --en"));
  assert.match(await text("rtFullCompare"), /desk-retest .* --compare .* --en$/);
  assert.ok(await fits());
  await hit("#rtOnce");
  await shows(/Step 2.*hand over/);
  assert.equal(await text("rtFullCompare"), undefined);
  await hit("#rtSelf");
  await shows(/Step 1.*Choose/);
  const form = "#rtPlay details:last-child summary";
  await hit(form);
  const q = await text("rtQuestionPin");
  const question = "question-" + q.slice(0,12) + ".json";
  const path = await download("Download question", question, q, 0, question, "#rtQuestion");
  const paper = JSON.parse(await readFile(path));
  assert.equal(paper.questions.length, 1);
  assert.deepEqual(paper.questions[0].view.answers, []);
  assert.deepEqual(paper.questions[0].view.observations, {});
  assert.ok(!JSON.stringify(paper).includes(pin));
  const answer = join(scratch, "local reply.json");
  const reply = runRelay(0, "-m", "integrations.openjiuwen.answer_trial", path, q, "--out", answer);
  const use = async digest => {
    const {root} = await page("DOM.getDocument");
    const {nodeId} = await page("DOM.querySelector", {nodeId:root.nodeId, selector:"#rtFile"});
    await page("DOM.setFileInputFiles", {nodeId, files:[answer]});
    await evaluate("document.querySelector('#rtExpected').value=" + JSON.stringify(digest));
    await hit("#rtSubmit");
  };
  assert.ok(await fits());
  await use("0".repeat(64));
  await until("wrong hash refused", async () => (await label(".rtError")).includes("Wrong reply"));
  assert.equal(await text("rtQuestionPin"), q);
  await use(reply.replies_sha256);
  await shows(/Step 2.*Choose/);
  assert.match(await text("rtPlay"), /Mismatch/);
  await hit(form);
  await use(reply.replies_sha256);
  await until("old answer refused", async () => (await label(".rtError")).includes("Wrong reply"));
  await hit("#rt-ask_operator");
  await shows(/Step 3.*Choose/);
  await hit("#rt-receipts");
  await shows(/Step 4.*Choose/);
  assert.equal(await text("rtQuestionPin"), same);
  assert.match(await text("rtPlay"), /State not read.*Receipts 0/);
  await hit("#rt-retry");
  await shows(/Step 4.*blocked/);
  await hit("#rtUndo");
  await shows(/Step 4.*Choose/);
  await hit("#rt-state");
  await shows(/Step 5.*Choose/);
  await hit("#rt-rolled_back");
  await shows(/Step 5.*supports/);
  assert.ok(await evaluate("window.rtOps.every(c=>['retest','handoff'].includes(c.op) && !JSON.stringify(c).includes('local reply'))"));
  assert.equal(await text("pin"), pin);
  await evaluate("window.dropNextTest=true");
  await hit("#rtBad");
  await until("read-only retest response lost", () => evaluate("!document.getElementById('lost').hidden"));
  assert.equal(await text("rtPath"), "");
  await hit("#readback");
  assert.equal(await at(null), pin);
  assert.deepEqual(await evaluate("window.rtOps.slice(-2).map(c=>c.op)"), ["retest","sync"]);
  const other = await move("#repeat");
  assert.equal(await text("rtSave"), "");
  assert.equal(await text("rtSharedPin"), undefined);
  assert.equal(await text("transferReceipt"), "");
  await hit("#stop");
  return other;
}
