import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";
import { answer } from "../community/openjiuwen/examples/refund_trial.mjs";
import { decide } from "../community/openjiuwen/examples/refund_consult.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

export async function checkRefundTrial(t, context) {
  const { tab, until, runRelay } = context;
  const entry = refundCaseFixture(context);
  const { page, evaluate, events, visit, click, download } = tab;
  const saved = runRelay(2, "-m", "ci.test_refund_case", "--trial", entry.folder, entry.case_sha256);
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
