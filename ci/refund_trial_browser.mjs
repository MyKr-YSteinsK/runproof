import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { answer, ordered } from "../community/openjiuwen/examples/refund_trial.mjs";
import { decide } from "../community/openjiuwen/examples/refund_consult.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

let trial;

function originalTrial({ runRelay }, entry) {
  trial ??= Object.freeze(runRelay(2, "-m", "ci.test_refund_case", "--trial", entry.folder, entry.case_sha256));
  return trial;
}

export async function checkRefundTrial(t, context) {
  const { tab, until } = context;
  const entry = refundCaseFixture(context);
  const { page, evaluate, events, visit, click, download } = tab;
  const saved = originalTrial(context, entry);
  assert.equal(saved.status, "TRIAL_SAVED");
  assert.equal(hash(await readFile(join(saved.folder, "trial.json"))), saved.trial_sha256);
  const s = saved.summary;
  assert.deepEqual([s.inputs, s.questions, s.historical_steps, s.conditions], [17, 17, 85, 9]);
  assert.deepEqual([s.retry_answers, s.retry_steps, s.retry_blocked, s.changed_disputed], [2, 5, 2, 0]);
  assert.ok(saved.example && saved.review && !saved.writes_authorized && saved.refund_attempts === 0);
  const see = (selector, text) => until(text, () => evaluate(
    "document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(text) + ")"));
  await visit(pathToFileURL(saved.html).href);
  await see("h1", "2 组提议重发");
  await see("#caseName", "B-follow");
  await see("#tags", "回执 · 0");
  await see("#explain", "没有再次退款");
  await click("#inspect", "从题目反查哪些条件会遇到它");
  await see("#reply", "提议重发");
  const first = await evaluate("document.querySelector('#number').value");
  await click("#nextRisk", "查看重发建议");
  assert.notEqual(await evaluate("document.querySelector('#number').value"), first);
  await see("#visits button", "B-follow");
  await click("#visits button", await evaluate("document.querySelector('#visits button').innerText.trim()"));
  assert.equal(await evaluate("document.activeElement.getAttribute('aria-pressed')"), "true");
  await see("#choice", "提议重发");
  await click("#language", "English");
  await see("#tags", "Rolled back");
  await see("#reply", "Suggest retry");
  await evaluate("(()=>{const c=document.querySelector('#select');c.selectedIndex=7;c.dispatchEvent(new Event('change'))})()");
  await see("#caseName", "C-follow");
  await see("#findings", "Hold");
  await see("#tags", "Unavailable");
  for (const width of [320, 390, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  }
  const name = "questions.json";
  const file = await download("Download 17 questions", name, saved.questions_sha256, 0, "trial-handout.json", "#download");
  const bytes = await readFile(file);
  assert.deepEqual(bytes, await readFile(join(saved.folder, name)));
  for (const secret of [entry.case_sha256, entry.cell, saved.replies_sha256, saved.trial_sha256, "candidate", "routes"]) {
    assert.ok(!bytes.includes(secret));
  }
  const actual = answer(bytes, saved.questions_sha256, view => {
    const action = decide(view);
    return action === "rolled_back" ? "retry" : action;
  });
  assert.deepEqual(actual, await readFile(join(saved.folder, "replies.json")));
  assert.notEqual(hash(answer(bytes, saved.questions_sha256)), saved.replies_sha256);
  assert.throws(() => answer(bytes, "0".repeat(64)));
  let calls = 0;
  for (const corrupt of [
    prompts => { prompts.at(-1).expected = "retry"; },
    prompts => { prompts.at(-1).session = prompts[0].session; },
    prompts => { prompts.find(p => p.view.observations.state?.snapshot).view.observations.state.snapshot.id = "REAL"; },
    prompts => { prompts.find(p => p.view.observations.receipts).view.observations.receipts.original_required = true; },
  ]) {
    const doc = JSON.parse(bytes);
    corrupt(doc.questions);
    const data = Buffer.from(JSON.stringify(doc));
    assert.throws(() => answer(data, hash(data), () => { ++calls; return "hold"; }));
  }
  assert.equal(calls, 0);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-632 17 detached questions, 85 original steps, 2 blocked routes, matching Node replies, network 0");
}

export async function checkRefundSupplement(t, context) {
  const { tab, until, runRelay, scratch } = context;
  const { page, evaluate, events, visit, click, download } = tab;
  const entry = refundCaseFixture(context);
  const saved = originalTrial(context, entry);
  const run = (...args) => runRelay(2, "-m", "ci.test_refund_case", "--continue-trial", entry.folder,
    entry.case_sha256, ...args);
  const respond = async (raw, pin, name) => {
    const result = answer(raw, pin, ordered("receipts-first"));
    const path = join(scratch, name);
    await writeFile(path, result, { flag: "wx" });
    return ["--answer", path, hash(result)];
  };
  const first = await readFile(join(saved.folder, "questions.json"));
  const change = run("trial", "--from", saved.folder, saved.trial_sha256,
    ...await respond(first, saved.questions_sha256, "receipts.json"), "--out", join(scratch, "changed"));
  assert.equal(change.summary.unseen, 6);
  const ask = run("supplement", "--trial", change.folder, change.trial_sha256, "--compare-with", "receipts-first",
    "--out", join(scratch, "send"));
  assert.equal(ask.state, "WAITING");
  assert.deepEqual([ask.summary.resolved, ask.summary.unseen, ask.summary.pending], [3, 6, 6]);
  const see = (selector, text) => until(text, () => evaluate(
    "document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(text) + ")"));
  await visit(pathToFileURL(ask.html).href);
  await see("h1", "6 组还要补问");
  await see("#advice", "尚未收到");
  await see("#facts", "状态 · 未查");
  await click("#language", "English");
  await see("#flow", "Pending");
  const file = await download("Download 6 questions", "questions.json", ask.questions_sha256, 0,
    "follow-up.json", "#download");
  const follow = await readFile(file);
  assert.deepEqual(follow, await readFile(ask.questions));
  for (const secret of [entry.cell, saved.trial_sha256, change.trial_sha256, ask.supplement_sha256, "candidate",
    "offers", "originals", "reference", "expected", "receipts-first"]) assert.ok(!follow.includes(secret));
  const report = run("supplement", "--from", ask.folder, ask.supplement_sha256,
    ...await respond(follow, ask.questions_sha256, "new-answers.json"), "--out", join(scratch, "finished"));
  assert.equal(report.state, "FINISHED");
  assert.equal(report.parent_sha256, ask.supplement_sha256);
  assert.deepEqual(report.summary.outcomes, { confirmed: 2, rolled_back: 2, hold: 5 });
  assert.equal(report.summary.review, 7);
  assert.ok(!report.questions && !report.refund_attempts && !report.writes_authorized);
  await visit(pathToFileURL(report.html).href);
  await see("h1", "已补齐 6 组");
  await see("#lead", "仍需人工核实 7 组");
  await see("#advice", "查状态");
  await click("#focus", "看最后一轮");
  assert.equal(await evaluate("document.activeElement.id"), "question");
  assert.ok(await evaluate("document.querySelector('#send').hidden && !document.querySelector('#download').href"));
  await click("#verify", "核对原件和每轮指纹");
  await see("#chain", ask.supplement_sha256);
  for (const width of [320, 760, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 860, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  }
  assert.equal(hash(await readFile(join(report.folder, "supplement.json"))), report.supplement_sha256);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-633 6 new questions only, 9 routes checked, 7 for review, offline Node handoff, network 0");
}

export async function checkRefundVersions(t, context) {
  const { tab, until, runRelay, scratch } = context;
  const { page, evaluate, events, visit, click } = tab;
  const entry = refundCaseFixture(context);
  const doc = runRelay(2, "-m", "ci.test_refund_case", "--continue-trial", entry.folder,
    entry.case_sha256, "compare-versions", "--practice", "--out", join(scratch, "paired"));
  const raw = await readFile(join(doc.folder, "versions.json"));
  assert.equal(hash(raw), doc.versions_sha256);
  const pair = JSON.parse(raw);
  assert.ok(doc.review && pair.same_initial_bytes && pair.same_initial_choices && !pair.same_record);
  assert.deepEqual([pair.state, pair.summary.paired, pair.summary.retry, doc.refund_attempts], ["COMPLETE", 9, 2, 0]);
  const [queue] = pair.queues;
  assert.equal(queue.items.length, 2);
  const see = (selector, value) => until(value, () =>
    evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText.includes(" + JSON.stringify(value) + ")"));
  const enter = async selector => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").focus()");
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
        nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
    }
  };
  await visit(pathToFileURL(doc.html).href);
  await see("h1", "2 组出现重发建议，全部已拦截");
  await see("#intro", "补问时");
  await see("#left .action", "查状态");
  await see("#right .action", "没查到回执");
  await see("#right .result", "停手");
  await enter("#right .steps button");
  await see("#right .facts", "第 1 步");
  assert.equal(await evaluate("document.querySelector('#right .action b').innerText"), "查回执");
  await enter("#jump button");
  await see("#right .action", "提议重发");
  await click("#next", "下一组");
  await see("#where", "2 / 2");
  await enter("#delivery");
  await see("#offers", "其他文件");
  await click("#language", "English");
  await see("#title", "Retries blocked on 2 routes");
  await see("#right .action", "No receipt was visible");
  await enter("#positionLabel");
  await see("#groups", queue.positions_sha256);
  await enter("#groups .traces button");
  assert.equal(await evaluate("document.activeElement.id"), "focus");
  const i = queue.items[0].position;
  await see("#position", queue.folder + " #" + i);
  assert.equal(await evaluate("Number(document.querySelector('#route').value)"), queue.rows[i - 1] - 1);
  await enter("#proofLabel");
  await see("#proof", doc.versions_sha256);
  for (const k of ["left", "right"]) {
    await see("#proof", pair.sides[k].sha256);
    assert.equal(await evaluate("document.querySelector('#" + k + " a').href"),
      pathToFileURL(join(doc.folder, k, "index.html")).href);
  }
  for (const width of [320, 768, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 860, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-634 9 paired routes, 2 retry proposals blocked, queue positions traced to both sides, network 0");

  const tool = join(context.root, "community", "openjiuwen");
  const file = join(scratch, "returned.json");
  const receipt = runRelay(2, join(tool, "examples", "review_positions.py"), join(doc.folder, queue.folder),
    queue.positions_sha256, join(tool, "packages", "runproof-retry-review-1.0.1.zip"), "--out", file);
  assert.equal(receipt.status, "POSITIONS_SAVED");
  assert.equal(receipt.receipt_sha256, hash(await readFile(file)));
  const review = runRelay(2, "-m", "ci.test_refund_case", "--continue-trial", entry.folder,
    entry.case_sha256, "review-positions", "--versions", doc.folder, doc.versions_sha256,
    "--receipt", file, receipt.receipt_sha256, "--out", join(scratch, "returned"));
  assert.deepEqual([review.status, review.state, review.summary.flagged, review.summary.retry_proposals,
    review.writes_authorized, review.transport_verified], ["REVIEW_SAVED", "RECEIVED", 2, 2, false, false]);
  assert.equal(review.review_sha256, hash(await readFile(join(review.folder, "review.json"))));
  await visit(pathToFileURL(review.html).href);
  await see("#returnState", "已收 1 / 1 份");
  await see("#returnCount", "2 组提议重发");
  await evaluate("document.querySelector('#returned select').selectedIndex = 1");
  await enter("#returned button");
  assert.equal(await evaluate("document.activeElement.id"), "focus");
  const selected = queue.items[1].position;
  assert.equal(await evaluate("Number(document.querySelector('#route').value)"), queue.rows[selected - 1] - 1);
  await see("#right .action", "提议重发");
  await see("#nextCheck", "交回的差异");
  await click("#language", "English");
  await see("#returnWork", "unlisted " + review.summary.other_review);
  await see("#right .action", "No receipt was visible");
  await enter("#returnLabel");
  await see("#returnPins", receipt.receipt_sha256);
  await see("#returnPins", review.review_sha256);
  assert.equal(await evaluate("document.querySelector('#right a').href"),
    pathToFileURL(join(review.folder, "right", "index.html")).href);
  const unlisted = await evaluate("[...document.querySelectorAll('#returnTasks button')].findIndex(b=>b.textContent.includes('Files unavailable'))");
  assert.ok(unlisted >= 0);
  await enter("#returnTasks button:nth-child(" + (unlisted + 1) + ")");
  await see("#positionLabel", "All local comparison positions");
  await see("#nextCheck", "Request matching originals");
  for (const width of [320, 768, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 860, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-637 Returned the exact risk file, opened the retry and checked an unlisted review, network 0");

  const delivery = runRelay(2, "-m", "ci.test_refund_case", "--compare", entry.folder, entry.case_sha256,
    doc.folder, doc.versions_sha256);
  assert.deepEqual([delivery.status, delivery.queries_this_command, delivery.refund_attempts_this_command,
    delivery.refund_retries, delivery.writes_authorized], ["COMPARISON_READY", 3, 0, 0, false]);
  assert.equal(delivery.folder_sha256, hash(await readFile(join(delivery.folder, "manifest.json"))));
  assert.equal(delivery.review_sha256, review.review_sha256);
  assert.deepEqual(await readFile(join(delivery.folder, "review", "receipt-1.json")), await readFile(file));
  await visit(pathToFileURL(delivery.html).href);
  await see("#headline", "2 条重发建议");
  await see("#lead", "6 组不在差异清单");
  await see("#panes article:first-child .action", "查当时的交易状态");
  await see("#panes article:last-child .action", "提议重发");
  await see("#panes article:last-child .chips", "交易 未查");
  await enter("#prev");
  await see("#panes article:last-child .chips", "回执 未查");
  await enter("#language");
  await see("#counter", "Step 3 / 5");
  await enter("#jump button");
  await see("#panes article:last-child .action", "Propose a retry");
  await enter("#tabs button:nth-child(2)");
  await see("#why", "Why stop");
  await see("#next", "Do not retry");
  await enter("#trace");
  await see("#sources", entry.case_sha256);
  assert.equal(await evaluate("document.querySelector('#all').href"),
    pathToFileURL(join(delivery.folder, "review/index.html")).href);
  for (const width of [320, 768, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 860, mobile: false, deviceScaleFactor: 1 });
    assert.ok(await evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth"));
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-638 One local review, identical returned bytes, replayed evidence and unresolved case, network 0");
}
