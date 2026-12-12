import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

export async function checkAgentReplies(t, { root, tab, server, until, runCommand }) {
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
  assert.deepEqual(server.requests, []);
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  t.diagnostic("RPF-405 " + JSON.stringify({ kit: hash(kitBytes), comparison: hash(encoded),
    pending: claim.facts.pending, matched: result.comparison.matched, collectiveErrors: 5, external: 0, provider: 0 }));
}
