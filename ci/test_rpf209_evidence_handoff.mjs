import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readFile, realpath, rename, stat, writeFile } from "node:fs/promises";
import { isAbsolute, join, relative, resolve } from "node:path";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { preview } from "vite";

const root = process.cwd();
const route = "/effectwitness/agent";
const api = "/effectwitness-product-api";
const module = "runtime.runproof_runtime.effectwitness.competition_agent_verify_file";
const digest = bytes => createHash("sha256").update(bytes).digest("hex");

function executable(name) {
  const value = process.env[name];
  assert.ok(value && isAbsolute(value), "Set " + name + " to the absolute executable path");
  return value;
}

function run(exe, args, timeout = 15000) {
  const child = spawnSync(exe, args, { cwd: root, encoding: "utf8", windowsHide: true, timeout });
  assert.ifError(child.error);
  assert.notEqual(child.status, null, child.stderr);
  return { exit: child.status, stdout: child.stdout.trim(), stderr: child.stderr.trim() };
}

async function until(description, probe, timeout = 12000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const result = await probe();
    if (result) return result;
    await delay(45);
  }
  throw new Error("Timed out waiting for " + description);
}

async function openBrowser(t, exe, scratch, origin) {
  const profile = join(scratch, "browser profile");
  let processError;
  let stderr = "";
  const child = spawn(exe, [
    "--headless=new", "--disable-background-networking", "--disable-component-update", "--disable-extensions",
    "--disable-sync", "--no-first-run", "--no-default-browser-check", "--proxy-server=http://127.0.0.1:1",
    "--remote-debugging-pipe", "--user-data-dir=" + profile,
    ...(process.platform === "linux" ? ["--no-sandbox"] : []),
    "about:blank",
  ], { cwd: root, windowsHide: true, stdio: ["ignore", "ignore", "pipe", "pipe", "pipe"] });
  // Chromium reads zero-terminated DevTools messages on fd 3 and replies on fd 4.
  const [, , , commands, replies] = child.stdio;
  child.stderr.on("data", chunk => { stderr = (stderr + chunk).slice(-3000); });
  const done = new Promise(resolve => child.once("close", resolve));
  const pending = new Map();
  const events = [];
  let next = 0;
  let closed = false;

  function pipeError(message) {
    const error = new Error(message + "\nBrowser stderr:\n" + stderr);
    if (!closed) processError ??= error;
    for (const reply of pending.values()) reply({ error });
    pending.clear();
  }
  child.on("error", error => pipeError(error.message));
  commands.on("error", error => pipeError(error.message));
  replies.on("error", error => pipeError(error.message));
  replies.on("end", () => pipeError("Browser closed the DevTools pipe"));

  function send(method, params = {}, sessionId) {
    if (processError) return Promise.reject(processError);
    const id = ++next;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error("DevTools did not answer " + method + "\nBrowser stderr:\n" + stderr));
      }, method === "Browser.getVersion" ? 24000 : 12000);
      pending.set(id, record => {
        clearTimeout(timer);
        if (record.error) reject(new Error(method + ": " + record.error.message));
        else resolve(record.result);
      });
      commands.write(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }) + "\0");
    });
  }

  async function close() {
    if (closed) return;
    closed = true;
    if (!commands.destroyed && child.exitCode === null && child.signalCode === null) {
      // Browser.close may disconnect before acknowledging the command.
      await Promise.race([send("Browser.close").catch(() => {}), done, delay(1200, undefined, { ref: false })]);
    }
    commands.destroy();
    replies.destroy();
    if (await Promise.race([done.then(() => true), delay(2500, false, { ref: false })])) return;
    if (child.exitCode === null && child.signalCode === null && child.pid) {
      if (process.platform === "win32") spawnSync("C:/Windows/System32/taskkill.exe",
        ["/PID", String(child.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore", timeout: 4000 });
      else child.kill("SIGKILL");
    }
    assert.ok(await Promise.race([done.then(() => true), delay(4000, false, { ref: false })]), "browser did not stop");
  }
  t.after(close);
  function dispatch(message) {
    if (message.id !== undefined) {
      const reply = pending.get(message.id);
      pending.delete(message.id);
      reply?.(message);
    } else if (message.method === "Fetch.requestPaused") {
      const { requestId, request } = message.params;
      const allowed = request.url.startsWith(origin + "/");
      if (!allowed) events.push({ method: "ExternalRequest", params: { url: request.url } });
      send(allowed ? "Fetch.continueRequest" : "Fetch.failRequest",
        allowed ? { requestId } : { requestId, errorReason: "BlockedByClient" }, message.sessionId)
        .catch(error => { if (!closed) processError = error; });
    } else if (message.method?.startsWith("Browser.download")) events.push(message);
  }
  let partial = "";
  replies.setEncoding("utf8").on("data", chunk => {
    const frames = (partial + chunk).split("\0");
    partial = frames.pop();
    for (const frame of frames) dispatch(JSON.parse(frame));
  });
  const { product } = await send("Browser.getVersion");
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  await send("Target.activateTarget", { targetId });
  const page = (method, params) => {
    if (processError) throw processError;
    return send(method, params, sessionId);
  };
  await page("Page.enable");
  await page("Fetch.enable", { patterns: [{ urlPattern: "http://*" }, { urlPattern: "https://*" }] });
  await page("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await page("Page.addScriptToEvaluateOnNewDocument", {
    source: "localStorage.setItem('runproof.locale','en-US'); window.handoffCopies = [];"
      + "Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>handoffCopies.push(text)}});",
  });
  return { send, page, close, events, product };
}

async function serveFixture(t, build, capability, initial) {
  const session = initial.data.session;
  let investigation = initial;
  const requests = [];
  const server = await preview({
    root, configFile: false, envDir: false, logLevel: "error", build: { outDir: build },
    preview: { host: "127.0.0.1", port: 0, strictPort: true },
    plugins: [{
      name: "runproof-handoff-readonly-fixture",
      configurePreviewServer(server) {
        server.middlewares.use((request, response, next) => {
          if (!request.url.startsWith(api + "/")) return next();
          requests.push({ method: request.method, path: request.url });
          const replies = {
            [api + "/capability"]: Buffer.from(JSON.stringify(capability)),
            [api + "/session/" + session.session_id]: Buffer.from(JSON.stringify(session)),
            [api + "/investigation/" + session.session_id]: investigation.bytes,
          };
          const body = request.method === "GET" && replies[request.url];
          if (!body) {
            response.writeHead(404, { "Content-Type": "application/json" });
            response.end('{"error":"UNEXPECTED_FIXTURE_REQUEST"}');
            return;
          }
          response.writeHead(200, {
            "Content-Type": "application/json", "Content-Length": body.length,
            "Cache-Control": "no-store", "X-Witness-SHA256": digest(body),
          });
          response.end(body);
        });
      },
    }],
  });
  let stopped = false;
  async function close() {
    if (stopped) return;
    stopped = true;
    await new Promise((resolve, reject) => {
      server.httpServer.close(error => error ? reject(error) : resolve());
      server.httpServer.closeAllConnections();
    });
  }
  t.after(close);
  const { address, port } = server.httpServer.address();
  assert.equal(address, "127.0.0.1");
  return { origin: "http://127.0.0.1:" + port, requests, close, setReport: report => { investigation = report; } };
}

test("browser downloads and copied commands preserve same-session evidence identity offline", { timeout: 75000 }, async t => {
  const browserExe = executable("RPF209_BROWSER");
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const local = await realpath(join(root, ".local"));
  const build = await realpath(resolve(root, process.env.RPF209_WEB_BUILD ?? ".local/rpf-100-product/ci-build"));
  const buildRelative = relative(local, build);
  assert.ok(buildRelative && !buildRelative.startsWith("..") && !isAbsolute(buildRelative), "the test serves a build under .local");
  const scratchParent = join(local, "rpf-209");
  await mkdir(scratchParent, { recursive: true });
  const scratch = await mkdtemp(join(scratchParent, "handoff-"));
  const downloads = join(scratch, "saved evidence files");
  await mkdir(downloads);

  const fixture = fileURLToPath(new URL("rpf209_evidence_fixture.py", import.meta.url));
  const prepared = run(python, ["-I", "-S", "-B", fixture, scratch]);
  assert.equal(prepared.exit, 0, prepared.stderr);
  const capability = JSON.parse(prepared.stdout);
  const originalBytes = await readFile(join(scratch, "original.json"));
  const currentBytes = await readFile(join(scratch, "current.json"));
  const original = { bytes: originalBytes, data: JSON.parse(originalBytes), hash: digest(originalBytes) };
  const current = { bytes: currentBytes, data: JSON.parse(currentBytes), hash: digest(currentBytes) };
  const id = original.data.session.session_id;
  assert.equal(current.data.session.session_id, id);
  assert.notEqual(current.hash, original.hash);
  assert.equal(capability.provider_reservations, 0);

  const fixtureServer = await serveFixture(t, build, capability, original);
  const browser = await openBrowser(t, browserExe, scratch, fixtureServer.origin);
  const { send, page, events } = browser;
  await send("Browser.setDownloadBehavior", { behavior: "allowAndName", downloadPath: downloads, eventsEnabled: true });
  async function evaluate(expression) {
    const result = await page("Runtime.evaluate", { expression, returnByValue: true });
    assert.ok(!result.exceptionDetails, result.exceptionDetails?.exception?.description);
    return result.result.value;
  }
  async function click(selector, label) {
    const hit = await until(label, () => evaluate("(() => {const el=[...document.querySelectorAll(" + JSON.stringify(selector)
      + ")].find(node=>node.innerText.trim()===" + JSON.stringify(label)
      + ");if(!el||el.disabled)return null;el.scrollIntoView({block:'center'});const box=el.getBoundingClientRect();"
      + "return box.width&&box.height?{x:box.x+box.width/2,y:box.y+box.height/2}:null})()"));
    await page("Input.dispatchMouseEvent", { type: "mousePressed", button: "left", clickCount: 1, ...hit });
    await page("Input.dispatchMouseEvent", { type: "mouseReleased", button: "left", clickCount: 1, ...hit });
  }
  async function visit(url) {
    const result = await page("Page.navigate", { url });
    assert.equal(result.errorText, undefined);
  }
  async function copy(label) {
    const calls = fixtureServer.requests.length;
    const offset = await evaluate("handoffCopies.length");
    await click(".competition-agent button", label);
    const text = await until(label + " writes to the clipboard", () => evaluate("handoffCopies[" + offset + "]"));
    assert.equal(fixtureServer.requests.length, calls);
    return text;
  }
  async function download(report) {
    const calls = fixtureServer.requests.length;
    const start = events.length;
    await click("section[aria-labelledby='ca-evidence'] button", "Download investigation");
    const began = await until("browser download", () => events.slice(start).find(event => event.method === "Browser.downloadWillBegin"));
    const { guid, suggestedFilename } = began.params;
    await until("download completion", () => events.slice(start).some(event => event.method === "Browser.downloadProgress"
      && event.params.guid === guid && event.params.state === "completed"));
    assert.equal(suggestedFilename, "investigation-" + report.hash.slice(0, 16) + "-" + id + ".json");
    const file = join(downloads, suggestedFilename);
    await rename(join(downloads, guid), file);
    assert.deepEqual(await readFile(file), report.bytes);
    assert.equal(fixtureServer.requests.length, calls);
    return file;
  }
  const hasText = text => evaluate("document.querySelector('.competition-agent')?.innerText.includes(" + JSON.stringify(text) + ")");

  await visit(fixtureServer.origin + route + "?session=" + id);
  await until("the original readback", () => hasText("Effect could not be confirmed in this readback"));
  const originalFile = await download(original);
  await click(".competition-agent summary", "Manual handoff summary");
  const handoff = await copy("Copy handoff summary");
  const handoffMatch = handoff.match(/^Handoff link (\S+)$/m);
  assert.ok(handoffMatch, "the copied summary did not contain a handoff link");
  const link = new URL(handoffMatch[1]);
  assert.equal(link.origin + link.pathname, fixtureServer.origin + route);
  assert.equal(link.searchParams.get("session"), id);
  assert.equal(link.searchParams.get("owner"), original.data.session.owner_id);
  assert.equal(link.searchParams.get("report_sha256"), original.hash);

  fixtureServer.setReport(current);
  await visit(link.href);
  await until("the two different fingerprints", () => hasText("The current investigation has a different fingerprint."));
  const currentFile = await download(current);
  const { root: document } = await page("DOM.getDocument");
  const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#ca-handoff-original" });
  assert.ok(nodeId);
  await page("DOM.setFileInputFiles", { nodeId, files: [originalFile] });
  await until("browser comparison of the saved handoff file", () => hasText("The selected file matches the handoff SHA-256."));
  await click("#ca-handoff-verification summary", "Verify the two investigation files");
  const copiedOriginal = await copy("Copy the handoff report command");
  const copiedCurrent = await copy("Copy the current report command");
  const flag = await evaluate("[...document.querySelectorAll('#ca-handoff-verification code')]"
    + ".find(el=>el.textContent.startsWith('--summary'))?.textContent");
  assert.equal(flag, "--summary en-US");
  assert.ok(fixtureServer.requests.every(request => request.method === "GET"));
  assert.ok(fixtureServer.requests.every(request => [api + "/capability", api + "/session/" + id, api + "/investigation/" + id].includes(request.path)));
  assert.equal(fixtureServer.requests.filter(request => request.path === api + "/investigation/" + id).length, 2);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  const requests = fixtureServer.requests.length;
  await browser.close();
  await fixtureServer.close();

  // Treat copied shell text as data until it matches the known command for this evidence.
  assert.equal(copiedOriginal, "& $py -B -m " + module + " $handoffFile --expected-sha256 " + original.hash);
  assert.equal(copiedCurrent, "& $py -B -m " + module + " $currentFile --expected-sha256 " + current.hash);
  const quote = value => "'" + value.replaceAll("'", "''") + "'";
  const savedTimes = () => Promise.all([originalFile, currentFile].map(async file => (await stat(file, { bigint: true })).mtimeNs));
  const originalTimes = await savedTimes();
  function verify(command, handoffFile, summary = "") {
    const script = "$py = " + quote(python) + "\n$handoffFile = " + quote(handoffFile)
      + "\n$currentFile = " + quote(currentFile) + "\n" + command + " " + summary + "\nexit $LASTEXITCODE";
    const encoded = Buffer.from(script, "utf16le").toString("base64");
    return { command: script, ...run(pwsh, ["-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]) };
  }
  const checkedOriginal = verify(copiedOriginal, originalFile, flag);
  assert.equal(checkedOriginal.exit, 0, checkedOriginal.stderr || checkedOriginal.stdout);
  for (const required of ["VERIFIED_ANCHORED", original.hash, id, "Order refund · Effect confirmed [COMMITTED]",
    "Configuration · Effect unconfirmed [UNCONFIRMED]", "TARGET_UNREADABLE", "MANUAL_REVIEW_NO_REPLAY", "Pause further writes"]) {
    assert.ok(checkedOriginal.stdout.includes(required), "offline handoff summary missing " + required);
  }
  const checkedCurrent = verify(copiedCurrent, originalFile);
  assert.equal(checkedCurrent.exit, 0, checkedCurrent.stderr || checkedCurrent.stdout);
  const resumed = JSON.parse(checkedCurrent.stdout);
  assert.deepEqual([resumed.status, resumed.sha256, resumed.session_id, resumed.assessment.next],
    ["VERIFIED_ANCHORED", current.hash, id, "MANUAL_REVIEW_NO_REPLAY"]);
  assert.deepEqual(resumed.assessment.domains.map(domain => domain.effect), ["COMMITTED", "COMMITTED"]);

  const wrongReport = verify(copiedOriginal, currentFile, flag);
  assert.equal(wrongReport.exit, 3, wrongReport.stderr || wrongReport.stdout);
  assert.deepEqual(JSON.parse(wrongReport.stdout), { status: "REJECTED", reason: "WITNESS_DIGEST" });
  assert.match(wrongReport.stderr, /Choose the file that matches the SHA-256 saved in the trusted handoff record/);
  assert.equal(fixtureServer.requests.length, requests);
  assert.deepEqual(await readFile(originalFile), original.bytes);
  assert.deepEqual(await readFile(currentFile), current.bytes);
  assert.deepEqual(await savedTimes(), originalTimes);
  const receipt = {
    browser: browser.product, node: process.version, getRequests: requests, offlineRequests: 0, providerReservations: 0,
    session: id, original: {file: originalFile, sha256: original.hash, exit: checkedOriginal.exit, status: "VERIFIED_ANCHORED", followup: "MANUAL_REVIEW_NO_REPLAY"},
    current: {file: currentFile, sha256: current.hash, exit: checkedCurrent.exit, status: resumed.status},
    wrongReport: {exit: wrongReport.exit, reason: "WITNESS_DIGEST"},
  };
  const offline = { original: checkedOriginal, current: checkedCurrent, wrongReport };
  await writeFile(join(scratch, "result.json"), JSON.stringify({ ...receipt, offline }, null, 2));
  t.diagnostic("RPF-209 " + JSON.stringify(receipt));
});
