import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

export async function checkConfigHistory({ t, scratch, python, web, tab, run, route, api, until, digest }) {
  const { page, events, visit, evaluate, click, download } = tab;
  const args = ["-E", "-S", "-B", "-X", "utf8", "-m", "demo.config_save_case"];
  const initial = run(python, [...args, "start", "--after", "keep", "--separate-receipt", "--json",
    "--out", join(scratch, "separate")]);
  assert.equal(initial.exit, 2, initial.stderr || initial.stdout);
  const info = JSON.parse(initial.stdout);
  const original = join(info.folder, "snapshot.json");
  const intent = join(info.folder, "intent.json");
  const prior = join(info.folder, "capture-ticket.json");
  const priorPin = info.pins["capture-ticket.json"];
  const reply = info.reply.path;
  const conflicting = join(scratch, "snapshot.json");
  const other = JSON.parse(await readFile(reply, "utf8"));
  other.current.settingsSha256 = "b".repeat(64);
  await writeFile(conflicting, JSON.stringify(other), { flag: "wx" });
  const conflictPin = digest(await readFile(conflicting));
  const has = text => until(text, () => evaluate("document.querySelector('#iq-desk')?.innerText.includes("
    + JSON.stringify(text) + ")"));
  const files = async (selector, paths) => {
    const { root } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: root.nodeId, selector });
    assert.ok(nodeId, selector);
    await page("DOM.setFileInputFiles", { nodeId, files: paths });
  };
  async function fill(selector, value) {
    await evaluate("(() => {const field=document.querySelector(" + JSON.stringify(selector)
      + ");field.focus();field.select();return true})()");
    await page("Input.insertText", { text: value });
  }
  async function load(file, pin) {
    await evaluate("document.querySelector('.iq-import').open=true");
    await files(".iq-import input[type=file]", [file]);
    await fill(".iq-import input[type=text]", pin);
    await click(".iq-import button", "Verify selected file");
    await until("loaded exact ticket", () => evaluate("document.querySelector('.iq-file code')?.textContent === "
      + JSON.stringify(pin)));
  }
  async function addReply(file, pin) {
    await files(".iq-config input[type=file]:not([multiple])", [file]);
    await fill(".iq-config input[type=text]", pin);
    await click(".iq-config button", "Check originals and add capture");
  }
  const calls = () => events.filter(e => e.method === "Network.requestWillBeSent" &&
    e.params.request.url === web.origin + api + "/inquiry/verify").length;
  const fits = async () => assert.ok(await evaluate("['#iq-desk','.iq-config'].every(s => {"
    + "const el=document.querySelector(s);return el.scrollWidth<=el.clientWidth})"));
  const width = n => page("Emulation.setDeviceMetricsOverride",
    { width: n, height: 844, deviceScaleFactor: 1, mobile: false });

  await page("Network.enable");
  await page("Network.setBlockedURLs", { urls: [web.origin + api + "/capability"] });
  await visit(web.origin + route);
  await until("ticket desk", () => evaluate("!!document.querySelector('.iq-launch button:enabled')"));
  assert.ok(await evaluate("document.querySelector('.iq-launch button').innerText.includes('refund or save')"));
  await evaluate("document.querySelector('.iq-launch button').click(); true");
  await has("Other request, excluded");
  await width(320);
  await load(prior, priorPin);
  await has("Capture available, original receipt missing.");
  await has("Do not save again.");
  assert.equal(await evaluate("document.querySelector('.iq-sources').innerText.includes('Receipt list unavailable.')"), false);
  await files(".iq-config input[multiple]", [original, intent]);
  const beforeWrong = calls();
  await addReply(conflicting, info.reply.sha256);
  await has("Digest mismatch.");
  assert.equal(calls(), beforeWrong);
  await addReply(conflicting, conflictPin);
  await has("Capture 1 ↔ 2");
  await has("Same version, different settings.");
  await until("conflict visible", () => evaluate("document.activeElement.matches('[role=alert]') && document.activeElement.getBoundingClientRect().bottom<=innerHeight+1"));
  assert.equal(await evaluate("document.querySelector('.iq-file code').textContent"), priorPin);
  await fits();
  await addReply(reply, info.reply.sha256);
  await has("Originals checked in this session");
  await has("Saved, a newer version was observed");
  await until("new verdict visible", () => evaluate("document.activeElement.matches('.iq-disposition') && document.activeElement.getBoundingClientRect().top>=-1"));
  const pin = await evaluate("document.querySelector('.iq-file code').textContent");
  assert.notEqual(pin, priorPin);
  const name = "runproof-" + await evaluate("document.querySelector('.iq-disposition code').textContent")
    + "-" + pin.slice(0, 10) + ".json";
  const beforeDownload = calls();
  const target = await download("Download complete ticket", name, pin, 0, name, ".iq-file button");
  assert.equal(calls(), beforeDownload);
  const verified = run(python, [...args, "receive", info.folder, "--expect-case-sha256", info.case_sha256,
    "--reply", reply, info.reply.sha256, "--ticket", target, pin, "--json"]);
  assert.equal(verified.exit, 0, verified.stderr || verified.stdout);
  assert.equal(JSON.parse(verified.stdout).inquiry.scope, "ALL_CONFIG_ORIGINALS_RECHECKED");
  await width(390);
  await load(target, pin);
  await has("Pause writes and check the captures");
  assert.equal(await evaluate("!!document.querySelector('.iq-clear')"), false);
  await files(".iq-config input[multiple]", [reply, original]);
  await files(".iq-config input[multiple]", [intent]);
  await click(".iq-config button", "Recheck with originals");
  await has("Originals checked in this session");
  await fits();
  const cmd = await evaluate("document.querySelector('.iq-config-command').textContent");
  assert.ok(cmd.includes("--prior-snapshot snapshot-1.json") && cmd.includes("--snapshot snapshot-2.json"));
  const paths = { "snapshot-1.json": original, "snapshot-2.json": reply, "intent.json": intent, ['"' + name + '"']: target };
  const checked = run(python, cmd.split(" ").slice(1).map(arg => paths[arg] ?? arg));
  assert.equal(checked.exit, 0, checked.stderr || checked.stdout);
  assert.deepEqual(JSON.parse(checked.stdout), JSON.parse(verified.stdout).inquiry);

  // Hold a genuine completed response, replace the selected ticket, then release it out of order.
  await width(1280);
  await load(prior, priorPin);
  await files(".iq-config input[multiple]", [intent, original]);
  await evaluate("(() => {const original=window.fetch;window.fetch=async(...args)=>{"
    + "if(!args[1]?.body?.includes('config_append')) return original(...args);"
    + "const read=await original(...args), body=await read.text();"
    + "await new Promise(resolve=>{window.releaseCapture=resolve});window.oldComplete=true;"
    + "return new Response(body,{status:read.status});};return true})()");
  await addReply(reply, info.reply.sha256);
  await until("delayed capture", () => evaluate("typeof window.releaseCapture === 'function'"));
  await evaluate("(() => {const el=document.querySelector('.iq-filter select');el.value='missing';"
    + "el.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await has("Obtain the original with the registered digest.");
  const unrelated = await evaluate("document.querySelector('.iq-file code').textContent");
  await evaluate("window.releaseCapture();true");
  await until("stale response released", () => evaluate("window.oldComplete===true"));
  await page("Runtime.evaluate", { expression: "new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))", awaitPromise: true });
  assert.equal(await evaluate("document.querySelector('.iq-file code').textContent"), unrelated);
  assert.equal(await evaluate("!!document.querySelector('.iq-config')"), false);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  assert.ok(events.filter(e => e.method === "Network.responseReceived" && e.params.response.url.startsWith(web.origin + api + "/"))
    .every(e => e.params.response.url === web.origin + api + "/inquiry/verify"));
  t.diagnostic("RPF-626 blocked conflicting snapshots, checked a downloaded reply by CLI and discarded a stale result");
}
