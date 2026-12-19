import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

export async function checkAgentReplies(t, { root, scratch, tab, server, until, runCommand }) {
  const { page, evaluate, click, visit, download, copy } = tab;
  const fixture = name => readFile(join(root, "web/src/features/effectwitness", name + ".json"));
  const kitBytes = await fixture("seriesPractice");
  const encoded = await fixture("seriesBanner");
  const claim = JSON.parse(encoded);
  const shown = selector => evaluate("Boolean(document.querySelector(" + JSON.stringify(selector) + ")?.offsetWidth)");
  const submit = async () => {
    await until("new trial", () => shown(".ar-run"));
    await evaluate("document.querySelector('.ar-run').click();true");
    await until("reviewed", () => shown(".ar-follow"));
    return evaluate("[...document.querySelectorAll('.ar-claims tbody tr')].map(r=>r.dataset.defect || '')");
  };
  await visit(server.origin + "/effectwitness/workbench");
  await click(".wb-steps a", "Compare five replies");
  await until("first synthetic request", () => shown(".ar-run"));
  const width = width => page("Emulation.setDeviceMetricsOverride",
    { width, height: 840, deviceScaleFactor: 1, mobile: false });
  await width(320);
  assert.ok(await evaluate("document.querySelector('.ar-top').getBoundingClientRect().top < 490"));
  assert.equal(await evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth"), 0);
  assert.equal(await shown(".primary-nav"), false);
  await evaluate("document.querySelector('.review-menu').focus();true");
  const key = async (key, code) => {
    for (const type of ["keyDown", "keyUp"]) await page("Input.dispatchKeyEvent",
      { type, key, code: key, text: type === "keyDown" && key === "Enter" ? "\r" : undefined, windowsVirtualKeyCode: code });
  };
  await key("Enter", 13);
  await until("navigation opens", () => shown(".primary-nav"));
  await key("Tab", 9);
  assert.ok(await evaluate("document.activeElement.matches('.primary-nav a')"));
  await key("Escape", 27);
  await until("navigation closes", () => evaluate("document.activeElement.matches('.review-menu[aria-expanded=false]')"));
  await width(1280);
  assert.ok(await shown(".primary-nav"));

  await click(".ar-top button", "Missing batch");
  for (const name of ["BANNER-72", "CHECKOUT-71"]) {
    await evaluate("(()=>{const s=document.querySelector('.ar-top select');s.value='inspect_config_save:" + name
      + "';s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
    await until("partial replies", () => evaluate("document.querySelector('.ar-kicker')?.innerText.includes('" + name
      + "') && !!document.querySelector('.ar-run')"));
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.ar-claims strong')].map(n=>n.innerText)"), Array(5).fill("2"));
    assert.doesNotMatch(await evaluate("document.querySelector('.ar-main').innerText"), /Batch 1|INVOICE-73|Altered copy/);
    assert.deepEqual(await submit(), Array(5).fill("ORIGINALS"));
    assert.equal(await shown(".ar-files"), false);
    await until("focus on the missing evidence", () => evaluate("document.activeElement.matches('.ar-partial h2')"));
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.ar-partial dd')].map(n=>n.innerText)"),
      [name === "BANNER-72" ? "Save confirmed" : "Confirmed after review", "Group holds · 2",
        name === "BANNER-72" ? "Confirmed after review" : "Conflicting evidence", "Group holds · 4"]);
    assert.match(await evaluate("document.querySelector('.ar-partial').innerText"), /No retry authorized/);
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.ar-follow div button')].map(n=>n.firstChild.textContent)"),
      ["CHECKOUT-71", "INVOICE-73"]);
  }
  await key("Tab", 9);
  await key("Tab", 9);
  await key("Enter", 13);
  await until("hold shown", () => evaluate("document.activeElement.id==='sr-current' && document.activeElement.innerText==='CHECKOUT-71'"));
  assert.equal(await evaluate("document.querySelectorAll('.sr-case .is-conflict').length"), 2);
  await click(".locale-switcher button", "中文");
  assert.match(await evaluate("document.querySelector('.ar-partial h2').innerText"), /缺第 1 批，漏了 2 笔/);
  await width(320);
  assert.equal(await evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth"), 0);
  await evaluate("document.querySelectorAll('.ar-follow div button')[1].click();true");
  await until("reused proof", () => evaluate("document.activeElement.id==='sr-current' && document.activeElement.innerText==='INVOICE-73'"
    + " && document.querySelector('.sr-case').innerText.includes('复用了同一份证据')"));
  await width(1280);
  await click(".locale-switcher button", "EN");
  await evaluate("(()=>{const s=document.querySelector('.ar-top select');s.value='inspect_config_save:BANNER-72';"
    + "s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await until("reset", () => shown(".ar-run"));
  assert.equal(await shown(".ar-partial"), false);
  await click(".ar-top button", "One omission");
  assert.deepEqual(await submit(), ["GROUP", "", "", "", ""]);
  await click(".ar-top button", "All omit holds");
  assert.deepEqual(await submit(), Array(5).fill("GROUP"));
  assert.equal(await shown(".ar-files"), false);
  await click(".ar-top button", "False approval");
  assert.deepEqual(await submit(), ["AUTHORITY", "", "", "", ""]);
  assert.equal(await shown(".ar-files"), false);
  await click(".ar-top button", "As saved");
  assert.deepEqual(await submit(), Array(5).fill(""));
  await click(".ar-files summary", "Download the comparison, kit and individual replies");
  const save = (name, label, bytes) => download("Save " + label, "runproof-" + name + "-" + hash(bytes).slice(0, 12)
    + ".json", bytes, 0, "Agent " + name + ".json", ".ar-files button");
  const kit = await save("kit", "Complete kit", kitBytes);
  const pair = await save("comparison", "Comparison", encoded);
  const command = await copy("Copy independent check", ".ar-recheck button");
  const checked = runCommand(command, kit, pair);
  assert.equal(checked.exit, 2, checked.stderr);
  const result = JSON.parse(checked.stdout);
  assert.equal(result.pending, 4);
  assert.equal(result.cases[0].requires_manual_review, false);
  assert.equal(result.comparison.matched, 5);
  assert.equal(result.comparison.execution_identity, "NOT_ESTABLISHED");
  assert.equal(result.comparison_file.sha256, hash(encoded));
  assert.equal(result.write_authorized, false);
  const swapped = runCommand(command, kit, kit);
  assert.equal(swapped.exit, 3);
  assert.equal(JSON.parse(swapped.stdout).status, "REJECTED");

  const choose = async (selector, file) => {
    const { root: tree } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: tree.nodeId, selector });
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
  };
  const fill = async (selector, text) => {
    await evaluate("document.querySelector(" + JSON.stringify(selector) + ").select();true");
    await page("Input.insertText", { text });
  };
  await click(".sr-header button", "Open local file");
  await choose("#sr-file", kit);
  await fill("#sr-pin", hash(kitBytes));
  await click(".sr-import button", "Check and open");
  const check = async () => click(".ar-controls button", "Check against this request");
  const select = async () => {
    await until("originals opened", () => shown(".ar-slot"));
    await choose(".ar-slot input[type=file]", pair);
    await fill(".ar-slot input[type=text]", hash(encoded));
  };
  await select();
  await check();
  await until("different request rejected", () => shown(".ar-local [role=alert]"));
  assert.equal(await shown(".ar-result"), false);
  await evaluate("document.querySelector('[data-key=\"inspect_config_save:BANNER-72\"]').click();true");
  await select();
  await check();
  await until("reopened comparison", () => shown(".ar-result[data-status=matched]"));
  assert.equal(await evaluate("document.querySelectorAll('.ar-result li').length"), 5);
  await evaluate("window.readOriginal=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){"
    + "return new Promise(r=>window.finish=()=>r(window.readOriginal.call(this)))};true");
  await check();
  await until("result read pending", () => evaluate("typeof window.finish==='function'"));
  await fill(".ar-slot input[type=text]", "e".repeat(64));
  await evaluate("File.prototype.arrayBuffer=window.readOriginal;window.finish();true");
  await delay(250);
  assert.equal(await shown(".ar-result"), false);
  // Only use synthetic replies with independent digests for these local checks.
  const limited = await fixture("seriesPartialBanner");
  assert.equal(hash(limited), "a939cad768776307dd376016c8b542ebdc8620390f7dbbba30427b21c34f317c");
  await choose(".ar-slot input[type=file]", join(root, "web/src/features/effectwitness/seriesPartialBanner.json"));
  await fill(".ar-slot input[type=text]", hash(limited));
  await check();
  await until("wrong scope", () => shown(".ar-gap"));
  assert.equal(await shown(".ar-files, .ar-result"), false);
  const sample = JSON.parse(limited);
  const direct = Buffer.from(JSON.stringify(sample.facts) + "\n");
  assert.equal(hash(direct), sample.reports[0].sha256);
  const partial = join(scratch, "direct reply.json");
  await writeFile(partial, direct, { flag: "wx" });
  await click(".ar-kind button", "Separate replies");
  assert.equal(await shown(".ar-gap"), false);
  await choose(".ar-slot input[type=file]", partial);
  await fill(".ar-slot input[type=text]", hash(direct));
  await check();
  await until("one omitted batch", () => shown(".ar-result[data-status=refused] .ar-gap"));
  assert.equal(await shown(".ar-files"), false);
  await click(".ar-gap summary", "Recompute from originals");
  const rejected = runCommand(await copy("Copy omission check", ".ar-gap button"), kit, partial);
  assert.equal(rejected.exit, 3, rejected.stderr);
  const reason = JSON.parse(rejected.stdout);
  assert.equal(reason.write_authorized, false);
  assert.equal(reason.original_pending, 4);
  assert.deepEqual(reason.possible_omission, { batch: 1, replies: 1, missed_holds: 2, added_holds: 0, pending: 2,
    original: "CONFIRMED_AFTER_REVIEW", simulated: "CONFIRMED_COMMITTED" });
  // A full answer and an exact partial answer from a different source are not a valid comparison.
  const engine = claim.reports.find(item => item.metadata.engine?.name === "openjiuwen");
  const entries = { ...claim.facts, ...engine.metadata };
  const bytes = Buffer.from(JSON.stringify(Object.fromEntries(Object.keys(entries).sort().map(k => [k, entries[k]]))) + "\n");
  assert.equal(hash(bytes), engine.sha256);
  const full = join(scratch, "full openjiuwen.json");
  await writeFile(full, bytes, { flag: "wx" });
  await click(".ar-controls button", "+ Add a reply");
  assert.equal(await shown(".ar-gap, .ar-result"), false);
  await choose(".ar-slot:nth-child(2) input[type=file]", full);
  await fill(".ar-slot:nth-child(2) input[type=text]", hash(bytes));
  await check();
  await until("mixed evidence", () => shown(".ar-result[data-status=refused] .ar-scopes"));
  assert.equal(await shown(".ar-files, .ar-gap"), false);
  assert.ok(await evaluate("document.querySelector('.ar-complete').innerText.includes('#2')"));
  assert.ok(await evaluate("document.querySelector('.ar-scope').innerText.includes('#1 · Without batch 1')"));
  await click(".ar-scopes summary", "Recompute from originals");
  const replay = runCommand(await copy("Copy omission check", ".ar-scopes button"), kit, partial, full);
  assert.equal(replay.exit, 3, replay.stderr);
  const mixed = JSON.parse(replay.stdout);
  assert.equal(mixed.write_authorized, false);
  assert.equal(mixed.original_pending, 4);
  assert.equal(mixed.possible_omission, undefined);
  assert.deepEqual(mixed.mixed_scopes, { complete: [2], omissions: [{ ...reason.possible_omission, positions: [1] }] });
  await click(".ar-scope button", "Inspect batch 1 ↑");
  assert.equal(await evaluate("document.activeElement.id"), "sr-batch-1");
  t.diagnostic("RPF-565 reproduced a mixed handoff with one complete reply and one missing batch without granting a retry");
  await fill(".ar-slot input[type=text]", "0".repeat(64));
  assert.equal(await shown(".ar-gap, .ar-result"), false);
  assert.deepEqual(server.requests, []);
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  t.diagnostic("RPF-563 traced two missed holds across ten saved replies and rejected a separately supplied reply");
  t.diagnostic("RPF-405 " + JSON.stringify({ kit: hash(kitBytes), comparison: hash(encoded),
    pending: claim.facts.pending, matched: result.comparison.matched, collectiveErrors: 5, external: 0, provider: 0 }));
}
