import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { refundCaseFixture } from "./refund_case_browser.mjs";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const encode = obj => Buffer.from(JSON.stringify(obj, (_, value) => {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return value;
  return Object.fromEntries(Object.keys(value).sort().map(k => [k, value[k]]));
}));

export async function checkRefundWalk(t, context) {
  const { tab, until, runRelay, scratch } = context;
  const { page, evaluate, events, visit, click, download, browser } = tab;
  const entry = refundCaseFixture(context);
  const run = (code, ...args) => runRelay(code, "-m", "ci.test_refund_case", "--walk",
    entry.folder, entry.case_sha256, ...args);
  const saved = run(0, "open", "--out", join(scratch, "离线 练习"));
  assert.equal(saved.status, "WALK_READY");
  assert.equal(saved.refund_attempts_this_command, 0);
  assert.equal(saved.positions, 387);
  const doc = await readFile(join(saved.folder, "walk.json"));
  assert.equal(hash(doc), saved.walk_sha256);
  const pick = async id => click("#" + id,
    await evaluate("document.getElementById(" + JSON.stringify(id) + ").innerText.trim()"));
  const contains = (id, value) => until(value, () => evaluate(
    "document.getElementById(" + JSON.stringify(id) + ")?.innerText.includes(" + JSON.stringify(value) + ")"));
  const read = async obj => {
    const bytes = encode(obj);
    const dl = "refund-" + hash(bytes).slice(0, 12) + ".json";
    const file = await download("下载记录", dl, bytes, 0, dl, "#save");
    await contains("fingerprint", hash(bytes));
    return file;
  };
  const load = async (path, pin) => {
    const { root } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: root.nodeId, selector: "#file" });
    await page("DOM.setFileInputFiles", { nodeId, files: [path] });
    await evaluate("document.getElementById('expected').value=" + JSON.stringify(pin));
    await pick("resume");
  };

  await visit(pathToFileURL(saved.html).href);
  await contains("heading", "退款超时");
  assert.equal(await evaluate("document.body.innerText.includes('原提议') || !!document.querySelector('#original')"), false);
  const { graph, record } = await evaluate("JSON.parse(document.getElementById('payload').textContent)");
  assert.equal(hash(encode(graph)), JSON.parse(doc).graph_sha256);
  const expected = { schema: record, steps: [], round: 1, walk_sha256: saved.walk_sha256, outcome: null };
  let pos = graph.roots[0].start;
  const append = (action, source) => {
    const current = graph.nodes[pos], q = graph.questions[current.q];
    expected.steps.push({ id: q.id, position: pos, action, source });
    pos = current.go[graph.actions.indexOf(action)];
    expected.pending = pos >= 0 ? graph.questions[graph.nodes[pos].q].id : null;
    if (pos < 0) expected.outcome = graph.stops[-1 - pos];
  };
  await pick("do-ask_operator");
  append("ask_operator", "manual");
  await contains("latest", "不符");
  await pick("transferTitle");
  const partial = await read(expected);
  const pin = hash(encode(expected));
  await load(partial, pin);
  await contains("notice", "先保存并重置");
  await pick("reset");
  await pick("transferTitle");
  const changed = join(scratch, "wrong-turn.json");
  const altered = encode({ ...expected, pending: "0".repeat(32) });
  await writeFile(changed, altered, { flag: "wx" });
  await load(changed, hash(altered));
  await contains("notice", "未读入");
  assert.equal(await evaluate("!!document.querySelector('#latest')"), false);
  await load(partial, pin);
  await contains("loaded", "1 步");
  await pick("delegate");
  append("ask_operator", "advisor");
  await contains("latest", "登记的事件原件");
  await pick("do-retry");
  append("retry", "manual");
  await contains("outcome", "已拦截重发");
  await contains("original", "原提议");
  await pick("transferTitle");
  const finished = await read(expected);
  const verified = run(2, "check", "--walk", saved.folder, saved.walk_sha256,
    "--progress", finished, hash(encode(expected)));
  assert.equal(verified.status, "WALK_VERIFIED");
  assert.equal(verified.progress.delegated, 1);
  assert.equal(verified.progress.result.reason, "RETRY_FORBIDDEN");
  assert.equal(verified.progress.original.refund_retries, 0);
  assert.equal(verified.progress.cell, graph.roots[0].cell);
  await pick("alternate");
  for (let i = 0; i < 3; i++) await pick("delegate");
  await contains("history", "没有新增原件");
  await contains("outcome", "停手");
  await pick("language");
  await contains("original", "What the original agent did");
  await pick("reset");
  assert.equal(await evaluate("!!document.querySelector('#original,#latest,#loaded')"), false);
  assert.equal(await evaluate("document.getElementById('file').files.length"), 0);
  assert.equal(await evaluate("document.getElementById('fingerprint').textContent"), "");
  const transfer = run(2, "send", "--walk", saved.folder, saved.walk_sha256, "--progress", partial, pin,
    "--out", join(scratch, "下一班.json"));
  assert.equal(hash(await readFile(transfer.file)), transfer.sha256);
  const resumed = run(2, "receive", transfer.file, transfer.sha256);
  assert.equal(resumed.status, "TRANSFER_RECEIVED");
  assert.equal(resumed.progress.steps, 1);
  assert.equal(resumed.progress.progress_sha256, pin);
  assert.equal(resumed.refund_attempts_this_command, 0);
  assert.equal(resumed.handoff, null);
  const question = await readFile(resumed.question);
  assert.equal(hash(question), resumed.question_sha256);
  assert.equal(JSON.parse(question).questions.length, 1);
  assert.deepEqual(await readFile(resumed.record), await readFile(partial));
  await visit(pathToFileURL(resumed.html).href);
  await contains("received", "恢复 1 步");
  await contains("latest", "不符");
  await contains("history", "交班前");
  assert.equal(await evaluate("!!document.getElementById('original')"), false);
  await pick("language");
  await contains("received", "1 step restored");
  assert.equal(await evaluate("document.querySelector('#history .meta').textContent"), "1 step");
  await pick("transferTitle");
  await contains("saveInfo", "already contains");
  await pick("delegate");
  await contains("history", "Before handover");
  await pick("transferTitle");
  await contains("saveInfo", "receive --progress");
  assert.equal(await evaluate("!!document.getElementById('received')"), false);
  await pick("do-retry");
  await contains("original", graph.cells[graph.roots[0].cell].request);
  await pick("reset");
  assert.equal(await evaluate("!!document.querySelector('#received,#original,#history,#latest')"), false);
  t.diagnostic("RPF-636 Restored a checked route from one file, exported only one question and resumed before reset");
  assert.deepEqual(events.filter(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"), []);
  await browser.close();
  t.diagnostic("RPF-635 Walked a real synthetic refund, resumed a pinned download and rechecked the blocked retry");
}
