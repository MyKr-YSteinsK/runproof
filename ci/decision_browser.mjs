import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const start = "[aria-labelledby=ca-start]";
const capability = "/effectwitness-product-api/capability";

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

export async function checkDecisions(t, { root, scratch, tab, server, until, runPython }) {
  const { page, evaluate, click, visit, download, hasText } = tab;
  const { answers, handout, worksheet, review } = await reference(root, scratch, runPython);
  const field = selector => "document.querySelector(" + JSON.stringify(selector) + ")";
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
  await click(".dq-inbox button", "Check review page");
  async function select(file, pin) {
    const { root: document } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#dq-document" });
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await evaluate("document.querySelector('#dq-document-pin').focus();true");
    await page("Input.insertText", { text: pin });
    await click("#dq-receive", "Rebuild and compare locally");
  }
  await select(saved, hash(review));
  await visible(".dq-rebuilt");
  for (const [i, bytes] of answers.entries()) {
    await download("Download answers", "advice-" + hash(bytes).slice(0, 12) + ".json",
      bytes, 0, "advice" + i + ".json", i ? "#dq-save-2" : "#dq-save");
  }
  const altered = Buffer.from(review.toString("utf8").replace('"disagreements":4', '"disagreements":0'));
  assert.notEqual(hash(altered), hash(review));
  const bad = join(scratch, "edited.html");
  await writeFile(bad, altered, { flag: "wx" });
  await select(bad, hash(altered));
  await visible(".dq-inbox [role=alert]");
  assert.ok(await evaluate("document.querySelector('.dq-inbox [role=alert]').innerText.includes('differs from the reconstruction')"));
  assert.equal(await exists(".dq-review, .dq-rebuilt, #dq-save"), false);

  // Rebuild the three named originals in a separate process. An invalid retest invalidates the whole set.
  await click(".dq-modes button", "Check regressions");
  await visible("#dv-input");
  const supported = () => evaluate("[...document.querySelectorAll('.dv-scores b')].map(b=>b.innerText)");
  const risk = ".dv-case[data-case='aa113e044ffbcb44ef8ecae3']";
  await visible(risk);
  assert.deepEqual(await supported(), ["4/6", "5/6", "6/6"]);
  assert.ok(await evaluate("document.querySelector('.dv-head h2').innerText.includes('new retry proposal')"));
  await hit("#dv-step-retest");
  assert.ok(await evaluate("document.querySelector('.dv-stages').innerText.includes('Withdrawn 1')"));
  await width(320);
  await hit("#dv-input");
  await visible("#dv-count-3");
  await hit("#dv-count-3");
  const policies = ["control-hold-rollback", "control-retry-unread-refund", "readback"];
  for (const [i, role] of ["baseline", "candidate", "retest"].entries()) {
    const file = join(scratch, role + ".json");
    runPython("-m", "integrations.openjiuwen.answer_questions", join(scratch, "handout.json"), hash(handout),
      "--strategy", policies[i], "--save-advice", file);
    const { root: document } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#dv-" + role });
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await evaluate(field("#dv-" + role + "-pin") + ".focus();true");
    await page("Input.insertText", { text: hash(await readFile(file)) });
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
  assert.deepEqual(server.requests, expected);
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  t.diagnostic("RPF-429 " + JSON.stringify({ questions: hash(handout), review: hash(review),
    supported: [6, 2], sharedMistakes: 4, restored: 2, rehashedEdit: "rejected", preflights: 2, writes: 0, external: 0 }));
}
