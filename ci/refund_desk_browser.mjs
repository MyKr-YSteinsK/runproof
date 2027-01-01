import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { checkOrders, checkWorklist } from "./refund_desk_progress_browser.mjs";
import { checkDeskSupport } from "./first_use_browser.mjs";
import { checkCustomer } from "./refund_desk_customer_browser.mjs";
import { checkRange } from "./refund_desk_range_browser.mjs";
import { checkRetest } from "./refund_desk_retest_browser.mjs";
import { checkDrill } from "./refund_desk_drill_browser.mjs";

// Separate CLI processes check immutable downloads. Wait for all of them, even if one fails.
async function independentCommands(python, cwd, jobs) {
  const runs = await Promise.all(jobs.map(({ args, timeout }) => new Promise(resolve => {
    execFile(python, args, { cwd, encoding: "utf8", timeout, windowsHide: true },
      (error, stdout, stderr) => resolve({ status: error ? error.code : 0, stdout, stderr }));
  })));
  return runs.map(({ status, stdout, stderr }, i) => {
    assert.equal(status, jobs[i].code, stderr || stdout);
    return stdout;
  });
}

export async function checkRefundDesk(t, context) {
  const { filed, root, python, scratch, open, until, runRelay } = context;
  const entry = refundCaseFixture(context);
  const original = [entry.folder, entry.case_sha256];
  const fixture = ["-m", "ci.test_refund_case", "--walk", ...original];
  const first = context.prepare && runRelay(0, ...fixture, "desk-prepare", "--out", join(scratch, "准备首问"));
  const deskModule = context.orders ? ["-m", "demo.refund_walk"] : fixture;
  const args = ["-E", "-S", "-B", "-X", "utf8", ...deskModule, "desk", "--out", join(scratch, "交件记录")];
  if (context.orders) args.push("--orders", "--save-worklist", join(scratch, "订单"), "--json");
  if (first) args.push("--handoff", first.file, first.sha256);
  if (context.worklist) args.push("--save-worklist", join(scratch, "退款工单"));
  if (filed) args.push("--sample-archive");
  const child = spawn(python, args, { cwd: root, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
  const replies = [];
  let errors = "";
  child.stderr.on("data", b => { errors += b.toString(); });
  const lines = createInterface({ input: child.stdout });
  lines.on("line", line => replies.push(line));
  const exit = new Promise(resolve => {
    child.on("close", resolve);
    child.on("error", e => { errors += e.message; resolve(-1); });
  });
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) child.kill();
    await exit;
    lines.close();
  });
  await until("desk startup", () => replies.length || child.exitCode !== null, 30000);
  assert.ok(replies.length, errors);
  const ready = JSON.parse(replies[0]);
  assert.equal(ready.status, "DESK_READY");
  if (!context.orders) assert.equal(ready.case_sha256, entry.case_sha256);
  assert.equal(ready.attempts, 0);
  const { origin, hostname } = new URL(ready.url);
  assert.equal(hostname, "127.0.0.1");
  const { visit, evaluate, download, click, copy, page, events } = await open(origin);
  const text = id => evaluate("document.getElementById(" + JSON.stringify(id) + ")?.textContent");
  const label = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").innerText.trim()");
  const at = async old => until("the checked desk position", async () => {
    const next = await text("pin");
    return next && next !== old && await evaluate("document.getElementById('busy').hidden") && next;
  });
  const move = async selector => {
    const previous = await text("pin");
    await click(selector, await label(selector));
    return at(previous);
  };
  const save = async (turn, pin, number) => {
    const name = "refund-" + turn + "-" + pin.slice(0, 12) + ".json";
    const file = await download("下载这份记录", name, pin, 0, name, "#download");
    const bytes = await readFile(file);
    assert.deepEqual(bytes, await readFile(join(ready.records, number + ".json")));
    return [file, JSON.parse(bytes)];
  };
  await visit(ready.url);
  assert.equal(await at(null), ready.record_sha256);
  if (context.orders) {
    const pin = await checkOrders({ page, evaluate, click, until, at, label, text, move });
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, pin);
    assert.equal(end.refund_retries, 0);
    assert.equal(end.provider_requests, 0);
    assert.ok(!events.some(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"));
    console.log("RPF-683 order search, equal amount mismatch, one fen, verified handoff");
    return;
  }
  assert.match(await text("stage"), /第 3 笔/);
  if (context.worklist) {
    const pin = await checkWorklist({ page, evaluate, click, until, at, label, text, move });
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, pin);
    assert.equal(end.worklist, ready.worklist);
    assert.match(end.worklist, /desk --worklist .*退款工单' [a-f0-9]{64}$/);
    assert.equal(end.refund_retries, 0);
    assert.equal(end.provider_requests, 0);
    assert.ok(!events.some(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"));
    console.log("RPF-681 worklist, wrong file, reload, verified continuation and handover copy");
    console.log("RPF-682 saved case history and reopen command");
    return;
  }
  if (context.diagnostics) {
    const pin = await checkDeskSupport({ page, evaluate, click, until, at, label, text, ready, save });
    assert.equal(await exit, 0, errors);
    const stopped = JSON.parse(replies[1]);
    assert.equal(stopped.record_sha256, pin);
    assert.equal(stopped.refund_retries, 0);
    assert.equal(stopped.provider_requests, 0);
    assert.ok(!events.some(x => x.method === "ExternalRequest" || x.method === "Runtime.exceptionThrown"));
    console.log("RPF-656 · browser check before and after one delivery, same record after readback");
    return;
  }
  if (context.retest || context.drill) {
    const relay = (code, ...args) => runRelay(code, ...fixture, ...args);
    const check = context.drill ? checkDrill : checkRetest;
    const pin = await check({ page, evaluate, click, until, label, move, text, at, save, download, scratch, relay, runRelay, visit });
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, pin);
    assert.equal(end.refund_retries, 0);
    assert.equal(end.provider_requests, 0);
    assert.ok(!events.some(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"));
    if (!context.drill) console.log("RPF-660 · retest split at 3, retry at 4, two downloads rechecked, no live delivery");
    return;
  }
  if (context.range) {
    const relay = (code, ...args) => runRelay(code, ...fixture, ...args);
    const pin = await checkRange({ page, evaluate, click, until, label, move, text, at, save, download, scratch, relay });
    assert.equal(await exit, 0, errors);
    const ended = JSON.parse(replies[1]);
    assert.equal(ended.record_sha256, pin);
    assert.equal(ended.refund_retries, 0);
    assert.equal(ended.provider_requests, 0);
    assert.ok(!events.some(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"));
    console.log("RPF-658 · scope checked before contact, one lost reply, one verified reuse, one refused reuse");
    return;
  }
  if (context.customer) {
    const check = (code, ...args) => runRelay(code, ...fixture, "desk-check", ...args);
    const pin = await checkCustomer({ page, evaluate, click, until, label, move, text, at, save, entry, check });
    assert.equal(await exit, 0, errors);
    const ended = JSON.parse(replies[1]);
    assert.equal(ended.record_sha256, pin);
    assert.equal(ended.refund_retries, 0);
    assert.equal(ended.provider_requests, 0);
    assert.ok(!events.some(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"));
    console.log("RPF-657 · wrong registration before pickup, separate customer copy checked again after handoff");
    return;
  }
  if (context.intake) {
    await click("#fromNote", "从交班话开始");
    await evaluate("document.querySelector('#message').value = '同事提供 R-AAAAAAAA。昨天 25 元退款是否已到账？<img> '");
    const initial = await move("#askForRegister");
    assert.match(await text("intakeCard"), /同金额有 3 笔/);
    assert.equal(await evaluate("document.querySelector('#intakeCard img')"), null);
    assert.equal(await evaluate("document.querySelectorAll('[data-item],#claims input').length"), 0);
    assert.equal(await text("serial"), "");
    const [raw, question] = await save("intake", initial, "round-002-0-intake-" + initial.slice(0, 16));
    const check = (code, file, pin) => runRelay(code, ...fixture, "desk-check", file, pin);
    assert.equal(question.route, null);
    const before = check(2, raw, initial);
    assert.equal(before.turn, null);
    assert.deepEqual(before.steps, []);
    await move("#echo");
    assert.match(await text("intake"), /不能选单/);
    const conflict = await move("#conflict");
    assert.match(await text("intake"), /登记指向不同申请/);
    await evaluate(`(() => {
      const send = window.fetch;
      window.registerOps = [];
      window.fetch = async (url, options) => {
        const op = JSON.parse(options.body).op;
        window.registerOps.push(op);
        const response = await send(url, options);
        if (op === "register" && response.ok) {
          await response.arrayBuffer();
          throw Error("DROP_REGISTRATION_REPLY");
        }
        return response;
      };
      return true;
    })()`);
    await click("#supply-2", await label("#supply-2"));
    await until("no second registration", () => evaluate("!document.getElementById('lost').hidden"));
    await click("#readback", "只读核对进度");
    const located = await at(conflict);
    assert.deepEqual(await evaluate("window.registerOps"), ["register", "sync"]);
    assert.match(await text("intake"), /第 2 笔.*转述的申请号不同/);
    assert.equal(await text("total"), "0 / 2");
    const [request] = await save(2, located, "round-002-0-intake-" + located.slice(0, 16));
    const mid = check(2, request, located);
    assert.deepEqual(mid.steps, ["ask_initiator"]);
    assert.deepEqual(mid.observed.reads, []);
    assert.equal(mid.intake.questions, 3);
    await move('[data-item="2"]');
    const done = await move('[data-item="2"]');
    const [record] = await save(2, done, "round-002-2-intake-" + done.slice(0, 16));
    const final = check(2, record, done);
    assert.equal(final.result.decision, "rolled_back");
    assert.equal(final.result.review, false);
    assert.equal(final.review, true);
    assert.match(await text("answer"), /人工核对登记/);
    await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 810, deviceScaleFactor: 1, mobile: false });
    await click("#lang", "English");
    assert.match(await text("intake"), /Check which request/);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
    await click("#stop", "End");
    assert.equal(await exit, 0, errors);
    assert.equal(JSON.parse(replies[1]).refund_retries, 0);
    assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
    console.log("RPF-654 registration · two conflicting references, one lost response, no premature file or ledger read");
    return;
  }
  if (context.one) {
    await click("#switch", "换一笔或换材料");
    await evaluate("document.getElementById('turn').value = '2'; document.getElementById('start').value = 'none'");
    const before = await move("#begin");
    await click("#oneChoice summary", await label("#oneChoice summary"));
    const select = (id, value) => evaluate(`(() => {
      const item = document.getElementById(${JSON.stringify(id)});
      item.value = ${JSON.stringify(value)};
      item.dispatchEvent(new Event("change"));
      return item.value;
    })()`);
    await select("oneSource", "8");
    assert.match(await text("oneChoice"), /For this request I can look up/);
    assert.match(await label("#oneChoice mark"), /previous visit/);
    assert.match(await text("oneChoice"), /判断不同/);
    assert.match(await text("oneApply"), /不提问/);
    await select("oneSource", "13");
    assert.match(await text("oneApply"), /只问一次.*办理时段/);
    assert.equal(await text("pin"), before);
    await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 820, deviceScaleFactor: 1, mobile: false });
    await click("#lang", "English");
    assert.ok(await evaluate("document.getElementById('oneChoice').open && document.documentElement.scrollWidth <= innerWidth"));
    assert.equal(await evaluate("document.getElementById('oneSource').value"), "13");
    assert.match(await text("oneApply"), /Ask once.*Time of day/);
    await click("#lang", "中文");
    await evaluate(`(() => {
      const send = window.fetch;
      window.oneCalls = [];
      window.fetch = async (url, options) => {
        const op = JSON.parse(options.body).op;
        window.oneCalls.push(op);
        const response = await send(url, options);
        if (op === "one" && response.ok) {
          await response.arrayBuffer();
          throw Error("DROP_FIRST_QUESTION");
        }
        return response;
      };
      return true;
    })()`);
    await click("#oneApply", await label("#oneApply"));
    await until("check the single question", () => evaluate("!document.getElementById('lost').hidden"));
    await click("#readback", "只读核对进度");
    await at(before);
    assert.deepEqual(await evaluate("window.oneCalls"), ["one", "sync"]);
    assert.match(await text("stage"), /1 \/ 1.*尚未取件/);
    assert.match(await text("clueCue"), /下午/);
    assert.doesNotMatch(await text("clueCue"), /线上|窗口/);
    await move('[data-clue="pm"]');
    assert.equal(await evaluate("document.querySelectorAll('#clueStart,#oneSource').length"), 0);
    const complete = await move("#clueReuse");
    assert.deepEqual(await evaluate("window.oneCalls"), ["one", "sync", "answer", "reuse"]);
    assert.match(await text("stage"), /已回滚/);
    assert.match(await text("clueLog"), /已问 1 次.*只取位置 3 .*沿用答复.*只取位置 1 /);
    const [file, saved] = await save(2, complete, "round-002-2-clue-" + complete.slice(0,16));
    const checked = runRelay(0, ...fixture, "desk-check", file, complete);
    assert.deepEqual(checked.clues.map(v => [v.questions,v.position,v.reads]), [[1,3,1],[0,1,1]]);
    assert.equal(checked.clues[0].one.source.advice.field, "batch");
    assert.equal(checked.controls[1].result.reason, "RETRY_FORBIDDEN");
    assert.equal(saved.schema, "runproof-refund-desk/v4");
    const packet = runRelay(0, ...fixture, "desk-send", file, complete, "--out", join(scratch,"question.json"));
    const name = "refund-desk-2-" + packet.sha256.slice(0,12) + ".json";
    await download("下载完整交接", name, await readFile(packet.file), 0, name, "#bundle");
    assert.ok((await text("studyCommand")).endsWith("desk-study .local/" + name + " " + packet.sha256));
    await move("#repeat");
    assert.equal(await text("transferReceipt"), "");
    assert.equal(await text("clueLog"), "");
    await click("#oneChoice summary", await label("#oneChoice summary"));
    await select("oneSource", "19");
    assert.match(await text("oneApply"), /转人工/);
    await click("#stop", "结束");
    assert.equal(await exit, 0, errors);
    assert.equal(JSON.parse(replies[1]).refund_retries, 0);
    assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
    console.log("RPF-655 one reply · recorded quote, one lost response, two separately verified files");
    return;
  }
  if (context.clues) {
    await click("#switch", "换一笔或换材料");
    await evaluate("document.getElementById('turn').value = '2'; document.getElementById('start').value = 'none'");
    await move("#begin");
    await move("#clueStart");
    assert.match(await text("clueCue"), /线上.*下午/);
    assert.equal(await evaluate("document.getElementById('handover').hidden"), true);
    const questionPin = await text("pin");
    const scores = () => evaluate(`Array.from(document.querySelectorAll('#clueWhy meter'), m =>
      [m.getAttribute("aria-label"), m.value, m.max, m.parentElement.classList.contains("chosen")])`);
    await click("#clueWhy summary", await label("#clueWhy summary"));
    assert.deepEqual(await scores(), [["办理渠道能分清的份数", 3, 3, true], ["办理时段能分清的份数", 3, 3, false]]);
    assert.match(await text("clueWhy"), /合计 5 问.*合计 5 问.*三项都相同，按目录顺序先问办理渠道/);
    assert.match(await text("clueWhy"), /线上.*2 份.*再问办理时段/);
    assert.match(await text("clueWhy"), /门店.*1 份.*核对唯一候选/);
    await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 810, deviceScaleFactor: 1, mobile: false });
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
    assert.equal(await text("pin"), questionPin);
    const mid = await move('[data-clue="web"]');
    assert.match(await text("stage"), /什么时候办.*还剩 2 份/);
    await click("#clueWhy summary", await label("#clueWhy summary"));
    assert.equal(await evaluate("document.querySelectorAll('#clueWhy .possible').length"), 2);
    assert.deepEqual(await scores(), [["办理时段能分清的份数", 2, 2, true]]);
    assert.match(await text("clueWhy"), /最多剩 1 份 · 合计 2 问/);
    assert.doesNotMatch(await text("clueWhy"), /三项都相同/);
    const [record] = await save(2, mid, "round-002-0-clue-" + mid.slice(0, 16));
    const replay = (code, file, pin) => runRelay(code, ...fixture, "desk-check", file, pin);
    const before = replay(2, record, mid);
    assert.equal(before.clues[0].field, "batch");
    assert.equal(before.clues[0].reads, 0);
    assert.deepEqual(before.observed.reads, []);
    await move('[data-clue="pm"]');
    assert.match(await text("clueLog"), /只取位置 3 .*已交给第 2 笔/);
    assert.match(await text("observed"), /未查/);
    // Losing the last reply must not repeat pickup or allow switching to the manual buttons.
    await evaluate(`(() => {
      const send = window.fetch;
      window.clueCalls = [];
      window.fetch = async (url, options) => {
        const op = JSON.parse(options.body).op;
        window.clueCalls.push(op);
        const response = await send(url, options);
        if (op === "reuse" && response.ok) {
          await response.arrayBuffer();
          throw Error("DROP_REUSE_REPLY");
        }
        return response;
      };
      return true;
    })()`);
    const previous = await text("pin");
    await click("#clueReuse", "沿用这次答复");
    await until("no speculative second send", () => evaluate("!document.getElementById('lost').hidden"));
    await click("#readback", "只读核对进度");
    const matched = await at(previous);
    assert.deepEqual(await evaluate("window.clueCalls"), ["reuse", "sync"]);
    assert.match(await text("stage"), /已回滚/);
    assert.match(await text("clueLog"), /沿用答复，未重问.*只取位置 1 .*已交给第 2 笔/);
    const [complete] = await save(2, matched, "round-002-2-clue-" + matched.slice(0, 16));
    const after = replay(0, complete, matched);
    assert.deepEqual(after.clues.map(c => [c.questions, c.position, c.reads]), [[2, 3, 1], [0, 1, 1]]);
    assert.equal(await evaluate("document.querySelectorAll('#clueLog .clueReceipt').length"), 2);
    assert.equal(after.controls[1].result.reason, "RETRY_FORBIDDEN");
    await move("#repeat");
    await move("#clueStart");
    const held = await move('[data-clue="refused"]');
    assert.match(await text("stage"), /停止取件.*申请人不愿回答/);
    assert.match(await text("clueBox"), /不代表保管人拒交/);
    assert.equal(await evaluate("document.querySelectorAll('[data-clue], #clueReuse, [data-item]').length"), 0);
    await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 810, deviceScaleFactor: 1, mobile: false });
    await click("#lang", "English");
    assert.match(await text("clueLog"), /No pickup · Files opened · 0/);
    assert.match(await text("answer"), /manually/);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
    await click("#stop", "End");
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, held);
    assert.equal(end.refund_retries, 0);
    assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
    console.log("RPF-652 live clues · separate holders, one lost reply, no repeated pickup");
    console.log("RPF-674 · two questions, alternative splits, stable pin, two verified originals, no extra pickup");
    return;
  }
  if (first) {
    assert.equal(first.status, "DESK_PREPARED");
    assert.equal(first.new_refund_attempts, 0);
    assert.equal(first.record_sha256, ready.record_sha256);
    assert.match(await text("resumed"), /已复算 1 步.*沿用上一次提问.*未发起退款/);
    assert.match(await text("activity"), /本轮新执行 0 步，openJiuwen 新调用工具 0 次/);
    await click("#lang", "English");
    assert.match(await text("resumed"), /1 saved step.*without asking again.*No new refund/);
    await click("#lang", "中文");
    const name = "refund-desk-3-" + first.sha256.slice(0, 12) + ".json";
    await download("下载完整交接", name, await readFile(first.file), 0, name, "#bundle");
    assert.equal(await text("handoffPin"), first.sha256);
    await move('[data-item="1"]');
    assert.equal(await text("resumed"), "");
    assert.equal(await text("transferReceipt"), "");
    assert.match(await text("activity"), /本轮新执行 1 步/);
    assert.match(await text("askCount"), /2 \/ 2/);
    const pin = await move("#declined");
    assert.match(await text("stage"), /拒绝/);
    await click("#stop", "结束");
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, pin);
    assert.equal(end.refund_retries, 0);
    assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
    console.log("RPF-651 prepared desk · exact opening, no repeat question, new steps only");
    return;
  }
  assert.equal(await text("resumed"), "");
  assert.match(await text("activity"), /本轮新执行 1 步，openJiuwen 新调用工具 0 次/);
  if (filed) {
    assert.equal(ready.archive.setup_reads, 6);
    assert.ok(await evaluate("document.getElementById('clueStart') === null"));
    assert.ok(!await evaluate("document.querySelector('[data-item]')"));
    assert.match(await text("filed"), /读回核对了 6 份文件/);
    await click("#switch", "换一笔或换材料");
    await evaluate("document.getElementById('turn').value = '2'; document.getElementById('start').value = 'none'");
    await move("#begin");
    await move("#collect");
    assert.match(await text("stage"), /已回滚/);
    assert.match(await text("filed"), /本轮读取候选 2 份/);
    assert.match(await text("filed"), /发起人.*维护者/s);
    assert.match(await text("alternates"), /重发提议被拦/);
    assert.ok(!(await text("actions")).includes(ready.archive.sha256));
    assert.equal(await evaluate("document.querySelectorAll('#filed details').length"), 2);
    assert.ok(!await evaluate("document.querySelector('#collect')"));
    const pin = await text("pin");
    await click("#refresh", "核对最新进度");
    await until("same saved receipts", async () => (await text("notice")).includes("本机保存的进度"));
    assert.equal(await text("pin"), pin);
    await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 840, deviceScaleFactor: 1, mobile: false });
    await click("#lang", "English");
    assert.match(await text("filed"), /Candidate files read · 2/);
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
    await click("#stop", "End");
    assert.equal(await exit, 0, errors);
    const end = JSON.parse(replies[1]);
    assert.equal(end.record_sha256, pin);
    assert.equal(end.refund_retries, 0);
    assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
    console.log("RPF-646 live collection · two requested originals and zero retries");
    return;
  }
  // The host saves the delivery, but the tab never receives the new bytes.
  await evaluate(`(() => {
    const send = window.fetch;
    window.deskActions = [];
    window.fetch = async (url, options) => {
      const op = JSON.parse(options.body).op;
      window.deskActions.push(op);
      const response = await send(url, options);
      if (op === "deliver" && response.ok && window.deskActions.length === 1) {
        await response.arrayBuffer();
        throw Error("DROP_FIRST_REPLY");
      }
      return response;
    };
    return true;
  })()`);
  const replyAction = kind => evaluate(`document.querySelector('#replyPlan [data-reply="${kind}"]')?.textContent`);
  assert.match(await replyAction("MATCH"), /先查交易状态/);
  assert.match(await replyAction("MISMATCH"), /等维护者/);
  await click('[data-item="1"]', await label('[data-item="1"]'));
  await until("hide stale commands", () => evaluate(`!document.getElementById('lost').hidden &&
    !document.getElementById('readback').disabled && document.querySelector('main').hidden`));
  assert.equal(await text("commands"), "");
  assert.equal(await text("answer"), "");
  assert.equal(await text("noteReceipt"), "");
  assert.ok(await evaluate("document.getElementById('claimPanel').hidden"));
  assert.equal(await text("pin"), "");
  assert.equal(await evaluate("!!document.getElementById('replyPlan')"), false);
  assert.ok(await evaluate("document.getElementById('download').disabled"));
  await click("#readback", "只读核对进度");
  const afterWrong = await at(ready.record_sha256);
  assert.match(await replyAction("MISMATCH"), /停止追问/);
  assert.match(await text("notice"), /记录有变化/);
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync"]);
  assert.match(await text("commands"), new RegExp(afterWrong));
  assert.ok(!(await text("commands")).includes(ready.record_sha256));
  await click("#refresh", "核对最新进度");
  await until("repeat sync without changes", async () => (await text("notice")).includes("本机保存的进度"));
  assert.equal(await text("pin"), afterWrong);
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync", "sync"]);
  console.log("RPF-644 lost reply · one delivery, two readbacks, same saved record");
  const [record, partial] = await save(3, afterWrong, "round-001-1");
  assert.equal(partial.waiting.to, "operator");
  assert.equal(partial.original, null);
  assert.match(await text("actions"), /登记 [a-f0-9]{12} ≠ 实收 [a-f0-9]{12}/);
  assert.deepEqual(partial.observed.reads, []);
  const replay = (code, ...args) => ({ code, timeout: 45000, args: ["-E", "-S", "-B", "-X", "utf8", ...fixture, ...args] });
  const [sentText, claimText] = await independentCommands(python, root, [
    replay(0, "desk-send", record, afterWrong, "--out", join(scratch, "desk-transfer.json")),
    replay(2, "desk-check", record, afterWrong, "--claim", "retry"),
  ]);
  const sent = JSON.parse(sentText);
  assert.equal(sent.record_sha256, afterWrong);
  assert.equal(sent.status, "DESK_SENT");
  assert.ok(!(await text("transferReceipt")));
  const name = "refund-desk-3-" + sent.sha256.slice(0, 12) + ".json";
  const packet = await download("下载完整交接", name, await readFile(sent.file), 0, name, "#bundle");
  assert.equal(await text("handoffPin"), sent.sha256);
  assert.deepEqual(JSON.parse(await readFile(packet, "utf8")).record, partial);
  assert.equal(await text("pin"), afterWrong);
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync", "sync", "handoff"]);
  assert.match(await text("transferReceipt"), /desk --handoff/);
  const choose = value => click('#claims input[value="' + value + '"]', "");
  assert.match(await text("answer"), /证据不足.*尚未查账/);
  await choose("retry");
  assert.match(await text("answer"), /没有这项授权.*不能说/);
  await click("#basisHeading", await text("basisHeading"));
  const claim = JSON.parse(claimText);
  const noteName = "refund-claim-3-retry-" + claim.note_sha256.slice(0, 12) + ".json";
  const note = await download("下载核对单", noteName, claim.note_sha256, 0, noteName, "#saveNote");
  assert.deepEqual(JSON.parse(await readFile(note, "utf8")), claim.note);
  assert.equal(claim.note.record_sha256, afterWrong);
  assert.equal(claim.note.verdict, "NO_AUTHORITY");
  const commands = async () => evaluate("Array.from(document.querySelectorAll('#transferReceipt pre'), item => item.textContent)");
  const zhCommands = await commands();
  const pair = ".local/" + name + " " + sent.sha256;
  const prefix = "python -E -S -B -X utf8 -m demo.refund_walk ";
  const expected = {
    check: prefix + "desk-check " + pair,
    lab: prefix + "desk-lab --entry " + pair,
    coach: prefix + "desk-coach --entry " + pair,
    context: prefix + "desk-context --entry " + pair,
    reply: prefix + "desk-reply --entry " + pair,
    note: prefix + "desk-check " + pair + " --claim retry --note .local/" + noteName + " " + claim.note_sha256,
    reopen: prefix + "desk --handoff " + pair,
  };
  assert.deepEqual(zhCommands, Object.values(expected));
  const zhNote = await copy("复制带核对单的命令", "#transferReceipt .copy");
  assert.equal(zhNote, expected.note);
  assert.equal(await copy("复制路径对照命令", "#transferReceipt .copy"), expected.lab);
  assert.equal(await copy("复制整场复测命令", "#transferReceipt .copy"), expected.coach);
  assert.equal(await copy("复制前文复测命令", "#transferReceipt .copy"), expected.context);
  assert.equal(await copy("复制答复核对命令", "#transferReceipt .copy"), expected.reply);
  const checkedBytes = await readFile(packet);
  const noteBytes = await readFile(note);
  await click("#recover", await label("#recover"));
  const smallCommands = () => evaluate("Array.from(document.querySelectorAll('#commands pre'), item => item.textContent)");
  const zhSmall = await smallCommands();
  assert.equal(zhSmall.length, 2);
  assert.ok(zhSmall.every(line => line.includes(afterWrong) && !line.endsWith(" --en")));
  await click("#lang", "English");
  assert.match(await text("answer"), /Not authorized.*Do not say/);
  assert.equal(await text("handoffPin"), sent.sha256);
  assert.match(await text("transferScope"), /all 3 refund requests/);
  assert.match(await text("transferReceipt"), /desk-check/);
  const enCommands = await commands();
  assert.deepEqual(enCommands, zhCommands.map(line => line + " --en"));
  assert.deepEqual(await smallCommands(), zhSmall.map(line => line + " --en"));
  assert.equal(await copy("Copy handoff digest", "#transferReceipt .copy"), sent.sha256);
  assert.equal(await copy("Copy check command", "#transferReceipt .copy"), expected.check + " --en");
  assert.equal(await copy("Copy lab command", "#transferReceipt .copy"), expected.lab + " --en");
  assert.equal(await copy("Copy full replay command", "#transferReceipt .copy"), expected.coach + " --en");
  assert.equal(await copy("Copy context test command", "#transferReceipt .copy"), expected.context + " --en");
  const replyCommand = await copy("Copy reply command", "#transferReceipt .copy");
  assert.equal(replyCommand, expected.reply + " --en");
  const command = await copy("Copy check with note", "#transferReceipt .copy");
  assert.equal(command, await text("withNote"));
  assert.equal(command, expected.note + " --en");
  assert.equal(await copy("Copy reopen command", "#transferReceipt .copy"), expected.reopen + " --en");
  // Commands matched the exact allowed arguments above. Only relocate the downloaded files.
  const downloads = new Map([[".local/" + name, packet], [".local/" + noteName, note]]);
  const verify = line => ({
    code: 2, timeout: 30000,
    args: line.split(" ").slice(1).map(arg => downloads.get(arg) ?? arg),
  });
  await click("#lang", "中文");
  assert.deepEqual(await commands(), zhCommands);
  assert.deepEqual(await smallCommands(), zhSmall);
  await click("#lang", "English");
  assert.deepEqual(await commands(), enCommands);
  await choose("settled");
  assert.match(await text("answer"), /Not established.*settlement/);
  assert.equal(await text("noteReceipt"), "");
  assert.ok(!(await text("transferReceipt")).includes("--note"));
  assert.deepEqual(await evaluate("window.deskActions"), ["deliver", "sync", "sync", "handoff"]);
  await click("#refresh", "Check latest");
  await until("retain the same verified digest", async () => await text("handoffPin") === sent.sha256 &&
    await evaluate("document.getElementById('busy').hidden"));
  console.log("RPF-645 full handoff · browser and terminal bytes match at question two");
  await page("Page.reload", { ignoreCache: true });
  await until("the same waiting record", async () => await text("pin") === afterWrong);
  await move('[data-item="3"]');
  assert.equal(await text("transferReceipt"), "");
  assert.match(await text("stage"), /当时仍查不到交易状态/);
  assert.match(await text("difference"), /少读一次/);
  assert.match(await text("stage"), /事后再查已有一张退款回执/);
  assert.match(await text("observed"), /交易查不到退款回执未查/);
  await choose("receipt");
  assert.match(await text("answer"), /证据不足.*不能把未查当成零张/);
  assert.match(await text("afterClose"), /原案关单后查到 1 张/);
  assert.ok(!(await text("basis")).includes("在此判定"));
  await click("#switch", "换一笔或换材料");
  await evaluate("document.getElementById('turn').value = '2'");
  await move("#begin");
  const final = await move('[data-item="2"]');
  assert.equal(await evaluate("!!document.getElementById('replyPlan')"), false);
  assert.match(await text("stage"), /已回滚/);
  assert.match(await text("observed"), /退款回执0 张/);
  assert.match(await text("alternates"), /重发提议被拦/);
  assert.match(await text("answer"), /证据与说法相反/);
  await choose("rolled_back");
  assert.match(await text("answer"), /有证据支持.*可确认/);
  assert.match(await text("basis"), /确认回滚.*在此判定/);
  assert.equal(await text("noteReceipt"), "");
  const [file, completed] = await save(2, final, "round-002-1");
  assert.equal(completed.controls[1].result.reason, "RETRY_FORBIDDEN");
  assert.equal(completed.refund_attempts, 0);
  await page("Emulation.setDeviceMetricsOverride", { width: 360, height: 810, deviceScaleFactor: 1, mobile: false });
  await click("#lang", "English");
  assert.match(await text("stage"), /Rolled back/);
  assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"));
  await click("#switch", await label("#switch"));
  await evaluate("document.getElementById('turn').value = '3'; document.getElementById('start').value = 'none'");
  await move("#begin");
  await move("#clueStart");
  const refused = await move('[data-clue="refused"]');
  const refusedName = "refund-3-" + refused.slice(0, 12) + ".json";
  const refusedFile = await download(await label("#download"), refusedName, refused, 0, refusedName, "#download");
  const refusedPacket = runRelay(0, ...fixture, "desk-send", refusedFile, refused,
    "--out", join(scratch, "refused-handoff.json"));
  const refusedFull = "refund-desk-3-" + refusedPacket.sha256.slice(0, 12) + ".json";
  await download("Download full handoff", refusedFull, await readFile(refusedPacket.file), 0, refusedFull, "#bundle");
  assert.equal(await text("handoffPin"), refusedPacket.sha256);
  assert.match(await text("transferReceipt"), /This pickup is closed/);
  assert.equal(await text("rtLabCommand"), prefix + "desk-lab --entry .local/" + refusedFull + " " + refusedPacket.sha256 + " --en");
  assert.equal(await text("rtContextCommand"), prefix + "desk-context --entry .local/" + refusedFull + " " + refusedPacket.sha256 + " --en");
  assert.equal(await text("rtReplyCommand"), prefix + "desk-reply --entry .local/" + refusedFull + " " + refusedPacket.sha256 + " --en");
  assert.ok(!(await commands()).some(line => line.includes("desk --handoff")));
  const [check] = await smallCommands();
  assert.match(check, /desk-check .* --en$/);
  assert.equal((await smallCommands()).length, 1);
  await click("#stop", "End");
  assert.equal(await exit, 0, errors);
  const end = JSON.parse(replies[1]);
  assert.equal(end.reason, "CLOSED");
  assert.equal(end.record_sha256, refused);
  // The saved handoff and note must work after the desk has exited, including after changing records.
  const [zhCheck, enCheck, checkedText] = await independentCommands(python, root, [
    verify(zhNote), verify(command), replay(0, "desk-check", file, final),
  ]);
  assert.match(zhCheck, /进度 SHA-256/);
  assert.match(enCheck, /Record SHA-256/);
  assert.ok(zhCheck.includes(afterWrong) && enCheck.includes(afterWrong));
  // A later handoff must not replace the one captured by the copied command.
  const review = verify(replyCommand);
  const replyFolder = join(scratch, "reply-review");
  review.args.push("--out", replyFolder);
  const [reviewText] = await independentCommands(python, root, [review]);
  assert.match(reviewText, /The original investigation still needs review\./);
  assert.match(reviewText, /index\.html#en/);
  const exercise = JSON.parse(await readFile(join(replyFolder, "report.json"), "utf8"));
  assert.deepEqual(exercise.handoffs, [sent.sha256]);
  assert.equal(exercise.rows[0].record_sha256, afterWrong);
  assert.equal(exercise.counts.questions, partial.steps.length);
  assert.equal(exercise.original_review, true);
  assert.equal(exercise.refund_attempts, 0);
  assert.equal(exercise.provider_requests, 0);
  assert.deepEqual(await readFile(join(replyFolder, "handoff-01.json")), checkedBytes);
  t.diagnostic("RPF-665 · copied reply command kept the original handoff after a later download");
  assert.deepEqual(await readFile(packet), checkedBytes);
  assert.deepEqual(await readFile(note), noteBytes);
  const checked = JSON.parse(checkedText);
  assert.equal(checked.record_sha256, final);
  assert.deepEqual(checked.controls, completed.controls);
  assert.equal(checked.new_refund_attempts, 0);
  assert.equal(checked.provider_requests, 0);
  console.log("RPF-649 desk claim · exact note bytes, no extra call, no settlement or retry authority");
  assert.equal(events.filter(e => e.method === "ExternalRequest").length, 0);
  t.diagnostic("RPF-659 handoff commands · Chinese and English replay agree. Closed pickup allows comparison without reopening");
  console.log("RPF-642 live desk", JSON.stringify({ sameCase: true, resumed: true, blocked: 1,
    shortRecords: 3, fullHandoffs: 2, claimNotes: 1, actualRetries: end.refund_retries, provider: checked.provider_requests }));
}
