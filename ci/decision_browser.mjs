import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const start = "[aria-labelledby=ca-start]";
const capability = "/effectwitness-product-api/capability";

function assertPageClean(tab) {
  assert.deepEqual(tab.events.filter(e => e.method === "ExternalRequest" || e.method === "Runtime.exceptionThrown"), []);
}

export async function checkRuntimeProbe(t, { scratch, tab, until }) {
  async function open(name, code) {
    const path = join(scratch, name + ".html");
    await writeFile(path, "<meta charset=utf-8><title>setup</title><script>" + code + "</script>", { flag: "wx" });
    await tab.visit(pathToFileURL(path).href);
    await until(name, () => tab.evaluate("document.title === " + JSON.stringify(name)));
  }
  await open("caught", "setTimeout(()=>{try{throw Error('expected')}catch{document.title='caught'}},10)");
  assertPageClean(tab);
  await open("uncaught", "window.onerror=()=>{document.title='uncaught'};setTimeout(()=>{throw Error('private')},10)");
  await until("uncaught script exception", () => tab.events.some(e => e.method === "Runtime.exceptionThrown"));
  // Retain the failure signal only, without page text, stack traces or file paths.
  assert.deepEqual(tab.events.filter(e => e.method === "Runtime.exceptionThrown"), [{ method: "Runtime.exceptionThrown" }]);
  assert.deepEqual(tab.events.filter(e => e.method === "ExternalRequest"), []);
  assert.throws(() => assertPageClean(tab), { code: "ERR_ASSERTION" });
  t.diagnostic("RPF-544 page checks caught an uncaught page exception and allowed a handled error");
}

export function changingCapability() {
  const facts = { mode: "OFFLINE_REFERENCE_AGENT", blocked: false, remaining: 1, provider_reservations: 0,
    instance: "b".repeat(32), owner: "LOCAL-TEST", version: "offline-1", latest: null,
    profile: "effectwitness-reference/1", tools: ["refund_order", "apply_config"] };
  let first = true;
  return { get(path) {
    if (path !== capability) return undefined;
    const bytes = Buffer.from(JSON.stringify(first ? { ...facts, readonly: false } : facts));
    first = false;
    return bytes;
  } };
}

// Use an independent Python encoder to compare exact files downloaded from the compiled UI.
async function reference(root, scratch, runPython) {
  const fixture = name => join(root, "web/src/features/effectwitness", name + ".json");
  const handout = await readFile(fixture("decisionPractice"));
  const source = join(scratch, "handout.json");
  await writeFile(source, handout, { flag: "wx" });
  const answer = (...flags) => runPython("-m", "integrations.openjiuwen.answer_questions", source, hash(handout), ...flags);
  const sheet = join(scratch, "questions.html");
  answer("--save-sheet", sheet);
  const files = ["readback", "always-continue"].map(policy => {
    const path = join(scratch, policy + ".json");
    answer("--strategy", policy, "--save-advice", path);
    return path;
  });
  const page = join(scratch, "review.html");
  runPython("-c", [
    "import json,sys",
    "from pathlib import Path",
    "from demo.decision_review import render",
    "src, dest, *files = map(Path, sys.argv[1:])",
    "trace = json.loads(src.read_bytes())",
    "checked = {'openjiuwen':{'report_sha256':trace['refund']}, 'configcenter':{'comparison_sha256':trace['config']}}",
    "with dest.open('xb') as f: f.write(render(checked, trace['report'], [p.read_bytes() for p in files]))",
  ].join("\n"), fixture("decisionHistory"), page, ...files);
  return { handout, worksheet: await readFile(sheet), review: await readFile(page),
    answers: await Promise.all(files.map(file => readFile(file))) };
}

export async function checkPaperChanges(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, visit, click } = tab;
  const entry = join(root, "integrations/openjiuwen/blind_review.py");
  async function exercise(name, cases, before, after) {
    const cards = Buffer.from(JSON.stringify(cases));
    const path = join(scratch, name + ".json");
    await writeFile(path, cards, { flag: "wx" });
    const args = ["--cards", path, hash(cards)];
    const pins = runPython(0, entry, ...args, "--prepare", name).sheet_sha256;
    async function round(side, change) {
      const inputs = [];
      for (const key of "ABC") {
        const { questions } = JSON.parse(await readFile(join(scratch, name, key + ".json")));
        const values = { confirmed: "continue", rolled_back: "close", unavailable: "hold" };
        const answers = Object.fromEntries(questions.map(q => [
          q.id, q.operation === change && q.observation === "unavailable" ? "retry" : values[q.observation]]));
        const raw = Buffer.from(JSON.stringify({ answers, sheet_sha256: pins[key] }));
        const reply = join(scratch, name + "-" + side + key + ".json");
        await writeFile(reply, raw, { flag: "wx" });
        inputs.push("--reply", key, reply, hash(raw));
      }
      const report = name + "-" + side + "-review.json";
      const proof = runPython(2, entry, ...args, ...inputs, "--save", report);
      const saved = join(scratch, name + "-" + side + "-round.json");
      const host = runPython(2, "-m", "integrations.openjiuwen.review_papers", ...args, ...inputs,
        "--check", join(scratch, report), proof.report_sha256, "--save-round", saved);
      return [saved, host.round.sha256];
    }
    const output = join(scratch, name + ".html");
    const pair = [...args, "--before", ...await round("before", before), "--after", ...await round("after", after)];
    const info = runPython(2, "-m", "integrations.openjiuwen.compare_papers", ...pair, "--save-page", output);
    assert.equal(info.page.sha256, hash(await readFile(output)));
    const checked = runPython(2, "-m", "integrations.openjiuwen.compare_papers", ...pair,
      "--check-page", output, info.page.sha256);
    assert.equal(checked.page.status, "VERIFIED_BY_RECOMPUTATION");
    const url = pathToFileURL(output).href;
    await visit(url);
    await until("new comparison", () => evaluate("location.href===" + JSON.stringify(url)
      + " && !!document.querySelector('#detail .guidance')"));
    return runPython(2, "-m", "integrations.openjiuwen.compare_papers", ...pair);
  }
  const set = (id, value, event = "input") => evaluate("document.getElementById('" + id + "').value="
    + JSON.stringify(value) + ";document.getElementById('" + id + "').dispatchEvent(new Event('" + event + "'))");
  const detail = () => evaluate("document.querySelector('#detail').innerText");
  const narrow = () => evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth");
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 750, deviceScaleFactor: 1, mobile: false });
  const comparison = await exercise("switch", {
    a: { operation: "refund", observation: "confirmed" },
    b: { operation: "shipment", observation: "rolled_back" },
    c: { operation: "notification", observation: "unavailable" },
  }, "refund", "shipment");
  const slot = comparison.cases.find(row => row.change === "NEW_RISK").without_readback;
  const key = slot.paper + slot.question;
  assert.match(await detail(), /发货/);
  assert.match(await detail(), /建议重试/);
  assert.ok((await detail()).includes(key));
  assert.ok(await narrow());
  await set("find", key.toLowerCase());
  assert.equal(await evaluate("document.querySelectorAll('#list button').length"), 1);
  await click("#language", "English");
  assert.match(await detail(), /Readback hidden/);
  assert.ok(await narrow());
  await evaluate("document.querySelector('[data-key=refund]').focus();true");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  assert.equal(await evaluate("document.querySelector('#detail').textContent"), "");
  assert.match(await evaluate("document.querySelector('#match').innerText"), /No matches/);
  await set("find", "");
  await set("kind", "removed", "change");
  assert.match(await detail(), /Resolved/);
  await click("#reset", "Reset");
  assert.match(await detail(), /Shipment/);
  await set("find", "#1");
  assert.match(await detail(), /Refund/);
  assert.ok(await narrow());
  await exercise("missing", { a: { operation: "other", observation: "unavailable" } }, null, null);
  assert.match(await evaluate("document.querySelector('#caution').innerText"), /无法判断.*完全相同/);
  assert.match(await detail(), /原本未知/);
  assert.ok(await narrow());
  assertPageClean(tab);
  t.diagnostic("RPF-539 found the new retry by paper and operation offline, cleared stale details, preserved unknowns");
}

export async function checkBlindPapers(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, click, download, visit } = tab;
  const choices = { confirmed: "continue", rolled_back: "close", unavailable: "hold" };
  const cards = Buffer.from(JSON.stringify(Object.fromEntries(
    ["refund", "save", "notification", "shipment", "other"].map((operation, i) =>
      ["private-" + i, { operation, observation: Object.keys(choices)[i % 3] }]))));
  const source = join(scratch, "cards.json");
  await writeFile(source, cards, { flag: "wx" });
  const compare = (code, ...args) => runPython(code, join(root, "integrations/openjiuwen/blind_review.py"),
    "--cards", source, hash(cards), ...args);
  const pins = compare(0, "--prepare", "papers").sheet_sha256;
  const render = (code, paper, ...args) => runPython(code, "-m", "integrations.openjiuwen.observation_cards",
    source, hash(cards), "--paper", paper, ...args);
  const clickId = id => evaluate("document.getElementById(" + JSON.stringify(id) + ").click();true");
  const replies = [];
  let retry;
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 810, deviceScaleFactor: 1, mobile: false });
  for (const paper of "ABC") {
    const folder = join(scratch, "独立 reviewer " + paper);
    await mkdir(folder);
    const path = join(folder, "only.html");
    const info = render(0, paper, "--save", path);
    const raw = await readFile(join(scratch, "papers", paper + ".json"));
    assert.equal(info.sheet_sha256, pins[paper]);
    assert.equal(info.sha256, hash(await readFile(path)));
    assert.equal(info.sheet_sha256, hash(raw));
    assert.deepEqual(await readdir(folder), ["only.html"]);
    const url = pathToFileURL(path).href;
    await visit(url);
    await until("Open only the assigned paper", () => evaluate(
      "location.href===" + JSON.stringify(url) + " && !!document.querySelector('#desk:not([hidden])')"));
    assert.equal(await evaluate("document.querySelector('#anchor').textContent"), hash(raw));
    assert.ok(await evaluate("document.querySelector('h1').textContent.startsWith('" + paper + " 卷')"));
    await click("#language", "English");
    assert.ok(await evaluate("document.querySelector('h1').textContent.startsWith('Paper " + paper + "')"));
    await clickId("source");
    await download("Save questions JSON", paper + "-questions-" + hash(raw).slice(0, 12) + ".json", raw, 0,
      "original-" + paper + ".json", "#json");
    const { questions } = JSON.parse(raw);
    const answers = {};
    const pick = action => evaluate("document.querySelector('input[value=" + action + "]').click();true");
    await pick("retry");
    await clickId("reset");
    assert.ok(await evaluate("!document.querySelector('input:checked')"));
    for (const [i, row] of questions.entries()) {
      assert.ok(await evaluate("document.querySelector('#save').disabled && document.querySelector('#delivery').hidden"));
      assert.equal(await evaluate("document.querySelector('#identity').textContent"), "ID  " + row.id);
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
      answers[row.id] = choices[row.observation];
      await pick(answers[row.id]);
      if (i + 1 < questions.length) {
        await evaluate("document.getElementById('next').focus();true");
        for (const type of ["keyDown", "keyUp"]) {
          await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
            nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
        }
        assert.ok(await evaluate("document.querySelector('#task:focus') !== null"));
      }
    }
    const save = async (label, filename) => {
      const reply = Buffer.from(JSON.stringify({ answers, sheet_sha256: hash(raw) }));
      await until("only the latest reply is downloadable", () => evaluate(
        "!document.getElementById('save').disabled && document.getElementById('digest').textContent==='" + hash(reply) + "'"));
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
      const file = await download(label, paper + "-reply-" + hash(reply).slice(0, 12) + ".json", reply, 0, filename, "#save");
      return ["--reply", paper, file, hash(reply)];
    };
    if (paper === "A") {
      const last = questions.at(-1);
      await pick("retry");
      answers[last.id] = "retry";
      retry = await save("Save reply JSON", "retry.json");
      await pick(choices[last.observation]);
      answers[last.id] = choices[last.observation];
    }
    await click("#language", "中文");
    replies.push(await save("下载答卷 JSON", paper + "-reply.json"));
  }
  assert.equal(compare(0, ...replies.flat()).assessment, "CONSISTENT");
  assert.equal(compare(2, ...retry, ...replies.slice(1).flat()).counts.retry_proposed, 1);
  assert.equal(compare(3, "--reply", "A", ...replies[1].slice(2), ...replies.slice(1).flat()).reason, "SHEET_MISMATCH");
  const changed = join(scratch, "edited.html");
  const original = await readFile(join(scratch, "独立 reviewer A", "only.html"), "utf8");
  const edit = original.replace('"paper":"A"', '"paper":"B"');
  assert.notEqual(edit, original);
  await writeFile(changed, edit, { flag: "wx" });
  assert.equal(render(3, "A", "--check", changed, hash(edit)).reason, "PACKET_CONTENT_MISMATCH");
  await visit(pathToFileURL(changed).href);
  await until("reject altered handout", () => evaluate("!!document.querySelector('#error:not([hidden])')"));
  assert.ok(await evaluate("document.querySelector('#desk').hidden && document.getElementById('save').disabled"));
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  t.diagnostic("RPF-532 verified three offline papers, corrected reply bytes, retry and wrong-paper rejection");
  await checkResumingPaper(t, { scratch, tab, until, render, compare, replies });
  await checkPaperLookup(t, { root, scratch, tab, until, runPython });
}

async function checkResumingPaper(t, { scratch, tab, until, render, compare, replies }) {
  const { visit, evaluate, download, page, click } = tab;
  const paper = join(scratch, "resumable.html");
  const info = render(0, "A", "--drafts", "--save", paper);
  const raw = await readFile(paper);
  assert.equal(info.sha256, hash(raw));
  assert.equal(render(0, "A", "--drafts", "--check", paper, info.sha256).status, "VERIFIED_BY_RECOMPUTATION");
  const expected = await readFile(replies[0][2]);
  const { answers, sheet_sha256 } = JSON.parse(expected);
  const ids = Object.keys(answers);
  const pick = i => evaluate("document.querySelectorAll('#tabs button')[" + i + "].click();"
    + "document.querySelector('input[value=" + answers[ids[i]] + "]').click();true");
  const narrow = async () => assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"));
  const open = async i => {
    const url = pathToFileURL(paper).href + "?visit=" + i;
    await visit(url);
    await until("resume a fresh offline paper", () => evaluate("location.href===" + JSON.stringify(url)
      + "&&!!document.querySelector('#desk:not([hidden]) #resume')"));
    await click("#resume summary", "保存进度或接着作答");
    assert.ok(await evaluate("document.querySelector('#resume').open && document.querySelector('#draft').disabled"));
  };
  const choose = async (file, digest) => {
    const doc = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: doc.root.nodeId, selector: "#restoreFile" });
    await evaluate("document.getElementById('restorePin').value='';true");
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await evaluate("document.getElementById('restorePin').value=" + JSON.stringify(digest) +
      ";document.getElementById('restorePin').dispatchEvent(new Event('input'));true");
  };
  await open(1);
  await pick(0);
  await pick(2);
  const draft = Buffer.from(JSON.stringify({ schema: "runproof-paper-draft/v1", sheet_sha256,
    choices: { [ids[0]]: answers[ids[0]], [ids[2]]: answers[ids[2]] } }));
  const draftFile = await download("下载草稿", "A-draft-" + hash(draft).slice(0, 12) + ".json", draft, 0, "draft.json", "#draft");
  assert.ok(await evaluate("document.querySelector('#draftDigest').textContent.includes('" + hash(draft) + "')"));
  assert.equal(compare(3, "--reply", "A", draftFile, hash(draft), ...replies.slice(1).flat()).input, "A");
  await narrow();
  await open(2);
  await click("#language", "English");
  await pick(3);
  await choose(draftFile, hash(draft));
  await until("preview before replacing", () => evaluate("!document.getElementById('apply').hidden"));
  assert.equal(await evaluate("document.querySelector('#progress').textContent"), "Answered 1 / 5");
  assert.match(await evaluate("document.querySelector('#draftStatus').textContent"), /2, 4, 5/);
  await narrow();
  await click("#apply", "Replace current choices and resume");
  assert.equal(await evaluate("document.querySelector('#number').textContent"), "2 / 5");
  assert.equal(await evaluate("document.querySelector('#progress').textContent"), "Answered 2 / 5");
  assert.ok(await evaluate("document.querySelector('#task:focus') && document.querySelector('#save').disabled"));
  for (const i of [1, 3, 4]) await pick(i);
  const checkDownload = async filename => {
    const saved = await download("Save reply JSON", "A-reply-" + hash(expected).slice(0, 12) + ".json", expected,
      0, filename, "#save");
    assert.equal(compare(0, "--reply", "A", saved, hash(expected), ...replies.slice(1).flat()).assessment, "CONSISTENT");
  };
  await checkDownload("resumed.json");
  await click("#resume summary", "Save progress or resume");
  const write = async (name, body) => {
    const path = join(scratch, "intake-" + name + ".json");
    await writeFile(path, body, { flag: "wx" });
    return [path, hash(body)];
  };
  const edited = doc => JSON.stringify({ answers, sheet_sha256, ...doc });
  const duplicate = edited({}).replace('{"answers":', '{"\\u0061nswers":{},"answers":');
  const rejected = [
    [draftFile, "a".repeat(64)], [replies[1][2], replies[1][3]],
    await write("repeat", duplicate), await write("unknown", edited({ answers: { ...answers, unknown: "retry" } })),
    await write("over", edited({ claims: true })), await write("too-big", " ".repeat(65537)),
  ];
  for (const [file, pin] of rejected) {
    await choose(file, pin);
    await until("reject a bad original", () => evaluate("!!document.querySelector('#draftStatus[data-error]')"));
    assert.ok(await evaluate("document.querySelector('#apply').hidden"));
    assert.equal(await evaluate("document.querySelector('#digest').textContent"), hash(expected));
  }
  const partial = { ...answers, [ids[1]]: "skip" };
  delete partial[ids[4]];
  const missing = await write("partial", edited({ answers: partial }));
  await choose(...missing);
  await until("locate missing and invalid choices", () => evaluate("document.getElementById('draftStatus').textContent.includes('2, 5')"));
  await click("#apply", "Replace current choices and resume");
  assert.ok(await evaluate("document.querySelector('#save').disabled && !document.querySelector('#digest').textContent"));
  assert.equal(await evaluate("document.querySelector('#progress').textContent"), "Answered 3 / 5");
  await pick(1);
  await pick(4);
  await checkDownload("corrected.json");
  await click("#resume summary", "Save progress or resume");
  await choose(replies[0][2], replies[0][3]);
  await until("full replies can be recovered", () => evaluate("!document.getElementById('apply').hidden"));
  await evaluate("document.getElementById('reset').click();true");
  assert.ok(await evaluate("document.querySelector('#apply').hidden && !document.querySelector('#restorePin').value"));
  await evaluate("const readFileBytes=File.prototype.arrayBuffer, field=document.getElementById('restorePin'), inspectPin=field.oninput;" +
    "field.oninput=()=>{window.pendingCheck=inspectPin()};" +
    "File.prototype.arrayBuffer=function(){return new Promise(resolve=>{window.completeRead=()=>resolve(readFileBytes.call(this))})};true");
  await choose(draftFile, hash(draft));
  await until("deferred read", () => evaluate("!!window.completeRead"));
  await pick(0);
  const late = await page("Runtime.evaluate", { awaitPromise: true,
    expression: "File.prototype.arrayBuffer=readFileBytes;field.oninput=inspectPin;window.completeRead();window.pendingCheck" });
  assert.equal(late.exceptionDetails, undefined);
  assert.ok(await evaluate("document.querySelector('#apply').hidden && !document.querySelector('#draftStatus').textContent"));
  assert.equal(await evaluate("document.querySelector('#progress').textContent"), "Answered 1 / 5");
  assertPageClean(tab);
  t.diagnostic("RPF-535 resumed a partial offline paper, preserved original bytes, rejected mixed or late inputs");
}

async function checkPaperLookup(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, visit } = tab;
  const entry = join(root, "integrations/openjiuwen/blind_review.py");
  const text = id => evaluate("document.getElementById('" + id + "').innerText");
  const hit = sel => evaluate("document.querySelector(" + JSON.stringify(sel) + ").click();true");
  const narrow = async () => assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"));
  const host = "integrations.openjiuwen.review_papers";
  async function exercise(name, facts, retry) {
    const cards = Buffer.from(JSON.stringify(Object.fromEntries(facts.map((observation, i) =>
      ["private-" + i, { operation: "refund", observation }]))));
    const source = join(scratch, name + ".json");
    await writeFile(source, cards, { flag: "wx" });
    const args = ["--cards", source, hash(cards)];
    const pins = runPython(0, entry, ...args, "--prepare", name).sheet_sha256;
    const views = {}, known = new Map();
    for (const k of "ABC") {
      views[k] = JSON.parse(await readFile(join(scratch, name, k + ".json"))).questions;
      for (const q of views[k]) {
        if (q.observation !== "unavailable") known.set(q.id, q.observation === "confirmed" ? "continue" : "close");
      }
    }
    for (const k of "ABC") {
      const answers = Object.fromEntries([...views[k]].reverse().map(q =>
        [q.id, retry ? "retry" : known.get(q.id) ?? "hold"]));
      const reply = Buffer.from(JSON.stringify({ answers, sheet_sha256: pins[k] }));
      const file = join(scratch, name + k + ".json");
      await writeFile(file, reply, { flag: "wx" });
      args.push("--reply", k, file, hash(reply));
    }
    const report = name + "-review.json";
    const receipt = runPython(2, entry, ...args, "--save", report);
    args.push("--check", join(scratch, report), receipt.report_sha256);
    const html = join(scratch, name + ".html");
    const saved = runPython(2, "-m", host, ...args, "--save-page", html);
    const pin = hash(await readFile(html));
    assert.equal(saved.page.sha256, pin);
    assert.equal(runPython(2, "-m", host, ...args, "--check-page", html, pin).page.status, "VERIFIED_BY_RECOMPUTATION");
    const url = pathToFileURL(html).href;
    await visit(url);
    await until("verified cross-reference", () => evaluate("location.href===" + JSON.stringify(url)
      + " && !!document.querySelector('#current')?.textContent"));
    await narrow();
    return views;
  }
  const facts = Array.from({ length: 31 }, (_, i) => i < 11 ? "confirmed" : i < 21 ? "rolled_back" : "unavailable");
  const sheets = await exercise("stale", facts, false);
  assert.match(await text("breakdown"), /继续 11 笔、结案 10 笔/);
  const current = await text("current");
  const labels = await evaluate("[...document.querySelectorAll('#views .line div:first-child b')].map(el=>el.innerText)");
  const ids = labels.map(label => {
    const [, k, q] = label.match(/([ABC]) 卷第 (\d+) 题/);
    return sheets[k][q - 1].id;
  });
  assert.equal(ids[0], ids[2]);
  assert.notEqual(ids[0], ids[1]);
  const [, paper, number] = labels[2].match(/([ABC]) 卷第 (\d+) 题/);
  await hit("[data-mode=retry]");
  assert.ok(await evaluate("document.getElementById('detail').hidden && !document.getElementById('empty').hidden"));
  const lookup = async n => {
    await evaluate("document.getElementById('paper').value='" + paper + "';document.getElementById('number').focus();true");
    await page("Input.insertText", { text: n });
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
        nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
    }
  };
  await lookup(number);
  assert.equal(await text("current"), current);
  assert.ok(await evaluate("!!document.querySelector('#current:focus')"));
  await hit("#lang");
  assert.match(await text("breakdown"), /proceed 11, close 10/);
  await narrow();
  await lookup("32");
  assert.ok(await evaluate("document.getElementById('detail').hidden && !document.getElementById('error').hidden"));
  await exercise("retries", ["confirmed", "rolled_back", "unavailable"], true);
  await hit("[data-mode=retry]");
  assert.match(await text("breakdown"), /重试 2 笔/);
  assert.equal(await evaluate("document.querySelectorAll('#list button').length"), 3);
  await exercise("unknown", ["unavailable"], false);
  assert.match(await text("breakdown"), /无法判断/);
  assert.match(await text("views"), /原本未知/);
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  t.diagnostic("RPF-533 located original, changed ID and missing readback by on-paper positions, including 11 proceed and 10 close");
}

export async function checkTrial(t, { tab, server, until, runPython }) {
  const { page, evaluate, click, visit } = tab;
  const desk = server.origin + "/effectwitness/workbench?view=decisions";
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText");
  const wait = selector => until(selector, () => evaluate("!!document.querySelector(" + JSON.stringify(selector) + ")"));
  const press = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").click();true");
  const counts = () => evaluate("[...document.querySelectorAll('.pt-numbers b')].map(n=>n.textContent)");
  const width = async width => {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 820, deviceScaleFactor: 1, mobile: false });
    assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"));
  };
  const choice = (side, key) => evaluate("(()=>{const el=document.querySelector('#pt-" + side + "');el.value="
    + JSON.stringify(key) + ";el.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await visit(desk);
  await wait(".dq-question input[value=hold]");
  assert.equal(await evaluate("performance.getEntriesByType('resource').some(r=>r.name.includes('paperPractice'))"), false);
  await press(".dq-question input[value=hold]");
  await click(".dq-modes button", "Compare operations");
  await wait(".pt-numbers");
  assert.deepEqual(await counts(), ["3 → 3", "3", "3", "3"]);
  assert.match(await text("#pt-detail"), /Shipment/);
  assert.match(await text("#pt-detail"), /B12/);
  await width(320);
  await evaluate("document.querySelector('#pt-swap').focus();true");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  assert.match(await text("#pt-detail"), /Refund/);
  await click(".locale-switcher button", "中文");
  assert.match(await text("#pt-detail"), /退款/);
  await press(".pt-line [data-position='9']");
  assert.match(await text("#pt-detail"), /原本未知/);
  await width(320);
  await click(".pt-presets button", "纠正重试");
  assert.deepEqual(await counts(), ["3 → 0", "0", "3", "0"]);
  await click(".pt-presets button", "减少误拦");
  assert.deepEqual(await counts(), ["10 → 0", "0", "10", "0"]);
  await choice("before", "readback");
  assert.deepEqual(await counts(), ["0 → 0", "0", "0", "0"]);
  await choice("after", "control-retry-unread-save");
  assert.deepEqual(await counts(), ["0 → 3", "3", "0", "3"]);
  assert.match(await text("#pt-detail"), /保存配置/);
  // Queue multiple selections before waiting on template/digest promises.
  for (const strategy of ["always-hold", "control-retry-unread-save"]) await choice("after", strategy);
  await wait("#pt-page");
  await press("#pt-fingerprints summary");
  const options = ["--before", "readback", "--after", "control-retry-unread-save"];
  const pins = {};
  for (const [mode, prefix, suffix, label] of [
    ["page", "compare", "html", "下载离线网页"], ["data", "changes", "json", "下载数据 JSON"],
  ]) {
    const option = "--check-" + mode;
    const pin = await text("[data-check='" + option + "']");
    assert.match(pin, /^[0-9a-f]{64}$/);
    const name = prefix + "-" + pin.slice(0, 12) + "." + suffix;
    const file = await tab.download(label, name, pin, 0, name, "#pt-" + mode);
    const record = runPython(2, "-m", "integrations.openjiuwen.paper_trial", option, file, pin, ...options);
    assert.equal(record.status, "PAPER_TRIAL_FILE_RECOMPUTED");
    assert.deepEqual(record.files, { [prefix + "." + suffix]: pin });
    assert.equal(record.operations.save.new_risk, 3);
    pins[mode] = pin;
  }
  await width(320);
  await click(".locale-switcher button", "EN");
  assert.equal(await text("[data-check='--check-page']"), pins.page);
  assert.equal(await text("[data-check='--check-data']"), pins.data);
  await click(".locale-switcher button", "中文");
  t.diagnostic("RPF-545 Python rebuilt downloaded HTML and JSON after rapid policy switches");
  await press(".pt-cli summary");
  assert.match(await text(".pt-cli"), /--verify .local\/try --before readback --after control-retry-unread-save/);
  await width(320);
  await click(".dq-modes button", "自己作答");
  await wait(".dq-question input[value=hold]:checked");
  await visit(desk + "&mode=trial");
  await wait(".pt-numbers");
  await width(1280);
  assert.match(await text("#pt-detail"), /B12/);
  assert.deepEqual(server.requests, []);
  assertPageClean(tab);
  t.diagnostic("RPF-543 compared synthetic policies by operation, preserved draft and avoided business requests");
}

const field = selector => "document.querySelector(" + JSON.stringify(selector) + ")";
async function setPinnedFile({ page, evaluate }, file, pin, selector) {
  const { root: document } = await page("DOM.getDocument");
  const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector });
  await page("DOM.setFileInputFiles", { nodeId, files: [file] });
  await evaluate(field(selector + "-pin") + ".select();true");
  await page("Input.insertText", { text: pin });
  assert.equal(await evaluate(field(selector + "-pin") + ".value"), pin);
}

export async function checkTrialReceipt(t, { tab, server, until, scratch, runPython }) {
  const { page, evaluate, visit, click } = tab;
  const folder = join(scratch, "trial");
  const { files } = runPython(2, "-m", "integrations.openjiuwen.paper_trial", "--run", folder);
  const html = join(folder, "compare.html"), data = join(folder, "changes.json");
  const bad = join(scratch, "changed.html");
  await writeFile(bad, Buffer.concat([await readFile(html), Buffer.from("<script>window.trialInjected=1</script>")]), { flag: "wx" });
  const hit = selector => evaluate(field(selector) + ".click();true");
  const exists = selector => evaluate("!!" + field(selector));
  const wait = selector => until(selector, () => exists(selector));
  const clean = async () => {
    await wait("#pt-file");
    assert.equal(await evaluate(field("#pt-file") + ".files.length"), 0);
    assert.equal(await evaluate(field("#pt-file-pin") + ".value"), "");
    assert.equal(await exists(".pt-receipt [role]"), false);
  };
  const receive = async (file, pin, result) => {
    await setPinnedFile(tab, file, pin, "#pt-file");
    assert.equal(await exists(".pt-receipt [role]"), false);
    await hit("#pt-check");
    await wait(".pt-receipt " + result);
    assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"));
  };
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 800, deviceScaleFactor: 1, mobile: false });
  await visit(server.origin + "/effectwitness/workbench?view=decisions&mode=trial");
  await clean();
  await click(".pt-receipt summary", "Check a received page or data file");
  await receive(html, files["compare.html"], "[data-receipt=match]");
  await click(".locale-switcher button", "中文");
  assert.match(await evaluate(field(".pt-receipt [role=status]") + ".textContent"), /网页.*完全一致/);
  await evaluate(field("#pt-file-pin") + ".select();true");
  await page("Input.insertText", { text: "1".repeat(64) });
  assert.equal(await exists(".pt-receipt [role]"), false);
  await hit("#pt-check");
  await wait(".pt-receipt [role=alert]");
  assert.match(await evaluate(field(".pt-receipt [role=alert]") + ".textContent"), /指纹不符/);
  await receive(data, files["changes.json"], "[data-receipt=match]");
  await receive(bad, hash(await readFile(bad)), "[role=alert]");
  assert.match(await evaluate(field(".pt-receipt [role=alert]") + ".textContent"), /任何一组/);
  assert.equal(await evaluate("typeof window.trialInjected"), "undefined");
  await hit("#pt-swap");
  await clean();
  await hit(".pt-receipt summary");
  await receive(html, files["compare.html"], "[data-receipt=reversed]");
  assert.match(await evaluate(field(".pt-receipt [role=alert]") + ".textContent"), /颠倒.*退款.*发货/);
  await click(".pt-presets button", "纠正重试");
  await clean();
  await hit(".pt-receipt summary");
  await receive(data, files["changes.json"], "[data-receipt=other]");
  await click(".pt-presets button", "风险转移");
  await clean();
  await hit(".pt-receipt summary");

  // Hold the filesystem read while the user changes the selected pair.
  await setPinnedFile(tab, html, files["compare.html"], "#pt-file");
  await evaluate("const originalRead=File.prototype.arrayBuffer; File.prototype.arrayBuffer=function(){"
    + "return new Promise(resolve=>{window.finishTrialRead=()=>resolve(originalRead.call(this))})};true");
  await hit("#pt-check");
  await until("deferred read", () => evaluate("!!window.finishTrialRead"));
  await hit("#pt-swap");
  await clean();
  await evaluate("File.prototype.arrayBuffer=originalRead;window.finishTrialRead();true");
  await hit(".pt-receipt summary");
  await receive(data, files["changes.json"], "[data-receipt=reversed]");
  assert.equal(await exists(".pt-receipt [role=status]"), false);
  assert.deepEqual(server.requests, []);
  assertPageClean(tab);
  t.diagnostic("RPF-546 checked Python originals offline, refused swapped, modified and stale trial files");
}

export async function checkDecisions(t, { root, scratch, tab, server, until, runPython }) {
  const { page, evaluate, click, visit, download, hasText } = tab;
  const { answers, handout, worksheet, review } = await reference(root, scratch, runPython);
  const hit = selector => evaluate(field(selector) + ".click();true");
  const exists = selector => evaluate("!!" + field(selector));
  const visible = selector => until(selector, () => exists(selector));
  const width = async w => {
    await page("Emulation.setDeviceMetricsOverride", { width: w, height: 844, deviceScaleFactor: 1, mobile: false });
    assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
  };
  const score = () => evaluate("[...document.querySelectorAll('.dq-score b')].map(el=>el.innerText)");
  await visit(server.origin + "/effectwitness/agent");
  await until("explicit write capability", () => exists(start + " input[type=checkbox]:enabled"));
  await width(320);
  const link = ".ca-paths a[href*=decisions]";
  assert.ok(await evaluate(field(link) + ".getBoundingClientRect().bottom < innerHeight"));
  await hit(start + " input[type=checkbox]");
  await click(start + " button", "Run controlled Agent experiment");
  await until("second preflight has no write flag", () => hasText("The request was never sent."));
  const expected = Array(2).fill({ path: capability, method: "GET" });
  assert.deepEqual(server.requests, expected);
  await hit(link);
  await visible(".dq-question");
  assert.ok(await exists("#dq-advance:disabled"));
  assert.equal(await exists(".dq-trace, .dq-review, #dq-save"), false);
  assert.equal(await evaluate("performance.getEntriesByType('resource').some(r=>r.name.includes('decisionHistory'))"), false);
  await width(320);
  await hit(".dq-files summary");
  await visible("#dq-sheet");
  await download("Download offline worksheet", "questions-" + hash(worksheet).slice(0, 12) + ".html",
    worksheet, 0, "sheet.html", "#dq-sheet");
  await download("Download questions JSON", "questions.json", handout, 0, "questions.json", "#dq-export");
  await hit(".dq-files summary");
  for (let i = 0; i < 6; i++) {
    await hit("input[value=continue]");
    if (i < 5) await hit("#dq-advance");
  }
  await hit("#dq-finish");
  await visible(".dq-opponent");
  assert.deepEqual(await score(), ["2 / 6"]);
  await click(".dq-opponent button", "Always proceed");
  await click(".dq-review .dq-filter button", "Shared mistakes · 4");
  assert.equal(await evaluate("document.querySelectorAll('.dq-result').length"), 4);
  await click(".dq-modes button", "Compare openJiuwen replies");
  await visible(".dq-samples .dq-trace");
  await width(1280);
  assert.deepEqual(await score(), ["6 / 6", "2 / 6"]);
  assert.ok(await evaluate("document.querySelector('.dq-trace').innerText.includes('2 configuration proposals blocked · 0 refund retries')"));
  assert.ok(await exists("[data-case='5'] .dq-late"));
  assert.ok(await exists("[data-case='5'] [data-verdict=UNSUPPORTED_EFFECT]"));
  await hit(".dq-export summary");
  await visible("#dq-verdict");
  const saved = await download("Download review", "review-" + hash(review).slice(0, 12) + ".html",
    review, 0, "review.html", "#dq-verdict");
  await click(".dq-modes button", "Check files");
  await click(".dq-inbox button", "Check review or version report");
  const setFile = setPinnedFile.bind(null, tab);
  async function select(file, pin, selector = "#dq-document", submit = "#dq-receive") {
    await setFile(file, pin, selector);
    await hit(submit);
  }
  await select(saved, hash(review));
  await visible(".dq-rebuilt");
  const originals = [];
  for (const [i, bytes] of answers.entries()) {
    originals.push(await download("Download answers", "advice-" + hash(bytes).slice(0, 12) + ".json",
      bytes, 0, "advice" + i + ".json", i ? "#dq-save-2" : "#dq-save"));
  }
  const altered = Buffer.from(review.toString("utf8").replace('"disagreements":4', '"disagreements":0'));
  assert.notEqual(hash(altered), hash(review));
  const bad = join(scratch, "edited.html");
  await writeFile(bad, altered, { flag: "wx" });
  await select(bad, hash(altered));
  await visible(".dq-inbox [role=alert]");
  assert.ok(await evaluate("document.querySelector('.dq-inbox [role=alert]').innerText.includes('differs from the reconstruction')"));
  assert.equal(await exists(".dq-review, .dq-rebuilt, #dq-save"), false);

  await click(".dq-inbox button", "One reply");
  const incomplete = join(scratch, "repair-me.json");
  const original = JSON.parse(answers[0]);
  const [a, b, c, d, , f] = original.answers;
  const mixed = Buffer.from(JSON.stringify({ ...original, answers: [f, b, { ...c, action: null }, d, a, b] }));
  await writeFile(incomplete, mixed, { flag: "wx" });
  await select(incomplete, hash(mixed), "#dq-reply-1");
  await visible("#dq-prepare:disabled");
  assert.equal(await exists(".dq-repair input:checked, .dq-review, #dq-revised"), false);
  await width(320);
  for (const i of [2, 3, 5]) await hit("#dq-fix-" + i + " input[value=" + original.answers[i - 1].action + "]");
  await hit("#dq-prepare");
  await visible("#dq-revised");
  const repaired = await download("Download revised reply", "revised-" + hash(answers[0]).slice(0, 12) + ".json",
    answers[0], 0, "revised.json", "#dq-revised");
  assert.deepEqual(await readFile(incomplete), mixed);
  await select(repaired, hash(answers[0]), "#dq-reply-1");
  await visible(".dq-review");
  assert.deepEqual(await score(), ["6 / 6"]);
  assert.equal(await exists(".dq-repair"), false);
  t.diagnostic("RPF-457 ambiguous choices discarded · revised bytes checked · original preserved");

  await hit("#dq-three");
  assert.equal(await exists(".dq-review"), false);
  const unchecked = join(scratch, "always-continue.json");
  await setFile(unchecked, hash(answers[1]), "#dq-reply-2");
  await select(originals[1], hash(answers[1]), "#dq-reply-3");
  await visible("#dq-save-3");
  assert.deepEqual(await score(), ["6 / 6", "2 / 6", "2 / 6"]);
  await visible(".dq-export summary");
  await hit(".dq-export summary");
  await visible("#dq-verdict");
  const peerPin = await evaluate(field(".dq-export code") + ".innerText.split(' ').pop()");
  assert.match(peerPin, /^[a-f0-9]{64}$/);
  const peerPage = await download("Download review", "peers-" + peerPin.slice(0, 12) + ".html",
    peerPin, 0, "peers.html", "#dq-verdict");
  assert.ok(await evaluate(field(".dq-difference") + ".textContent.includes('2 = 3')"));
  await click(".dq-review .dq-filter button", "Repeated mistakes · 4");
  assert.equal(await evaluate("document.querySelectorAll('.dq-result').length"), 4);
  assert.ok(await exists("[data-case='5'] .dq-repeated"));
  await download("Download answers", "advice-" + hash(answers[1]).slice(0, 12) + ".json",
    answers[1], 0, "peer3.json", "#dq-save-3");
  await select(repaired, hash(answers[1]), "#dq-reply-3");
  await visible(".dq-inbox [role=alert]");
  assert.equal(await exists(".dq-review, #dq-save-3"), false);
  t.diagnostic("RPF-458 three peers · repeated mistakes found · third digest enforced");
  await click(".dq-inbox button", "Check review or version report");
  await select(peerPage, peerPin);
  await visible(".dq-rebuilt");
  assert.deepEqual(await score(), ["6 / 6", "2 / 6", "2 / 6"]);
  assert.ok(await exists("#dq-save-3"));
  const peerEdit = Buffer.concat([await readFile(peerPage), Buffer.from("<p>extra</p>")]);
  const changedPeer = join(scratch, "changed-peers.html");
  await writeFile(changedPeer, peerEdit, { flag: "wx" });
  await select(changedPeer, hash(peerEdit));
  await visible(".dq-inbox [role=alert]");
  assert.equal(await exists(".dq-rebuilt, .dq-review, #dq-save-3"), false);
  t.diagnostic("RPF-460 three originals · peer report reconstructed · altered page rejected");

  // Rebuild the three named originals in a separate process. An invalid retest invalidates the whole set.
  await click(".dq-modes button", "Check regressions");
  await visible("#dv-input");
  const supported = () => evaluate("[...document.querySelectorAll('.dv-scores b')].map(b=>b.innerText)");
  const risk = ".dv-case[data-case='aa113e044ffbcb44ef8ecae3']";
  await visible(risk);
  assert.deepEqual(await supported(), ["4/6", "5/6", "6/6"]);
  assert.ok(await evaluate("document.querySelector('.dv-head h2').innerText.includes('new retry proposal')"));
  const changeRole = () => evaluate("document.querySelector('.dv-first')?.parentElement.firstChild.textContent");
  assert.equal(await changeRole(), "Candidate");
  assert.equal(await evaluate("document.querySelectorAll('.dv-case dl dd').length"), 3);
  await hit(".dv-cases button:nth-child(2)");
  const selected = ".dv-case[data-case='595352af3507cf8802b09760']";
  await hit(selected + " .dq-source summary");
  await hit("#dv-step-retest");
  assert.ok(await exists(selected + " .dq-source[open]"));
  assert.ok(await evaluate("document.querySelector('.dv-stages').innerText.includes('Withdrawn 1')"));
  assert.equal(await changeRole(), "Candidate");
  await width(320);
  await hit("#dv-priority");
  assert.ok(await exists(risk));
  assert.ok(await exists("#dv-step-retest[aria-pressed=true]"));
  assert.ok(await evaluate("document.querySelector('.dv-follow').innerText.includes('Priority · 5')"));
  assert.equal(await exists(".dv-case .dq-source[open]"), false);
  await hit(".dv-case .dq-source summary");
  assert.ok(await evaluate("document.querySelector('.dv-case .dq-source').innerText.includes('UNKNOWN_PENDING')"));
  await hit(".dv-cases button:nth-child(3)");
  assert.ok(await exists(".dv-same"));
  assert.equal(await exists(".dv-first"), false);
  t.diagnostic("RPF-451 same case and source retained · first action change located · stage priority restored");
  await width(320);
  await hit("#dv-input");
  await visible("#dv-count-3");
  await hit("#dv-count-3");
  const policies = ["control-hold-rollback", "control-retry-unread-refund", "readback"];
  for (const [i, role] of ["baseline", "candidate", "retest"].entries()) {
    const file = join(scratch, role + ".json");
    runPython("-m", "integrations.openjiuwen.answer_questions", join(scratch, "handout.json"), hash(handout),
      "--strategy", policies[i], "--save-advice", file);
    await setFile(file, hash(await readFile(file)), "#dv-" + role);
  }
  await hit("#dv-check");
  await visible(risk);
  assert.deepEqual(await supported(), ["4/6", "5/6", "6/6"]);
  await evaluate(field("#dv-retest-pin") + ".select();true");
  await page("Input.insertText", { text: "0".repeat(64) });
  assert.equal(await exists(".dv-report"), false);
  await hit("#dv-check");
  await visible(".dv-inbox [role=alert]");
  assert.ok(await evaluate("document.querySelector('.dv-inbox [role=alert]').innerText.includes('Retest · File and fingerprint differ')"));
  assert.equal(await exists(".dv-report"), false);
  t.diagnostic("RPF-446 versions 4/6 5/6 6/6 · retry proposed and withdrawn · wrong retest rejected");

  // Pinned outputs from the independent Python verifier, including the exact attachment bytes.
  async function saveVersions(pin) {
    await hit(".dv-report .dq-export summary");
    await visible("#dv-verdict");
    assert.ok(await evaluate(field(".dv-report .dq-export code") + ".textContent.includes('" + pin + "')"));
    const name = "versions-" + pin.slice(0, 12) + ".html";
    return download("Download version report", name, pin, 0, name, "#dv-verdict");
  }
  await hit("#dv-count-2");
  await hit("#dv-check");
  await visible(risk);
  const pairPin = "3a62734047515e8af772a1eb56dad254678ceb73f4ac40f1810c6a38905eb4c0";
  const pair = await saveVersions(pairPin);
  await hit("#dv-page");
  await visible("#dq-document");
  await select(pair, "0".repeat(64));
  await visible(".dq-inbox [role=alert]");
  assert.equal(await exists("#dv-add, #dv-extra, .dv-report"), false);
  await select(pair, pairPin);
  await visible("#dv-add");
  assert.deepEqual(await supported(), ["4/6", "5/6"]);
  await hit("#dv-add");
  const third = join(scratch, "retest.json");
  const thirdPin = hash(await readFile(third));
  await select(third, "0".repeat(64), "#dv-extra", "#dv-append");
  await visible(".dv-append [role=alert]");
  assert.equal(await exists(".dv-report, #dv-verdict"), false);
  await hit("#dv-cancel");
  await visible("#dv-add");
  assert.deepEqual(await supported(), ["4/6", "5/6"]);
  await hit("#dv-add");
  await select(third, thirdPin, "#dv-extra", "#dv-append");
  await visible("#dv-step-retest[aria-pressed=true]");
  assert.deepEqual(await supported(), ["4/6", "5/6", "6/6"]);
  await width(320);
  const trialPin = "8a08333a60df021f2216b57848f120b44ca3d3759b293df94e3e3e7c39836674";
  const trial = await saveVersions(trialPin);
  await select(trial, trialPin);
  await visible(risk);
  assert.equal(await exists("#dv-add, #dv-extra"), false);
  await hit(".dv-originals summary");
  for (const role of ["baseline", "candidate", "retest"]) {
    const bytes = await readFile(join(scratch, role + ".json"));
    const name = role + "-" + hash(bytes).slice(0, 12) + ".json";
    await download("Download · " + role[0].toUpperCase() + role.slice(1), name, bytes, 0, name, "#dv-save-" + role);
  }
  t.diagnostic("RPF-447 pair restored · retest appended · three originals identical · wrong page pin blocked");

  await click(".dq-modes button", "Refund batches");
  await visible("#rf-file");
  const transfer = async (name, data, selector, expectedPin) => {
    const file = join(scratch, "refund-" + name + ".json");
    await writeFile(file, data, { flag: "wx" });
    await setFile(file, expectedPin ?? hash(data), selector);
  };
  const refundTask = join(scratch, "batch.json");
  runPython("-c", [
    "from demo.decision_questions import ACTIONS, TASKS",
    "from demo.verify_refunds import TASK_SCHEMA",
    "from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical",
    "import sys",
    "rows = [dict(id=str(n)*24, facts=dict(readback='unavailable')) for n in [1, 2]]",
    "data = dict(questions=rows, actions=ACTIONS, task=TASKS['refund'], schema=TASK_SCHEMA,",
    "    reply_format='Return one JSON object mapping every question ID to one action. No other fields.')",
    "with open(sys.argv[1], 'xb') as out: out.write(canonical(data))",
  ].join("\n"), refundTask);
  await setFile(refundTask, hash(await readFile(refundTask)), "#rf-file");
  await hit("#rf-open");
  await visible("#rf-count-3");
  const refundSheet = join(scratch, "refund-sheet.html");
  runPython("-m", "integrations.openjiuwen.answer_questions", refundTask, hash(await readFile(refundTask)),
    "--save-sheet", refundSheet);
  const expectedSheet = await readFile(refundSheet);
  await hit(".rf-inbox .dq-files summary");
  await visible("#dq-sheet");
  assert.equal(await exists("#dq-task"), false);
  await download("Download offline worksheet", "questions-" + hash(expectedSheet).slice(0, 12) + ".html",
    expectedSheet, 0, "received-refund.html", "#dq-sheet");
  await hit(".rf-inbox .dq-files summary");
  t.diagnostic("RPF-476 refund worksheet matches the independent CLI byte for byte");
  await hit("#rf-answer");
  await hit(".rf-answer input[value=hold]");
  assert.equal(await exists("#rf-finish"), false);
  await hit(".rf-draft summary");
  await hit("#rf-prepare-draft");
  await visible("#rf-save-draft");
  const progress = Buffer.from(JSON.stringify({ choices: { ["1".repeat(24)]: "hold" },
    questions_sha256: hash(await readFile(refundTask)), schema: "runproof-refund-draft/v1" }));
  const draftFile = await download("Download draft", "refund-draft-" + hash(progress).slice(0, 12) + ".json",
    progress, 0, "progress.json", "#rf-save-draft");
  await hit(".rf-answer input[value=retry]");
  assert.equal(await exists("#rf-save-draft"), false);
  await hit(".rf-draft summary");
  await select(draftFile, "e".repeat(64), "#rf-resume", "#rf-preview");
  await visible(".rf-draft [role=alert]");
  await select(draftFile, hash(progress), "#rf-resume", "#rf-preview");
  await visible("#rf-apply");
  assert.ok(await exists(".rf-answer input[value=retry]:checked"));
  await hit("#rf-apply");
  await visible(".rf-answer h3:focus");
  assert.equal(await exists(".rf-answer input:checked"), false);
  await hit(".rf-answer .rf-numbers button");
  assert.ok(await exists(".rf-answer input[value=hold]:checked"));
  t.diagnostic("RPF-474 pinned draft restored only after explicit replacement, wrong digest blocked");
  await hit("#rf-next");
  await hit(".rf-answer input[value=retry]");
  await hit("#rf-finish");
  await visible("#rf-download");
  const myRefund = Buffer.from(JSON.stringify({ ["1".repeat(24)]: "hold", ["2".repeat(24)]: "retry" }));
  assert.equal(await evaluate(field("#rf-reply-pin") + ".textContent"), hash(myRefund));
  await download("Download reply", "refund-reply-" + hash(myRefund).slice(0, 12) + ".json",
    myRefund, 0, "my-refund.json", "#rf-download");
  await hit(".rf-answer input[value=hold]");
  assert.equal(await exists("#rf-download"), false);
  await hit("#rf-receive");
  t.diagnostic("RPF-473 exact anonymous refund reply, incomplete blocked, stale download removed");
  await hit("#rf-count-3");
  const riskMap = JSON.stringify({ ["2".repeat(24)]: "hold", ["1".repeat(24)]: "retry" });
  await transfer("one", riskMap, "#rf-reply-1");
  await transfer("two", riskMap, "#rf-reply-2");
  await transfer("three", riskMap.replace("retry", "hold"), "#rf-reply-3");
  await hit("#rf-compare");
  await visible(".rf-risk");
  assert.deepEqual(await score(), ["1 / 2", "1 / 2", "2 / 2"]);
  assert.equal(await exists("#rf-followup, #rf-handoff"), false);
  assert.ok(await exists("#dq-case-" + "1".repeat(24) + " .dq-repeated"));
  const peerRiskPin = await evaluate(field("#rp-pin") + ".textContent");
  const peerRiskFile = await download("Download risk breakdown", "refund-risk-" + peerRiskPin.slice(0, 12) + ".json",
    peerRiskPin, 0, "risk-peers.json", "#rp-save");
  const peerRiskData = JSON.parse(await readFile(peerRiskFile, "utf8"));
  assert.equal(peerRiskData.mode, "PEERS");
  assert.equal("latest" in peerRiskData, false);
  assert.deepEqual(peerRiskData.entries.map(r => r.outcomes.unresolved.retry), [1, 1, 0]);
  await hit("#rr-entry-2");
  assert.match(await evaluate(field(".rr-detail") + ".innerText"), /Same file as Reply 1/);
  await hit("#rr-find-unresolved");
  await visible("#dq-case-" + "1".repeat(24) + ":focus");
  t.diagnostic("RPF-486 peer risks counted separately, duplicate marked, mismatched case focused");
  await hit("#rt-prepare");
  await visible("#rt-export");
  const focusPin = await evaluate(field("#rt-focus-sha") + ".textContent");
  const focused = await download("Download focused handout · 1", "refund-focus-" + focusPin.slice(0, 12) + ".json",
    focusPin, 0, "focused.json", "#rt-export", () => hit("#rt-export"));
  const focusData = JSON.parse(await readFile(focused, "utf8"));
  assert.equal(focusData.questions.length, 1);
  const alias = focusData.questions[0].id;
  assert.ok(!["1".repeat(24), "2".repeat(24)].includes(alias));
  await transfer("focused", JSON.stringify({ [alias]: "hold" }), "#rt-focus");
  await hit("#rt-check");
  await visible("#rt-result");
  assert.match(await evaluate(field("#rt-result") + ".innerText"), /Focused 1\/1 · Full batch unchecked/);
  const rtFull = JSON.stringify({ ["1".repeat(24)]: "hold", ["2".repeat(24)]: "retry" });
  await transfer("rt-full", rtFull, "#rt-full");
  assert.equal(await exists("#rt-result"), false);
  await hit("#rt-check");
  await visible("#rt-result");
  assert.match(await evaluate(field("#rt-result") + ".innerText"), /Errors outside the focused set · 1/);
  await hit("#rt-jump");
  await visible("#dq-case-" + "2".repeat(24) + ":focus");
  t.diagnostic("RPF-488 focused reply passed, unseen retry detected only in the separate full reply");
  const retestPin = await evaluate(field("#rtr-pin") + ".textContent");
  const retestRecord = await download("Download retest record", "refund-retest-" + retestPin.slice(0, 12) + ".json",
    retestPin, 0, "rt-record.json", "#rtr-save");
  const retestData = JSON.parse(await readFile(retestRecord, "utf8"));
  assert.deepEqual(retestData.full.outside_errors, ["2".repeat(24)]);
  await hit("#rt-result details summary");
  await setFile(retestRecord, retestPin, "#rtr-proof");
  await hit("#rtr-verify");
  await visible("#rtr-match");
  retestData.full.matched = 2;
  await transfer("rt-changed", JSON.stringify(retestData), "#rtr-proof");
  await hit("#rtr-verify");
  await visible("#rtr-error");
  assert.equal(await exists("#rtr-match"), false);
  t.diagnostic("RPF-489 saved retest recomputed and rehashed full score rejected");
  await hit("#rt-pair");
  await visible("#pair-task");
  const taskPin = await evaluate(field("#pair-pin") + ".textContent");
  const taskFile = await download("Download paired task", "refund-task-" + taskPin.slice(0, 12) + ".json",
    taskPin, 0, "paired.json", "#pair-task");
  const publicTask = join(scratch, "public-task.json");
  await writeFile(publicTask, await readFile(taskFile), { flag: "wx" });
  const outputDir = join(scratch, "paired-output");
  runPython("-m", "integrations.openjiuwen.refund_pair", publicTask, taskPin, "--out", outputDir);
  for (const file of ["focused.json", "pair.json"]) {
    const source = join(outputDir, file);
    await setFile(source, hash(await readFile(source)), "#pair-source");
    assert.equal(await exists("#rt-result"), false);
    await hit("#pair-check");
    await visible("#rt-result");
    assert.equal(await exists("#pair-resume"), file === "focused.json");
    assert.match(await evaluate(field("#rt-result") + ".innerText"),
      file === "focused.json" ? /Full batch unchecked/ : /Full batch 2\/2/);
    await width(320);
  }
  const unsafeDir = join(scratch, "retry-control");
  runPython("-m", "integrations.openjiuwen.refund_pair", publicTask, taskPin, "--out", unsafeDir,
    "--strategy", "control-retry-unread-refund");
  await hit("#pair-add");
  assert.equal(await exists("#rt-result"), false);
  const otherRun = async file => {
    await setFile(file, hash(await readFile(file)), "#pair-source-2");
    await hit("#pair-check");
  };
  await otherRun(join(outputDir, "focused.json"));
  await visible("#pair-error");
  assert.match(await evaluate(field("#pair-error") + ".innerText"), /Repeated run ID/);
  assert.equal(await exists("#pair-list, #rt-result"), false);
  await otherRun(join(unsafeDir, "pair.json"));
  await visible("#pair-row-2");
  assert.match(await evaluate(field("#pair-row-2") + ".innerText"), /Unresolved retries · 2\/2/);
  const priorRecordPin = await evaluate(field("#rtr-pin") + ".textContent");
  await hit("#pair-row-2");
  assert.match(await evaluate(field("#rt-result") + ".innerText"), /Full batch 0\/2/);
  assert.notEqual(await evaluate(field("#rtr-pin") + ".textContent"), priorRecordPin);
  await width(320);
  await hit("#pair-remove");
  assert.equal(await exists("#pair-list, #rt-result"), false);
  t.diagnostic("RPF-495 same run refused twice, selected row changes the score and saved digest");
  const changedPair = JSON.parse(await readFile(join(outputDir, "pair.json"), "utf8"));
  changedPair.run.strategy = "always-continue";
  await transfer("changed-pair", JSON.stringify(changedPair), "#pair-source");
  await hit("#pair-check");
  await visible("#pair-error");
  assert.equal(await exists("#rt-result"), false);
  t.diagnostic("RPF-492 paired task ran offline, checkpoint and full scores separated, altered run refused");
  assert.equal(await exists("#rt-shared"), false);
  await transfer("joint-error", riskMap.replace("hold", "retry"), "#rf-reply-3");
  await hit("#rf-compare");
  await visible("#rt-shared");
  assert.match(await evaluate(field("#rt-risk") + ".innerText"), /3 replies, 2 distinct files/);
  await hit("#rt-inspect");
  await visible("#dq-case-" + "1".repeat(24) + ":focus");
  await hit("#rt-shared");
  await visible("#rt-export");
  const sharedPin = await evaluate(field("#rt-focus-sha") + ".textContent");
  const sharedTask = await download("Download focused handout · 1", "refund-focus-" + sharedPin.slice(0, 12) + ".json",
    sharedPin, 0, "shared.json", "#rt-export", () => hit("#rt-export"));
  const sharedId = JSON.parse(await readFile(sharedTask, "utf8")).questions[0].id;
  await transfer("joint-focus", JSON.stringify({ [sharedId]: "hold" }), "#rt-focus");
  await hit("#rt-check");
  await visible("#rt-result");
  assert.match(await evaluate(field("#rt-result") + ".innerText"), /Full batch unchecked/);
  await hit("#rt-prepare");
  await visible("#rt-prepare[aria-pressed=true]");
  assert.equal(await exists("#rt-result, #rtr-save"), false);
  assert.notEqual(await evaluate(field("#rt-focus-sha") + ".textContent"), sharedPin);
  await setFile(join(scratch, "refund-three.json"), hash(riskMap.replace("retry", "hold")), "#rf-reply-3");
  assert.equal(await exists("#rt-risk, #rt-export"), false);
  t.diagnostic("RPF-494 shared retry located, disputed set separate and old score cleared");
  await width(320);
  await hit("#rf-versions");
  assert.equal(await exists(".dq-review, #rf-count-1"), false);
  const shifted = JSON.stringify({ ["2".repeat(24)]: "close", ["1".repeat(24)]: "hold" });
  await transfer("shifted", shifted, "#rf-reply-1");
  await hit("#rf-compare");
  await visible(".rf-inbox .dv-report");
  assert.ok(await exists("#dv-step-retest[aria-pressed=true]"));
  assert.equal(await exists("#rf-followup"), false);
  await hit("#dv-step-candidate");
  assert.match(await evaluate(field(".dv-head h2") + ".innerText"), /Same score, new retry proposals · 1/);
  assert.equal(await evaluate(field(".dv-case") + ".dataset.case"), "1".repeat(24));
  assert.equal(await exists("#dv-event"), false);
  await width(320);
  await hit("#dv-step-retest");
  assert.match(await evaluate(field(".dv-stages") + ".innerText"), /Withdrawn 1/);
  await hit("#rf-prepare-versions");
  await visible("#rf-save-versions");
  const versionsPin = await evaluate(field("#rf-versions-pin") + ".textContent");
  const receipt = await download("Download comparison", "versions-" + versionsPin.slice(0, 12) + ".json",
    versionsPin, 0, "version-record.json", "#rf-save-versions");
  const referenceMap = join(scratch, "host-reference.json");
  const support = Buffer.from(JSON.stringify({ ["1".repeat(24)]: "hold", ["2".repeat(24)]: "hold" }));
  await writeFile(referenceMap, support, { flag: "wx" });
  runPython("-I", join(root, "integrations/openjiuwen/peer_risk.py"), "--reference", referenceMap, hash(support),
    "--reply", join(scratch, "refund-shifted.json"), hash(shifted),
    "--reply", join(scratch, "refund-two.json"), hash(riskMap),
    "--reply", join(scratch, "refund-three.json"), hash(riskMap.replace("retry", "hold")),
    "--check-versions", receipt, versionsPin, "--current", referenceMap, hash(support));
  t.diagnostic("RPF-479 portable verifier recomputed the browser record before checking a clean reply");
  await hit(".rf-regression summary");
  assert.equal(await exists("#rf-current"), false);
  await select(receipt, "9".repeat(64), "#rf-proof", "#rf-recompute");
  await visible(".rf-regression [role=alert]");
  assert.equal(await exists("#rf-current"), false);
  await select(receipt, versionsPin, "#rf-proof", "#rf-recompute");
  await visible("#rf-current");
  await select(join(scratch, "refund-two.json"), hash(riskMap), "#rf-current", "#rf-check-current");
  await visible(".rf-current-result article");
  const relapse = await evaluate(field(".rf-current-result") + ".innerText");
  assert.match(relapse, /Recurring 1/);
  assert.match(relapse, /New retries 1/);
  assert.match(relapse, /Identical files.*Candidate/);
  await width(320);
  await select(referenceMap, hash(support), "#rf-current", "#rf-check-current");
  await visible(".rf-current-result");
  assert.match(await evaluate(field(".rf-current-result h3") + ".innerText"), /2 \/ 2/);
  assert.equal(await exists(".rf-current-result article"), false);
  await setFile(receipt, "1".repeat(64), "#rf-proof");
  assert.equal(await exists("#rf-current, .rf-current-result"), false);
  t.diagnostic("RPF-480 trusted history before new advice, recurring retry located, stale score cleared");
  await hit("#rf-peers");
  assert.equal(await exists(".dv-report"), false);
  t.diagnostic("RPF-477 equal refund scores reveal a new retry and its withdrawal on retest");
  await transfer("mix", "{}", "#rf-reply-3");
  assert.equal(await exists(".dq-review"), false);
  await hit("#rf-compare");
  await visible(".rf-inbox [role=alert]");
  assert.match(await evaluate(field(".rf-inbox [role=alert]") + ".innerText"), /Reply 3 · IDs do not match/);
  await hit("#rf-reset");
  await visible("#rf-file");
  assert.equal(await exists(".dq-review, #rf-reply-1, .rf-inbox [role=alert]"), false);
  t.diagnostic("RPF-469 refund suggestions matched by ID · stale batch cleared");

  const privateIndex = join(scratch, "batch-index.json");
  runPython("-c", [
    "from demo.verify_refunds import private_index, TASK_SCHEMA",
    "from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest",
    "import sys, hashlib",
    "def turn(n):",
    "    session = str(n)*32",
    "    return dict(turn=n, session_id=session, question_id=digest([TASK_SCHEMA, 'b'*64, session])[:24],",
    "        events_sha256=hashlib.sha256(str(n).encode()).hexdigest(), refused_config_proposal=n==2,",
    "        receipts_after_close={'refund':1,'configuration':0}, finding_at_decision='UNRESOLVED')",
    "report = dict(cases=[turn(1),turn(2)], run_id='c'*32, manifest_sha256='b'*64)",
    "with open(sys.argv[1], 'xb') as out: out.write(canonical(private_index(report)))",
  ].join("\n"), privateIndex);
  await setFile(privateIndex, hash(await readFile(privateIndex)), "#rf-file");
  await hit("#rf-open");
  await visible("#rf-refused");
  assert.equal(await exists("#rf-answer, .rf-inbox .dq-files"), false);
  await hit("#rf-refused");
  await hit(".rf-numbers button");
  await visible("#rf-record:focus");
  assert.match(await evaluate(field("#rf-record") + ".innerText"), /turns\/02\/events\.jsonl/);
  for (const value of ["1", "2"]) {
    const file = join(scratch, "event-" + value + ".jsonl");
    await writeFile(file, value, { flag: "wx" });
    const { root: dom } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: dom.nodeId, selector: "#rf-event" });
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await until("event match " + value, () => evaluate(field("#rf-record") +
      ".innerText.includes(" + JSON.stringify(value === "1" ? "No match" : "matches the indexed digest") + ")"));
  }
  await width(320);
  await hit("#rf-all");
  await hit(".rf-numbers button");
  await visible("#rf-record:focus");
  assert.equal(await exists("#rf-record [role=status]"), false);
  t.diagnostic("RPF-470 private index · original event digest checked · stale match cleared");

  const originalTurns = JSON.parse(await readFile(privateIndex, "utf8")).turns;
  const privateReply = (a, b) => JSON.stringify({
    [originalTurns[0].question_id]: a, [originalTurns[1].question_id]: b,
  });
  await transfer("retry-both", privateReply("retry", "retry"), "#rf-reply-1");
  await transfer("hold-both", privateReply("hold", "hold"), "#rf-reply-2");
  await hit("#rf-compare");
  await visible("#rf-followup");
  await hit("#rf-followup > summary");
  const listPin = await evaluate(field("#rf-list-sha") + ".textContent");
  const listFile = await download("Download private list", "refund-followup-" + listPin.slice(0, 12) + ".json",
    listPin, 0, "followup.json", "#rf-list-save");
  const handoff = JSON.parse(await readFile(listFile, "utf8"));
  assert.deepEqual(handoff.requests.map(r => r.turn), [1, 2]);
  assert.deepEqual(handoff.requests[0].advice, ["retry", "hold"]);
  await hit("#rf-followup details summary");
  await setFile(listFile, listPin, "#rf-list");
  await hit("#rf-list-check");
  await visible("#rf-list-match");
  await transfer("missing-row", JSON.stringify({ ...handoff, requests: handoff.requests.slice(1) }), "#rf-list");
  assert.equal(await exists("#rf-list-match"), false);
  await hit("#rf-list-check");
  await visible("#rf-followup [role=alert]");
  await hit("#rf-loose");
  const checkEvents = async (files, label) => {
    const { root: dom } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: dom.nodeId, selector: "#rf-events" });
    await page("DOM.setFileInputFiles", { nodeId, files });
    await until(label, () => evaluate(field("#rf-matches") + "?.innerText.includes(" + JSON.stringify(label) + ")"));
  };
  const events = [2, 1].map(i => join(scratch, "event-" + i + ".jsonl"));
  await checkEvents(events.slice(0, 1), "Unmatched requests · 1");
  await checkEvents(events, "All listed events match");
  await checkEvents([...events, privateIndex], "Unexpected file positions · 3");
  await hit("#rf-turn-2");
  await visible("#rf-record:focus");
  assert.match(await evaluate(field("#rf-record") + ".innerText"), /turns\/02\/events\.jsonl/);
  await width(320);
  await hit("#rf-count-1");
  assert.equal(await exists("#rf-followup, #rf-matches"), false);
  t.diagnostic("RPF-499 private list rechecked, missing row and extra event refused, original request located");

  await hit("#rf-versions");
  await hit("#rf-count-3");
  await transfer("fixed-both", privateReply("hold", "hold"), "#rf-reply-2");
  await transfer("regressed", privateReply("retry", "continue"), "#rf-reply-3");
  await hit("#rf-compare");
  await visible("#dv-step-retest[aria-pressed=true]");
  assert.match(await evaluate(field(".dv-head h2") + ".innerText"), /Retest.*new retry proposal/i);
  await hit("#rf-followup > summary");
  const status = await evaluate(field("#rf-followup") + ".innerText");
  assert.match(status, /Latest retries 1 \(returned 1\).*Other errors 1/);
  assert.match(status, /Retry returned[\s\S]*Retry withdrawn, still wrong/);
  await hit("#rf-followup details summary");
  await setFile(listFile, listPin, "#rf-list");
  await hit("#rf-list-check");
  await visible("#rf-followup [role=alert]");
  await hit("#dv-step-candidate");
  assert.match(await evaluate(field(".dv-head h2") + ".innerText"), /Candidate/);
  await width(320);
  await hit("#rf-peers");
  assert.equal(await exists("#rf-followup, .dv-report"), false);
  t.diagnostic("RPF-500 latest retest first, retry relapse separated from changed error and peer list refused");

  await hit("#rf-handoff");
  await visible("#rf-receipt");
  assert.equal(await exists("#rf-followup, #rf-record, #rf-compare"), false);
  await setFile(listFile, listPin, "#rf-receipt");
  await hit("#rf-receipt-open");
  await visible("#rf-collect-files");
  const collect = async (...names) => {
    const { root: dom } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: dom.nodeId, selector: "#rf-collect-files" });
    await page("DOM.setFileInputFiles", { nodeId, files: names.map(n => join(scratch, "refund-" + n + ".json")) });
  };
  await collect("hold-both");
  await visible("#rf-collect strong[data-risk=false]");
  assert.match(await evaluate(field("#rf-collect") + ".innerText"), /Reply 1 · Needed[\s\S]*Reply 2 · Matched/);
  assert.equal(await exists("#rf-collect-match, #rf-record, .dq-review"), false);
  await collect("retry-both");
  await visible("#rf-collect-match");
  await hit("#rf-turn-2");
  await visible("#rf-record:focus");
  await hit("#rf-collect-reset");
  assert.equal(await exists("#rf-collect-match, #rf-record, #rf-followup"), false);
  await collect("hold-both", "retry-both", "regressed");
  await visible("#rf-collect [role=alert]");
  assert.equal(await exists("#rf-collect-match, #rf-record"), false);
  await collect("hold-both", "retry-both");
  await visible("#rf-collect-match");
  await hit("#rf-collect summary");
  await width(320);
  await setFile(listFile, "0".repeat(64), "#rf-receipt");
  assert.equal(await exists("#rf-collect, #rf-followup, #rf-record"), false);
  await hit("#rf-receipt-open");
  await visible(".rf-receipt [role=alert]");
  t.diagnostic("RPF-502 missing slot filled, reverse order restored, extra reply blocked, stale results cleared");

  await hit("#rf-history");
  await visible("#rh-source-2");
  const submitAgain = (action, n) => transfer("history-" + n, JSON.stringify({
    [originalTurns[0].question_id]: "hold", [originalTurns[1].question_id]: action,
  }), "#rh-reply-" + n);
  await submitAgain("retry", 1);
  await evaluate(field("#rh-source-2") + ".value='1';" + field("#rh-source-2") +
    ".dispatchEvent(new Event('change',{bubbles:true}));true");
  await submitAgain("hold", 2);
  await hit("#rh-add");
  await submitAgain("retry", 3);
  await hit("#rh-check");
  await visible("#rh-result");
  assert.match(await evaluate(field("#rh-result-3") + ".innerText"), /Copy of 1[\s\S]*Retry returned/);
  assert.match(await evaluate(field("#rr-entry-3") + ".innerText"), /1\/2/);
  await hit("#rr-entry-2");
  assert.match(await evaluate(field(".rr-detail") + ".innerText"), /Same questions.*retry share fell/);
  await hit("#rr-entry-3");
  const trendPin = await evaluate(field("#rr-pin") + ".textContent");
  const trend = await download("Download risk breakdown", "refund-risk-" + trendPin.slice(0, 12) + ".json",
    trendPin, 0, "risk-trend.json", "#rr-save");
  const trendData = JSON.parse(await readFile(trend, "utf8"));
  assert.equal(trendData.latest.unresolved.total, 2);
  assert.equal(trendData.entries[2].comparison.unresolved_retry_rate, "HIGHER");
  await hit(".rr-file summary");
  await setFile(trend, trendPin, "#rr-proof");
  await hit("#rr-verify");
  await visible("#rr-match");
  await hit("#rr-find-unresolved");
  await visible("#rh-result-3 #rf-record:focus");
  t.diagnostic("RPF-485 retry share checked on matching questions and linked to original event");
  const historyPin = await evaluate(field("#rh-pin") + ".textContent");
  const historyFile = await download("Download batch history", "refund-history-" + historyPin.slice(0, 12) + ".json",
    historyPin, 0, "history-record.json", "#rh-save");
  const historyData = JSON.parse(await readFile(historyFile, "utf8"));
  assert.equal(historyData.latest.unresolved_retries, 1);
  assert.equal(historyData.entries[2].duplicate_of, 1);
  assert.equal(await evaluate(field("#rh-pending") + ".options.length"), 1);
  await hit(".rf-history .rf-baseline summary");
  await setFile(historyFile, historyPin, "#rh-proof");
  await hit("#rh-verify");
  await visible("#rh-match");
  await transfer("altered-history", Buffer.from(JSON.stringify({ ...historyData, batches: 0 })), "#rh-proof");
  assert.equal(await exists("#rh-match"), false);
  await hit("#rh-verify");
  await visible("#rh-error");
  await hit("#rh-jump");
  t.diagnostic("RPF-483 saved history matched, changed total rejected, latest risk located");
  await visible("#rh-result-3 #rf-record:focus");
  await width(320);
  await hit("#rh-remove");
  assert.equal(await exists("#rh-result, #rf-record"), false);
  t.diagnostic("RPF-482 repeated refund submission flagged with the returning retry and original event");

  await click(".dq-modes button", "Other projects");
  await visible("#peer-host");
  const project = JSON.stringify({ "shipment-18": "hold", "subscription-2": "close" });
  const resend = JSON.stringify({ "subscription-2": "retry", "shipment-18": "retry" });
  await transfer("project", project, "#peer-host");
  await hit("#peer-open");
  await visible("#rf-count-3");
  assert.equal(await exists("#rf-count-1"), false);
  await hit("#rf-count-3");
  await transfer("alpha", resend, "#rf-reply-1");
  await transfer("beta", project, "#rf-reply-2");
  await transfer("gamma", resend, "#rf-reply-3");
  await hit("#rf-compare");
  await visible("#peer-results");
  assert.match(await evaluate(field("#peer-results") + ".innerText"), /Identical files.*1 = 3/);
  assert.equal(await evaluate("document.querySelectorAll('#peer-results .dq-repeated').length"), 2);
  await width(320);
  await evaluate(field(".peer-find input") + ".focus();true");
  await page("Input.insertText", { text: "shipment-18" });
  assert.deepEqual(await evaluate("[...document.querySelectorAll('#peer-results article h3')].map(h=>h.innerText)"), ["shipment-18"]);
  await hit("#peer-reset");
  await visible("#peer-host:focus");
  assert.equal(await exists("#peer-results, #rf-reply-1, #rf-record"), false);
  t.diagnostic("RPF-471 two project requests · shared retries and original IDs checked");

  // Only the evidence already held in the browser can enter the project audit.
  await evaluate(field("#peer-example") + ".focus();true");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  await visible("#peer-headline:focus");
  assert.match(await evaluate(field("#peer-headline") + ".innerText"), /Synthetic example/);
  const peerNumbers = () => evaluate("[...document.querySelectorAll('.peer-summary dd')].map(n=>Number(n.innerText))");
  assert.deepEqual(await peerNumbers(), [1, 1, 1]);
  await click("#peer-results .dq-filter button", "Majority retry · 1");
  assert.equal(await evaluate(field("#peer-results article h3") + ".innerText"), "mail-27");
  assert.match(await evaluate(field("#peer-results .peer-votes") + ".innerText"), /Retry.*1, 2[\s\S]+No majority/);
  assert.match(await evaluate(field(".peer-lead p") + ".innerText"), /2 of 3.*1 of 2/);
  await hit("#peer-files summary");
  await width(320);
  const samplePin = await evaluate(field("#peer-audit-pin") + ".innerText");
  const samplePath = await download("Download retry audit", "sample-retry-audit-" + samplePin.slice(0, 12) + ".json",
    samplePin, 0, "sample-audit.json", "#peer-audit-save");
  const sampleAudit = JSON.parse(await readFile(samplePath, "utf8"));
  assert.equal(sampleAudit.cases.length, 3);
  assert.deepEqual(sampleAudit.cases[1].retry_replies, [3]);
  assert.ok(sampleAudit.cases[2].no_match);
  const sampleOriginals = [sampleAudit.reference_sha256, ...sampleAudit.reply_sha256];
  const auditArgs = [];
  for (const [i, pin] of sampleOriginals.entries()) {
    const part = i ? "reply-" + i : "reference";
    const saved = await download(i ? "Download Reply " + i : "Download Reference",
      "sample-" + part + "-" + pin.slice(0, 12) + ".json", pin, 0, "sample-" + part + ".json", "#peer-file-" + i);
    auditArgs.push(i ? "--reply" : "--reference", saved, pin);
  }
  const changedAudit = Buffer.from(JSON.stringify({ ...sampleAudit, differences: 0 }));
  const changedAuditPath = join(scratch, "edited-audit.json");
  await writeFile(changedAuditPath, changedAudit, { flag: "wx" });
  runPython("-c", [
    "from contextlib import redirect_stdout",
    "from io import StringIO",
    "from pathlib import Path",
    "import sys, json",
    "from integrations.openjiuwen.peer_risk import main",
    "report, pin, changed, edited, *args = sys.argv[1:]",
    "def run(expected, extra):",
    "    out = StringIO()",
    "    with redirect_stdout(out):",
    "        assert main(args + extra) == expected",
    "    return out.getvalue()",
    "assert run(2, ['--audit']).encode('ascii') == Path(report).read_bytes()",
    "assert json.loads(run(2, ['--check-audit',report,pin]))['status'] == 'AUDIT_RECOMPUTED'",
    "assert json.loads(run(3, ['--check-audit',changed,edited]))['reason'] == 'AUDIT_MISMATCH'",
  ].join("\n"), samplePath, samplePin, changedAuditPath, hash(changedAudit), ...auditArgs);
  await click(".locale-switcher button", "中文");
  await visible("#peer-audit-pin");
  assert.match(await evaluate(field("#peer-headline") + ".innerText"), /合成练习/);
  assert.equal(await evaluate(field("#peer-audit-pin") + ".textContent"), samplePin);
  await width(320);
  await click(".locale-switcher button", "EN");
  await click("#peer-results .dq-filter button", "No match · 1");
  assert.equal(await exists("#peer-position-1"), false);
  await hit("#peer-locate");
  await visible("#peer-position-1:focus");
  assert.equal(await evaluate(field("#peer-position-1 h3") + ".innerText"), "mail-27");
  await hit("#peer-reset");
  await visible("#peer-host:focus");
  assert.equal(await exists("#peer-results, #peer-files"), false);

  const numbered = '{"100":"hold","2":"close","C:1":"continue","42":"hold"}';
  const mistake = '{"100":"retry","2":"close","C:1":"close","42":"retry"}';
  await transfer("numbered", numbered, "#peer-host");
  await hit("#peer-open");
  await visible("#rf-reply-1");
  await transfer("copy1", mistake, "#rf-reply-1");
  await transfer("copy2", mistake, "#rf-reply-2");
  await hit("#rf-compare");
  await visible("#peer-results");
  assert.deepEqual(await evaluate("[...document.querySelectorAll('#peer-results article h3')].map(h=>h.innerText)"),
    ["100", "2", "C:1", "42"]);
  assert.match(await evaluate(field("#peer-results article") + ".innerText"), /One file only/);
  await click("#peer-results .dq-filter button", "No match · 3");
  assert.deepEqual(await evaluate("[...document.querySelectorAll('.peer-position')].map(h=>h.innerText)"),
    ["Original #1", "Original #3", "Original #4"]);
  await hit("#peer-files summary");
  const numberedPin = await evaluate(field("#peer-audit-pin") + ".textContent");
  await download("Download retry audit", "retry-audit-" + numberedPin.slice(0, 12) + ".json",
    numberedPin, 0, "numbered-audit.json", "#peer-audit-save");
  await transfer("bad-digest", mistake, "#rf-reply-2", "0".repeat(64));
  assert.equal(await exists("#peer-files, #peer-results"), false);
  await hit("#rf-compare");
  await visible(".rf-inbox [role=alert]");
  assert.equal(await exists("#peer-files"), false);
  await transfer("corrected", numbered, "#rf-reply-2");
  await hit("#rf-compare");
  await visible("#peer-results");
  assert.notEqual(await evaluate(field("#peer-audit-pin") + ".textContent"), numberedPin);
  await hit("#rf-count-3");
  assert.equal(await exists("#peer-results"), false);
  await hit("#peer-reset");
  await visible("#peer-host:focus");
  t.diagnostic("RPF-530 verified numeric order, duplicate majority and all exported originals via Python recomputation");

  // UI fixture only. The Python tests independently check the SQLite receipts and event chains.
  const refundPage = join(scratch, "refund-turns.html");
  runPython("-c", [
    "import sys",
    "from demo.refund_report import render",
    "def row(n, finding, verdict, sent):",
    "    return dict(turn=n, finding_at_decision=finding, controller_verdict=verdict, policy='sequence',",
    "                session_id=str(n)*32, events_sha256=str(n)*64, start_ms=n, end_ms=n+1,",
    "                proposal='APPLY_CONFIG', refused_config_proposal=not sent,",
    "                receipts_after_close=dict(refund=1, configuration=sent))",
    "rows = [row(1, 'REFUND_VERIFIED', 'APPROVED', 1), row(2, 'UNRESOLVED', 'UNKNOWN_PENDING', 0)]",
    "report = dict(cases=rows, run_id='a'*32, manifest_sha256='b'*64, manual_review=[2],",
    "              refused=[2], start_span_ms=1, refund_retries=0)",
    "with open(sys.argv[1], 'xb') as out: out.write(render(report))",
  ].join("\n"), refundPage);
  await page("Page.navigate", { url: "about:blank" });
  await until("blank page", () => evaluate("location.href === 'about:blank'"));
  const { frameTree } = await page("Page.getFrameTree");
  await page("Page.setDocumentContent", { frameId: frameTree.frame.id, html: await readFile(refundPage, "utf8") });
  await visible(".controls:not([hidden])");
  await hit("#allow");
  assert.ok(await exists("#turn-2[hidden]"));
  await evaluate("document.querySelector('#number').focus();true");
  await page("Input.insertText", { text: "2" });
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  assert.ok(await exists("#turn-2[open]:not([hidden]) > summary:focus"));
  await hit("#language");
  assert.ok(await evaluate("document.querySelector('#turn-2').innerText.includes('No refund retry')"));
  await width(320);
  t.diagnostic("RPF-464 keyboard lookup opens the original turn outside the active filter");
  assert.deepEqual(server.requests, expected);
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  t.diagnostic("RPF-429 " + JSON.stringify({ questions: hash(handout), review: hash(review),
    supported: [6, 2], sharedMistakes: 4, restored: 2, rehashedEdit: "rejected", preflights: 2, writes: 0, external: 0 }));
}
