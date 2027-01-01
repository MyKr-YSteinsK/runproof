import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { EventEmitter } from "node:events";
import { cp, mkdir, mkdtemp, readFile, readdir, realpath, rename, stat, writeFile } from "node:fs/promises";
import { basename, isAbsolute, join, relative, resolve } from "node:path";
import { request as httpRequest } from "node:http";
import { createInterface } from "node:readline";
import { PassThrough } from "node:stream";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { preview } from "vite";
import { releaseBrowserLog, watchBrowser } from "./browser_shutdown.mjs";
import { checkEntry, checkRequestSetup } from "./first_use_browser.mjs";
import { checkAgentReplies } from "./series_agent_browser.mjs";
import { checkRefundBatch, checkRefundLedger, checkRefundOrigin } from "./refund_ledger_browser.mjs";
import { checkFinanceCutoff } from "./refund_cutoff_browser.mjs";
import { checkRefundProgress } from "./refund_progress_browser.mjs";
import { checkCombinedRefunds } from "./refund_combined_browser.mjs";
import { checkRefundTrace } from "./refund_trace_browser.mjs";
import { checkRefundCase, checkRefundHandoff } from "./refund_case_browser.mjs";
import { checkRefundWalk } from "./refund_walk_browser.mjs";
import { checkRefundDesk } from "./refund_desk_browser.mjs";
import { checkDeskReview } from "./refund_desk_review_browser.mjs";
import { checkDeskLab } from "./refund_desk_lab_browser.mjs";
import { checkDeskReply } from "./refund_desk_reply_browser.mjs";
import { checkDeskReplyPath } from "./refund_desk_reply_path_browser.mjs";
import { checkDeskCoach } from "./refund_desk_coach_browser.mjs";
import { checkDeskDiagnosis } from "./refund_desk_diagnosis_browser.mjs";
import { checkDeskRegression } from "./refund_desk_regression_browser.mjs";
import { checkDeskIntervention } from "./refund_desk_intervention_browser.mjs";
import { checkDeskContext } from "./refund_desk_context_browser.mjs";
import { checkDeskRescue } from "./refund_desk_rescue_browser.mjs";
import { checkDeskShift } from "./refund_desk_shift_browser.mjs";
import { checkDeskPickup } from "./refund_desk_pickup_browser.mjs";
import { checkDeskJoin } from "./refund_desk_join_browser.mjs";
import { checkDeskFollow } from "./refund_desk_follow_browser.mjs";
import { checkDeskChoices } from "./refund_desk_choices_browser.mjs";
import { checkRescueReplies } from "./refund_desk_reply_rescue_browser.mjs";
import { checkRefundSupplement, checkRefundTrial, checkRefundVersions } from "./refund_trial_browser.mjs";
import { checkRefundContrast } from "./refund_contrast_browser.mjs";
import { checkEvidenceDesk } from "./evidence_desk_browser.mjs";
import { checkVersionPractice } from "./config_settings_browser.mjs";
import { checkConfigHistory } from "./config_history_browser.mjs";
import { checkConfigInbox } from "./config_inbox_browser.mjs";
import { checkEvidenceChoice, checkInquiryPractice } from "./inquiry_practice_browser.mjs";
import { checkClaimReplay } from "./claim_browser.mjs";
import { checkCitations, checkReadingExercise } from "./reading_browser.mjs";
import { checkClarification, checkLookup } from "./clarify_browser.mjs";
import { checkQuestionStudy, checkRefundQuestion } from "./refund_question_browser.mjs";
import { changingCapability, checkRuntimeProbe, checkBlindPapers, checkPaperChanges, checkTrial, checkTrialReceipt, checkDecisions } from "./decision_browser.mjs";

const root = process.cwd();
const route = "/effectwitness/agent";
const api = "/effectwitness-product-api";
const evidenceActions = "section[aria-labelledby='ca-evidence']";
const module = "runtime.runproof_runtime.effectwitness.competition_agent_verify_file";
const digest = bytes => createHash("sha256").update(bytes).digest("hex");

function executable(name) {
  const value = process.env[name];
  assert.ok(value && isAbsolute(value), "Set " + name + " to the absolute executable path");
  return value;
}

function run(exe, args, timeout = 15000, cwd = root) {
  const child = spawnSync(exe, args, { cwd, encoding: "utf8", windowsHide: true, timeout });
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
  const shutdown = watchBrowser(child);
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
    try {
      const result = await shutdown(() => send("Browser.close"));
      if (process.env.RPF209_TRACE_SHUTDOWN === "1") t.diagnostic("Browser shutdown " + JSON.stringify(result));
    } finally {
      pipeError("Browser shutdown");
    }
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
    } else if (message.method === "Runtime.exceptionThrown") {
      events.push({ method: message.method });
    } else if (message.method?.startsWith("Browser.download") || message.method === "Network.responseReceived"
        || message.method === "Network.loadingFinished") events.push(message);
  }
  let partial = "";
  replies.setEncoding("utf8").on("data", chunk => {
    const frames = (partial + chunk).split("\0");
    partial = frames.pop();
    for (const frame of frames) dispatch(JSON.parse(frame));
  });
  const { product } = await send("Browser.getVersion");
  async function openPage(browserContextId) {
    const { targetId } = await send("Target.createTarget", { url: "about:blank", browserContextId });
    const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
    await send("Target.activateTarget", { targetId });
    const page = (method, params) => {
      if (processError) throw processError;
      return send(method, params, sessionId);
    };
    await page("Page.enable");
    await page("Runtime.enable");
    await page("Fetch.enable", { patterns: [{ urlPattern: "http://*" }, { urlPattern: "https://*" }] });
    await page("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
    await page("Page.addScriptToEvaluateOnNewDocument", {
      source: "localStorage.setItem('runproof.locale','en-US'); window.handoffCopies = [];"
        + "Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>handoffCopies.push(text)}});",
    });
    return { targetId, page };
  }
  return { ...await openPage(), send, openPage, close, events, product };
}

// Port zero can select a Chromium-restricted port on machines whose dynamic
// range includes e.g. 6000. Keep preview separate from the product server.
const previewPorts = [4173, 4174, 4175, 4176];

async function openPreview(options, start = preview) {
  for (const port of previewPorts) {
    const local = { host: "127.0.0.1", port, strictPort: true };
    try {
      return await start({ ...options, preview: local });
    } catch (error) {
      // Vite 7 wraps EADDRINUSE in a plain Error for a strict port.
      const busy = error?.code === "EADDRINUSE" && error.address === local.host && error.port === port;
      if (!busy && (error?.code || error?.message !== "Port " + port + " is already in use")) throw error;
    }
  }
  throw new Error("All local test preview ports 4173–4176 are in use");
}

async function serveFixture(t, build, replies, submit) {
  const requests = [];
  const aborted = [];
  const server = await openPreview({
    root, configFile: false, envDir: false, logLevel: "error", build: { outDir: build },
    plugins: [{
      name: "runproof-handoff-readonly-fixture",
      configurePreviewServer(server) {
        server.middlewares.use(async (request, response, next) => {
          if (!request.url.startsWith(api + "/")) return next();
          const call = { method: request.method, path: request.url };
          requests.push(call);
          response.once("close", () => {
            if (!response.writableEnded) aborted.push(call);
          });
          if (submit && request.method === "POST" && request.url === api + "/session") {
            await submit(request, response);
            return;
          }
          const reply = request.method === "GET" && await replies.get(request.url);
          if (response.destroyed) return;
          if (!reply) {
            response.writeHead(404, { "Content-Type": "application/json" });
            response.end('{"error":"UNEXPECTED_FIXTURE_REQUEST"}');
            return;
          }
          const body = Buffer.isBuffer(reply) ? reply : reply.body;
          response.writeHead(reply.status ?? 200, {
            "Content-Type": "application/json", "Content-Length": body.length,
            "Cache-Control": "no-store", "X-Witness-SHA256": reply.hash ?? digest(body),
          });
          if (reply.tail) {
            response.write(body.subarray(0, 64));
            await reply.tail;
            if (!response.destroyed) response.end(body.subarray(64));
          } else {
            response.end(body);
          }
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
  assert.ok(previewPorts.includes(port), "Unexpected local test preview port " + port);
  return { origin: "http://127.0.0.1:" + port, requests, aborted, close };
}

async function browserScratch(task) {
  const local = await realpath(join(root, ".local"));
  const build = await realpath(resolve(root, process.env.RPF209_WEB_BUILD ?? ".local/rpf-100-product/ci-build"));
  const buildRelative = relative(local, build);
  assert.ok(buildRelative && !buildRelative.startsWith("..") && !isAbsolute(buildRelative), "the test serves a build under .local");
  const scratchTask = process.env.RPF209_SCRATCH_TASK ?? task;
  assert.ok(["rpf-209", "rpf-212", "rpf-226", "rpf-259", "rpf-260", "rpf-261", "rpf-576", "rpf-578", "rpf-579", "rpf-580", "rpf-581", "rpf-582", "rpf-583", "rpf-584", "rpf-585", "rpf-586", "rpf-587", "rpf-588", "rpf-590", "rpf-591",
    "rpf-592", "rpf-593", "rpf-594", "rpf-595", "rpf-596", "rpf-597", "rpf-598", "rpf-599", "rpf-600", "rpf-601", "rpf-602", "rpf-604", "rpf-605", "rpf-606", "rpf-607", "rpf-608", "rpf-609", "rpf-612", "rpf-613", "rpf-614",
    "rpf-615", "rpf-616", "rpf-617", "rpf-618", "rpf-619", "rpf-620", "rpf-621", "rpf-622", "rpf-623", "rpf-624", "rpf-625", "rpf-626", "rpf-627", "rpf-628", "rpf-629", "rpf-630", "rpf-631", "rpf-632", "rpf-633", "rpf-634", "rpf-635", "rpf-636", "rpf-637", "rpf-638", "rpf-639",
    "rpf-640", "rpf-641", "rpf-642", "rpf-643", "rpf-647", "rpf-648", "rpf-650", "rpf-656", "rpf-663", "rpf-664", "rpf-665", "rpf-666", "rpf-667", "rpf-668", "rpf-669", "rpf-670",
    "rpf-672", "rpf-673", "rpf-675", "rpf-676", "rpf-677", "rpf-678", "rpf-679", "rpf-680",
    "rpf-264", "rpf-265", "rpf-266", "rpf-268", "rpf-269", "rpf-270", "rpf-273", "rpf-274", "rpf-275",
    "rpf-278", "rpf-283", "rpf-284", "rpf-328", "rpf-340", "rpf-346", "rpf-351", "rpf-361", "rpf-372", "rpf-389", "rpf-405", "rpf-429", "rpf-431", "rpf-433", "rpf-446", "rpf-447", "rpf-448", "rpf-451", "rpf-457", "rpf-458", "rpf-460", "rpf-464", "rpf-469", "rpf-473", "rpf-477", "rpf-481", "rpf-484", "rpf-487", "rpf-490", "rpf-493", "rpf-498", "rpf-501", "rpf-505", "rpf-508", "rpf-511", "rpf-513", "rpf-516", "rpf-519", "rpf-520", "rpf-521", "rpf-522", "rpf-523", "rpf-524", "rpf-525", "rpf-530", "rpf-532", "rpf-533", "rpf-535", "rpf-539", "rpf-543", "rpf-544", "rpf-545", "rpf-546", "rpf-547", "rpf-551", "rpf-552", "rpf-553", "rpf-554", "rpf-555", "rpf-556", "rpf-557", "rpf-559", "rpf-561", "rpf-562", "rpf-563", "rpf-565", "rpf-569", "rpf-571", "rpf-572"].includes(scratchTask));
  const scratchParent = join(local, scratchTask);
  await mkdir(scratchParent, { recursive: true });
  assert.equal(await realpath(scratchParent), scratchParent);
  const scratch = await mkdtemp(join(scratchParent, "handoff-"));
  const downloads = join(scratch, "saved evidence files");
  await mkdir(downloads);
  return { build, scratch, downloads };
}

function prepareEvidence(python, scratch, ...options) {
  const fixture = fileURLToPath(new URL("rpf209_evidence_fixture.py", import.meta.url));
  const prepared = run(python, ["-I", "-S", "-B", fixture, scratch, ...options]);
  assert.equal(prepared.exit, 0, prepared.stderr);
  return JSON.parse(prepared.stdout);
}

async function readEvidence(file) {
  const bytes = await readFile(file);
  return { bytes, data: JSON.parse(bytes), hash: digest(bytes), file, mtime: (await stat(file, { bigint: true })).mtimeNs };
}

async function stoppedEvidenceRuntime(python, scratch) {
  const location = join(scratch, "stopped RunProof");
  const ownerRoot = join(location, ".local", "rpf-100-product");
  await mkdir(ownerRoot, { recursive: true });
  const archive = join(scratch, "runtime.zip");
  const exported = run("git", ["--no-lazy-fetch", "--no-replace-objects", "--no-optional-locks", "archive",
    "--format=zip", "--output=" + archive, "HEAD", "--", "runtime/__init__.py", "runtime/runproof_runtime"]);
  assert.equal(exported.exit, 0, exported.stderr);
  const extracted = run(python, ["-I", "-S", "-B", "-m", "zipfile", "-e", archive, location]);
  assert.equal(extracted.exit, 0, extracted.stderr);
  const owner = join(ownerRoot, "sender");
  await cp(join(scratch, "sender"), owner, { recursive: true });
  return { location, ownerRoot, owner };
}

function evidenceReplies(capability, report, witness) {
  const session = report.data.session;
  const id = session.session_id;
  const replies = new Map([
    [api + "/capability", Buffer.from(JSON.stringify(capability))],
    [api + "/session/" + id, Buffer.from(JSON.stringify(session))],
    [api + "/investigation/" + id, report.bytes],
  ]);
  if (witness) replies.set(api + "/witness/" + id, witness.bytes);
  return replies;
}

async function evidenceBrowser(t, browserExe, scratch, downloads, fixtureServer) {
  const browser = await openBrowser(t, browserExe, scratch, fixtureServer.origin);
  const { send, page, events } = browser;
  await send("Browser.setDownloadBehavior", { behavior: "allowAndName", downloadPath: downloads, eventsEnabled: true });
  return { browser, ...evidencePage(page, events, fixtureServer, downloads) };
}

function evidencePage(page, events, fixtureServer, downloads) {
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
    assert.equal(result.errorText, undefined, "Navigation failed at " + fixtureServer.origin + " " + result.errorText);
  }
  async function copy(label, selector = ".competition-agent button") {
    const calls = fixtureServer.requests.length;
    const offset = await evaluate("handoffCopies.length");
    await click(selector, label);
    const text = await until(label + " writes to the clipboard", () => evaluate("handoffCopies[" + offset + "]"));
    assert.equal(fixtureServer.requests.length, calls);
    return text;
  }
  async function download(label, name, expectedBytes, requestCount = 0, savedName = name,
    button = evidenceActions + " button", activate = () => click(button, label)) {
    const calls = fixtureServer.requests.length;
    const start = events.length;
    await activate();
    const began = await until("browser download", () => events.slice(start).find(event => event.method === "Browser.downloadWillBegin"));
    const { guid, suggestedFilename } = began.params;
    await until("download completion", () => events.slice(start).some(event => event.method === "Browser.downloadProgress"
      && event.params.guid === guid && event.params.state === "completed"));
    assert.equal(suggestedFilename, name);
    const file = join(downloads, savedName);
    await rename(join(downloads, guid), file);
    const content = await readFile(file);
    if (typeof expectedBytes === "function") expectedBytes(content);
    else if (typeof expectedBytes === "string") assert.equal(digest(content), expectedBytes);
    else assert.deepEqual(content, expectedBytes);
    assert.equal(fixtureServer.requests.length, calls + requestCount);
    return file;
  }
  const hasText = text => evaluate("document.querySelector('.competition-agent')?.innerText.includes(" + JSON.stringify(text) + ")");
  return { page, events, evaluate, click, visit, copy, download, hasText };
}

async function copyRequestHandoff(tab) {
  const details = "#ca-request-recovery details";
  if (!await tab.evaluate("document.querySelector(" + JSON.stringify(details) + ")?.open")) {
    await tab.click(details + " summary", "Original request handoff");
  }
  return tab.copy("Copy handoff summary", details + " button");
}

function reportFilename(report) {
  return "investigation-" + report.hash.slice(0, 16) + "-" + report.data.session.session_id + ".json";
}

function verifyCopiedCommand(pwsh, python, variables, command, cwd = root) {
  const quote = value => "'" + value.replaceAll("'", "''") + "'";
  const assignments = Object.entries({ py: python, ...variables })
    .map(([name, value]) => "$" + name + " = " + (value === null ? "$null" : quote(value)));
  return runPowerShell(pwsh, [...assignments, command].join("\n"), cwd);
}

function runPowerShell(pwsh, command, cwd = root) {
  const script = command + "\nexit $LASTEXITCODE";
  const encoded = Buffer.from(script, "utf16le").toString("base64");
  return { command: script, ...run(pwsh, ["-NoProfile", "-NonInteractive", "-EncodedCommand", encoded], 15000, cwd) };
}

function verifyCopiedPosix(sh, python, paths, command, cwd) {
  const script = 'python3() { "$RPF_REVIEW_TEST_PYTHON" "$@"; }\n' + command;
  const child = spawnSync(sh, ["-c", script], {
    cwd, input: paths.join("\n") + "\n", encoding: "utf8", timeout: 15000, windowsHide: true,
    env: { ...process.env, BASH_ENV: "", ENV: "", RPF_REVIEW_TEST_PYTHON: python },
  });
  assert.ifError(child.error);
  assert.notEqual(child.status, null, child.stderr);
  return { exit: child.status, stdout: child.stdout.trim(), stderr: child.stderr.trim() };
}

async function fillPreparedField(page, evaluate, name, value) {
  const target = JSON.stringify("ca-prepared-" + name);
  await evaluate("(() => {const input=document.getElementById(" + target + ");input.focus();input.select();return true})()");
  if (value) await page("Input.insertText", { text: value });
  else {
    await page("Input.dispatchKeyEvent", { type: "keyDown", key: "Backspace", code: "Backspace", windowsVirtualKeyCode: 8 });
    await page("Input.dispatchKeyEvent", { type: "keyUp", key: "Backspace", code: "Backspace", windowsVirtualKeyCode: 8 });
  }
  assert.equal(await evaluate("document.getElementById(" + target + ").value"), value, name);
}

async function startConfigSavePage(t, scratch, python) {
  const origin = "http://127.0.0.1:4187";
  const environment = { TEMP: scratch, TMP: scratch, VITE_CONTROL_PLANE_DATA_SOURCE: "fixture",
    RPF100_GATEWAY_TOKEN: "c".repeat(64) };
  for (const name of ["SystemRoot", "WINDIR", "SystemDrive", "ComSpec"]) {
    if (process.env[name]) environment[name] = process.env[name];
  }
  const child = spawn(process.execPath, ["demo/competition-bundle/checkout-server.mjs", python],
    { cwd: root, env: environment, windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
  let stderr = "";
  const exited = new Promise(resolve => {
    child.once("error", error => { stderr += String(error); resolve(false); });
    child.once("close", () => resolve(true));
  });
  child.stderr.setEncoding("utf8").on("data", chunk => { stderr = (stderr + chunk).slice(-3000); });
  const close = async () => {
    child.kill();
    assert.ok(await Promise.race([exited, delay(5000, false, { ref: false })]), "checkout server did not stop");
  };
  t.after(close);
  await until("checkout investigation page", async () => {
    assert.equal(child.exitCode, null, stderr);
    const response = await fetch(origin + route, { signal: AbortSignal.timeout(500) }).catch(() => null);
    if (response) await response.body.cancel();
    return response?.ok;
  }, 22000);
  return { origin, close, requests: [] };
}

test("preview binds only local browser ports and retries only occupied listeners", async t => {
  const attempts = [];
  const busy = async ({ preview: local }) => {
    assert.deepEqual(local, { host: "127.0.0.1", port: 4173 + attempts.length, strictPort: true });
    attempts.push(local.port);
    if (attempts.length === 1) throw new Error("Port 4173 is already in use");
    throw Object.assign(new Error("occupied"), { code: "EADDRINUSE", address: local.host, port: local.port });
  };
  await assert.rejects(openPreview({}, busy), /4173–4176/);
  assert.deepEqual(attempts, [4173, 4174, 4175, 4176]);
  attempts.length = 0;
  const ready = await openPreview({}, async options => options.preview.port === 4174 ? "ready" : busy(options));
  assert.equal(ready, "ready");
  assert.deepEqual(attempts, [4173]);
  for (const failure of [
    new Error("Port 4187 is already in use"),
    Object.assign(new Error("Port 4173 is already in use"), { code: "EACCES" }),
    Object.assign(new Error("foreign listener"), { code: "EADDRINUSE", address: "127.0.0.1", port: 4187 }),
  ]) {
    let calls = 0;
    await assert.rejects(openPreview({}, async () => { calls++; throw failure; }), error => error === failure);
    assert.equal(calls, 1);
  }
  t.diagnostic("RPF-554 strict loopback previews stop after four busy ports and propagate other errors");
});

test("browser teardown releases an inherited log only after the browser exits", () => {
  for (const status of [{ exitCode: 0, signalCode: null }, { exitCode: null, signalCode: "SIGTERM" }]) {
    for (const exited of [true, false]) {
      const child = Object.assign(new EventEmitter(), {
        stderr: new PassThrough(), ...(exited ? status : { exitCode: null, signalCode: null }),
      });
      releaseBrowserLog(child);
      if (!exited) {
        assert.equal(child.stderr.destroyed, false);
        Object.assign(child, status);
        child.emit("exit", status.exitCode, status.signalCode);
      }
      assert.equal(child.stderr.destroyed, true);
      assert.equal(child.listenerCount("exit"), 0);
    }
  }
});

function simulatedBrowser() {
  const stderr = new PassThrough();
  const child = Object.assign(new EventEmitter(), {
    stderr, stdio: [null, null, stderr, new PassThrough(), new PassThrough()],
    pid: 123, exitCode: null, signalCode: null,
  });
  function exit(code = 0, signal = null) {
    child.exitCode = code;
    child.signalCode = signal;
    child.emit("exit", code, signal);
    child.emit("close", code, signal);
  }
  return { child, exit };
}

test("browser teardown waits for process exit and all three pipes despite an early disconnect", async () => {
  const { child, exit } = simulatedBrowser();
  const shutdown = watchBrowser(child, { stop: assert.fail });
  const result = await shutdown(async () => {
    setImmediate(exit);
    throw new Error("disconnected before acknowledgement");
  });
  assert.equal(result.exitCode, 0);
  for (const key of ["request", "exit", "stderr", "commands", "replies", "close"]) {
    assert.ok(result.ms[key] >= result.ms.shutdown, key);
  }
});

test("browser teardown reports a live process even when forced cleanup succeeds", async () => {
  for (const recovered of [true, false]) {
    const { child, exit } = simulatedBrowser();
    const shutdown = watchBrowser(child, { grace: 5, cleanup: 10, stop: target => {
      assert.equal(target, child);
      if (recovered) exit(1);
      return "attempted";
    } });
    await assert.rejects(shutdown(async () => {}), error => {
      const report = JSON.parse(error.message.slice(error.message.indexOf("{")));
      assert.equal(report.waiting, "process");
      assert.equal(report.before.exitCode, null);
      assert.equal(report.before.ms.exit, undefined);
      assert.equal(report.action, "attempted");
      assert.equal(report.stopped, recovered);
      assert.equal(report.after.exitCode, recovered ? 1 : null);
      return true;
    });
    if (!recovered) exit();
  }
});

test("browser teardown never kills an exited process while waiting on a pipe", async () => {
  const { child, exit } = simulatedBrowser();
  const pipe = child.stdio[4] = new PassThrough({ emitClose: false });
  const shutdown = watchBrowser(child, { grace: 5, cleanup: 10, stop: assert.fail });
  await assert.rejects(shutdown(async () => exit()), /"waiting":"pipes".*"action":"none".*"stopped":false/);
  pipe.emit("close");
});

test("browser teardown rejects premature exits and crashes even when every pipe closed", async () => {
  const early = simulatedBrowser();
  const finish = watchBrowser(early.child, { stop: assert.fail });
  early.exit();
  await assert.rejects(finish(assert.fail), /Abnormal browser exit/);
  for (const status of [[1, null], [null, "SIGTERM"]]) {
    const { child, exit } = simulatedBrowser();
    const shutdown = watchBrowser(child, { stop: assert.fail });
    await assert.rejects(shutdown(async () => exit(...status)), /Abnormal browser exit/);
  }
});

test("the Witness download stays under the pointer when a delayed investigation arrives",
  { timeout: 75000 }, async t => {
    const { build, scratch, downloads } = await browserScratch("rpf-433");
    const { sender } = prepareEvidence(executable("RPF209_PYTHON"), scratch, "completed");
    const report = await readEvidence(join(scratch, "sender-report.json"));
    const witness = await readEvidence(join(scratch, "sender-witness.json"));
    const id = report.data.session.session_id;
    const replies = evidenceReplies(sender, report, witness);
    const server = await serveFixture(t, build, replies);
    const { browser, page, events, evaluate, visit, hasText, download } =
      await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
    const path = api + "/investigation/" + id;
    const button = label => "[...document.querySelectorAll(" + JSON.stringify(evidenceActions + " button")
      + ")].find(b => b.textContent===" + JSON.stringify(label) + ")";
    const widths = [1280, 390, 320];
    for (const width of widths) {
      const fail = width === 320;
      const label = width === 390 ? "下载 Agent Witness" : "Download Agent Witness";
      const reportLabel = width === 390 ? "下载调查报告" : "Download investigation";
      const response = Promise.withResolvers();
      replies.set(path, response.promise);
      const offset = server.requests.length;
      await page("Emulation.setDeviceMetricsOverride", { width, height: 810, deviceScaleFactor: 1, mobile: false });
      await page("Page.addScriptToEvaluateOnNewDocument", {
        source: "localStorage.setItem('runproof.locale','" + (width === 390 ? "zh-CN" : "en-US") + "')",
      });
      await visit(server.origin + route + "?session=" + id);
      await until("pending readback", () => server.requests.slice(offset).some(r => r.path === path));
      await until("independent Witness access", () => hasText(label));
      const original = button(label);
      const reportButton = button(reportLabel);
      assert.equal(await evaluate(reportButton + ".disabled"), true);
      const position = () => evaluate("(()=>{const r=" + original + ".getBoundingClientRect();"
        + "return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
      await evaluate(original + ".focus();" + original + ".scrollIntoView({block:'center'});true");
      const point = await position();
      await page("Input.dispatchMouseEvent", { type: "mouseMoved", ...point });
      response.resolve(fail ? { status: 503, body: Buffer.from("{}") } : report.bytes);
      await until("readback settled", () => hasText(fail ? "GATEWAY_503" : report.hash));
      assert.deepEqual(await position(), point, "investigation displaced the intended download at " + width);
      assert.equal(await evaluate("document.activeElement===" + original), true);
      assert.equal(await evaluate(reportButton + ".disabled"), fail);
      await download(label, id + "-witness.json", witness.bytes, 1, "witness-" + width + ".json", undefined, async () => {
        for (const type of ["mousePressed", "mouseReleased"]) {
          await page("Input.dispatchMouseEvent", { type, button: "left", clickCount: 1, ...point });
        }
      });
      await until("matching Witness fingerprint", () => hasText(witness.hash));
      if (!fail) await download(reportLabel, reportFilename(report), report.bytes, 0, "report-" + width + ".json");
      assert.deepEqual(server.requests.slice(offset).map(r => [r.method, r.path]), [
        ["GET", api + "/capability"], ["GET", api + "/session/" + id], ["GET", path], ["GET", api + "/witness/" + id],
      ]);
    }
    assert.deepEqual(events.filter(e => e.method === "ExternalRequest"), []);
    await browser.close();
    t.diagnostic("RPF-433 " + JSON.stringify({ widths, witness: 3, investigations: 2, extraReads: 0, writes: 0 }));
  });

function paperRunner(scratch, timeout = 15000) {
  const python = executable("RPF209_PYTHON");
  return (code, ...args) => {
    const result = run(python, ["-E", "-S", "-B", "-X", "utf8", ...args], timeout, args[0] === "-m" ? root : scratch);
    assert.equal(result.exit, code, result.stderr || result.stdout);
    return JSON.parse(result.stdout);
  };
}

async function offlinePaperBrowser(t, task, verify) {
  const { scratch, downloads } = await browserScratch(task);
  // No server. Intercept and reject every HTTP(S) request, even over loopback.
  const fixture = { origin: "file://", requests: [] };
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  await verify(t, { root, scratch, tab, until, runPython: paperRunner(scratch), runRelay: paperRunner(scratch, 45000) });
}

test("browser distinguishes uncaught page exceptions from handled errors", { timeout: 45000 }, async t => {
  await offlinePaperBrowser(t, "rpf-544", checkRuntimeProbe);
});

test("refund ledger preserves the missing export and locates the changed amount after supply", { timeout: 60000 }, async t => {
  await offlinePaperBrowser(t, "rpf-612", checkRefundLedger);
});

test("refund cutoff distinguishes a later notification from an omitted row in identical exports", { timeout: 60000 }, async t => {
  await offlinePaperBrowser(t, "rpf-617", checkFinanceCutoff);
});

test("refund progress keeps the journal request until the correct file arrives and preserves the cap hold",
  { timeout: 90000 }, async t => {
    await offlinePaperBrowser(t, "rpf-618", checkRefundProgress);
  });

test("refund combined handoffs reveal wrong request IDs only after receiving both histories",
  { timeout: 90000 }, async t => {
    await offlinePaperBrowser(t, "rpf-619", checkCombinedRefunds);
  });

test("paired investigations share one action at a time and reproduce each downloaded route",
  { timeout: 70000 }, async t => {
    await offlinePaperBrowser(t, "rpf-628", checkInquiryPractice);
  });

test("one-read selection rejects substituted files and independently replays a downloaded choice",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-639", checkEvidenceChoice);
  });

test("equal claims distinguish lucky hits from justified picks and replay the exact download",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-643", checkClaimReplay);
  });

test("a second reading withholds unresolved originals and never certifies a lucky match",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-648", checkReadingExercise);
  });

test("passage review distinguishes an unsupported quote from the actual file",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-650", checkCitations);
  });

test("a missing platform has explicit exercises and a separate file verification check", { timeout: 60000 }, async t => {
  const { build, scratch, downloads } = await browserScratch("rpf-656");
  const server = await serveFixture(t, build, new Map());
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await checkEntry(tab, server.origin, until);
  assert.equal(server.requests.length, 0);
});

test("a browser without request IDs or storage can still look up the existing request", { timeout: 60000 }, async t => {
  const { build, scratch, downloads } = await browserScratch("rpf-656");
  const capability = Buffer.from(JSON.stringify({
    mode: "CONTROLLED_LOCAL_PRODUCT", provider_reservations: 0, remaining: 1, blocked: false, latest: null,
  }));
  const server = await serveFixture(t, build, new Map([[api + "/capability", capability]]));
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await checkRequestSetup(tab, server, until);
});

async function refundDeskScenario(t, mode) {
  const { scratch, downloads } = await browserScratch("rpf-642");
  const python = executable("RPF209_PYTHON");
  const open = origin => evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads,
    { origin, requests: [] });
  await checkRefundDesk(t, { worklist: mode === "worklist", filed: mode === "filed", prepare: mode === "prepare", clues: mode === "clues",
    intake: mode === "intake", one: mode === "one", diagnostics: mode === "diagnostics", orders: mode === "orders",
    customer: mode === "customer", range: mode === "range", retest: mode === "retest", drill: mode === "drill",
    root, scratch, python, open, until, runPython: paperRunner(scratch),
    runRelay: paperRunner(scratch, 45000) });
}

test("a refund worklist resumes the right verified record after switching requests and reloading",
  { timeout: 80000 }, async t => {
    await refundDeskScenario(t, "worklist");
    await refundDeskScenario(t, "orders");
  });

test("the desk keeps an uncertain save separate from a blocked browser and a changed reply",
  { timeout: 80000 }, t => refundDeskScenario(t, "diagnostics"));

test("a local refund desk waits for a real delivery before choosing what to check",
  { timeout: 80000 }, t => refundDeskScenario(t, "direct"));

test("a local refund desk collects only the two requested registered files",
  { timeout: 80000 }, t => refundDeskScenario(t, "filed"));

test("a prepared desk replays the same question and exports identical bytes before new deliveries",
  { timeout: 80000 }, t => refundDeskScenario(t, "prepare"));

test("a refund desk verifies the right original after applicant questions and a lost pickup response",
  { timeout: 80000 }, t => refundDeskScenario(t, "clues"));

test("a refund desk asks once and reuses the answer only after verifying the first original",
  { timeout: 80000 }, t => refundDeskScenario(t, "one"));

test("a refund desk keeps the disputed subject separate through a lost registration reply and replay",
  { timeout: 80000 }, t => refundDeskScenario(t, "intake"));

test("a refund desk matches a separately retained request before any pickup and rechecks it on receipt",
  { timeout: 80000 }, t => refundDeskScenario(t, "customer"));

test("a refund desk asks once within confirmed scope and reuses only an authorized verified answer",
  { timeout: 80000 }, t => refundDeskScenario(t, "range"));

test("refund decision lab distinguishes a missed prompt from a corrected answer",
  { timeout: 60000 }, t => offlinePaperBrowser(t, "rpf-663", checkDeskLab));

test("refund reply review distinguishes an accurate citation from a promise of settlement",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-665", checkDeskReply));

test("refund coach finds live-only and later retries and rechecks the separate reviewer",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-666", checkDeskCoach));

test("refund diagnosis keeps a later retry visible beyond the shortest distinguishing questions",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-678", checkDeskDiagnosis));

test("refund retest distinguishes a rejoined route from a live answer and an isolated supplement",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-679", checkDeskRegression));

test("refund one-step handback separates the same policy from a reviewer and a single answer",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-680", checkDeskIntervention));

test("refund route replies cite actual reads without crediting the reviewer to the program",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-667", checkDeskReplyPath));

test("refund context distinguishes explicit history from a changed session and a later retry",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-668", checkDeskContext));

test("refund interruption preserves the original gap and a separate evidence-led reviewer",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-669", checkDeskRescue));

test("refund answers after a disconnect cite the right actor and never display an altered draft",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-670", checkRescueReplies));

test("refund shift groups disconnected work by request and separates merchant evidence from unfinished checks",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-672", checkDeskShift));

test("refund pickup compares two gaps, checks one original and keeps the previous shift intact",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-673", checkDeskPickup));

test("combined refund handoffs distinguish a new recommendation from each omitted report",
  { timeout: 90000 }, t => offlinePaperBrowser(t, "rpf-675", checkDeskJoin));

test("later refund handoffs keep the original question distinct from a duplicate receipt",
  { timeout: 120000 }, t => offlinePaperBrowser(t, "rpf-676", checkDeskFollow));

test("the same refund reply can allow a check, require a correction or end the conversation",
  { timeout: 120000 }, t => offlinePaperBrowser(t, "rpf-677", checkDeskChoices));

test("refund handover drill forks before an answer and verifies the same decision with fewer repeated steps",
  { timeout: 80000 }, t => refundDeskScenario(t, "drill"));

test("a refund desk catches a retry missed by the original questions and checks a detached response",
  { timeout: 80000 }, t => refundDeskScenario(t, "retest"));

test("multiple desk handoffs locate the two answers without losing a pending request",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-647", checkDeskReview);
  });

test("a private index locates one copy and the actual file check decides admission",
  { timeout: 75000 }, async t => {
    await offlinePaperBrowser(t, "rpf-641", checkLookup);
  });

test("adaptive clarification narrows a same-name menu and checks the exported decision",
  { timeout: 75000 }, async t => {
    await offlinePaperBrowser(t, "rpf-640", checkClarification);
  });

test("configuration inbox matches two deliveries and keeps conflicting evidence on hold", { timeout: 70000 }, async t => {
  await offlinePaperBrowser(t, "rpf-627", checkConfigInbox);
});

test("evidence desk matches original files from an independent register and saves separate requests",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-623", checkEvidenceDesk);
  });

test("refund case keeps the original decision through intake, finance and reset",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-622", checkRefundCase);
  });

// Reuse the pinned case but isolate the two follow-up commands from intake and finance.
test("refund handoff retains the wrong batch and verifies all follow-up questions",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-630", checkRefundHandoff);
  });

test("refund contrast locates the first different choice on the same visible facts",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-631", checkRefundContrast);
  });

test("refund trial checks an update against agreements and traces changed replies to cases",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-632", checkRefundTrial);
  });

test("refund supplement checks a new order without handing out any results",
  { timeout: 90000 }, async t => {
    await offlinePaperBrowser(t, "rpf-633", checkRefundSupplement);
  });

test("refund versions return from an anonymous review position to the original proposal",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-634", checkRefundVersions);
  });

test("refund walk starts without the ruling, resumes a checked route and refuses a repeated payment",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-635", checkRefundWalk);
  });

test("refund trace preserves both handoffs, receipt ownership and the original hold",
  { timeout: 60000 }, async t => {
    await offlinePaperBrowser(t, "rpf-620", checkRefundTrace);
  });

test("refund origin traces the same wrong receipt in both exports to its own turn", { timeout: 60000 }, async t => {
  await offlinePaperBrowser(t, "rpf-613", checkRefundOrigin);
});

test("refund batch counts the entire session and follows a dispute to its original rows", { timeout: 60000 }, async t => {
  await offlinePaperBrowser(t, "rpf-615", checkRefundBatch);
});

test("refund question study compares three replies to one note without a server", { timeout: 60000 }, async t => {
  await offlinePaperBrowser(t, "rpf-616", checkQuestionStudy);
});

test("three offline papers return distinct replies to the independent reviewer", { timeout: 75000 }, async t => {
  await offlinePaperBrowser(t, "rpf-532", checkBlindPapers);
});

test("offline comparison locates risk moving between operations and exact questions", { timeout: 75000 }, async t => {
  await offlinePaperBrowser(t, "rpf-539", checkPaperChanges);
});

test("compare operations on the same synthetic facts without losing a draft", { timeout: 65000 }, async t => {
  const { build, scratch, downloads } = await browserScratch("rpf-543");
  const server = await serveFixture(t, build, changingCapability());
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await checkTrial(t, { tab, server, until, runPython: paperRunner(scratch) });
});

test("receive a comparison without opening untrusted HTML or reusing a stale result", { timeout: 65000 }, async t => {
  const { build, scratch, downloads } = await browserScratch("rpf-546");
  const server = await serveFixture(t, build, changingCapability());
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await checkTrialReceipt(t, { scratch, tab, server, until, runPython: paperRunner(scratch) });
});

test("six timeout decisions preserve both replies and refuse a rehashed verdict",
  { timeout: 90000 }, async t => {
    const { build, scratch, downloads } = await browserScratch("rpf-429");
    const server = await serveFixture(t, build, changingCapability());
    const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
    const python = executable("RPF209_PYTHON");
    const runPython = (...args) => {
      const result = run(python, ["-E", "-S", "-B", "-X", "utf8", ...args]);
      assert.equal(result.exit, 0, result.stderr || result.stdout);
    };
    await checkDecisions(t, { root, scratch, tab, server, until, runPython });
  });

test("five saved replies are checked against the handoff, including unanimous errors",
  { timeout: 90000 }, async t => {
    const { build, scratch, downloads } = await browserScratch("rpf-405");
    const server = await serveFixture(t, build, new Map());
    const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
    const python = executable("RPF209_PYTHON"), pwsh = executable("RPF209_PWSH");
    const runCommand = (command, ...files) => {
      const inputs = Object.fromEntries(files.map((path, i) => ["inputFile" + i, path]));
      const prompts = Object.keys(inputs).map(key => "$answers.Enqueue($" + key + ")").join("\n");
      return verifyCopiedCommand(pwsh, python, inputs,
        "$answers = [Collections.Generic.Queue[string]]::new()\n" + prompts
        + "\nfunction Read-Host { param($Prompt) return $answers.Dequeue() }\n" + command);
    };
    await checkAgentReplies(t, { root, scratch, tab, server, until, runCommand });
  });

test("multi-handoff desk independently verifies downloaded originals and keeps missing evidence visible",
  { timeout: 90000 }, async t => {
    const { build, scratch, downloads } = await browserScratch("rpf-389");
    const server = await serveFixture(t, build, new Map());
    const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
    const { page, evaluate, visit, click, download, copy } = tab;
    const python = executable("RPF209_PYTHON"), pwsh = executable("RPF209_PWSH");
    const source = join(root, "web/src/features/effectwitness/seriesPractice.json");
    const kitBytes = Buffer.from((await readFile(source, "utf8")).replace(/\r\n$/, "\n"));
    const kitHash = digest(kitBytes);
    const current = () => evaluate("document.querySelector('#sr-current')?.textContent");
    await visit(server.origin + "/effectwitness/workbench");
    await click(".wb-steps a", "Investigate handoffs");
    await until("first conflicting request", async () => await current() === "CHECKOUT-71");
    const totals = () => evaluate("[...document.querySelectorAll('.sr-summary dd')].map(n=>n.textContent)");
    assert.deepEqual(await totals(), ["5", "4", "2", "1"]);
    assert.equal(await evaluate("document.querySelectorAll('.sr-track .is-conflict').length"), 2);
    await evaluate("document.querySelector('.sr-impact summary').click();true");
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.sr-sim-results b')].map(n=>n.innerText)"),
      ["CHECKOUT-71", "INVOICE-73"]);
    await click(".sr-sim-options button", "Omit batch 3");
    assert.deepEqual(await evaluate("[...document.querySelectorAll('.sr-sim-results b')].map(n=>n.innerText)"),
      ["CHECKOUT-71", "CATALOG-75"]);
    await evaluate("document.querySelector('.sr-sim-results button:last-child').click();true");
    // The request text changes before follow() focuses and scrolls the heading on the next frame.
    await until("affected write focused", () => evaluate(
      "document.activeElement?.id === 'sr-current' && document.activeElement.textContent === 'CATALOG-75'"));
    assert.deepEqual(await totals(), ["5", "4", "2", "1"]);
    const kit = await download("Download Complete kit", "runproof-kit-" + kitHash.slice(0, 12) + ".json",
      kitBytes, 0, "received handoff kit.json", ".sr-save-all");
    t.diagnostic("RPF-448 CATALOG-75 focused before complete kit download");
    const single = join(scratch, "expected dossier.json");
    const result = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "integrations.openjiuwen.investigate_series",
      "--kit", kit, kitHash, "--assess-loss", "--investigate-key", "inspect_config_save:CATALOG-75",
      "--save-dossier", single], 30000);
    assert.equal(result.exit, 2, result.stdout + result.stderr);
    const expected = JSON.parse(result.stdout);
    assert.deepEqual(expected.loss_assessment.batches.map(item => item.missed_holds), [0, 0, 1]);
    const bytes = await readFile(single);
    assert.ok(!bytes.includes("CHECKOUT-71"));
    const selected = await download("Download selected dossier", "runproof-request-" + digest(bytes).slice(0, 12)
      + ".json", bytes, 0, "received dossier.json", ".sr-save-one");
    await click(".sr-transfer summary", "File digests and independent verification");
    await evaluate("(()=>{const s=document.querySelector('.sr-command-options select');s.value='selected';"
      + "s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
    const command = await copy("Copy verification command", ".sr-transfer details button");
    assert.ok(command.includes(kitHash) && command.includes(digest(bytes)) && command.includes("CATALOG-75"));
    const recompute = file => verifyCopiedCommand(pwsh, python, { kit, file },
      "$answers = [Collections.Generic.Queue[string]]::new()\n$answers.Enqueue($kit)\n$answers.Enqueue($file)\n"
      + "function Read-Host { param($Prompt) return $answers.Dequeue() }\n" + command);
    const checked = recompute(selected);
    assert.equal(checked.exit, 2, checked.stdout + checked.stderr);
    const data = JSON.parse(checked.stdout);
    assert.equal(data.dossier.status, "VERIFIED_BY_RECOMPUTATION");
    assert.equal(data.pending, 4);
    assert.deepEqual(data.cases, expected.cases);
    const wrong = recompute(kit);
    assert.equal(wrong.exit, 3);
    assert.equal(JSON.parse(wrong.stdout).reason, "BATCH_REPORT_DIGEST_MISMATCH");
    await click(".sr-header button", "Open local file");
    assert.equal(await current(), undefined);
    const { root: tree } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: tree.nodeId, selector: "#sr-file" });
    await page("DOM.setFileInputFiles", { nodeId, files: [kit] });
    const fill = async text => {
      await evaluate("document.querySelector('#sr-pin').select();true");
      await page("Input.insertText", { text });
    };
    await fill(kitHash);
    await click(".sr-import button", "Check and open");
    await until("kit reopened", async () => await current() === "CHECKOUT-71");
    await fill("0".repeat(64));
    assert.equal(await current(), undefined);
    await click(".sr-import button", "Check and open");
    await until("mismatch", () => evaluate("document.querySelector('.sr-message')?.innerText.includes('Digest mismatch')"));
    await fill(kitHash);
    await evaluate("window.readOriginal=File.prototype.arrayBuffer;File.prototype.arrayBuffer=function(){"
      + "return new Promise(r=>window.finish=()=>r(window.readOriginal.call(this)))};true");
    await click(".sr-import button", "Check and open");
    await until("reading local file", () => evaluate("typeof window.finish==='function'"));
    await fill("e".repeat(64));
    await evaluate("File.prototype.arrayBuffer=window.readOriginal;window.finish();true");
    await delay(300);
    assert.equal(await current(), undefined);
    assert.deepEqual(server.requests, []);
    assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
    t.diagnostic("RPF-389 " + JSON.stringify({ kitHash, dossier: digest(bytes), pending: 4, withheld: "CATALOG-75",
      paths: ["recompute", "wrong-file", "input-changed"], provider: 0 }));
  });

async function selectEvidenceFiles(tab, target, files) {
  const { root: tree } = await tab.page("DOM.getDocument");
  const { nodeId } = await tab.page("DOM.querySelector", { nodeId: tree.nodeId, selector: target });
  // Directory enumeration can finish after CDP returns. A prior selection keeps the button
  // enabled, even when its files belong to a different folder. Wait for this change.
  const directory = await tab.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(target)});
    if (!input.hasAttribute("webkitdirectory")) return false;
    window.evidenceFolderPaths = null;
    input.addEventListener("change", e => {
      window.evidenceFolderPaths = Array.from(e.target.files, f => f.webkitRelativePath);
    }, { once: true });
    return true;
  })()`);
  if (directory) assert.equal(files.length, 1);
  await tab.page("DOM.setFileInputFiles", { nodeId, files });
  if (directory) {
    const prefix = basename(files[0]) + "/";
    const paths = await until("selected " + prefix, () => tab.evaluate("window.evidenceFolderPaths"));
    assert.ok(paths.length && paths.every(path => path.startsWith(prefix)), "Expected files from " + prefix);
  }
}

test("a copied batch ZIP remains verifiable from the workbench and a new process", { timeout: 90000 }, async t => {
  const scope = process.env.RPF209_SCRATCH_TASK ?? "rpf-328";
  const { build, scratch, downloads } = await browserScratch(scope);
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const py = (name, options, wanted) => {
    const invoked = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", name, ...options]);
    assert.equal(invoked.exit, wanted, invoked.stdout + invoked.stderr);
    return invoked.stdout;
  };
  const check = (name, options, wanted) => JSON.parse(py("integrations.openjiuwen." + name, options, wanted));
  prepareEvidence(python, scratch, "completed");
  const investigation = join(scratch, "sender-report.json");
  const witness = join(scratch, "sender-witness.json");
  const reference = JSON.parse(py("integrations.jiuwenswarm.prepare_saved_request",
    [investigation, "--investigation-sha256", digest(await readFile(investigation)), "--witness", witness,
      "--witness-sha256", digest(await readFile(witness)), "--scope", scope, "--save-entry"], 0));
  const request = "received-batch-config";
  const intent = join(scratch, "config-intent.json");
  const handoff = join(scratch, "config-handoff.txt");
  await writeFile(intent, JSON.stringify({
    schema: "rpf-config-save-intent-v1",
    target: { sourceCommit: "b".repeat(40), jarSha256: "c".repeat(64), id: "d".repeat(32) },
    operation: { kind: "CONFIG_UPSERT", app: "fixture", env: "test", key: "locale",
      number: request, intentSha256: "a".repeat(64) },
    before: { version: 1, settingsSha256: "1".repeat(64) },
    desired: { version: 2, settingsSha256: "2".repeat(64) },
  }));
  const note = py("runtime.runproof_runtime.effectwitness.competition_agent_investigate",
    ["config-save", intent, "--request", request, "--intent-sha256", digest(await readFile(intent)), "--print-handoff"], 2);
  await writeFile(handoff, note + "\n");
  const config = JSON.parse(py("integrations.jiuwenswarm.prepare_config_save",
    [handoff, intent, "--handoff-sha256", digest(await readFile(handoff)), "--scope", scope, "--save-entry"], 0));
  const flags = [];
  for (const selected of [reference, config]) {
    const entry = join(selected.cwd, "entry.json");
    flags.push("--entry", entry, digest(await readFile(entry)));
  }
  const report = join(scratch, "batch-report.json");
  const baseline = check("review_batch", [...flags, "--save-report", report], 2);
  assert.equal(baseline.checked, 2);
  const pending = [{ tool: "inspect_config_save", request_id: request }];
  assert.deepEqual(baseline.manual_review, pending);
  const outgoing = join(scratch, "prepared evidence");
  const index = check("batch_handoff", ["create", outgoing, "--report", report, "--report-sha256",
    baseline.report.sha256, ...flags], 2).handoff.index_sha256;
  const archive = join(scratch, "send.zip");
  const copiedZip = join(scratch, "receipt copy.zip");
  const received = join(scratch, "new recipient");
  check("batch_archive", ["pack", outgoing, "--archive", archive, "--index-sha256", index], 0);
  await cp(archive, copiedZip);
  const checked = check("batch_archive", ["unpack", received, "--archive", copiedZip, "--index-sha256", index], 2);
  const records = join(received, "review.json");
  assert.deepEqual(await readFile(records), await readFile(report));
  assert.deepEqual(checked.manual_review, pending);
  assert.equal(digest(await readFile(join(received, "case-01", "witness.json"))), digest(await readFile(witness)));

  const server = await serveFixture(t, build, new Map());
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await tab.page("Page.addScriptToEvaluateOnNewDocument", { source: "localStorage.setItem('runproof.locale','en-US');" });
  await tab.visit(server.origin + "/effectwitness/workbench#wb-batch");
  const panel = ".wb-batch";
  const matches = text => tab.evaluate(`document.querySelector('${panel}')?.innerText.includes(${JSON.stringify(text)})`);
  await until("batch review area", () => matches("Open a saved batch review"));
  await tab.evaluate("document.querySelector('.wb-batch > label input').click();true");
  for (const [selector, file] of [["#wb-batch-file", records], ["#wb-batch-index", join(received, "index.json")]]) {
    const { root: tree } = await tab.page("DOM.getDocument");
    const { nodeId } = await tab.page("DOM.querySelector", { nodeId: tree.nodeId, selector });
    await tab.page("DOM.setFileInputFiles", { nodeId, files: [file] });
  }
  await tab.evaluate("document.querySelector('#wb-batch-pin').focus();true");
  await tab.page("Input.insertText", { text: index });
  await tab.click(panel + " button", "Open report");
  await until("both fingerprints match", () => matches("Index and report fingerprints matched"));
  await until("the original request is visible", () => matches(request));
  await tab.evaluate("document.querySelector('.wb-batch-result > label input').click();true");
  assert.equal(await tab.evaluate("document.querySelectorAll('.wb-batch-rows li').length"), 1);
  await tab.click(".wb-batch-command summary", "Recheck the original evidence in the terminal");
  const command = await tab.copy("Copy the batch verification command", ".wb-batch-command button");
  assert.ok(command.includes(index));
  const execute = folder => verifyCopiedCommand(pwsh, python, { fixtureFolder: folder },
    "function Read-Host { param($Prompt) return $fixtureFolder }\n" + command);
  const accepted = execute(received);
  assert.equal(accepted.exit, 2, accepted.stdout + accepted.stderr);
  assert.deepEqual(JSON.parse(accepted.stdout), checked);
  const changed = join(scratch, "modified recipient");
  await cp(received, changed, { recursive: true });
  const replacedWitness = join(changed, "case-01", "witness.json");
  await writeFile(replacedWitness, Buffer.concat([await readFile(replacedWitness), Buffer.from("\n")]));
  const rejected = execute(changed);
  assert.equal(rejected.exit, 3, rejected.stdout + rejected.stderr);
  assert.deepEqual(JSON.parse(rejected.stdout), { status: "REJECTED", reason: "BATCH_HANDOFF_FILE_DIGEST_MISMATCH" });
  await tab.evaluate("document.querySelector('#wb-folder-mode').click();true");
  await tab.evaluate("document.querySelector('#wb-batch-pin').focus();true");
  await tab.page("Input.insertText", { text: index });
  const hasConnector = () => tab.evaluate("!!document.querySelector('.wb-workswarm')");
  assert.equal(await hasConnector(), false);
  for (const [directory, expected] of [[received, "Files checked"], [changed, "File mismatch case-01/witness.json"]]) {
    await selectEvidenceFiles(tab, "#wb-folder", [directory]);
    await until("folder is selected", () => tab.evaluate("!document.querySelector('.wb-batch-inputs button').disabled"));
    await tab.click(panel + " button", "Open report");
    await until(expected, () => matches(expected));
    assert.equal(await hasConnector(), directory === received);
    if (directory === received) {
      await tab.click(".wb-workswarm summary", "Review this folder in WorkSwarm");
      const setup = await tab.copy("Copy setup command", ".wb-workswarm button");
      assert.ok(setup.includes(index) && !setup.includes(received));
      const register = folder => verifyCopiedCommand(pwsh, python, { mcpPython: python, picked: folder },
        "function Read-Host { param($Prompt) return $picked }\n" + setup + " --scope " + scope);
      const saved = register(received);
      assert.equal(saved.exit, 0, saved.stdout + saved.stderr);
      const server = JSON.parse(saved.stdout).mcpServers["runproof-saved-batch"];
      assert.deepEqual(server.args.slice(3, 7), ["--handoff-directory", received, "--index-sha256", index]);
      const bytes = await readFile(join(server.env.HOME, "workswarm.json"));
      assert.deepEqual(JSON.parse(bytes), JSON.parse(saved.stdout));
      assert.ok(saved.stderr.includes(digest(bytes)));
      const refused = register(changed);
      assert.equal(refused.exit, 3, refused.stderr);
      assert.ok(refused.stderr.includes("BATCH_HANDOFF_FILE_DIGEST_MISMATCH"));
      console.log("RPF361_DESKTOP_OK saved=true changed_refused=true");
      const selectCommand = async (action, label) => {
        await tab.evaluate(`(() => {
          const picker = document.querySelector(".wb-workswarm select");
          picker.value = "${action}";
          picker.dispatchEvent(new Event("change", {bubbles: true}));
        })()`);
        await until("new action clears the copied state", () => tab.evaluate("!document.querySelector('.wb-workswarm [role=status]')"));
        const command = await tab.copy(label, ".wb-workswarm button");
        assert.ok(command.includes(index) && !command.includes(received) && !command.includes(server.env.HOME));
        return command;
      };
      const inspect = await selectCommand("check", "Copy settings check");
      const rebind = await selectCommand("rebind", "Copy rebuild command");
      const reconnect = await selectCommand("reconnect", "Copy reconnection test");
      assert.ok(reconnect.includes("--reconnect --connector") && reconnect.includes("--summary en-US"));
      const savedPath = join(server.env.HOME, "workswarm.json");
      const checkBinding = (command, folder, pin = digest(bytes)) => verifyCopiedCommand(pwsh, python,
        { mcpPython: python, picked: folder, settings: savedPath, digest: pin },
        "$answers = [System.Collections.Queue]::new()\n$answers.Enqueue($picked)\n$answers.Enqueue($settings)\n" +
        "$answers.Enqueue($digest)\nfunction Read-Host { param($Prompt) return $answers.Dequeue() }\n" + command + " --scope " + scope);
      const same = checkBinding(inspect, received);
      assert.equal(same.exit, 2, same.stderr);
      assert.equal(JSON.parse(same.stdout).status, "CONNECTOR_CURRENT");
      const other = checkBinding(inspect, outgoing);
      assert.equal(other.exit, 3);
      assert.deepEqual(JSON.parse(other.stdout).changes, ["RECEIVED_DIRECTORY_CHANGED"]);
      assert.equal(checkBinding(rebind, outgoing, "0".repeat(64)).exit, 3);
      const foreign = checkBinding(rebind.replace(index, "0".repeat(64)), outgoing);
      assert.equal(foreign.exit, 3);
      assert.ok(foreign.stderr.includes("CONNECTOR_BATCH_MISMATCH"));
      assert.equal(checkBinding(rebind, changed).exit, 3);
      const moved = checkBinding(rebind, outgoing);
      assert.equal(moved.exit, 2, moved.stderr);
      assert.equal(JSON.parse(moved.stdout).status, "CONNECTOR_REBUILT");
      assert.deepEqual(JSON.parse(moved.stdout).manual_review, pending);
      assert.deepEqual(await readFile(savedPath), bytes);
      await tab.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 850, deviceScaleFactor: 1, mobile: false });
      await until("desktop commands fit", () => tab.evaluate(`(() => {
        const box = document.querySelector(".wb-workswarm");
        return innerWidth === 390 && box.clientWidth > 0 && box.scrollWidth <= box.clientWidth + 1;
      })()`));
      await tab.page("Emulation.clearDeviceMetricsOverride");
      await tab.evaluate("document.querySelector('#wb-batch-pin').select();true");
      await tab.page("Input.insertText", { text: "0".repeat(64) });
      await until("editing the index removes the desktop commands", async () => !await hasConnector());
      await tab.evaluate("document.querySelector('#wb-batch-pin').select();true");
      await tab.page("Input.insertText", { text: index });
      console.log("RPF362_TRANSFER_OK offline_only=true original_preserved=true");
    }
  }
  assert.ok(!await matches("Files checked"));
  console.log("RPF346_FOLDER_OK changed_copy_refused=true");
  async function switchInput(selector, directory) {
    await tab.evaluate("document.querySelector('#wb-folder-mode').click();true");
    assert.deepEqual(await tab.evaluate(`(() => {
      const picker = document.querySelector('${selector}');
      return [picker.hasAttribute('webkitdirectory'), picker.files.length, document.querySelector('#wb-batch-pin').value,
        document.querySelector('.wb-batch-inputs button').disabled, !!document.querySelector('.wb-batch-result')];
    })()`), [directory, 0, "", true, false]);
  }
  await switchInput("#wb-batch-file", false);
  const { root: fresh } = await tab.page("DOM.getDocument");
  const selected = await tab.page("DOM.querySelector", { nodeId: fresh.nodeId, selector: "#wb-batch-file" });
  await tab.page("DOM.setFileInputFiles", { nodeId: selected.nodeId, files: [records] });
  await tab.evaluate("document.querySelector('#wb-batch-pin').focus();true");
  await tab.page("Input.insertText", { text: digest(await readFile(records)) });
  await tab.click(panel + " button", "Open report");
  await until("open a single file after leaving the folder", () => matches(request));
  assert.equal(await hasConnector(), false);
  await switchInput("#wb-folder", true);
  console.log("RPF353_MODE_OK returned_to_file=true retained_files=0");
  const manual = join(scratch, "receipt.json");
  const receipt = check("manual_receipt", ["create", received, "--index-sha256", index, "--receipt", manual, "--request",
    pending[0].tool, request], 2);
  const retained = check("manual_receipt", ["verify", received, "--index-sha256", index, "--receipt", manual,
    "--receipt-sha256", receipt.receipt.sha256], 2);
  assert.deepEqual(retained.manual_review, pending);
  assert.equal(retained.receipt.status, "VERIFIED");
  // The second directory has the same unresolved save. Accepting it must not imply success.
  const comparison = join(scratch, "request comparison.json");
  const inputs = ["--before-handoff", outgoing, index, "--after-handoff", received, index];
  const saved = check("compare_saved_batches", [...inputs, "--save-comparison", comparison], 2);
  async function chooseAndPin(selector, file, field, pin) {
    const { root: doc } = await tab.page("DOM.getDocument");
    const { nodeId } = await tab.page("DOM.querySelector", { nodeId: doc.nodeId, selector });
    await tab.page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await tab.evaluate(`document.querySelector('${field}').focus();true`);
    await tab.page("Input.insertText", { text: pin });
  }
  await chooseAndPin("#wb-comparison-file", comparison, "#wb-comparison-pin", saved.report.sha256);
  await tab.click(".wb-comparison > .wb-batch-inputs button", "Open comparison");
  await tab.click(".wb-comparison .wb-receipt > summary", "Track an earlier handoff receipt");
  await chooseAndPin("#wb-earlier-receipt", manual, "#wb-earlier-receipt-pin", retained.receipt.sha256);
  await tab.click(".wb-comparison .wb-receipt button", "Check receipt");
  const group = ".wb-queue [data-group=recorded]";
  await until("recorded hold", () => tab.evaluate(`!!document.querySelector('${group}')`));
  await tab.evaluate(`document.querySelector('${group}').click();true`);
  const selectedCase = ".wb-comparison .wb-batch-rows > li";
  await until("one pending case", () => tab.evaluate(`document.querySelectorAll('${selectedCase}').length === 1`));
  await tab.click(".wb-timeline > summary", "Investigation timeline and sources");
  await tab.click(".wb-request-command summary", "Recheck this request from originals");
  const single = await tab.copy("Copy request investigation command", ".wb-request-command button");
  assert.ok(single.includes(retained.receipt.sha256) && single.includes(saved.report.sha256));
  const recomputed = verifyCopiedCommand(pwsh, python, { manual, outgoing, received, comparison },
    "$queue = [System.Collections.Queue]::new()\n" +
    "$manual,$outgoing,$received,$comparison | ForEach-Object { $queue.Enqueue($_) }\n" +
    "function Read-Host { param($Prompt) return $queue.Dequeue() }\n" + single);
  assert.equal(recomputed.exit, 2, recomputed.stdout + recomputed.stderr);
  const history = JSON.parse(recomputed.stdout).investigation;
  assert.equal(history.cases.length, 1);
  assert.equal(history.cases[0].request_id, request);
  assert.equal(history.cases[0].action, "MANUAL_REVIEW_NO_REPLAY");
  assert.equal(history.cases[0].receipt, "RECORDED");
  assert.equal(history.queue.recorded_pending, 1);
  await tab.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await until("request command fits", () => tab.evaluate(`innerWidth === 390 && (() => {
    const panel = document.querySelector(".wb-comparison"); return panel.scrollWidth <= panel.clientWidth + 1;
  })()`));
  for (const field of ["#wb-earlier-receipt-pin", "#wb-comparison-pin"]) {
    await tab.evaluate(`document.querySelector('${field}').select();true`);
    await tab.page("Input.insertText", { text: "0".repeat(64) });
    await until("receipt cleared", () => tab.evaluate(`!document.querySelector('.wb-comparison').textContent.includes('${retained.receipt.sha256}')`));
  }
  assert.equal(await tab.evaluate("!!document.querySelector('.wb-timeline')"), false);
  console.log("RPF372_HISTORY_OK recorded=1 held=1 stale_cleared=true");
  assert.deepEqual(server.requests, []);
  assert.deepEqual(tab.events.filter(event => event.method === "ExternalRequest"), []);
  const result = { cases: 2, manual: 1, index, report_sha256: checked.handoff.report_sha256,
    terminal_exits: [accepted.exit, rejected.exit], receipt_sha256: retained.receipt.sha256, provider: 0, network: 0 };
  await writeFile(join(scratch, "batch-browser.json"), JSON.stringify(result, null, 2));
  t.diagnostic("RPF-328 " + JSON.stringify(result));
});

test("the browser checks ConfigCenter evidence through the original verifier and discards old results", { timeout: 90000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-259");
  const python = executable("RPF209_PYTHON");
  const state = (version, digit) => ({ version, settingsSha256: digit.repeat(64) });
  const operation = { app: "fixture", env: "test", key: "配置", number: "saved-config-1",
    kind: "CONFIG_UPSERT", intentSha256: "a".repeat(64) };
  const target = { sourceCommit: "b".repeat(40), jarSha256: "c".repeat(64), id: "d".repeat(32) };
  const intentDoc = { schema: "rpf-config-save-intent-v1", target, operation, before: state(1, "1"), desired: state(2, "2") };
  const snapshotDoc = { schema: "rpf-config-save-snapshot-v1", target, operation, current: state(3, "3"),
    originalHistory: state(2, "2"), historyCount: 2, namespaceRevision: 3,
    receipt: { status: "MATCHING_RECEIPT", result: state(2, "2") } };
  const make = async (name, data) => {
    const file = join(scratch, name + ".json");
    await writeFile(file, JSON.stringify(data, null, 2) + "\r\n");
    return readEvidence(file);
  };
  const intent = await make("原意图", intentDoc);
  const snapshot = await make("read-only snapshot", snapshotDoc);
  const otherOperation = { ...operation, number: "other-config" };
  const otherIntent = await make("another intent", { ...intentDoc, operation: otherOperation });
  const other = await make("another request", { ...snapshotDoc, operation: otherOperation });
  const missingReceipt = await make("missing receipt", { ...snapshotDoc, receipt: null });
  const rollback = await make("rollback", { ...snapshotDoc, receipt: null, current: intentDoc.before,
    originalHistory: null, historyCount: 0, namespaceRevision: 0,
    rollback: { kind: "FIXTURE_RECEIPT_COMPLETION_REJECTED", httpStatus: 500, serverLogSha256: "e".repeat(64) } });
  const oversized = await make("too large", "x".repeat(32768));
  const fixture = await startConfigSavePage(t, scratch, python);
  const { browser, page, evaluate, click, visit, events } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  const panel = "#ca-config-save";
  await page("Page.addScriptToEvaluateOnNewDocument", { source: `
    window.verificationCalls = [];
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = async (path, init) => {
      if (init?.method !== "POST") return fetchOriginal(path, init);
      const held = window.holdConfigReply;
      window.holdConfigReply = false;
      verificationCalls.push({path, body: JSON.parse(init.body)});
      const response = await fetchOriginal(path, init);
      if (!held) return response;
      const data = await response.arrayBuffer();
      return new Promise(resolve => {
        window.deliverConfigReply = () => {
          const copy = new Response(data, {status: response.status});
          const readJson = copy.json.bind(copy);
          copy.json = async () => {
            const value = await readJson();
            window.heldConfigReplyRead = true;
            return value;
          };
          resolve(copy);
        };
      });
    };` });
  await visit(fixture.origin + route);
  await until("the initial session lookup finishes", () => evaluate(
    "Boolean(document.querySelector('#ca-config-save')) && !document.querySelector('.competition-agent').innerText.includes('Looking up the session.')"));
  await click(panel + " summary", "Check a ConfigCenter save");
  await until("the ConfigCenter file fields are open", () => evaluate("document.querySelector('#ca-config-save').open"));
  const select = name => panel + ' input[name="' + name + '"]';
  async function pick(name, file) {
    const { root: tree } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: tree.nodeId, selector: select(name) });
    await page("DOM.setFileInputFiles", { nodeId, files: [file.file] });
  }
  async function fill(name, value) {
    await evaluate("(() => {const input=document.querySelector(" + JSON.stringify(select(name))
      + ");input.focus();input.select();return true})()");
    await page("Input.insertText", { text: value });
    assert.equal(await evaluate("document.querySelector(" + JSON.stringify(select(name)) + ").value"), value);
  }
  const text = () => evaluate("document.querySelector('#ca-config-save form').innerText");
  const versions = () => evaluate("[...document.querySelectorAll('#ca-config-save dd')].map(x=>x.textContent)");
  const calls = () => evaluate("verificationCalls.length");
  const submit = () => click(panel + " button", "Verify configuration evidence");
  const expectText = expected => until(expected, async () => (await text()).includes(expected));
  async function useSnapshot(file, sha = file.hash) {
    await pick("snapshot", file);
    await fill("snapshotSha", sha);
  }
  const assertions = [];
  async function outcome(label, expected, expectedVersions = null) {
    await submit();
    await expectText(expected);
    if (expectedVersions) assert.deepEqual(await versions(), expectedVersions);
    assertions.push(label);
  }
  await fill("requestNumber", operation.number);
  await pick("intent", intent);
  await fill("intentSha", intent.hash.toUpperCase());
  await useSnapshot(snapshot);
  await outcome("saved", "Save confirmed", ["1", "2", "3"]);
  await expectText("Only the description might have changed.");
  const first = await evaluate("verificationCalls[0]");
  assert.equal(first.path, api + "/config-save/verify");
  assert.deepEqual(first.body, { requestNumber: operation.number,
    intent: { bytes: intent.bytes.toString("base64"), sha256: intent.hash },
    snapshot: { bytes: snapshot.bytes.toString("base64"), sha256: snapshot.hash } });

  await fill("requestNumber", "not-the-request");
  assert.deepEqual(await versions(), []);
  await outcome("wrong request", "The intent has a different request number.");
  await fill("requestNumber", operation.number);
  await useSnapshot(other);
  await outcome("other snapshot", "The snapshot belongs to a different configuration request.", ["1", "Unverified", "Unverified"]);
  assert.equal(await evaluate("document.querySelectorAll('#ca-config-save .ca-settings').length"), 0);
  await useSnapshot(snapshot, "0".repeat(64));
  await outcome("wrong digest", "The file does not match the trusted SHA-256.");
  await useSnapshot(oversized);
  const before = await calls();
  await outcome("file limit", "Each file may be at most 32 KiB.");
  assert.equal(await calls(), before);
  await useSnapshot(missingReceipt);
  await outcome("missing receipt", "The snapshot has no receipt for this request.", ["1", "Unverified", "3"]);
  await expectText("the save remains unconfirmed.");
  assert.ok((await text()).includes("pause further writes"));
  assert.ok(!(await text()).includes("close this investigation"));
  await useSnapshot(rollback);
  await outcome("rollback", "Rollback confirmed", ["1", "None", "1"]);
  assert.ok((await text()).includes("close this investigation"));
  assert.ok((await text()).includes("Any further write requires separate approval."));

  await useSnapshot(snapshot);
  await evaluate("window.holdConfigReply = true");
  await submit();
  await until("first verification result is held", () => evaluate("typeof deliverConfigReply === 'function'"));
  await click(panel + " button", "Remove snapshot");
  assert.equal(await evaluate("document.activeElement.name"), "snapshot");
  await outcome("missing snapshot", "The read-only snapshot is missing.", ["1", "Unverified", "Unverified"]);
  assert.ok((await text()).includes("pause further writes"));
  assert.ok(!(await text()).includes("close this investigation"));
  await evaluate("deliverConfigReply();true");
  await until("held result was read", () => evaluate("heldConfigReplyRead === true"));
  assert.deepEqual(await versions(), ["1", "Unverified", "Unverified"]);
  assert.equal(await evaluate("document.querySelectorAll('#ca-config-save .ca-settings').length"), 0);
  await fill("requestNumber", otherOperation.number);
  await pick("intent", otherIntent);
  await fill("intentSha", otherIntent.hash);
  await useSnapshot(other);
  await outcome("switched request", "Save confirmed", ["1", "2", "3"]);
  assert.ok((await text()).includes(otherOperation.number));
  assert.ok(!(await text()).includes(operation.number));
  for (const width of [390, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('#ca-config-save').scrollWidth <= document.querySelector('#ca-config-save').clientWidth"), width);
  }
  await click(panel + " button", "Clear configuration evidence");
  assert.deepEqual(await versions(), []);
  assert.equal(await evaluate("document.querySelector('#ca-config-save input[type=file]').files.length"), 0);
  assert.equal(events.filter(event => event.method === "ExternalRequest").length, 0);
  const paths = await evaluate("verificationCalls.map(call=>call.path)");
  assert.ok(paths.every(path => path === api + "/config-save/verify"));
  await browser.close();
  await fixture.close();
  const check = run(python, ["-E", "-S", "-B", "-m", "runtime.runproof_runtime.effectwitness.competition_agent_investigate",
    "config-save", "--request", operation.number, intent.file, "--intent-sha256", intent.hash,
    "--snapshot", snapshot.file, "--snapshot-sha256", snapshot.hash]);
  assert.equal(check.exit, 0, check.stderr);
  console.log("RPF274_CONFIG_SAVE_GUIDANCE_OK rollback=close unknown=pause");
  assert.deepEqual(JSON.parse(check.stdout), { status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH",
    requestNumber: operation.number, originalVersion: 2, currentVersion: 3 });
  for (const file of [intent, snapshot, otherIntent, other, missingReceipt, rollback]) {
    const after = await readEvidence(file.file);
    assert.equal(after.hash, file.hash);
    assert.equal(after.mtime, file.mtime);
  }
  const receipt = { browser: browser.product, assertions, posts: paths.length, terminalExit: check.exit,
    widths: [390, 1280], externalRequests: 0 };
  await writeFile(join(scratch, "config-save-browser.json"), JSON.stringify(receipt, null, 2));
  t.diagnostic("RPF-259 " + JSON.stringify(receipt));
});

test("refund question separates the note from the original and rechecks the downloaded result", { timeout: 70000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-616");
  const python = executable("RPF209_PYTHON");
  const web = await startConfigSavePage(t, scratch, python);
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  await checkRefundQuestion(t, { tab, until, web, run, python, scratch, route, digest, api });
  await tab.browser.close();
  await web.close();
});

test("recorded inquiry checks the exact request and preserves both decisions after recovery", { timeout: 70000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-604");
  const python = executable("RPF209_PYTHON");
  const web = await startConfigSavePage(t, scratch, python);
  const { page, events, visit, evaluate, click, download, browser } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  await page("Network.enable");
  // Only the real checkout verifier is needed. Do not contact a business gateway.
  await page("Network.setBlockedURLs", { urls: [web.origin + api + "/capability"] });
  await page("Page.addScriptToEvaluateOnNewDocument", { source: `{
    const load = window.fetch;
    const gate = Promise.withResolvers();
    window.finishStatus = gate.resolve;
    window.fetch = async (input, init) => {
      if (new URL(input.url ?? input, location.href).pathname === ${JSON.stringify(api + "/capability")}) {
        await gate.promise;
      }
      return load(input, init);
    };
  }` });
  await visit(web.origin + route);
  const top = () => evaluate("document.querySelector('#ca-config-save > summary').getBoundingClientRect().top");
  await until("inquiry actions reserved", () => evaluate("document.querySelectorAll('.iq-launch button:disabled').length === 4"));
  const initial = await top();
  await evaluate("document.querySelector('.iq-launch button').click(); true");
  assert.equal(await evaluate("!!document.querySelector('#iq-desk')"), false);
  await evaluate("finishStatus(); true");
  await until("checkout inquiry button", () => evaluate("!!document.querySelector('.iq-launch button:enabled')"));
  assert.ok(Math.abs(await top() - initial) <= 1, "read-only controls must keep the same place");
  await evaluate("document.querySelector('.iq-launch button').click(); true");
  const has = text => until(text, () => evaluate("document.querySelector('#iq-desk')?.innerText.includes("
    + JSON.stringify(text) + ")"));
  const change = async (pos, value) => evaluate("(() => {const select=document.querySelectorAll('.iq-filter select')["
    + pos + "];select.value=" + JSON.stringify(value)
    + ";select.dispatchEvent(new Event('change',{bubbles:true}));return select.value})()");
  const pin = () => evaluate("document.querySelector('.iq-file code')?.textContent");
  await has("Other request, excluded");
  await change(1, "original");
  await has("Trial 11 ·");
  await has("Unsupported proposal blocked");
  const wrong = await pin();
  const rebuild = await evaluate("document.querySelector('.iq-rebuild').textContent");
  assert.equal(rebuild, "python -E -S -B -X utf8 -m demo.compare_inquiries --paired export --trial 11 "
    + "--expect-ticket-sha256 " + wrong + " --out .local/trial-" + wrong.slice(0, 12));
  const output = join(scratch, "rebuild");
  const rebuilt = run(python, [...rebuild.split(" ").slice(1, -1), output]);
  assert.equal(rebuilt.exit, 0, rebuilt.stderr);
  assert.equal(digest(await readFile(join(output, "ticket.json"))), wrong);
  await change(1, "indexed");
  await has("Investigator stopped");
  assert.notEqual(await pin(), wrong);
  await click(".iq-index summary", "Row index at proposal time");
  await has("Matching references · 0");
  await has("Other request rows · 1");
  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await evaluate("document.querySelector('.iq-score').open=true");
  await has("false clearances 0");
  assert.ok(await evaluate("document.querySelector('#iq-desk').scrollWidth<=document.querySelector('#iq-desk').clientWidth"));
  await change(0, "missing");
  await has("Obtain the original with the registered digest.");
  const missing = await pin();
  await click(".iq-example button", "Try a re-export");
  await has("Digest mismatch.");
  assert.equal(await pin(), missing);
  await click(".iq-example button", "Restore original");
  await has("Current · 2 · Refund booked");
  assert.equal(await evaluate("!!document.querySelector('.iq-rebuild')"), false);
  await has("Previous · 1 · Pause for human review");
  const restored = await pin();
  assert.notEqual(restored, missing);
  const identity = await evaluate("document.querySelector('.iq-disposition code').textContent");
  const filename = "runproof-" + identity + "-" + restored.slice(0, 10) + ".json";
  const file = await download("Download complete ticket", filename, restored, 0, filename, ".iq-file button");
  const result = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "demo.investigate", "check",
    "--ticket", file, restored]);
  assert.equal(result.exit, 0, result.stderr || result.stdout);
  const report = JSON.parse(result.stdout);
  assert.equal(report.revisions, 2);
  assert.equal(report.handoff.status, "ledger_confirmed");
  assert.equal(report.new_model_execution, false);
  const urls = events.filter(e => e.method === "Network.responseReceived")
    .map(e => e.params.response.url).filter(url => url.startsWith(web.origin + api + "/"));
  assert.deepEqual(urls, Array(6).fill(web.origin + api + "/inquiry/verify"));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  await web.close();
  t.diagnostic("RPF-604 wrong receipt blocked, indexed proposal paused, re-export rejected, restored ticket replayed");
});

test("configuration ticket checks the registered captures before recovering a receipt", { timeout: 70000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-626");
  const python = executable("RPF209_PYTHON");
  const web = await startConfigSavePage(t, scratch, python);
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  await checkConfigHistory({ t, scratch, python, web, tab, run, route, api, until, digest });
  await tab.browser.close();
  await web.close();
});

test("shift handoff retains opposing tickets and sends the exact downloaded batch to the CLI", { timeout: 70000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-605");
  const python = executable("RPF209_PYTHON");
  const web = await startConfigSavePage(t, scratch, python);
  const { page, events, visit, evaluate, click, copy, download, browser } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  await page("Network.enable");
  await page("Network.setBlockedURLs", { urls: [web.origin + api + "/capability"] });
  await visit(web.origin + route);
  const hit = async selector => until(selector, () => evaluate("(() => {const el=document.querySelector("
    + JSON.stringify(selector) + ");if(!el||el.disabled)return false;el.click();return true;})()"));
  const has = text => until(text, () => evaluate("document.querySelector('#shift-desk')?.innerText.includes("
    + JSON.stringify(text) + ")"));
  await hit(".sh-launch");
  await has("Incomplete transfer");
  await has("Proposal blocked");
  await hit("[data-case='Q6']");
  await has("Files are missing.");
  await hit("[data-action='finish']");
  await has("All received, review needed");
  await has("New holds 1");
  await has("Resolved locally 1");
  await has("Transaction outcomes disagree");
  assert.equal(await evaluate("document.querySelector('.sh-queue button[aria-pressed=true]').dataset.case"), "Q3");
  for (const at of ["3.1.state", "7.1.state", "3.1.row1"])
    assert.ok(await evaluate("!!document.querySelector(" + JSON.stringify("[data-point='" + at + "']") + ")"));
  await hit("[data-case='Q4']");
  await has("Earlier copy");
  await has("Revision 2 · Refund booked");
  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await click(".sh-review > summary", "Check rollback advice and citations");
  await click("[data-action=audit]", "Find rollbacks with receipts");
  await has("Fully supported flags 3");
  assert.ok(await evaluate("document.querySelector('#shift-desk').scrollWidth<=document.querySelector('#shift-desk').clientWidth"));
  await click(".sh-transfer > summary", "Save register and batch");
  const [scope, pin] = await evaluate("[...document.querySelectorAll('.sh-dl code')].map(el=>el.innerText)");
  const filename = "runproof-batch-" + pin.slice(0, 10) + ".json";
  const file = await download("Download batch", filename, pin, 0, filename, "[data-action=batch]");
  const result = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "demo.shift", "check",
    "--batch", file, pin, "--register-pin", scope]);
  assert.equal(result.exit, 2, result.stderr || result.stdout);
  const report = JSON.parse(result.stdout);
  assert.equal(report.batch_sha256, pin);
  assert.deepEqual([report.registered, report.cases.length, report.pending, report.writes_authorized], [8, 6, 3, false]);
  const sheetPin = await evaluate("document.querySelector('[data-pin=worksheet]').textContent");
  const sheetName = "runproof-worksheet-" + sheetPin.slice(0, 10) + ".json";
  const sheet = await download("Get worksheet", sheetName, sheetPin, 0, sheetName, ".sh-review button");
  const masked = await readFile(sheet, "utf8");
  assert.equal(JSON.parse(masked).batch_sha256, pin);
  for (const item of report.cases) assert.ok(!masked.includes(item.key.split(":")[1]));
  await hit(".sh-coverage > summary");
  await click("[data-action=scope-example]", "Try a split example");
  await has("Absent from these registers");
  await hit("[data-variant=missing]");
  await has("Registered but missing.");
  await hit("[data-variant=other]");
  await has("Outside the roster");
  await hit("[data-variant=rollback]");
  await has("New across batches 1");
  await has("Batch 1 holds alone 0 · Batch 2 holds alone 0");
  for (const at of ["1.1.1.state", "2.1.1.state", "1.1.1.row1"])
    assert.ok(await evaluate("!!document.querySelector(" + JSON.stringify(".sh-cross [data-point='" + at + "']") + ")"));
  await hit(".sh-export > summary");
  const coveredPin = await evaluate("document.querySelector('[data-pin=coverage]').textContent");
  const coveredName = "runproof-coverage-" + coveredPin.slice(0, 10) + ".json";
  const covered = await download("Coverage report", coveredName, coveredPin, 0, coveredName, ".sh-export button");
  const cross = JSON.parse(await readFile(covered, "utf8"));
  assert.deepEqual([cross.status, cross.covered, cross.pending, cross.new_holds, cross.writes_authorized], ["REVIEW", true, 1, 1, false]);
  const downloaded = (label, kind, hash, selector = ".sh-export button") => {
    const name = "runproof-" + kind + "-" + hash.slice(0, 10) + ".json";
    return download(label, name, hash, 0, name, selector);
  };
  const replay = async (section, args, recordFile, hash) => {
    const cmd = ["-E", "-S", "-B", "-X", "utf8", "-m", "demo.shift", ...args, "--verify", recordFile, hash];
    const expected = ["python", ...cmd.map(x => isAbsolute(x) ? ".local/received/" + basename(x) : x)].join(" ");
    assert.equal(await evaluate("document.querySelector(" + JSON.stringify(section + " pre") + ").textContent"), expected);
    assert.equal(await copy("Copy verification command", section + " button"), expected);
    const checked = run(python, cmd);
    assert.equal(checked.exit, 2, checked.stderr || checked.stdout);
    const receipt = JSON.parse(checked.stdout);
    assert.deepEqual([receipt.record_matches, receipt.record_sha256, receipt.writes_authorized], [true, hash, false]);
    return receipt;
  };
  const roster = await downloaded("Roster", "roster", cross.roster_sha256);
  const [b1, b2] = cross.batches;
  const saved = await downloaded("Batch 1", "batch", b1.batch);
  const rolled = await downloaded("Batch 2", "batch", b2.batch);
  const joint = await replay(".sh-export", ["reconcile", "--roster", roster, cross.roster_sha256,
    "--batch", saved, b1.batch, "--register-pin", b1.register, "--also", rolled, b2.batch, b2.register], covered, coveredPin);
  assert.deepEqual([joint.received, joint.new_holds, joint.pending], [2, 1, 1]);
  assert.equal(await evaluate("document.querySelectorAll('.sh-dl code')[1].textContent"), pin);
  // Removing the first file must never render its previous digest next to the second name.
  await hit(".sh-desk [data-action=open]");
  const { packets, register } = JSON.parse(await readFile(file, "utf8"));
  const pair = [join(scratch, "a.json"), join(scratch, "b.json")];
  for (const [i, target] of pair.entries())
    await writeFile(target, JSON.stringify(packets[i]), { flag: "wx" });
  const { root: currentDom } = await page("DOM.getDocument");
  const input = await page("DOM.querySelector", { nodeId: currentDom.nodeId, selector: ".sh-form [name=tickets]" });
  await page("DOM.setFileInputFiles", { nodeId: input.nodeId, files: pair });
  const second = register.tickets[1];
  await until("both ticket previews", () => evaluate("document.querySelectorAll('.sh-picks code').length===2"));
  await evaluate(`(() => {
    const form = document.querySelector(".sh-form");
    window.stalePreview = false;
    const check = root => {
      for (const row of root.querySelectorAll(".sh-line")) {
        if (row.querySelector("bdi")?.textContent === "b.json" &&
            row.querySelector("code")?.textContent !== ${JSON.stringify(second)}) window.stalePreview = true;
      }
    };
    new MutationObserver(records => {
      check(form);
      // An effect can clear a stale list before the observer receives its queued mutations.
      for (const record of records) for (const node of record.removedNodes)
        if (node.nodeType === Node.ELEMENT_NODE) check(node);
    }).observe(form, { subtree: true, childList: true, characterData: true });
  })()`);
  await hit(".sh-picks button");
  await until("remaining digest", () => evaluate("document.querySelectorAll('.sh-picks code').length===1"
    + "&&document.querySelector('.sh-picks code')?.textContent===" + JSON.stringify(second)));
  assert.equal(await evaluate("window.stalePreview"), false);
  await hit(".sh-desk [data-action=open]");
  await hit("[data-action=review-example]");
  await has("Two of the ten requests");
  await hit("[data-action=audit]");
  await has("Unflagged but still held 2");
  await hit("[data-action=recheck-related]");
  await has("Supported after follow-up 6/7");
  await hit("[data-action=recheck-all]");
  await has("Supported after follow-up 7/7");
  await has("Business holds 9");
  await hit(".sh-audit-export > summary");
  const auditPin = await evaluate("document.querySelector('[data-pin=followup]').textContent");
  const auditName = "runproof-audit-" + auditPin.slice(0, 10) + ".json";
  const record = await download("Get follow-up record", auditName, auditPin, 0, auditName, "[data-action=follow-record]");
  const advice = JSON.parse(await readFile(record, "utf8"));
  assert.deepEqual([advice.partial_flags, advice.followup.complete, advice.followup.silent_holds, advice.pending,
    advice.provider_requests, advice.writes_authorized], [7, 7, ["Q7", "Q8"], 9, 0, false]);
  const group = await downloaded("Get this batch", "batch", advice.batch_sha256, ".sh-audit-export button");
  const reviewScope = await evaluate("document.querySelector('.sh-dl code').textContent");
  const review = await replay(".sh-audit-export", ["audit", "--batch", group, advice.batch_sha256,
    "--register-pin", reviewScope, "--follow-up", "all"], record, auditPin);
  assert.deepEqual(review.followup, advice.followup);
  await hit("[data-inspect=Q14]");
  await has("Above this ticket’s request by ¥0.01");
  await until("focus on the differing receipt", () => evaluate(
    "document.activeElement?.dataset.finding==='RECEIPT_MISMATCH' && !!document.activeElement.querySelector('[data-point=\"14.1.row1\"]')"));
  await hit("[data-silent=Q8]");
  await until("inspect silent hold", () => evaluate("document.querySelector('[data-case=Q8]').getAttribute('aria-pressed')==='true'"));
  assert.ok(await evaluate("document.querySelector('#shift-desk').scrollWidth<=document.querySelector('#shift-desk').clientWidth"));
  // The independent editor must also work without opening the batch or sending any new review request.
  await hit(".sh-launch");
  await hit(".sh-independent");
  await until("standalone worksheet", () => evaluate("!!document.querySelector('dialog[open] [name=worksheet]')"));
  const { root: dom } = await page("DOM.getDocument");
  const { nodeId } = await page("DOM.querySelector", { nodeId: dom.nodeId, selector: "[name=worksheet]" });
  await page("DOM.setFileInputFiles", { nodeId, files: [sheet] });
  await evaluate("document.querySelector('[name=worksheet-pin]').focus(); true");
  await page("Input.insertText", { text: sheetPin });
  await click(".sh-paper .sh-primary", "Check digest and open");
  await hit("[name='1.1.state']");
  await hit("[name='1.1.row1']");
  assert.equal(await evaluate("document.querySelectorAll('.sh-paper input:checked').length"), 2);
  assert.ok(await evaluate("document.querySelector('.sh-paper').scrollWidth<=document.querySelector('.sh-paper').clientWidth"));
  assert.ok(!await evaluate("!!document.querySelector('#shift-desk')"));
  const urls = events.filter(e => e.method === "Network.responseReceived")
    .map(e => e.params.response.url).filter(url => url.startsWith(web.origin + api + "/"));
  assert.deepEqual(urls, Array(12).fill(web.origin + api + "/inquiry/verify"));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  await web.close();
  t.diagnostic("RPF-605 8 tickets, 6 requests, 3 holds, 0 business POSTs, exact batch verified offline, standalone worksheet read locally");
  t.diagnostic("RPF-606 split saves 0+0 to 1 hold, 6/7 then 7/7 supported, 2 unflagged holds, all 9 retained");
});

test("shift continuity keeps an earlier hold and accepts only requested evidence", { timeout: 70000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-607");
  const python = executable("RPF209_PYTHON");
  const web = await startConfigSavePage(t, scratch, python);
  const { page, events, visit, evaluate, click, copy, download, browser } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  await page("Network.enable");
  await page("Network.setBlockedURLs", { urls: [web.origin + api + "/capability"] });
  const fixture = run(python, ["-E", "-S", "-B", "-X", "utf8", "-c", `
from pathlib import Path
import sys
from ci.test_shift_split import colliding_revision, complete_example
from integrations.openjiuwen.inquiry import roster_example, shift, ticket
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical
spec, files = roster_example.exercise()
batch = shift.review_example()
good = ticket.issue(sample("mixed", 923), previous=batch["packets"][6])
other = next(sample("success", n) for n in range(1220, 1270) if sample("success", n)["request"]["value"] == 3000)
full, first_revision, next_revision = complete_example()
sibling = ticket.issue(sample("success", 924), previous=full["packets"][7])
for name, data in [("small", spec | {"items": spec["items"][:1]}), ("saved", files["saved"]),
                   ("good", good), ("wrong", ticket.issue(other)),
                   ("full", full), ("full-receipt", first_revision), ("full-state", next_revision),
                   ("full-collision", colliding_revision(full)),
                   ("older-state", full["packets"][7]), ("sibling-state", sibling)]:
    with (Path(sys.argv[1]) / (name + ".json")).open("xb") as stream:
        stream.write(canonical(data))
`, scratch]);
  assert.equal(fixture.exit, 0, fixture.stderr);
  const file = name => join(scratch, name + ".json");
  const setFiles = async (selector, files) => {
    const { root: dom } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: dom.nodeId, selector });
    assert.ok(nodeId, selector);
    await page("DOM.setFileInputFiles", { nodeId, files });
  };
  const fill = async (name, value) => {
    await evaluate(`(() => {const el=document.querySelector('[name="${name}"]');el.focus();el.select();return true})()`);
    await page("Input.insertText", { text: value });
  };
  const hit = async selector => until(selector, () => evaluate("(() => {const el=document.querySelector("
    + JSON.stringify(selector) + ");if(!el||el.disabled)return false;el.click();return true;})()"));
  const has = text => until(text, () => evaluate("document.querySelector('#shift-desk')?.innerText.includes("
    + JSON.stringify(text) + ")"));
  const savedPin = digest(await readFile(file("saved")));
  const saved = JSON.parse(await readFile(file("saved"),"utf8"));
  const scope = digest(JSON.stringify(saved.register));
  await visit(web.origin + route);
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 758, deviceScaleFactor: 1, mobile: false });
  await hit(".sh-launch");
  await has("Incomplete transfer");
  await hit("[data-action=review-example]");
  await has("Two of the ten requests");
  await hit(".sh-supplement > summary");
  await click(".sh-supplement label", "Q7");
  await click(".sh-supplement label", "Q8");
  await hit("[data-action=make-evidence-request]");
  await has("7.1.request / 7.1.row1");
  const requestPin = await evaluate("document.querySelector('[data-pin=evidence-request]').textContent");
  const ledger = '.sh-order [data-order-case="Q7"][data-contact=ledger]';
  const system = '.sh-order [data-order-case="Q8"][data-contact=system]';
  await hit(ledger + " > summary");
  await hit(system + " > summary");
  const ledgerNote = await copy("Copy this evidence request", ledger + " button");
  const systemNote = await copy("Copy this evidence request", system + " button");
  const revised = JSON.parse(await readFile(file("good"), "utf8"));
  const firstTicketPin = digest(JSON.stringify({ ...revised, entries: revised.entries.slice(0, -1) }));
  assert.ok(ledgerNote.includes("Accounting") && ledgerNote.includes("7.1.request / 7.1.row1")
    && ledgerNote.includes(firstTicketPin) && ledgerNote.includes(requestPin) && !ledgerNote.includes("8.1.state"));
  assert.ok(systemNote.includes("Business system owner") && systemNote.includes("8.1.state")
    && systemNote.includes(requestPin) && !systemNote.includes(firstTicketPin));
  const ticketName = "runproof-ticket-7-" + firstTicketPin.slice(0, 10) + ".json";
  await download("Get ticket 7", ticketName, firstTicketPin, 0, ticketName, ledger + " button.sh-ticket");
  const requestName = "runproof-request-" + requestPin.slice(0, 10) + ".json";
  const order = await download("Download request", requestName, requestPin, 0, requestName, "[data-action=download-evidence-request]");
  const text = await readFile(order, "utf8");
  assert.deepEqual(JSON.parse(text).cases.map(row => row.case), ["Q7", "Q8"]);
  assert.ok(Buffer.byteLength(text) < 500);
  await setFiles("[name=supplement-request]", [order]);
  await fill("supplement-request-pin", requestPin);
  async function supplement(name) {
    const received = file(name);
    await setFiles("[name=supplement-tickets]", [received]);
    await fill("supplement-pin-0", digest(await readFile(received)));
    await hit("[data-action=accept-evidence]");
  }
  await supplement("wrong");
  await has("does not extend the ticket revision requested");
  await has("Held 9");
  await supplement("good");
  await has("Resolved locally 1");
  await has("Held 8");
  assert.ok(await evaluate("!document.querySelector('[data-pin=evidence-request]')"));
  await hit(".sh-coverage > summary");
  await hit("[data-action=scope-example]");
  await has("Absent from these registers");
  await hit("[data-variant=rollback]");
  await has("New across batches 1");
  await hit("[data-action=remember-coverage]");
  await has("Earlier check retained");
  await hit(".sh-desk [data-action=open]");
  await evaluate(`(() => {const s=document.querySelector('.sh-form select');s.value='check';s.dispatchEvent(new Event('change',{bubbles:true}));return true})()`);
  await setFiles(".sh-form [name=source]", [file("saved")]);
  await fill("pin", savedPin);
  await fill("scope", scope);
  await hit("[data-action=inspect]");
  await has("Register checked");
  await hit(".sh-coverage > summary");
  await has("Earlier check retained");
  await setFiles("[name=roster]", [file("small")]);
  await fill("roster-pin", digest(await readFile(file("small"))));
  await hit("[data-action=check-scope]");
  await has("All sources matched");
  await hit("[data-action=compare-coverage]");
  await has("Earlier holds 1 · Current alone 0 · Holds to follow up 1");
  await has("Earlier hold carried forward");
  const section = ".sh-coverage section .sh-export";
  await hit(section + " > summary");
  const command = await copy("Copy verification command", section + " button");
  assert.match(command, /demo\.shift compare-coverage .+ --verify /);
  const args = command.split(" ").slice(1);
  const expectedFiles = [...new Set(args.filter(a => a.startsWith(".local/received/")))];
  for (const target of expectedFiles) {
    const name = basename(target);
    const hub = name.match(/^runproof-(\w+)-([a-f0-9]+)\.json$/);
    const pair = args[args.indexOf(target) + 1];
    await download(hub[1] + " · " + hub[2], name, pair, 0, name, section + " button");
  }
  const checked = run(python, args.map(arg => arg.startsWith(".local/received/") ? join(downloads, basename(arg)) : arg));
  assert.equal(checked.exit, 2, checked.stderr || checked.stdout);
  const result = JSON.parse(checked.stdout);
  assert.deepEqual([result.record_matches, result.pending, result.scope.scope_removed, result.holds[0].change],
    [true, 1, 1, "CARRIED_FORWARD"]);
  const fullRaw = await readFile(file("full"));
  const fullPin = digest(fullRaw);
  await hit(".sh-desk [data-action=open]");
  await evaluate("(() => {const s=document.querySelector('.sh-form select');s.value='check';s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await setFiles(".sh-form [name=source]", [file("full")]);
  await fill("pin", fullPin);
  await fill("scope", digest(JSON.stringify(JSON.parse(fullRaw).register)));
  await hit("[data-action=inspect]");
  await has("Files 24/24");
  await hit(".sh-supplement > summary");
  await has("The original batch is full");
  await click(".sh-supplement label", "Q7");
  await click(".sh-supplement label", "Q8");
  await hit("[data-action=make-evidence-request]");
  await has("7.1.request / 7.1.row1");
  const splitOrderPin = await evaluate("document.querySelector('[data-pin=evidence-request]').textContent");
  const splitOrderName = "runproof-request-" + splitOrderPin.slice(0, 10) + ".json";
  const splitOrder = await download("Download request", splitOrderName, splitOrderPin, 0, splitOrderName, "[data-action=download-evidence-request]");
  await setFiles("[name=supplement-request]", [splitOrder]);
  await fill("supplement-request-pin", splitOrderPin);
  async function splitInputs(names) {
    const files = names.map(file);
    await setFiles("[name=supplement-tickets]", files);
    assert.ok(await evaluate("!document.querySelector('.sh-split')"));
    for (const [i, p] of files.entries()) await fill("supplement-pin-" + i, digest(await readFile(p)));
    await hit("[data-action=split-evidence]");
  }
  await splitInputs(["full-state"]);
  await has("Holds across both batches 8");
  await has("Requested positions still missing 1");
  await has("1.7 → Still missing");
  await hit(".sh-split .sh-export > summary");
  const earlierCmd = await copy("Copy verification command", ".sh-split .sh-export button");
  const previousArgs = earlierCmd.split(" ");
  const [oldPackName, oldPackPin] = previousArgs.slice(previousArgs.indexOf("--supplement") + 1);
  const [oldReportName, oldReportPin] = previousArgs.slice(previousArgs.indexOf("--verify") + 1);
  const priorPack = await download("Supplement batch", basename(oldPackName), oldPackPin, 0, basename(oldPackName),
    "[data-split-file=supplement]");
  const priorReport = await download("Verification record", basename(oldReportName), oldReportPin, 0, basename(oldReportName),
    "[data-split-file=split]");
  await splitInputs(["full-state", "full-collision"]);
  await has("Holds across both batches 9");
  assert.equal(await evaluate("document.querySelectorAll('.sh-split [data-split-hold]').length"), 9);
  const collision = '.sh-split [data-split-hold="refund:R-DB247E90"]';
  await hit(collision + " > summary");
  const finding = collision + " [data-finding=REUSED_RECEIPT]";
  assert.deepEqual(await evaluate("Array.from(document.querySelectorAll("
    + JSON.stringify(finding + " [data-point]") + "), el=>el.dataset.point)"), ["1.11.1.row1", "2.1.2.row1"]);
  const laterPoint = finding + ' [data-point="2.1.2.row1"]';
  await hit(laterPoint + " > summary");
  const collisionPin = digest(await readFile(file("full-collision")));
  assert.equal(await evaluate("document.querySelector(" + JSON.stringify(laterPoint + " [data-ticket-pin]") + ").innerText"), collisionPin);
  const collisionName = "runproof-ticket-1-" + collisionPin.slice(0, 10) + ".json";
  await download("Get ticket 1", collisionName, collisionPin, 0, collisionName, laterPoint + " button");
  await splitInputs(["full-state", "full-receipt"]);
  await has("Holds across both batches 7");
  await has("1.7 → 2.1");
  await has("1.8 → 2.2");
  await hit(".sh-split .sh-export > summary");
  const splitCmd = await copy("Copy verification command", ".sh-split .sh-export button");
  const splitArgs = splitCmd.split(" ").slice(1);
  const captions = {batch:"Original batch", request:"Evidence request", supplement:"Supplement batch", split:"Verification record"};
  for (const target of splitArgs.filter(a => a.startsWith(".local/received/"))) {
    const name = basename(target), pair = splitArgs[splitArgs.indexOf(target) + 1];
    const kind = name.split("-")[1];
    await download(captions[kind], name, pair, 0, name, "[data-split-file=" + kind + "]");
  }
  const verified = run(python, splitArgs.map(arg => arg.startsWith(".local/received/") ? join(downloads, basename(arg)) : arg));
  assert.equal(verified.exit, 2, verified.stderr || verified.stdout);
  const splitResult = JSON.parse(verified.stdout);
  assert.deepEqual([splitResult.record_matches, splitResult.pending, splitResult.waiting.length], [true, 7, 0]);
  assert.equal(splitResult.holds.length, 7);
  const completePin = await evaluate("document.querySelector('[data-pin=split]').textContent");
  const earlierFolder = join(scratch, "earlier");
  const laterFolder = join(scratch, "later");
  await mkdir(earlierFolder);
  await mkdir(laterFolder);
  const oldRecord = join(earlierFolder, "split.json");
  const oldSupplement = join(earlierFolder, "supplement.json");
  const nextRecord = join(laterFolder, "split.json");
  const nextSupplement = join(laterFolder, "supplement.json");
  await cp(priorReport, oldRecord);
  await cp(priorPack, oldSupplement);
  await cp(join(downloads, basename(splitArgs[splitArgs.indexOf("--verify") + 1])), nextRecord);
  await cp(join(downloads, basename(splitArgs[splitArgs.indexOf("--supplement") + 1])), nextSupplement);
  // Start a fresh page for the next shift. It only receives the saved files.
  await visit(web.origin + route);
  await hit(".sh-launch");
  await has("Incomplete transfer");
  await hit(".sh-desk [data-action=open]");
  await evaluate("(() => {const s=document.querySelector('.sh-form select');s.value='check';s.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
  await setFiles(".sh-form [name=source]", [file("full")]);
  await fill("pin", fullPin);
  await fill("scope", digest(JSON.stringify(JSON.parse(fullRaw).register)));
  await hit("[data-action=inspect]");
  await has("Files 24/24");
  await hit(".sh-supplement > summary");
  await click(".sh-supplement label", "Resume from saved supplements");
  await setFiles("[name=supplement-request]", [splitOrder]);
  await fill("supplement-request-pin", splitOrderPin);
  await fill("prior-split-pin", oldReportPin);
  const calls = () => events.filter(e => e.method === "Network.requestWillBeSent"
    && e.params.request.url === web.origin + api + "/inquiry/verify").length;
  const beforeSearch = calls();
  const hint = role => evaluate("document.querySelector('[data-expected=" + role + "]')?.textContent");
  await has("Missing earlier verification record");
  assert.equal(await hint("prior-record"), oldReportPin);
  await setFiles("[name=prior-split-files]", [nextRecord, nextSupplement]);
  await has("Other unmatched files · 2");
  assert.equal(await hint("prior-record"), oldReportPin);
  assert.ok(await evaluate("document.querySelector('[data-action=resume-evidence]').disabled"));
  await setFiles("[name=prior-split-files]", [oldRecord]);
  await has("Missing earlier supplement batch");
  assert.equal(await hint("prior-supplement"), oldPackPin);
  assert.ok(await evaluate("document.querySelector('[data-action=resume-evidence]').disabled"));
  await setFiles("[name=prior-split-files]", [oldSupplement, priorReport]);
  await has("Identical copies of matched files · 1");
  assert.equal(calls(), beforeSearch);
  await click("[data-action=resume-evidence]", "Verify saved progress");
  await has("Retained from earlier shift · 1.8").catch(async error => {
    const message = await evaluate("document.querySelector('.sh-supplement [role=alert]')?.innerText");
    throw new Error([error.message, message].filter(Boolean).join(" · "), { cause: error });
  });
  await has("1.7 → Still missing");
  assert.equal(await evaluate("document.querySelector('[data-pin=split]').textContent"), oldReportPin);
  await setFiles("[name=supplement-tickets]", [file("older-state")]);
  await fill("supplement-pin-0", digest(await readFile(file("older-state"))));
  await click("[data-action=resume-evidence]", "Continue with new tickets");
  await has("1.8 · This revision predates the earlier accepted one.");
  assert.ok(await evaluate("!document.querySelector('[data-pin=split]')"));
  const stateBytes = await readFile(file("full-state"));
  const statePin = digest(stateBytes);
  const siblingPin = digest(await readFile(file("sibling-state")));
  await has(statePin);
  await setFiles("[name=supplement-tickets]", [file("sibling-state")]);
  assert.ok(await evaluate("!document.querySelector('[data-pin=accepted-revision]')"));
  await fill("supplement-pin-0", siblingPin);
  await click("[data-action=resume-evidence]", "Continue with new tickets");
  await has("1.8 · The new ticket follows a different branch");
  assert.equal(await evaluate("document.querySelector('[data-pin=accepted-revision]').textContent"), statePin);
  assert.equal(await evaluate("document.querySelector('[data-pin=revision-candidate]').textContent"), siblingPin);
  assert.ok(await evaluate("!document.querySelector('[data-pin=split]')"));
  assert.ok(await evaluate("document.querySelector('#shift-desk').scrollWidth<=document.querySelector('#shift-desk').clientWidth"));
  const acceptedName = "runproof-accepted-ticket-" + statePin.slice(0, 10) + ".json";
  const acceptedFile = await download("Download earlier accepted ticket", acceptedName, stateBytes, 0,
    acceptedName, ".sh-supplement .sh-file button");
  assert.deepEqual(await readFile(acceptedFile), stateBytes);
  await setFiles("[name=supplement-tickets]", [file("full-receipt")]);
  assert.ok(await evaluate("!document.querySelector('[data-pin=accepted-revision]')"));
  await fill("supplement-pin-0", digest(await readFile(file("full-receipt"))));
  await click("[data-action=resume-evidence]", "Continue with new tickets");
  await has("First received now · 1.7");
  await has("Holds across both batches 7");
  assert.equal(await evaluate("document.querySelectorAll('.sh-split [data-split-hold]').length"), 7);
  const stillHeld = '.sh-split [data-split-hold="refund:R-84BFFCC4"]';
  await hit(stillHeld + " > summary");
  assert.deepEqual(await evaluate("Array.from(document.querySelectorAll("
    + JSON.stringify(stillHeld + " [data-finding=ROLLBACK_CONFLICT] [data-point]")
    + "), el=>el.dataset.point)"), ["1.1.1.state", "1.2.1.row1"]);
  assert.equal(await evaluate("document.querySelector('[data-pin=split]').textContent"), completePin);
  await fill("prior-split-pin", "0".repeat(64));
  assert.ok(await evaluate("!document.querySelector('[data-pin=split]')"));
  await has("Missing earlier verification record");
  assert.equal(await hint("prior-record"), "0".repeat(64));
  assert.equal(await hint("prior-supplement"), undefined);
  assert.equal(digest(await readFile(file("full"))), fullPin);
  assert.ok(await evaluate("document.querySelector('#shift-desk').scrollWidth<=document.querySelector('#shift-desk').clientWidth"));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  const replies = events.filter(e => e.method === "Network.responseReceived")
    .map(e => e.params.response.url).filter(url => url.startsWith(web.origin + api + "/"));
  assert.deepEqual(replies, Array(22).fill(web.origin + api + "/inquiry/verify"));
  await browser.close();
  await web.close();
  t.diagnostic("RPF-607 wrong receipt refused, requested revision 9 to 8, smaller roster 1 to 0 retained 1, offline record matched");
  t.diagnostic("RPF-608 original 24 plus two requested revisions retained, partial 8, both 7, split record replayed offline");
  t.diagnostic("RPF-609 restored 1.8, stale version named at 1.8, received 1.7, exact full report retained");
  t.diagnostic("Shift resume matched same-name files locally, named missing record and supplement, and rejected stale preview");
  t.diagnostic("Split handoff lists all seven unchanged holds and traces a new same-count hold to both original receipt rows");
  t.diagnostic("Shift request gives each custodian only its own instructions and verifies the downloaded earlier ticket");
  t.diagnostic("Shift fork names both digests, downloads the accepted bytes without a request, and clears on input change");
});

test("the configuration exercise takes no files and replays both reviews before export", { timeout: 60000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-559");
  const python = executable("RPF209_PYTHON");
  const web = await startConfigSavePage(t, scratch, python);
  const { page, events, visit, evaluate, click, download, browser } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  await page("Network.enable");
  const calls = () => events.filter(e => e.method === "Network.responseReceived")
    .map(e => e.params.response.url).filter(url => url.startsWith(web.origin + api + "/"));
  const has = text => until(text, () => evaluate("document.querySelector('.cp-exercise')?.innerText.includes("
    + JSON.stringify(text) + ")"));
  const hash = "3da42c8948fb79e80af7435fb98509118370b306e9bd7724f559c7fc5b2e3247";
  await visit(web.origin + "/effectwitness/workbench?view=config&mode=practice");
  await has("CHECKOUT-71");
  assert.equal(await evaluate("!!document.querySelector('input[type=file], .cp-verdict, .cp-evidence')"), false);
  assert.equal(await evaluate("document.querySelector('.cp-check button').disabled"), true);
  await click(".cp-choices label", "Confirm the save");
  assert.deepEqual(calls(), []);
  await click(".cp-check button", "Check both sets");
  await has("It is too early to confirm");
  await has("Same file as #1");
  assert.deepEqual(await evaluate("[...document.querySelectorAll('.cp-pair td small')].map(e => e.innerText)"),
    ["Observed version 1", "Observed version 2", "Observed version 2", "Observed version 2", "Same file as #1"]);
  await click(".cp-evidence > summary", "Inspect the first difference and download both sets");
  await has("First difference #1");
  await has(hash);
  const name = "config-comparison-" + hash.slice(0, 16) + ".zip";
  const archive = await download("Download A, B and report (ZIP)", name, bytes => assert.ok(bytes.length > 0),
    0, name, ".ca-review-download button");
  await click(".cp-exercise > button", "Start over");
  assert.equal(await evaluate("!!document.querySelector('.cp-verdict, .cp-evidence, .cp-choices :checked')"), false);
  assert.deepEqual(calls(), Array(3).fill(web.origin + api + "/config-save/verify"));
  await checkVersionPractice(t, { page, evaluate, download, click, calls, run, python, until });
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  await browser.close();
  await web.close();
  const check = run(python, ["-E", "-S", "-B", "-c", `
import sys, zipfile
from integrations.config_center.review_practice import rebuild
result, files = rebuild()
assert result["reportSha256"] == sys.argv[2]
with zipfile.ZipFile(sys.argv[1]) as archive:
    assert len(archive.namelist()) == len(files) == 10 and set(archive.namelist()) == files.keys()
    for name, data in files.items():
        assert archive.getinfo(name).file_size == len(data) and archive.read(name) == data
`, archive, hash]);
  assert.equal(check.exit, 0, check.stderr);
  t.diagnostic("RPF-559 rechecked the identical final snapshot, exposed the missing rollback and rebuilt all ten files offline");
});

test("ConfigCenter terminal requests guide file selection and independent replay", { timeout: 60000 }, async t => {
  const { build, scratch, downloads } = await browserScratch("rpf-547");
  const python = executable("RPF209_PYTHON");
  const flags = ["-E", "-S", "-B", "-X", "utf8"];
  const setup = run(python, [...flags, "-c",
    "import sys\nfrom ci.test_config_center_save_evidence import request_fixture\nrequest_fixture(sys.argv[1])", scratch]);
  assert.equal(setup.exit, 0, setup.stderr);
  const original = async name => {
    const file = join(scratch, "request", name);
    return { file, hash: digest(await readFile(file)) };
  };
  const record = await original("record.json"), note = await original("handoff.txt");
  const intent = await original("intent.json"), snapshot = await original("snapshot.json");
  const receive = [...flags, "-m", "integrations.config_center.save_followup", "--receive", record.hash, note.hash,
    "--files", record.file, note.file];
  const request = run(python, [...receive, "--print-request", "B", "zh-CN"]);
  assert.equal(request.exit, 2);
  assert.equal(request.stderr, "");
  const requestFile = join(scratch, "saved list.txt");
  const save = run(python, [...receive, "--save-request", "B", "zh-CN", requestFile]);
  const rawList = await readFile(requestFile);
  const hash = digest(rawList);
  assert.equal(save.exit, 2, save.stderr);
  assert.equal(save.stdout, "REQUEST_SAVED " + hash);
  assert.equal(rawList.toString("utf8"), request.stdout.replaceAll("\r\n", "\n") + "\n");
  const reply = changingCapability();
  const held = Promise.withResolvers();
  t.after(() => held.resolve());
  const server = await serveFixture(t, build, { async get(path) {
    await held.promise;
    return reply.get(path);
  } });
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  const { evaluate, visit, click, page } = tab;
  const wait = label => until(label, () => tab.hasText(label));
  const fill = async (name, value) => {
    await evaluate("document.querySelector('[name=" + name + "]').select();true");
    await page("Input.insertText", { text: value });
  };
  // Aim before the read finishes. Opening the adjacent evidence panel is a user-visible failure.
  await page("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
  await visit(server.origin + route);
  await wait("Looking up the session.");
  const aim = await evaluate(`(() => {
    const el = document.querySelector("#ca-config-save > summary");
    el.scrollIntoView({ block: "center" });
    const { x, y, width, height } = el.getBoundingClientRect();
    return { label: el.innerText.trim(), x: x + width / 2, y: y + height / 2 };
  })()`);
  assert.equal(aim.label, "Check a ConfigCenter save");
  held.resolve();
  await wait("One local simulation available. Confirmation required.");
  assert.equal(await evaluate(`document.elementFromPoint(${aim.x},${aim.y})?.closest("details")?.id`), "ca-config-save");
  for (const type of ["mousePressed", "mouseReleased"]) {
    await page("Input.dispatchMouseEvent", { type, x: aim.x, y: aim.y, button: "left", clickCount: 1 });
  }
  await until("targeted config panel opened", () => evaluate("document.querySelector('#ca-config-save').open"));
  assert.equal(await evaluate("document.querySelector('#ca-saved-evidence').open"), false);
  t.diagnostic("ConfigCenter kept the same pointer target when local status arrived");
  const selectFiles = async (name, files) => {
    const { root: dom } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: dom.nodeId, selector: "[name=" + name + "]" });
    await page("DOM.setFileInputFiles", { nodeId, files });
  };
  const checkOverflow = async (name, value) => {
    await fill(name, value);
    await wait("List exceeds 2,048 characters.");
    assert.equal(await evaluate("document.querySelector('[name=" + name + "]').value"), "");
    assert.equal(await tab.hasText("Current list matches."), false);
    assert.equal(await evaluate("document.querySelectorAll('.ca-save-copy').length"), 0);
  };
  const calls = server.requests.length;
  const text = request.stdout.replaceAll("\r\n", "\n");
  const previous = text.replace(" · B · ", " · A · ").padEnd(2048);
  await click("#ca-config-save button", "Receive a review record");
  await fill("recordPin", record.hash);
  await fill("handoffPin", note.hash);
  await selectFiles("receivedFiles", [record.file, note.file]);
  await wait("Originals selected 2 / 4");
  const visible = await evaluate("document.querySelector('.ca-supplement pre').textContent");
  const expected = Buffer.from(visible + "\n");
  const fileHash = digest(expected);
  const name = "runproof-A-request-" + fileHash.slice(0, 16) + ".txt";
  await wait(fileHash);
  await evaluate("navigator.clipboard.writeText=async()=>{throw new Error('denied')};true");
  await click(".ca-supplement button", "Copy missing file list");
  await wait("Clipboard unavailable.");
  await evaluate("window.makeUrl=URL.createObjectURL; URL.createObjectURL=()=>{throw Error('blocked')}; true");
  await click(".ca-list-download", "Download missing file list");
  await wait("List download unavailable.");
  await evaluate("URL.createObjectURL=window.makeUrl; true");
  const downloaded = await tab.download("Download missing file list", name, expected, 0, name, ".ca-list-download");
  const check = (...extra) => run(python, [...receive, ...extra, "--check-request", "A", downloaded]);
  assert.deepEqual(check(), { exit: 2, stdout: "REQUEST_CURRENT", stderr: "" });
  assert.deepEqual(check(intent.file), { exit: 3, stdout: "REQUEST_NOT_CURRENT", stderr: "" });
  t.diagnostic("RPF-553 downloaded the displayed list with clipboard denied and rechecked its bytes in the terminal");
  // A saved request may be mixed in with the files it describes.
  await selectFiles("receivedFiles", [downloaded, requestFile]);
  await wait("Remove missing file lists from originals · #3, #4");
  const blocked = () => evaluate("document.querySelector('.ca-receiver button[type=submit]').disabled");
  assert.equal(await blocked(), true);
  assert.equal(await evaluate("document.querySelector('.ca-supplement pre').textContent"), visible);
  await click(".ca-file-selection button", "Remove lists only (2)");
  await wait("Originals selected 2 / 4");
  await until("non-list selection", async () => !(await blocked()));
  assert.equal(await evaluate("document.querySelectorAll('.ca-file-selection ol li').length"), 2);
  assert.deepEqual(await readFile(downloaded), expected);
  assert.deepEqual(await readFile(requestFile), rawList);
  t.diagnostic("RPF-555 separated both saved lists before submission and retained the two originals");
  await click(".ca-supplement summary", "Check an earlier list");
  await selectFiles("earlierListFile", [downloaded]);
  await wait("Current list matches.");
  assert.equal(await evaluate("document.querySelector('[name=earlierList]').value"), visible);
  await fill("earlierList", previous);
  await wait("Current list matches.");
  await checkOverflow("earlierList", previous + "CHANGE");
  await selectFiles("earlierListFile", [requestFile]);
  await wait("List outdated or different.");
  await wait(hash);
  await fill("earlierList", previous.trim());
  await wait("Current list matches.");
  assert.equal(await tab.hasText(hash), false);
  await selectFiles("receivedFiles", [intent.file, snapshot.file]);
  await wait("Selection complete. Recompute from files.");
  assert.equal(await evaluate("!!document.querySelector('.ca-list-download, .ca-list-digest')"), false);
  assert.equal(await tab.hasText(fileHash), false);
  await click("#ca-config-save button", "Find requested files");
  await selectFiles("requestedListFile", [requestFile]);
  await wait(hash);
  assert.equal(await evaluate("document.querySelector('[name=requestedList]').value"), text);
  await selectFiles("finderFiles", [intent.file, snapshot.file, note.file, record.file]);
  await wait("B · Found 2 / 2");
  await wait("Follow-up #1 · Follow-up #2");
  const buttons = ".ca-finder-results .ca-save-copy";
  assert.equal(await evaluate("document.querySelectorAll('.ca-save-copy').length"), 0);
  await evaluate("document.querySelector('[name=checkRequest]').click();true");
  await fill("finder-record", "f".repeat(64));
  await fill("finder-handoff", note.hash);
  await wait("List, digests or originals disagree.");
  await fill("finder-record", record.hash);
  await wait("Listed roles match the reference material.");
  const copies = [];
  for (const [number, name, file] of [[1, "intent", intent], [2, "follow-up-1", snapshot]]) {
    const saved = "runproof-B-" + name + "-" + file.hash + ".json";
    copies.push(await tab.download("Save copy #" + number, saved, file.hash, 0, saved, buttons));
  }
  const checked = run(python, [...receive, ...copies]);
  assert.equal(checked.exit, 0, checked.stderr);
  const result = JSON.parse(checked.stdout);
  assert.equal(result.recordAction, "MATCHED");
  assert.deepEqual(result.matched.filter(m => m.sha256 === snapshot.hash).map(m => m.slot), [1, 2]);
  await checkOverflow("requestedList", text.padEnd(2048) + "🎯");
  assert.equal(await tab.hasText("B · Found 2 / 2"), false);
  await fill("requestedList", text);
  await until("fresh selection", () => evaluate("!!document.querySelector('[name=finderFiles]')"));
  assert.equal(await evaluate("document.querySelector('[name=finder-record]').value"), "");
  t.diagnostic("RPF-551 both list inputs rejected excess text without retaining a matching prefix");
  await selectFiles("requestedListFile", [intent.file]);
  await wait("Invalid file. Choose a complete RunProof list.");
  assert.equal(await evaluate("document.querySelector('[name=requestedList]').value"), "");
  assert.equal(await evaluate("!!document.querySelector('[name=finderFiles]')"), false);
  // A delayed read must not replace a new choice or a pasted request.
  for (const next of ["edit", "choose"]) {
    await evaluate(`window.nativeDigest = crypto.subtle.digest;
      crypto.subtle.digest = async function(...args) {
        crypto.subtle.digest = window.nativeDigest;
        const actual = await window.nativeDigest.apply(this, args);
        return new Promise(resolve => {
          window.finishOldList = () => {
            resolve(actual);
            requestAnimationFrame(() => requestAnimationFrame(() => { delete window.finishOldList; }));
          };
        });
      }; true`);
    await selectFiles("requestedListFile", [requestFile]);
    await until("delayed request", () => evaluate("!!window.finishOldList"));
    if (next === "edit") await fill("requestedList", previous.trim());
    else await selectFiles("requestedListFile", [intent.file]);
    if (next === "choose") await wait("Invalid file. Choose a complete RunProof list.");
    await evaluate("window.finishOldList(); true");
    await until("released list digest", () => evaluate("!window.finishOldList"));
    assert.equal(await evaluate("document.querySelector('[name=requestedList]').value"),
      next === "edit" ? previous.trim() : "");
    assert.equal(await tab.hasText(hash), false);
  }
  t.diagnostic("RPF-552 verified the saved list digest, discarded wrong files and ignored superseded reads");
  // A transposed digest can produce a perfectly formed but misdirected request.
  await click("#ca-config-save button", "Receive a review record");
  await fill("recordPin", intent.hash);
  await fill("handoffPin", note.hash);
  await selectFiles("receivedFiles", [note.file]);
  await wait("Record and handoff 1 / 2");
  const misdirected = await evaluate("document.querySelector('.ca-supplement pre').textContent");
  assert.ok(misdirected.includes(intent.hash));
  await selectFiles("receivedFiles", [intent.file]);
  await wait("File format does not match this field.");
  assert.equal(await evaluate("!!document.querySelector('.ca-supplement pre')"), false);
  await click("#ca-config-save button", "Find requested files");
  await fill("requestedList", misdirected);
  await selectFiles("finderFiles", [intent.file]);
  await wait("A · Found 0 / 1");
  await wait("#1 · Review record");
  await evaluate("document.querySelector('[name=checkRequest]').click();true");
  await fill("finder-record", intent.hash);
  await fill("finder-handoff", note.hash);
  await wait("File format does not match the requested role.");
  assert.equal(await evaluate("document.querySelectorAll('.ca-save-copy').length"), 0);
  t.diagnostic("RPF-556 kept a misplaced intent digest from relabeling an intent as a review record");
  await visit(server.origin + "/effectwitness/workbench?domain=ops");
  await click(".wb-steps a", "Check a ConfigCenter save");
  const emptyField = name => until("fresh " + name, () =>
    evaluate("document.querySelector('.wb-config [name=" + name + "]')?.value === ''"));
  const see = text => until(text, () => evaluate("document.querySelector('.wb-config')?.innerText.includes("
    + JSON.stringify(text) + ")"));
  await emptyField("recordPin");
  await see("To recompute, open the local verifier");
  await fill("recordPin", record.hash);
  await fill("handoffPin", note.hash);
  await selectFiles("receivedFiles", [record.file, note.file]);
  await see("Originals selected 2 / 4");
  assert.equal(await evaluate("document.querySelector('.ca-supplement pre').textContent"), visible);
  await click(".locale-switcher button", "中文");
  await see("接收调查");
  assert.equal(await evaluate("document.querySelector('[name=recordPin]').value"), record.hash);
  await click(".locale-switcher button", "EN");
  const configLinks = ".wb-config > nav a";
  await click(configLinks, "Find files");
  await emptyField("requestedList");
  await selectFiles("requestedListFile", [requestFile]);
  await see(hash);
  await selectFiles("finderFiles", [intent.file, snapshot.file]);
  await see("B · Found 2 / 2");
  await click(configLinks, "Check originals");
  await emptyField("requestNumber");
  await fill("requestNumber", "local-only");
  await evaluate("history.back();true");
  await emptyField("requestedList");
  await click(configLinks, "Receive review");
  await emptyField("recordPin");
  await emptyField("receivedFiles");
  assert.equal(await evaluate("location.search"), "?view=config&mode=receive&domain=ops");
  assert.equal(await evaluate("!!document.querySelector('.competition-agent, .ca-supplement')"), false);
  t.diagnostic("RPF-557 walked all three workbench checks without a session request and discarded old selections");
  await click(configLinks, "Try a sample");
  await see("Copy practice command");
  assert.equal(await evaluate("!!document.querySelector('.cp-check, .cp-verdict, .cp-evidence, input[type=file]')"), false);
  await click(configLinks, "Receive review");
  await emptyField("recordPin");
  assert.equal(server.requests.length, calls);
  assert.deepEqual(tab.events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-547 terminal list located two originals in the browser and replayed both snapshot references");
});

test("a ConfigCenter handoff is rechecked before the receiver compares added evidence", { timeout: 90000 }, async t => {
  const { scratch, downloads } = await browserScratch("rpf-260");
  const python = executable("RPF209_PYTHON");
  const state = (version, digit) => ({ version, settingsSha256: digit.repeat(64) });
  const operation = { app: "fixture", env: "test", key: "feature.enabled", number: "config-handoff-1",
    kind: "CONFIG_UPSERT", intentSha256: "a".repeat(64) };
  const target = { sourceCommit: "b".repeat(40), jarSha256: "c".repeat(64), id: "d".repeat(32) };
  const desired = state(2, "2");
  const intentDoc = { schema: "rpf-config-save-intent-v1", target, operation, before: state(1, "1"), desired };
  const snapshotDoc = { schema: "rpf-config-save-snapshot-v1", target, operation, current: state(3, "3"),
    originalHistory: desired, historyCount: 2, namespaceRevision: 3,
    receipt: { status: "MATCHING_RECEIPT", result: desired } };
  const make = async (name, data) => {
    const file = join(scratch, name + ".json");
    await writeFile(file, JSON.stringify(data, null, 2) + "\r\n");
    return readEvidence(file);
  };
  const intent = await make("发送方原意图", intentDoc);
  const snapshot = await make("received snapshot", snapshotDoc);
  const later = await make("later snapshot", { ...snapshotDoc, current: state(4, "4"), historyCount: 3, namespaceRevision: 4 });
  const rollback = await make("rollback snapshot", { ...snapshotDoc, receipt: null, originalHistory: null,
    current: intentDoc.before, historyCount: 0, namespaceRevision: 0,
    rollback: { kind: "FIXTURE_RECEIPT_COMPLETION_REJECTED", httpStatus: 500, serverLogSha256: "e".repeat(64) } });
  const wrongRequest = await make("wrong request", { ...snapshotDoc, operation: { ...operation, number: "another-request" } });
  const wrongTarget = await make("wrong database", { ...snapshotDoc, target: { ...target, id: "e".repeat(32) } });
  const web = await startConfigSavePage(t, scratch, python);
  const sender = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, web);
  const { browser, events } = sender;
  const peer = await browser.openPage();
  const receiver = evidencePage(peer.page, events, web, downloads);
  const panel = "#ca-config-save";
  const comparison = "[aria-label='Handoff and additional evidence comparison']";
  const control = name => panel + " [name=" + name + "]";
  const buttons = panel + " button";
  const read = (tab, selector) => tab.evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.innerText");
  const has = (tab, expected) => until(expected, async () => (await read(tab, panel))?.includes(expected));
  const verify = tab => tab.click(buttons, "Verify configuration evidence");
  const count = tab => tab.evaluate("configPosts.length");

  async function open(tab) {
    await tab.page("Page.addScriptToEvaluateOnNewDocument", { source: `
      window.configPosts = [];
      const request = window.fetch.bind(window);
      window.fetch = async (path, init) => {
        if (init?.method !== "POST") return request(path, init);
        const body = JSON.parse(init.body);
        configPosts.push({path, body});
        const supplement = body.followUps?.length === 1 ? body.followUps[0] : body.snapshot;
        if (window.unavailableSupplement && supplement?.sha256 === window.unavailableSupplement) {
          throw new Error("Synthetic supplement diagnostics");
        }
        const shouldHold = body.compare ? window.holdComparison : body.receive ? window.holdReceipt :
          body.snapshot?.sha256 === window.holdSnapshot && Boolean(window.holdSnapshot);
        const reply = await request(path, init);
        if (!shouldHold) return reply;
        const data = await reply.arrayBuffer();
        return new Promise(resolve => {
          window.deliverSupplement = () => {
            const copy = new Response(data, {status: reply.status});
            const readJson = copy.json.bind(copy);
            copy.json = async () => {
              const value = await readJson();
              window.supplementRead = true;
              return value;
            };
            resolve(copy);
          };
        });
      };` });
    await tab.visit(web.origin + route);
    await until("initial lookup finished", () => tab.evaluate(
      "Boolean(document.querySelector('#ca-config-save')) && !document.querySelector('.competition-agent').innerText.includes('Looking up the session.')"));
    await tab.click(panel + " > summary", "Check a ConfigCenter save");
    await until("configuration panel open", () => tab.evaluate("document.querySelector('#ca-config-save').open"));
  }
  async function fill(tab, name, value) {
    await tab.evaluate("(() => {const el=document.querySelector(" + JSON.stringify(control(name)) + ");el.focus();el.select();return true})()");
    await tab.page("Input.insertText", { text: value });
    assert.equal(await tab.evaluate("document.querySelector(" + JSON.stringify(control(name)) + ").value"), value);
  }
  async function pick(tab, name, file) {
    const { root: tree } = await tab.page("DOM.getDocument");
    const { nodeId } = await tab.page("DOM.querySelector", { nodeId: tree.nodeId, selector: control(name) });
    await tab.page("DOM.setFileInputFiles", { nodeId, files: [file.file] });
  }
  async function loadHandoff(tab, text) {
    if (!await tab.evaluate("document.getElementById('ca-config-save-import').open")) {
      await tab.click("#ca-config-save-import > summary", "Load from handoff");
    }
    await fill(tab, "handoff", text);
    const before = await count(tab);
    await tab.click(buttons, "Load handoff summary");
    assert.equal(await count(tab), before);
  }
  async function loadHandoffFile(tab, note, anchor = note.hash) {
    if (!await tab.evaluate("document.getElementById('ca-config-save-import').open")) {
      await tab.click("#ca-config-save-import > summary", "Load from handoff");
    }
    await pick(tab, "handoffFile", { file: note.path });
    if (anchor !== null) await fill(tab, "handoffFileSha", anchor);
    const before = await count(tab);
    await tab.click(buttons, "Load handoff file");
    assert.equal(await count(tab), before);
  }
  async function add(tab, file, pin = file.hash) {
    await pick(tab, "additionalSnapshot", file);
    await fill(tab, "additionalSha", pin);
  }
  async function copySummary(tab, title) {
    await tab.click(panel + " details > summary", title);
    return tab.copy("Copy handoff summary", buttons);
  }
  async function downloadSummary(tab, text, label, savedName) {
    const raw = Buffer.from(text, "utf8");
    const hash = digest(raw);
    const name = `config-save-${hash.slice(0, 16)}-handoff.txt`;
    await until("download fingerprint matches the visible note",
      async () => (await read(tab, panel + " .ca-handoff-file code")) === hash);
    const requests = await count(tab);
    const file = await tab.download(label, name, raw, 0, savedName ?? name, panel + " .ca-handoff-file button");
    assert.equal(await count(tab), requests);
    return { path: file, name, hash };
  }
  async function sideBySide(tab, earlier, after) {
    const display = await until("independent results side by side", () => read(tab, comparison));
    assert.ok(display.includes("Handoff recheck") && display.includes("Additional snapshot check"));
    assert.ok(display.includes(earlier) && display.includes(after), display);
  }

  await open(sender);
  await fill(sender, "requestNumber", operation.number);
  await pick(sender, "intent", intent);
  await fill(sender, "intentSha", intent.hash);
  await verify(sender);
  await has(sender, "The read-only snapshot is missing.");
  const sent = await copySummary(sender, "ConfigCenter handoff summary");
  assert.ok(sent.includes("snapshotSha256=-") && sent.includes("intentSha256=" + intent.hash));
  assert.ok(!sent.includes(scratch) && !sent.includes("feature.enabled"));
  await sender.click(".locale-switcher button", "中文");
  const downloadedInitial = await downloadSummary(sender, sent, "下载交接说明");
  await sender.click(".locale-switcher button", "EN");

  await open(receiver);
  await loadHandoff(receiver, sent.replace(" v1", " v2"));
  await has(receiver, "The handoff text is invalid.");
  await loadHandoffFile(receiver, downloadedInitial, null);
  await has(receiver, "Check the format of the trusted SHA-256.");
  await loadHandoffFile(receiver, downloadedInitial, "0".repeat(64));
  await has(receiver, "The file does not match the trusted SHA-256.");
  assert.equal(await receiver.evaluate("document.querySelector('#ca-config-save [name=requestNumber]').readOnly"), false);
  for (const [name, bytes, reason] of [
    ["unreadable-text.txt", Buffer.from([255]), "This handoff file could not be loaded."],
    ["oversized-text.txt", Buffer.alloc(2049, 65), "The handoff file may be at most 2 KiB."],
  ]) {
    const path = join(scratch, name);
    await writeFile(path, bytes);
    await loadHandoffFile(receiver, { path, hash: digest(bytes) });
    await has(receiver, reason);
  }
  await loadHandoffFile(receiver, downloadedInitial, downloadedInitial.hash.toUpperCase());
  await has(receiver, "Handoff request and fingerprints loaded.");
  assert.equal(await count(receiver), 0);
  assert.equal(await receiver.evaluate("document.querySelector('" + control("intentSha") + "').value"), intent.hash);
  assert.equal(await receiver.evaluate("document.querySelector('" + control("requestNumber") + "').readOnly"), true);
  assert.equal(await receiver.evaluate("Boolean(document.querySelector('#ca-config-save dd'))"), false);
  await verify(receiver);
  await has(receiver, "Select the original intent file and enter its full SHA-256.");
  assert.equal(await count(receiver), 0);
  await pick(receiver, "intent", intent);
  await add(receiver, snapshot, "0".repeat(64));
  await verify(receiver);
  await has(receiver, "The file does not match the trusted SHA-256.");
  assert.equal(await read(receiver, comparison), undefined);

  await fill(receiver, "additionalSha", snapshot.hash);
  await verify(receiver);
  await sideBySide(receiver, "Manual review needed", "Save confirmed");
  const latest = await copySummary(receiver, "Additional snapshot handoff summary");
  assert.ok(latest.includes("snapshotSha256=" + snapshot.hash) && latest.includes("currentVersion=3"));
  const sentBodies = await receiver.evaluate("configPosts.slice(-2)");
  assert.deepEqual(sentBodies.map(post => post.path), [api + "/config-save/verify", api + "/config-save/verify"]);
  assert.deepEqual(sentBodies.map(post => post.body.intent),
    Array(2).fill({ sha256: intent.hash, bytes: intent.bytes.toString("base64") }));
  assert.equal(sentBodies[0].body.snapshot, undefined);
  assert.deepEqual(sentBodies[1].body.snapshot, { sha256: snapshot.hash, bytes: snapshot.bytes.toString("base64") });
  await receiver.evaluate(`(() => {
    const write = navigator.clipboard.writeText;
    navigator.clipboard.writeText = async () => {
      navigator.clipboard.writeText = write;
      throw new Error("fixture denied");
    };
    return true;
  })()`);
  await receiver.click(buttons, "Copy handoff summary");
  await has(receiver, "Clipboard unavailable. Select and copy the summary manually.");
  assert.equal(await read(receiver, panel + " pre"), latest);
  const downloadedUpdate = await downloadSummary(receiver, latest, "Download handoff file");
  assert.notEqual(downloadedInitial.hash, downloadedUpdate.hash);

  await loadHandoff(sender, latest);
  await pick(sender, "intent", intent);
  const beforeMissing = await count(sender);
  await verify(sender);
  await has(sender, "Choose the original snapshot from the handoff.");
  assert.equal(await count(sender), beforeMissing);
  await pick(sender, "snapshot", snapshot);
  await add(sender, later);
  await verify(sender);
  await sideBySide(sender, "Version at snapshot time\n3", "Version at snapshot time\n4");
  await add(sender, snapshot);
  await verify(sender);
  await has(sender, "matches the verified original snapshot byte for byte");
  assert.equal(await read(sender, comparison), undefined);
  assert.equal(await copySummary(sender, "ConfigCenter handoff summary"), latest);
  console.log("RPF283_CONFIG_DUPLICATE_OK original_summary=true additional_view=false");
  for (const [file, pin, reason] of [
    [wrongRequest, wrongRequest.hash, "The snapshot belongs to a different configuration request."],
    [wrongTarget, wrongTarget.hash, "The snapshot comes from a different database."],
    [later, "0".repeat(64), "The file does not match the trusted SHA-256."],
    [later, later.hash, "The additional snapshot could not be verified."],
  ]) {
    await add(sender, file, pin);
    await sender.evaluate("window.unavailableSupplement=" + JSON.stringify(pin === later.hash ? pin : ""));
    await verify(sender);
    await has(sender, reason);
    await has(sender, "pause further writes");
    await has(sender, "The handoff summary covers the verified original evidence.");
    await has(sender, "Verified original evidence handoff summary");
    assert.equal(await read(sender, comparison), undefined);
    assert.ok(!(await read(sender, panel)).includes("Additional snapshot handoff summary"));
  }
  const retained = await copySummary(sender, "Verified original evidence handoff summary");
  assert.equal(retained, latest);
  const retainedDownload = await downloadSummary(sender, retained, "Download handoff file", "retained original handoff.txt");
  assert.equal(retainedDownload.hash, downloadedUpdate.hash);
  await sender.evaluate("window.unavailableSupplement=''; true");
  await verify(sender);
  await sideBySide(sender, "Version at snapshot time\n3", "Version at snapshot time\n4");
  assert.ok(!(await read(sender, panel)).includes("Verified original evidence handoff summary"));
  assert.match(await sender.evaluate("document.querySelector('#ca-config-save pre').textContent"),
    new RegExp("snapshotSha256=" + later.hash));
  console.log("RPF275_CONFIG_SAVE_SUPPLEMENT_OK failures=4 original_bytes=equal retry=verified");

  const changed = await make("same version changed settings", { ...snapshotDoc, current: state(3, "7") });
  const older = await make("previous observation", { ...snapshotDoc, current: desired });
  const pairFiles = [];
  for (const [file, message, reason] of [
    [changed, "Settings differ at the same version.", "VERSION_CONTENT_CONFLICT"],
    [older, "Lower version. Check the supplied order.", "LOWER_VERSION"],
  ]) {
    await add(sender, file);
    assert.equal(await read(sender, panel + " .ca-config-pair"), undefined);
    await verify(sender);
    await has(sender, message);
    await has(sender, "pause further writes");
    assert.ok(await sender.evaluate("document.querySelector('.ca-config-dispute').getBoundingClientRect().top < "
      + "document.querySelector('#ca-config-save .ca-columns').getBoundingClientRect().top"));
    for (const width of [390, 1280]) {
      await sender.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
      assert.ok(await sender.evaluate("document.documentElement.scrollWidth <= innerWidth"), width);
    }
    assert.equal(await read(sender, panel + " pre"), undefined);
    assert.ok(!(await read(sender, panel)).includes("Copy handoff summary"));
    const pin = await until("pair review digest", () => read(sender, panel + " .ca-config-pair code"));
    const name = "config-review-" + pin.slice(0, 16) + ".json";
    const before = await count(sender);
    const record = await sender.download("Download review record", name, pin, 0, name, panel + " .ca-config-pair button");
    assert.equal(await count(sender), before);
    pairFiles.push({ file, record, pin, reason });
  }

  const rollbackNote = run(python, ["-E", "-S", "-B", "-m",
    "runtime.runproof_runtime.effectwitness.competition_agent_investigate", "config-save", intent.file,
    "--request", operation.number, "--intent-sha256", intent.hash, "--snapshot", rollback.file,
    "--snapshot-sha256", rollback.hash, "--print-handoff"]);
  assert.equal(rollbackNote.exit, 0, rollbackNote.stderr);
  for (const [note, first, second] of [[latest, snapshot, rollback], [rollbackNote.stdout, rollback, snapshot]]) {
    await loadHandoff(sender, note);
    await pick(sender, "intent", intent);
    await pick(sender, "snapshot", first);
    await add(sender, second);
    await verify(sender);
    await sideBySide(sender, "Save confirmed", "Rollback confirmed");
    await has(sender, "The save and rollback evidence conflict for the same request.");
    await has(sender, "pause further writes");
    assert.ok(!(await read(sender, panel)).includes("close this investigation"));
    assert.equal(await read(sender, panel + " .ca-handoff-file"), undefined);
    assert.equal(await read(sender, panel + " pre"), undefined);
  }
  console.log("RPF273_CONFIG_SAVE_CONFLICT_OK orders=2 confirmed_handoff_exports=0");

  const mixed = await make("mixed receipt", { ...snapshotDoc,
    rollback: { kind: "FIXTURE_RECEIPT_COMPLETION_REJECTED", httpStatus: 500, serverLogSha256: "e".repeat(64) } });
  const mixedNote = run(python, ["-E", "-S", "-B", "-m",
    "runtime.runproof_runtime.effectwitness.competition_agent_investigate", "config-save", intent.file,
    "--request", operation.number, "--intent-sha256", intent.hash, "--snapshot", mixed.file,
    "--snapshot-sha256", mixed.hash, "--print-handoff"]);
  assert.equal(mixedNote.exit, 2, mixedNote.stderr);
  for (const second of [snapshot, rollback]) {
    await loadHandoff(sender, mixedNote.stdout);
    await pick(sender, "intent", intent);
    await pick(sender, "snapshot", mixed);
    await add(sender, second);
    await verify(sender);
    await sideBySide(sender, "The available evidence is contradictory.",
      second === snapshot ? "Save confirmed" : "Rollback confirmed");
    await has(sender, "pause further writes");
    assert.ok(!(await read(sender, panel)).includes("close this investigation"));
    assert.equal(await read(sender, panel + " .ca-handoff-file"), undefined);
    assert.equal(await read(sender, panel + " pre"), undefined);
  }
  console.log("RPF340_INTERNAL_CONFLICT_OK supplements=2 confirmed_handoff_exports=0");

  for (const [name, text, initial, supplemental, observed] of [
    ["wrong claim", sent.replace("reason=READBACK_UNAVAILABLE", "reason=ORIGINAL_RECEIPT_MISSING"),
      null, snapshot, "Manual review needed"],
    ["wrong version", latest.replace("currentVersion=3", "currentVersion=4"),
      snapshot, later, "Save confirmed"],
  ]) {
    const notePath = join(scratch, name + ".txt");
    const bytes = Buffer.from(text, "utf8");
    const hash = digest(bytes);
    await writeFile(notePath, bytes);
    await loadHandoffFile(receiver, { path: notePath, hash });
    await has(receiver, "Handoff request and fingerprints loaded.");
    await pick(receiver, "intent", intent);
    if (initial) await pick(receiver, "snapshot", initial);
    await add(receiver, supplemental);
    const beforeMismatch = await count(receiver);
    await verify(receiver);
    await has(receiver, "The reported conclusion differs from this recheck.");
    await has(receiver, observed);
    await has(receiver, "pause further writes");
    assert.equal(await count(receiver), beforeMismatch + 1);
    assert.equal(await read(receiver, comparison), undefined);
    assert.equal(await read(receiver, panel + " .ca-handoff-file"), undefined);
    assert.equal(await read(receiver, panel + " pre"), undefined);
    assert.ok(!(await read(receiver, panel)).includes("Copy handoff summary"));
    const independent = run(python, ["-E", "-S", "-B", "-m",
      "runtime.runproof_runtime.effectwitness.competition_agent_investigate", "config-save", intent.file,
      "--handoff", notePath, "--handoff-sha256", hash, ...(initial ? ["--snapshot", initial.file] : []),
      "--additional-snapshot", supplemental.file, "--additional-snapshot-sha256", supplemental.hash, "--print-handoff"]);
    assert.equal(independent.exit, 3, independent.stderr);
    assert.equal(JSON.parse(independent.stdout).reason, "HANDOFF_RESULT_MISMATCH");
    assert.deepEqual(await readFile(notePath), bytes);
  }
  await loadHandoffFile(receiver, downloadedUpdate);
  await has(receiver, "Handoff request and fingerprints loaded.");
  await pick(receiver, "intent", intent);
  await pick(receiver, "snapshot", snapshot);
  await add(receiver, later);
  await verify(receiver);
  await sideBySide(receiver, "Version at snapshot time\n3", "Version at snapshot time\n4");
  await has(receiver, "Additional snapshot handoff summary");
  console.log("RPF278_CONFIG_SAVE_ASSERTION_OK refused=2 copy=0 extra_reads=0 recovery=verified");

  for (const edit of [
    () => fill(receiver, "handoffFileSha", "0".repeat(64)),
    () => pick(receiver, "handoffFile", { file: downloadedInitial.path }),
    () => fill(receiver, "handoff", latest),
  ]) {
    const before = await count(receiver);
    await edit();
    assert.equal(await receiver.evaluate("document.querySelector('#ca-config-save [name=requestNumber]').readOnly"), false);
    assert.equal(await receiver.evaluate("document.querySelector('#ca-config-save [name=requestNumber]').value"), "");
    assert.equal(await read(receiver, comparison), undefined);
    await verify(receiver);
    await has(receiver, "Enter the original request number");
    assert.equal(await count(receiver), before);
    await loadHandoffFile(receiver, downloadedUpdate);
    await has(receiver, "Handoff request and fingerprints loaded.");
  }
  await pick(receiver, "intent", intent);
  await pick(receiver, "snapshot", snapshot);
  await add(receiver, later);
  await verify(receiver);
  await sideBySide(receiver, "Version at snapshot time\n3", "Version at snapshot time\n4");
  console.log("RPF284_HANDOFF_EDIT_OK fields=3 stale_posts=0 reload=verified");

  await loadHandoff(receiver, sent);
  await pick(receiver, "intent", intent);
  await add(receiver, snapshot);
  await receiver.evaluate("window.holdSnapshot=" + JSON.stringify(snapshot.hash));
  await verify(receiver);
  await until("additional result is delayed", () => receiver.evaluate("typeof deliverSupplement === 'function'"));
  await receiver.click(buttons, "Clear configuration evidence");
  await receiver.evaluate("deliverSupplement();true");
  await until("obsolete supplementary reply read", () => receiver.evaluate("window.supplementRead === true"));
  assert.equal(await read(receiver, comparison), undefined);
  assert.equal(await receiver.evaluate("Boolean(document.querySelector('#ca-config-save dd'))"), false);
  assert.equal(await read(receiver, panel + " .ca-handoff-file"), undefined);

  await receiver.evaluate(`(() => {
    const originalRead = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = function () {
      if (this.name !== ${JSON.stringify(downloadedInitial.name)}) return originalRead.call(this);
      File.prototype.arrayBuffer = originalRead; // Delay only this read, not subsequent receipts of the same file.
      return originalRead.call(this).then(bytes => new Promise(resolve => {
        window.finishHandoffRead = () => { resolve(bytes); setTimeout(() => window.handoffReadFinished = true, 0); };
      }));
    };
    return true;
  })()`);
  const beforeFileClear = await count(receiver);
  await loadHandoffFile(receiver, downloadedInitial);
  await has(receiver, "Checking the handoff file fingerprint.");
  await until("handoff file read is held", () => receiver.evaluate("typeof finishHandoffRead === 'function'"));
  await receiver.click(buttons, "Clear configuration evidence");
  await receiver.evaluate("finishHandoffRead();true");
  await until("obsolete handoff file read completes", () => receiver.evaluate("window.handoffReadFinished === true"));
  assert.equal(await count(receiver), beforeFileClear);
  assert.ok(!await receiver.hasText("Handoff request and fingerprints loaded."));
  assert.equal(await receiver.evaluate("document.querySelector('#ca-config-save [name=requestNumber]').value"), "");
  const importResult = { fileLoaded: true, wrongFingerprintRejected: true, malformedAndOversizedRejected: true,
    discardedLateRead: true, importRequests: 0, provider: 0 };
  t.diagnostic("RPF-269 " + JSON.stringify(importResult));

  await loadHandoff(receiver, sent);
  await pick(receiver, "intent", intent);
  await add(receiver, wrongRequest);
  await receiver.click(buttons, "Add another snapshot");
  await pick(receiver, "additionalSnapshot2", later);
  await fill(receiver, "additionalSha2", later.hash);
  const history = panel + " .ca-config-series";
  await verify(receiver);
  await has(receiver, "Replace the rejected files before downloading the record.");
  assert.ok((await read(receiver, history)).includes("#1 · The snapshot belongs to a different configuration request."));
  assert.equal(await read(receiver, history + " button"), undefined);
  await add(receiver, rollback);
  assert.equal(await read(receiver, history), undefined);
  await verify(receiver);
  await has(receiver, "#2 ↔ #1");
  assert.ok((await read(receiver, history)).includes("Review this request manually. Pause writes."));
  const downloadReview = async () => {
    const pin = await until("review file digest", () => read(receiver, history + " .ca-handoff-file code"));
    const before = await count(receiver);
    const name = "config-review-" + pin.slice(0, 16) + ".json";
    const file = await receiver.download("Download review record", name, pin, 0, name, history + " button");
    assert.equal(await count(receiver), before);
    return { pin, file, record: JSON.parse(await readFile(file, "utf8")) };
  };
  const dispute = await downloadReview();
  assert.equal(dispute.record.status, "NEEDS_REVIEW");
  await add(receiver, snapshot);
  await receiver.click(buttons, "Add another snapshot");
  await pick(receiver, "additionalSnapshot3", later);
  await fill(receiver, "additionalSha3", later.hash);
  await verify(receiver);
  await has(receiver, "Identical file to #2");
  const resolved = await downloadReview();
  assert.deepEqual(resolved.record.rows.map(row => row.currentVersion), [null, "3", "4", "4"]);
  assert.deepEqual(resolved.record.rows.map(row => row.originalVersion), [null, "2", "2", "2"]);
  for (const width of [390, 1280]) {
    await receiver.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await receiver.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-config-series').scrollWidth <= document.querySelector('.ca-config-series').clientWidth"), width);
  }
  await receiver.click(buttons, "Remove last snapshot");
  assert.equal(await read(receiver, history), undefined);
  await loadHandoff(receiver, latest);
  assert.equal(await receiver.evaluate("Boolean(document.querySelector('[name=additionalSnapshot2]'))"), false);
  assert.equal(await receiver.evaluate("document.querySelector('#ca-config-save [name=additionalSnapshot]').files.length"), 0);

  await receiver.click(buttons, "Receive a review record");
  const addFiles = async files => {
    const { root: tree } = await receiver.page("DOM.getDocument");
    const { nodeId } = await receiver.page("DOM.querySelector", { nodeId: tree.nodeId, selector: control("receivedFiles") });
    await receiver.page("DOM.setFileInputFiles", { nodeId, files });
  };
  const recompute = () => receiver.click(buttons, "Recompute from files");
  const archiveButton = ".ca-review-download button";
  const noResult = async () => {
    assert.equal(await read(receiver, history), undefined);
    assert.equal(await read(receiver, ".ca-review-diff"), undefined);
    assert.equal(await read(receiver, archiveButton), undefined);
  };
  const saveArchive = async (pin, pair = false) => {
    const posts = await count(receiver);
    const name = (pair ? "config-comparison-" : "config-originals-") + pin.slice(0, 16) + ".zip";
    const label = pair ? "Download A, B and report (ZIP)" : "Download verified files (ZIP)";
    await receiver.evaluate(`window.originalReader = File.prototype.arrayBuffer;
      File.prototype.arrayBuffer = () => { throw Error("archive reread a source file"); }; true`);
    try {
      const path = await receiver.download(label, name, bytes => assert.equal(bytes.readUInt32LE(), 0x04034b50),
        0, name, archiveButton);
      assert.equal(await count(receiver), posts);
      return path;
    } finally {
      await receiver.evaluate("File.prototype.arrayBuffer = window.originalReader; true");
    }
  };
  const shared = [later.file, intent.file, downloadedInitial.path];
  await fill(receiver, "recordPin", resolved.pin);
  await fill(receiver, "handoffPin", downloadedInitial.hash);
  const unsortedPosts = await count(receiver);
  await addFiles([resolved.file]);
  await has(receiver, "Record and handoff 1 / 2");
  const requestList = () => receiver.copy("Copy missing file list", buttons);
  const oldList = await requestList();
  const scope = digest(resolved.pin + ":" + downloadedInitial.hash);
  assert.equal(oldList, "RunProof · A · Please send these files first (SHA-256)\nNeeded Handoff · "
    + downloadedInitial.hash + "\nReview ID · " + scope);
  const openEarlier = async () => {
    if (!await receiver.evaluate("document.querySelector('.ca-supplement details').open")) {
      await receiver.click(".ca-supplement summary", "Check an earlier list");
    }
  };
  await openEarlier();
  await fill(receiver, "earlierList", oldList);
  await has(receiver, "Current list matches.");
  await addFiles([intent.file, downloadedInitial.path, wrongRequest.file]);
  await has(receiver, "Originals selected 3 / 5");
  const recent = () => read(receiver, ".ca-latest-addition");
  assert.match(await recent(), /Files just added: 3 · New originals: 2/);
  for (const hint of ["File #2 · Intent", "File #3 · Handoff", "Outside this review · #4"]) {
    assert.ok((await recent()).includes(hint), hint);
  }
  await has(receiver, "List outdated or different.");
  assert.ok(!(await read(receiver, ".ca-supplement")).includes("List copied."));
  const twoNeeded = await requestList();
  assert.equal(twoNeeded, ["RunProof · A · Please send one original per digest (SHA-256)",
    "Needed Follow-up #1 · " + snapshot.hash, "Needed Follow-up #2 · Follow-up #3 · " + later.hash,
    "Review ID · " + scope].join("\n"));
  for (const width of [390, 1280]) {
    await receiver.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await receiver.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-supplement').scrollWidth <= document.querySelector('.ca-supplement').clientWidth"), width);
  }
  await receiver.click(buttons, "Clear selected files");
  await addFiles([...shared, resolved.file, wrongRequest.file]);
  await has(receiver, "Originals selected 4 / 5");
  assert.equal(await recent(), undefined);
  await has(receiver, "Needed Follow-up #1");
  const oneNeeded = await requestList();
  assert.equal(oneNeeded, twoNeeded.split("\n").filter(line => !line.includes("#2")).join("\n"));
  await has(receiver, "Outside this review");
  await has(receiver, "Follow-up #2 · Follow-up #3");
  assert.equal(await count(receiver), unsortedPosts);
  await noResult();
  await recompute();
  await has(receiver, "Missing Follow-up #1");
  await has(receiver, snapshot.hash);
  await has(receiver, "Unlisted or unreadable file");
  assert.equal(await requestList(), oneNeeded);
  assert.equal((await read(receiver, ".ca-receiver")).split(snapshot.hash).length, 2);
  await noResult();
  await receiver.click(buttons, "Remove #5");
  await addFiles([snapshot.file]);
  await recompute();
  await has(receiver, "Original files match the review record.");
  await has(receiver, "Identical file to #2");
  assert.equal(await read(receiver, history + " .ca-handoff-file code"), resolved.pin);
  assert.ok((await read(receiver, ".ca-receiver ol")).includes("Follow-up #2 · Follow-up #3"));
  const receiveBody = await receiver.evaluate("configPosts.at(-1).body.receive");
  assert.equal(receiveBody.files.length, 5);
  assert.ok(!JSON.stringify(receiveBody).includes("snapshot.json"));
  const receivedFiles = [...shared, resolved.file, snapshot.file];
  const singleZip = await saveArchive(resolved.pin);
  const beforeDownload = await count(receiver);
  await receiver.download("Download review record", "config-review-" + resolved.pin.slice(0, 16) + ".json",
    await readFile(resolved.file), 0, "recomputed.json", history + " button");
  assert.equal(await count(receiver), beforeDownload);
  await receiver.click(panel + " .ca-folder-command summary", "Check a folder in the terminal");
  const folderCommand = await receiver.copy("Copy folder check", buttons);
  assert.ok(folderCommand.includes(resolved.pin) && folderCommand.includes(downloadedInitial.hash));
  const switchTerminal = (value) => receiver.evaluate(`(() => {
    const select = document.querySelector('#ca-config-save select[name=configCommandShell]');
    select.value = ${JSON.stringify(value)};
    select.dispatchEvent(new Event('change', { bubbles: true }));
    return select.value;
  })()`);
  const beforeSwitch = await count(receiver);
  assert.equal(await switchTerminal("posix"), "posix");
  const posixFolderCommand = await receiver.copy("Copy folder check", buttons);
  assert.ok(posixFolderCommand.includes(resolved.pin) && posixFolderCommand.includes(downloadedInitial.hash));
  assert.equal(await count(receiver), beforeSwitch);
  for (const width of [390, 1280]) {
    await receiver.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await receiver.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-receiver').scrollWidth <= document.querySelector('.ca-receiver').clientWidth"), width);
  }
  assert.equal(await switchTerminal("powershell"), "powershell");
  await addFiles([intent.file]);
  await recompute();
  await has(receiver, "No files missing. Remove the flagged files and recompute.");
  await noResult();
  await receiver.click(buttons, "Remove #6");
  await addFiles([later.file]);
  await has(receiver, "Removing duplicates is optional.");
  await recompute();
  await has(receiver, "Original files match the review record.");
  assert.equal(await receiver.evaluate("configPosts.at(-1).body.receive.files.length"), 6);
  await receiver.download("Download verified files (ZIP)", basename(singleZip), await readFile(singleZip),
    0, "repeated-single.zip", archiveButton);
  await fill(receiver, "recordPin", dispute.pin);
  await noResult();
  assert.equal(await read(receiver, ".ca-receiver ol"), undefined);
  await addFiles([dispute.file, ...shared, rollback.file]);
  await recompute();
  await has(receiver, "Review this request manually. Pause writes.");
  await has(receiver, "#2 ↔ #1");
  await receiver.click(buttons, "Compare another review");
  await fill(receiver, "otherRecordPin", resolved.pin);
  const addOther = async files => {
    const { root: tree } = await receiver.page("DOM.getDocument");
    const { nodeId } = await receiver.page("DOM.querySelector", { nodeId: tree.nodeId, selector: control("otherFiles") });
    await receiver.page("DOM.setFileInputFiles", { nodeId, files });
  };
  const compareReviews = () => receiver.click(buttons, "Recompute both reviews");
  const beforeRequests = await count(receiver);
  await addOther(receivedFiles.slice(0, -1));
  await has(receiver, "Originals selected 4 / 5");
  await openEarlier();
  await fill(receiver, "earlierList", oneNeeded);
  await has(receiver, "List outdated or different.");
  const bList = await requestList();
  assert.equal(bList, oneNeeded.replace("· A ·", "· B ·"));
  await fill(receiver, "earlierList", bList);
  await has(receiver, "Current list matches.");
  await receiver.evaluate("navigator.clipboard.writeText=async()=>{ throw new Error('denied') };true");
  await receiver.click(buttons, "Copy missing file list");
  await has(receiver, "Clipboard unavailable. Copy the list above manually.");
  assert.equal(await read(receiver, ".ca-supplement pre"), bList);
  await receiver.evaluate("navigator.clipboard.writeText=async text=>handoffCopies.push(text);true");
  assert.equal(await count(receiver), beforeRequests);
  await compareReviews();
  await has(receiver, "B files incomplete.");
  await has(receiver, "Missing Follow-up #1");
  await has(receiver, snapshot.hash);
  await noResult();
  await addOther([snapshot.file]);
  await has(receiver, "Originals selected 5 / 5");
  assert.match(await recent(), /Files just added: 1 · New originals: 1/);
  assert.ok((await recent()).includes("File #5 · Follow-up #1"));
  assert.equal(await read(receiver, ".ca-supplement > div button"), undefined);
  assert.equal(await read(receiver, ".ca-list-download"), undefined);
  assert.equal(await read(receiver, ".ca-list-digest"), undefined);
  assert.equal(await receiver.evaluate("!!document.querySelector('[name=earlierListFile]')"), true);
  await has(receiver, "Selection complete. Recompute from files.");
  await has(receiver, "List outdated or different.");
  assert.equal(await count(receiver), beforeRequests + 1);
  await compareReviews();
  await has(receiver, "First difference #1");
  assert.equal(await read(receiver, ".ca-supplement"), undefined);
  t.diagnostic("RPF-521 missing originals requested once, stale and cross-set lists refused, clipboard fallback worked without a POST");
  await has(receiver, "#1 A · Rollback confirmed");
  await has(receiver, "#1 B · Save confirmed");
  await has(receiver, "Identical within this set #2");
  await has(receiver, "Keep both sets. Pause writes for manual review.");
  await has(receiver, "2 differing positions");
  await has(receiver, "B vs A · 1 fewer, 2 more");
  await has(receiver, "Distinct fingerprints only in A: 1, only in B: 1");
  await has(receiver, "A remains unresolved even though B has a verdict.");
  const diffPosts = await count(receiver);
  const lookup = ".ca-review-diff .ca-occurrences";
  await fill(receiver, "findSnapshot", "ROLLBACK SNAPSHOT.JSON");
  const matches = () => receiver.evaluate("document.querySelectorAll('.ca-fingerprint').length");
  assert.equal(await matches(), 1);
  await receiver.evaluate("document.querySelector('.ca-fingerprint summary').click(); true");
  assert.ok((await read(receiver, lookup)).includes(rollback.hash));
  assert.ok((await read(receiver, lookup)).includes("No follow-up here uses this file"));
  assert.ok((await read(receiver, lookup)).includes("A (1) #1"));
  await fill(receiver, "findSnapshot", "not-a-matching-name");
  await has(receiver, "No matching follow-ups.");
  assert.equal(await matches(), 0);
  await fill(receiver, "findSnapshot", later.hash.toUpperCase());
  assert.equal(await matches(), 1);
  assert.ok((await read(receiver, lookup)).includes("A (1) #2"));
  assert.ok((await read(receiver, lookup)).includes("B (2) #2, #3"));
  await receiver.evaluate("document.querySelector('.ca-fingerprint summary').click(); true");
  assert.ok((await read(receiver, lookup)).includes("later snapshot.json"));
  await receiver.click(buttons, "Show all follow-ups");
  assert.equal(await matches(), 3);
  assert.equal(await count(receiver), diffPosts);
  const comparedBody = await receiver.evaluate("configPosts.at(-1).body.compare");
  assert.ok(comparedBody.before && comparedBody.after);
  assert.ok(!JSON.stringify(comparedBody).includes("snapshot.json"));
  const diffPin = await read(receiver, ".ca-review-diff .ca-handoff-file code");
  const diffName = "config-diff-" + diffPin.slice(0, 16) + ".json";
  const postCount = await count(receiver);
  const diffPath = await receiver.download("Download difference report", diffName, diffPin, 0, diffName,
    ".ca-review-diff .ca-handoff-file button");
  const diffRecord = JSON.parse(await readFile(diffPath, "utf8"));
  const pairZip = await saveArchive(diffPin, true);
  assert.deepEqual(diffRecord.differentSlots, [1, 3]);
  assert.equal(diffRecord.before.recordSha256, dispute.pin);
  assert.equal(diffRecord.after.recordSha256, resolved.pin);
  assert.equal(diffRecord.status, "NEEDS_REVIEW");
  assert.ok(!JSON.stringify(diffRecord).includes("snapshot.json"));
  assert.ok(!Object.hasOwn(diffRecord, "occurrences"));
  await receiver.click(panel + " .ca-folder-command summary", "Recheck both reviews and the report offline");
  const diffCommand = await receiver.copy("Copy difference check", buttons);
  for (const pin of [dispute.pin, resolved.pin, downloadedInitial.hash, diffPin]) assert.ok(diffCommand.includes(pin));
  assert.equal(await switchTerminal("posix"), "posix");
  const posixDiffCommand = await receiver.copy("Copy difference check", buttons);
  for (const pin of [dispute.pin, resolved.pin, downloadedInitial.hash, diffPin]) assert.ok(posixDiffCommand.includes(pin));
  assert.equal(await switchTerminal("powershell"), "powershell");
  assert.equal(await count(receiver), postCount);
  for (const width of [390, 1280]) {
    await receiver.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await receiver.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-review-diff').scrollWidth <= document.querySelector('.ca-review-diff').clientWidth"), width);
  }
  const toggleReport = () => receiver.evaluate("document.querySelector('[name=checkReport]').click();true");
  const checkReport = () => receiver.click(buttons, "Recompute and check report");
  const checkDisabled = () => receiver.evaluate("document.querySelector('.ca-receiver button[type=submit]').disabled");
  await toggleReport();
  await noResult();
  assert.equal(await checkDisabled(), true);
  await pick(receiver, "receivedReport", { file: diffPath });
  assert.equal(await checkDisabled(), true);
  await fill(receiver, "receivedReportPin", "0".repeat(64));
  await checkReport();
  await has(receiver, "Report digest mismatch.");
  await noResult();
  assert.equal(await count(receiver), postCount);
  await fill(receiver, "receivedReportPin", diffPin);
  await addOther([diffPath]);
  await checkReport();
  await has(receiver, "The report duplicates a selected original.");
  await noResult();
  assert.equal(await count(receiver), postCount);
  await receiver.click(buttons, "Remove B #" + (receivedFiles.length + 1));
  const changedReport = await make("different formatting", diffRecord);
  await pick(receiver, "receivedReport", changedReport);
  await fill(receiver, "receivedReportPin", changedReport.hash);
  await checkReport();
  await has(receiver, "Digest matched, but the report differs from recomputation.");
  await noResult();
  // Independently reconstruct B -> A from the originals, not the received report.
  const reversePath = join(scratch, "reverse.json");
  const reverseCheck = run(python, ["-E", "-S", "-B", "-X", "utf8", "-c", `
import json, sys
from pathlib import Path
from integrations.config_center.review_diff import compare
from integrations.config_center.save_followup import _canonical
handoff, left, right, out = json.loads(sys.argv[1])
def side(data):
    return data[0], list(map(Path, data[1]))
result = compare(handoff, side(left), side(right))
with Path(out).open("xb") as stream:
    stream.write(_canonical(result["report"]))
`, JSON.stringify([downloadedInitial.hash, [resolved.pin, receivedFiles],
    [dispute.pin, [dispute.file, ...shared, rollback.file]], reversePath])]);
  assert.equal(reverseCheck.exit, 0, reverseCheck.stderr);
  const reverseReport = await readEvidence(reversePath);
  const pinsOnly = await make("swapped pins", { ...diffRecord,
    before: { ...diffRecord.before, recordSha256: resolved.pin },
    after: { ...diffRecord.after, recordSha256: dispute.pin } });
  const padded = join(scratch, "reverse with space.json");
  await writeFile(padded, Buffer.concat([reverseReport.bytes, Buffer.from(" ")]), { flag: "wx" });
  for (const report of [pinsOnly, await readEvidence(padded), reverseReport]) {
    await pick(receiver, "receivedReport", report);
    await fill(receiver, "receivedReportPin", report.hash);
    await checkReport();
    await has(receiver, report === reverseReport ? "The report matches the reverse order byte for byte."
      : "Digest matched, but the report differs from recomputation.");
    await has(receiver, "Pause writes.");
    await noResult();
  }
  t.diagnostic("RPF-571 only the independently reconstructed reverse bytes identified the opposite order");
  const selectReport = async () => {
    await pick(receiver, "receivedReport", { file: diffPath });
    await fill(receiver, "receivedReportPin", diffPin);
    await checkReport();
    await has(receiver, "Received report matches the recomputed bytes");
    await has(receiver, "Keep both sets. Pause writes for manual review.");
    assert.equal(await read(receiver, ".ca-review-diff .ca-handoff-file code"), diffPin);
  };
  await selectReport();
  assert.deepEqual(await receiver.evaluate("configPosts.slice(" + postCount + ").map(p => p.body)"),
    Array(5).fill({ compare: comparedBody }));
  await receiver.click(panel + " .ca-folder-command summary", "Recheck both reviews and the report offline");
  assert.equal(await receiver.copy("Copy difference check", buttons), diffCommand);
  await fill(receiver, "receivedReportPin", "invalid");
  await noResult();
  await selectReport();
  await pick(receiver, "receivedReport", changedReport);
  await noResult();
  await selectReport();
  await addOther([dispute.file]);
  await checkReport();
  await has(receiver, "B has no missing files. Remove the flagged files and recompute.");
  await has(receiver, "#6 Unlisted or unreadable file");
  await noResult();
  await receiver.click(buttons, "Remove B #6");
  await addOther([later.file, later.file]);
  await checkReport();
  await has(receiver, "#7 Extra copy");
  await noResult();
  await receiver.click(buttons, "Remove B #7");
  await has(receiver, "Removing duplicates is optional.");
  assert.ok(!(await read(receiver, ".ca-receiver")).includes("Remove extras and recompute"));
  await checkReport();
  await has(receiver, "Received report matches the recomputed bytes");
  assert.equal(await receiver.evaluate("configPosts.at(-1).body.compare.after.files.length"), 6);
  await receiver.download("Download A, B and report (ZIP)", basename(pairZip), await readFile(pairZip),
    0, "repeated-pair.zip", archiveButton);
  await receiver.click(buttons, "Remove B #6");
  await noResult();
  await selectReport();
  t.diagnostic("RPF-572 repeated references preserved both ZIPs byte for byte, extra copies and unrelated files blocked");
  for (const width of [390, 1280]) {
    await receiver.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await receiver.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-receiver').scrollWidth <= document.querySelector('.ca-receiver').clientWidth"), width);
  }
  await receiver.evaluate("window.deliverSupplement = undefined; window.supplementRead = false; window.holdComparison = true");
  await checkReport();
  await until("report check held", () => receiver.evaluate("typeof deliverSupplement === 'function'"));
  await toggleReport();
  await receiver.evaluate("deliverSupplement(); true");
  await until("obsolete report check read", () => receiver.evaluate("window.supplementRead === true"));
  await noResult();
  t.diagnostic("RPF-519 received report verified locally, re-pinned changes refused, stale match cleared, manual hold preserved");

  await receiver.evaluate("window.holdComparison = false");
  const beforeSorting = await count(receiver);
  const mixedFolder = join(scratch, "mixed");
  await mkdir(mixedFolder);
  const collision = join(mixedFolder, "later snapshot.json");
  await writeFile(collision, await readFile(wrongRequest.file));
  await addOther([collision, intent.file, diffPath]);
  await has(receiver, "Files just added: 3 · New originals: 0");
  for (const hint of ["Outside this review · #6", "Duplicates · #7 matches #2", "Possible reports to check separately · #8"]) {
    assert.ok((await recent()).includes(hint), hint);
  }
  await has(receiver, "Same name, different contents");
  await has(receiver, "Same contents as #2");
  await has(receiver, "Possible difference report. Check separately.");
  await noResult();
  await compareReviews();
  await has(receiver, "Move the difference report to the report field");
  await receiver.click(buttons, "Move to report field #8");
  assert.equal(await checkDisabled(), true);
  assert.equal(await receiver.evaluate("document.querySelector('[name=receivedReportPin]').value"), "");
  await has(receiver, "Keep only 5 required files");
  assert.equal(await recent(), undefined);
  await receiver.click(buttons, "Keep only 5 required files");
  await fill(receiver, "receivedReportPin", diffPin);
  assert.equal(await count(receiver), beforeSorting);
  await checkReport();
  await has(receiver, "Received report matches the recomputed bytes");
  await has(receiver, "Keep both sets. Pause writes for manual review.");
  assert.equal(await count(receiver), beforeSorting + 1);
  assert.deepEqual(await receiver.evaluate("configPosts.at(-1).body.compare"), comparedBody);
  await toggleReport();
  await noResult();

  // Release an old mixed preview after selection has already changed.
  await receiver.evaluate(`(() => {
    const read = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = function() {
      if (this.name !== ${JSON.stringify(diffName)}) return read.call(this);
      File.prototype.arrayBuffer = read;
      return read.call(this).then(bytes => new Promise(resolve => {
        window.resumeSorting = () => { resolve(bytes); setTimeout(() => window.sortedLate = true, 0); };
      }));
    };
    return true;
  })()`);
  await addOther([diffPath]);
  await until("local preview delayed", () => receiver.evaluate("typeof resumeSorting === 'function'"));
  assert.equal(await checkDisabled(), true);
  await receiver.click(buttons, "Remove B #6");
  await has(receiver, "Follow-up #2 · Follow-up #3");
  await receiver.evaluate("resumeSorting(); true");
  await until("old selection released", () => receiver.evaluate("window.sortedLate === true"));
  assert.equal(await recent(), undefined);
  t.diagnostic("RPF-524 staged A and B additions identified new originals, duplicates and exclusions without stale progress");
  assert.ok(!(await read(receiver, ".ca-file-selection")).includes("Possible difference report"));
  assert.equal(await count(receiver), beforeSorting + 1);
  t.diagnostic("RPF-520 mixed files sorted locally, misplaced report isolated, late preview discarded and original hold reproduced");

  await receiver.evaluate("window.deliverSupplement = undefined; window.supplementRead = false; window.holdComparison = true");
  await compareReviews();
  await until("comparison held", () => receiver.evaluate("typeof deliverSupplement === 'function'"));
  await receiver.click(buttons, "Remove B #1");
  await receiver.evaluate("deliverSupplement(); true");
  await until("obsolete comparison read", () => receiver.evaluate("window.supplementRead === true"));
  await noResult();
  await receiver.click(buttons, "Back to receiver");
  await recompute();
  await has(receiver, "#2 ↔ #1");
  await receiver.click(buttons, "Append a new snapshot");
  await noResult();
  const originalPosts = await count(receiver);
  await pick(receiver, "appendSnapshot", snapshot);
  await fill(receiver, "appendPin", "0".repeat(64));
  await receiver.click(buttons, "Recompute and append");
  await has(receiver, "The file does not match the trusted SHA-256.");
  assert.equal(await count(receiver), originalPosts);
  await noResult();
  await fill(receiver, "appendPin", snapshot.hash);
  await receiver.click(buttons, "Recompute and append");
  await has(receiver, "Original record checked. New snapshot appended.");
  await has(receiver, "After · Manual review needed");
  await has(receiver, "#2 ↔ #1");
  const continued = await downloadReview();
  const updatedZip = await saveArchive(continued.pin);
  assert.notEqual(continued.pin, dispute.pin);
  assert.deepEqual(continued.record.rows.slice(0, -1), dispute.record.rows);
  assert.equal(continued.record.rows.at(-1).snapshotSha256, snapshot.hash);
  assert.deepEqual(continued.record.issues[0], dispute.record.issues[0]);
  await receiver.click(panel + " .ca-folder-command summary", "Check a folder in the terminal");
  const updatedCommand = await receiver.copy("Copy folder check", buttons);
  assert.ok(updatedCommand.includes(continued.pin) && !updatedCommand.includes(dispute.pin));
  assert.ok(updatedCommand.includes(downloadedInitial.hash));
  for (const width of [390, 1280]) {
    await receiver.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await receiver.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-receiver').scrollWidth <= document.querySelector('.ca-receiver').clientWidth"), width);
  }
  await pick(receiver, "appendSnapshot", wrongRequest);
  await noResult();
  assert.equal(await read(receiver, ".ca-folder-command"), undefined);
  await receiver.click(buttons, "Cancel append");
  await receiver.evaluate("window.deliverSupplement = undefined; window.supplementRead = false; window.holdReceipt = true");
  await recompute();
  await until("receipt held", () => receiver.evaluate("typeof deliverSupplement === 'function'"));
  await receiver.click(buttons, "Remove #1");
  await receiver.evaluate("deliverSupplement(); true");
  await until("obsolete receipt read", () => receiver.evaluate("window.supplementRead === true"));
  await noResult();
  await receiver.click(buttons, "Back to individual checks");
  assert.equal(await read(receiver, ".ca-receiver"), undefined);
  assert.equal(await receiver.evaluate("document.querySelector('#ca-config-save [name=requestNumber]').value"), "");

  const finderPosts = await count(sender);
  const addCandidates = async files => {
    const { root: tree } = await sender.page("DOM.getDocument");
    const { nodeId } = await sender.page("DOM.querySelector", { nodeId: tree.nodeId, selector: control("finderFiles") });
    assert.ok(nodeId);
    await sender.page("DOM.setFileInputFiles", { nodeId, files });
  };
  const candidateView = () => read(sender, ".ca-finder-results");
  await sender.click(buttons, "Find requested files");
  await fill(sender, "requestedList", twoNeeded);
  const mutableCopy = join(mixedFolder, "selected copy.json");
  await writeFile(mutableCopy, await readFile(later.file));
  await addCandidates([collision, later.file, mutableCopy, diffPath, intent.file]);
  await has(sender, "A · Found 1 / 2");
  await has(sender, "Follow-up #1 · Not found");
  await has(sender, "Follow-up #2 · Follow-up #3 · 2 candidates");
  await has(sender, "Same name, different contents");
  await has(sender, "Same contents as #2");
  await sender.click(".ca-finder-results summary", "Other files excluded · 3");
  await has(sender, "Possible difference report excluded");
  await addCandidates([snapshot.file]);
  await has(sender, "A · Found 2 / 2");
  await has(sender, "Review and roles unchecked.");
  assert.equal(await read(sender, ".ca-save-copy"), undefined);
  assert.ok(!(await candidateView()).includes("Save confirmed"));
  await sender.evaluate("document.querySelector('[name=checkRequest]').click();true");
  assert.equal(await candidateView(), undefined);
  const checkRoles = async pin => {
    await fill(sender, "finder-record", pin);
    await fill(sender, "finder-handoff", downloadedInitial.hash);
  };
  await checkRoles(dispute.pin);
  await has(sender, "List, digests or originals disagree.");
  assert.equal(await candidateView(), undefined);
  await fill(sender, "finder-record", resolved.pin);
  await has(sender, "Add the matching record and handoff.");
  await addCandidates([resolved.file, downloadedInitial.path]);
  await has(sender, "Listed roles match the reference material.");
  for (const width of [390, 1280]) {
    await sender.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    const widths = await sender.evaluate("[...document.querySelectorAll('.ca-finder input[type=text]')].map(el=>el.clientWidth)");
    assert.ok(widths.length === 2 && widths[0] > 0 && Math.abs(widths[0] - widths[1]) <= 1, widths);
  }
  const saveButtons = ".ca-finder-results .ca-save-copy";
  assert.equal(await sender.evaluate("document.querySelectorAll('.ca-finder-results .ca-save-copy').length"), 3);
  const savedLater = await sender.download("Save copy #3", "runproof-A-follow-up-2-" + later.hash + ".json",
    await readFile(later.file), 0, "chosen-later.json", saveButtons);
  const savedSnapshot = await sender.download("Save copy #6", "runproof-A-follow-up-1-" + snapshot.hash + ".json",
    await readFile(snapshot.file), 0, "chosen-snapshot.json", saveButtons);
  await has(sender, "Download requested. Check your downloads.");
  const expectedDownloads = () => events.filter(e => e.method === "Browser.downloadWillBegin").length;
  const starts = expectedDownloads();
  await sender.evaluate(`(() => {
    const read = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = function() {
      File.prototype.arrayBuffer = read;
      return read.call(this).then(bytes => new Promise(resolve => {
        window.resumeCopy = () => { resolve(bytes); setTimeout(() => window.copyRead = true, 0); };
      }));
    };
    return true;
  })()`);
  await sender.click(saveButtons, "Save copy #2");
  await until("copy held", () => sender.evaluate("!!window.resumeCopy"));
  await fill(sender, "finder-record", dispute.pin);
  await has(sender, "List, digests or originals disagree.");
  await sender.evaluate("resumeCopy();true");
  await until("stale copy released", () => sender.evaluate("window.copyRead"));
  await fill(sender, "finder-record", resolved.pin);
  await has(sender, "Listed roles match the reference material.");
  assert.equal(expectedDownloads(), starts);
  await writeFile(mutableCopy, await readFile(wrongRequest.file));
  await sender.click(saveButtons, "Save copy #3");
  await has(sender, "Files changed or unreadable. No download.");
  assert.equal(await candidateView(), undefined);
  await addCandidates([collision, later.file, later.file, diffPath, intent.file, snapshot.file, resolved.file, downloadedInitial.path]);
  await has(sender, "Listed roles match the reference material.");
  assert.equal(expectedDownloads(), starts);
  await sender.click(buttons, "Remove candidate #6");
  await has(sender, "A · Found 1 / 2");
  await addCandidates(Array(10).fill(snapshot.file));
  await has(sender, "More than 16 files.");
  assert.equal(await candidateView(), undefined);
  await sender.click(buttons, "Show previous selection");
  await has(sender, "A · Found 1 / 2");
  await fill(sender, "requestedList", twoNeeded.replace(" · Follow-up #3", ""));
  assert.equal(await candidateView(), undefined);
  assert.equal(await sender.evaluate("document.querySelector('[name=checkRequest]').checked"), true);
  assert.equal(await sender.evaluate("document.querySelector('[name=finder-record]').value"), "");
  await checkRoles(resolved.pin);
  await addCandidates(receivedFiles);
  await has(sender, "List, digests or originals disagree.");
  assert.equal(await candidateView(), undefined);
  await fill(sender, "requestedList", bList + "\nextra");
  await has(sender, "Invalid list.");
  assert.equal(await sender.evaluate("!!document.querySelector('[name=finderFiles]')"), false);
  await fill(sender, "requestedList", bList);
  await sender.evaluate("document.querySelector('[name=checkRequest]').click();true");
  const overLimit = join(mixedFolder, "oversize");
  await writeFile(overLimit, Buffer.alloc(32769));
  await addCandidates([overLimit]);
  await has(sender, "A file exceeds 32 KiB.");
  assert.equal(await candidateView(), undefined);
  await addCandidates([snapshot.file]);
  await has(sender, "B · Found 1 / 1");
  for (const width of [390, 1280]) {
    await sender.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await sender.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('.ca-finder').scrollWidth <= document.querySelector('.ca-finder').clientWidth"), width);
  }
  await sender.evaluate(`(() => {
    const read = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = function() {
      File.prototype.arrayBuffer = read;
      return read.call(this).then(bytes => new Promise(resolve => {
        window.resumeCandidate = () => { resolve(bytes); setTimeout(() => window.candidateDone = true, 0); };
      }));
    };
    return true;
  })()`);
  await addCandidates([later.file]);
  await until("candidate read pending", () => sender.evaluate("!!window.resumeCandidate"));
  await fill(sender, "requestedList", oldList);
  await addCandidates([downloadedInitial.path]);
  await has(sender, "A · Found 1 / 1");
  await sender.evaluate("resumeCandidate();true");
  await until("candidate released", () => sender.evaluate("window.candidateDone"));
  assert.ok((await candidateView()).includes("Handoff · 1 candidate"));
  await sender.evaluate("document.querySelector('[name=checkRequest]').click();true");
  await checkRoles(resolved.pin);
  const savedNote = await sender.download("Save copy #1", "runproof-A-handoff-" + downloadedInitial.hash + ".txt",
    await readFile(downloadedInitial.path), 0, "chosen-handoff.txt", saveButtons);
  assert.equal(expectedDownloads(), starts + 1);
  await sender.evaluate("File.prototype.arrayBuffer=async()=>{throw new Error('unreadable')};true");
  await addCandidates([wrongRequest.file]);
  await has(sender, "Read failed.");
  assert.equal(await candidateView(), undefined);
  await sender.click(buttons, "Back to individual checks");
  assert.equal(await read(sender, ".ca-finder"), undefined);
  assert.equal(await count(sender), finderPosts);
  t.diagnostic("RPF-522 copied requests matched local candidates once, edited references refused, late reads discarded without a POST");

  for (const width of [390, 1280]) {
    await sender.page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    assert.ok(await sender.evaluate("document.documentElement.scrollWidth <= innerWidth && "
      + "document.querySelector('#ca-config-save').scrollWidth <= document.querySelector('#ca-config-save').clientWidth"), width);
  }
  const externalRequests = events.filter(event => event.method === "ExternalRequest").length;
  assert.equal(externalRequests, 0);
  await browser.close();
  await web.close();
  const cli = [null, snapshot].map(file => run(python, ["-E", "-S", "-B", "-m",
    "runtime.runproof_runtime.effectwitness.competition_agent_investigate", "config-save", "--request", operation.number,
    intent.file, "--intent-sha256", intent.hash, ...(file ? ["--snapshot", file.file, "--snapshot-sha256", file.hash] : [])]));
  assert.deepEqual(cli.map(item => item.exit), [2, 0]);
  assert.deepEqual(cli.map(item => JSON.parse(item.stdout).currentVersion), [null, 3]);
  const handoffCommand = ["-E", "-S", "-B", "-m", "runtime.runproof_runtime.effectwitness.competition_agent_investigate",
    "config-save", intent.file, "--handoff"];
  for (const [saved, files, expected] of [[dispute, [rollback, later], 2], [resolved, [snapshot, later, later], 0]]) {
    const replay = run(python, ["-E", "-S", "-B", "-m", "integrations.config_center.save_followup",
      intent.file, "--handoff", downloadedInitial.path, "--handoff-sha256", downloadedInitial.hash,
      ...files.flatMap(file => ["--follow-up", file.file, file.hash]), "--check-record", saved.file, saved.pin]);
    assert.equal(replay.exit, expected, replay.stdout);
    assert.deepEqual(JSON.parse(replay.stdout), { ...saved.record, recordAction: "MATCHED", recordSha256: saved.pin });
  }
  t.diagnostic("RPF-507 wrong slot replaced, conflict preserved, download rechecked offline");
  for (const { file, record, pin, reason } of pairFiles) {
    const replay = run(python, ["-E", "-S", "-B", "-m", "integrations.config_center.save_followup",
      intent.file, "--handoff", downloadedUpdate.path, "--handoff-sha256", downloadedUpdate.hash,
      "--snapshot", snapshot.file, "--follow-up", file.file, file.hash, "--check-record", record, pin]);
    assert.equal(replay.exit, 2, replay.stdout);
    const result = JSON.parse(replay.stdout);
    assert.equal(result.recordAction, "MATCHED");
    assert.equal(result.status, "NEEDS_REVIEW");
    assert.deepEqual(result.issues, [{ slot: 1, reason, against: 0 }]);
    assert.deepEqual(result.rows.map(row => row.snapshotSha256), [snapshot.hash, file.hash]);
  }
  t.diagnostic("Single supplement retained both snapshots, same-version and reversed-order holds replayed offline");
  const replayCopies = run(python, ["-E", "-S", "-B", "-m", "integrations.config_center.save_followup",
    intent.file, "--handoff", savedNote, "--handoff-sha256", downloadedInitial.hash,
    "--follow-up", savedSnapshot, snapshot.hash, "--follow-up", savedLater, later.hash,
    "--follow-up", savedLater, later.hash, "--check-record", resolved.file, resolved.pin]);
  assert.equal(replayCopies.exit, 0, replayCopies.stdout);
  assert.deepEqual(JSON.parse(replayCopies.stdout), { ...resolved.record, recordAction: "MATCHED", recordSha256: resolved.pin });
  t.diagnostic("RPF-523 selected copies downloaded byte for byte, stale and changed files blocked, saved originals replayed offline");
  // Compare every member with the actual source bytes, then run the copied
  // commands against the unpacked downloads with the browser and server closed.
  const baseFiles = { "handoff.txt": downloadedInitial.path, "intent.json": intent.file, "follow-up-2.json": later.file };
  const resolvedFiles = { ...baseFiles, "record.json": resolved.file, "follow-up-1.json": snapshot.file };
  const disputeFiles = { ...baseFiles, "record.json": dispute.file, "follow-up-1.json": rollback.file };
  const inFolder = (name, files) => Object.fromEntries(Object.entries(files).map(([key, path]) => [name + "/" + key, path]));
  const receivedFolder = join(scratch, "recheck 'folder' 收件");
  const updatedFolder = join(scratch, "updated");
  const pairFolder = join(scratch, "两组");
  const extendedFiles = { ...disputeFiles, "record.json": continued.file, "follow-up-3.json": snapshot.file };
  const archives = [
    [singleZip, receivedFolder, resolvedFiles],
    [updatedZip, updatedFolder, extendedFiles],
    [pairZip, pairFolder, { ...inFolder("A", disputeFiles), ...inFolder("B", resolvedFiles), "difference.json": diffPath }],
  ];
  const unpacked = run(python, ["-I", "-S", "-B", "-X", "utf8", "-c", `
import json, pathlib, sys, zipfile
for archive, folder, expected in json.loads(sys.argv[1]):
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist()) == sorted(expected) and z.testzip() is None
        for name, path in expected.items():
            assert z.read(name) == pathlib.Path(path).read_bytes(), name
        pathlib.Path(folder).mkdir()
        z.extractall(folder)
`, JSON.stringify(archives)]);
  assert.equal(unpacked.exit, 0, unpacked.stderr);
  const continuedCheck = run(python, ["-E", "-S", "-B", "-m", "integrations.config_center.save_followup",
    "--receive", continued.pin, downloadedInitial.hash, "--files",
    ...Object.keys(extendedFiles).map(name => join(updatedFolder, name))]);
  assert.equal(continuedCheck.exit, 2, continuedCheck.stdout + continuedCheck.stderr);
  const received = JSON.parse(continuedCheck.stdout);
  assert.equal(received.recordAction, "MATCHED");
  for (const [key, value] of Object.entries(continued.record)) assert.deepEqual(received[key], value);
  t.diagnostic("RPF-512 appended snapshot retained the old dispute and replayed offline");
  const leftFolder = join(pairFolder, "A");
  const rightFolder = join(pairFolder, "B");
  const diffOffline = verifyCopiedCommand(executable("RPF209_PWSH"), python,
    { leftFolder, rightFolder, diffPath: join(pairFolder, "difference.json") },
    "function Read-Host { param($Prompt) if ($Prompt -eq 'Folder A') {return $leftFolder} "
      + "if ($Prompt -eq 'Folder B') {return $rightFolder} if ($Prompt -eq 'Difference report file') {return $diffPath} "
      + "throw 'unexpected prompt' }\n" + diffCommand);
  assert.equal(diffOffline.exit, 2, diffOffline.stdout + diffOffline.stderr);
  assert.deepEqual(JSON.parse(diffOffline.stdout), { reportAction: "MATCHED", reportSha256: diffPin,
    report: diffRecord, status: "NEEDS_REVIEW" });
  await writeFile(join(scratch, "difference-command.json"), JSON.stringify({
    diffCommand, diffPath, diffPin, leftFolder, rightFolder, exit: diffOffline.exit,
  }));
  t.diagnostic("RPF-515 both reviews reconstructed, difference report and copied command replayed offline");
  t.diagnostic("RPF-518 occurrence counts and local file lookup kept the verified report and issued no new request");
  const applyFolder = () => verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: receivedFolder },
    "function Read-Host { param($Prompt) return $fixtureFolder }\n" + folderCommand);
  const requiredSnapshot = join(receivedFolder, "follow-up-1.json");
  const heldSnapshot = join(scratch, "held snapshot.json");
  await rename(requiredSnapshot, heldSnapshot);
  const missing = applyFolder();
  assert.equal(missing.exit, 2, missing.stdout + missing.stderr);
  assert.equal(JSON.parse(missing.stdout).missing[0].slot, 1);
  await rename(heldSnapshot, requiredSnapshot);
  const completed = applyFolder();
  assert.equal(completed.exit, 0, completed.stdout + completed.stderr);
  assert.deepEqual(JSON.parse(completed.stdout).rows, resolved.record.rows);
  await writeFile(join(scratch, "receipt-command.json"), JSON.stringify({
    command: folderCommand, pin: resolved.pin, note: downloadedInitial.hash, receivedFolder, exits: [2, 0],
  }));
  t.diagnostic("RPF-510 missing evidence resumed, wrong file removed, conflict kept and copied command verified offline");
  t.diagnostic("RPF-525 received, extended and paired ZIP downloads reproduced verified bytes and decisions offline");
  const sh = process.env.RPF209_POSIX ? executable("RPF209_POSIX") : process.platform === "win32" ? null : "/bin/sh";
  if (sh) {
    // Recompute the archives in a new directory containing only the offline verifier's modules.
    const portable = join(scratch, "portable verifier");
    const modules = [
      "integrations/config_center/review_diff.py", "integrations/config_center/save_evidence.py",
      "integrations/config_center/save_followup.py", "integrations/config_center/save_handoff.py",
      "integrations/jiuwenswarm/__init__.py", "integrations/jiuwenswarm/saved_files.py",
      "runtime/__init__.py", "runtime/runproof_runtime/__init__.py",
      "runtime/runproof_runtime/effectwitness/__init__.py", "runtime/runproof_runtime/effectwitness/effect_oracle.py",
      "runtime/runproof_runtime/effectwitness/ops_oracle.py", "runtime/runproof_runtime/effectwitness/product_local_contracts.py",
    ];
    for (const path of modules) {
      await mkdir(resolve(portable, path, ".."), { recursive: true });
      await cp(join(root, path), join(portable, path));
    }
    const offline = (paths, command) => verifyCopiedPosix(sh, python, paths, command, portable);
    const empty = offline([""], posixFolderCommand);
    assert.equal(empty.exit, 1);
    assert.equal(empty.stdout, "");
    assert.match(empty.stderr, /No path entered/);

    const inspectFolder = (exit, action) => {
      const result = offline([receivedFolder], posixFolderCommand);
      assert.equal(result.exit, exit, result.stdout + result.stderr);
      const contents = JSON.parse(result.stdout);
      assert.equal(contents.recordAction, action);
      return contents;
    };
    await rename(requiredSnapshot, heldSnapshot);
    const absent = inspectFolder(2, "INCOMPLETE");
    assert.deepEqual(absent.missing, [{ role: "followUp", sha256: snapshot.hash, slot: 1 }]);
    await cp(rollback.file, requiredSnapshot);
    const wrong = inspectFolder(2, "INCOMPLETE");
    assert.deepEqual(wrong.missing, absent.missing);
    assert.equal(wrong.unexpected[0].name, basename(requiredSnapshot));
    assert.equal(wrong.unexpected[0].reason, "FILE_NOT_LISTED");
    await rename(requiredSnapshot, join(scratch, "unrelated copy.json"));
    const restored = join(receivedFolder, "重新收到的 快照.json");
    await rename(heldSnapshot, restored);
    const recomputed = inspectFolder(0, "MATCHED");
    assert.deepEqual(recomputed.rows, resolved.record.rows);
    assert.equal(recomputed.recordSha256, resolved.pin);
    assert.equal(digest(await readFile(restored)), snapshot.hash);
    assert.equal(digest(await readFile(join(receivedFolder, "record.json"))), resolved.pin);
    assert.equal(digest(await readFile(join(receivedFolder, "handoff.txt"))), downloadedInitial.hash);
    const pair = offline([leftFolder, rightFolder, join(pairFolder, "difference.json")], posixDiffCommand);
    assert.equal(pair.exit, 2, pair.stdout + pair.stderr);
    assert.deepEqual(JSON.parse(pair.stdout), JSON.parse(diffOffline.stdout));
    const portableReview = {
      platform: process.platform, exits: [empty.exit, 2, 2, 0, pair.exit],
      review: digest(await readFile(singleZip)), comparison: digest(await readFile(pairZip)),
      record: resolved.pin, report: diffPin,
    };
    await writeFile(join(scratch, "portable-config-receipt.json"), JSON.stringify(portableReview) + "\n");
    t.diagnostic("Copied config commands checked offline " + JSON.stringify(portableReview));
  }
  const apiArgs = [...handoffCommand, downloadedInitial.path, "--handoff-sha256", downloadedInitial.hash];
  const extraArgs = [...apiArgs, "--additional-snapshot", snapshot.file, "--additional-snapshot-sha256", snapshot.hash];
  const originalNote = run(python, [...apiArgs, "--print-handoff"]);
  const updatedNote = run(python, [...extraArgs, "--print-handoff"]);
  assert.deepEqual([originalNote.exit, updatedNote.exit], [2, 0]);
  assert.deepEqual([originalNote.stdout, updatedNote.stdout], [sent, latest]);
  const terminal = run(python, extraArgs);
  assert.equal(terminal.exit, 0);
  const compared = JSON.parse(terminal.stdout);
  assert.deepEqual([compared.comparable, compared.original.currentVersion, compared.additional.currentVersion], [true, null, 3]);
  t.diagnostic("RPF-261 " + JSON.stringify({ clipboardCompatible: true, comparisons: true, terminalExits: [2, 0, 0] }));

  const prepared = [];
  for (const [note, file] of [[downloadedInitial, null], [downloadedUpdate, snapshot]]) {
    const noteBytes = await readFile(note.path);
    const args = ["-E", "-S", "-B", "-m", "integrations.jiuwenswarm.prepare_config_save", note.path, intent.file,
      "--handoff-sha256", note.hash, "--scope", process.env.RPF209_SCRATCH_TASK ?? "rpf-264"];
    const command = run(python, [...args, ...(file ? ["--snapshot", file.file] : [])]);
    assert.equal(command.exit, 0, command.stderr);
    const entry = JSON.parse(command.stdout);
    assert.ok(entry.args.includes("--request-id=" + operation.number));
    assert.equal(entry.args.at(-1), digest(noteBytes));
    assert.deepEqual(await readFile(join(entry.cwd, "handoff.txt")), noteBytes);
    assert.deepEqual(await readFile(join(entry.cwd, "intent.json")), intent.bytes);
    if (file) {
      assert.deepEqual(await readFile(join(entry.cwd, "snapshot.json")), file.bytes);
      const mixed = run(python, [...args, "--snapshot", wrongRequest.file]);
      assert.equal(mixed.exit, 3);
      assert.equal(mixed.stdout, "");
      assert.equal(JSON.parse(mixed.stderr).reason, "FILE_DIGEST_MISMATCH");
    }
    prepared.push(entry.cwd);
  }
  assert.notEqual(prepared[0], prepared[1]);
  assert.deepEqual((await readdir(prepared[0])).sort(), ["handoff.txt", "intent.json"]);
  assert.deepEqual(await readFile(join(prepared[0], "handoff.txt")), Buffer.from(sent, "utf8"));
  t.diagnostic("RPF-264 " + JSON.stringify({ prepared: 2, clipboardBytes: true, rejectedMixed: true, provider: 0 }));

  const supplementScope = process.env.RPF209_SCRATCH_TASK ?? "rpf-266";
  const supplementParent = join(root, ".local", supplementScope, "jiuwenswarm");
  const supplementEntries = [];
  for (const [note, original, extra] of [[downloadedInitial, null, snapshot], [downloadedUpdate, snapshot, later]]) {
    const noteBytes = await readFile(note.path);
    const argv = ["-E", "-S", "-B", "-m", "integrations.jiuwenswarm.prepare_config_save", note.path, intent.file,
      "--handoff-sha256", note.hash, "--scope", supplementScope, ...(original ? ["--snapshot", original.file] : [])];
    const command = run(python, [...argv, "--additional-snapshot", extra.file, "--additional-snapshot-sha256", extra.hash]);
    assert.equal(command.exit, 0, command.stderr);
    const entry = JSON.parse(command.stdout);
    assert.match(relative(supplementParent, entry.cwd), /^[a-f0-9]{32}$/);
    assert.deepEqual(entry.args.slice(-2), ["--config-additional-snapshot-sha256", extra.hash]);
    assert.deepEqual(await readFile(join(entry.cwd, "handoff.txt")), noteBytes);
    assert.deepEqual(await readFile(join(entry.cwd, "intent.json")), intent.bytes);
    if (original) {
      assert.deepEqual(await readFile(join(entry.cwd, "snapshot.json")), original.bytes);
    } else {
      await assert.rejects(stat(join(entry.cwd, "snapshot.json")), { code: "ENOENT" });
    }
    assert.deepEqual(await readFile(join(entry.cwd, "additional-snapshot.json")), extra.bytes);
    supplementEntries.push(entry.cwd);
  }
  assert.notEqual(supplementEntries[0], supplementEntries[1]);
  const existingRegistrations = (await readdir(supplementParent)).sort();
  const wrongSupplement = run(python, ["-E", "-S", "-B", "-m", "integrations.jiuwenswarm.prepare_config_save",
    downloadedInitial.path, intent.file, "--handoff-sha256", downloadedInitial.hash,
    "--scope", supplementScope, "--additional-snapshot", wrongTarget.file, "--additional-snapshot-sha256", wrongTarget.hash]);
  assert.deepEqual([wrongSupplement.exit, wrongSupplement.stdout, JSON.parse(wrongSupplement.stderr)],
    [3, "", { status: "REJECTED", reason: "TARGET_MISMATCH" }]);
  assert.deepEqual((await readdir(supplementParent)).sort(), existingRegistrations);
  const changedDownload = join(scratch, "edited handoff.txt");
  await writeFile(changedDownload, sent + "\n");
  const changedTerminal = run(python, [...handoffCommand, changedDownload,
    "--handoff-sha256", downloadedInitial.hash, "--summary", "en-US"]);
  assert.equal(changedTerminal.exit, 3);
  assert.deepEqual(JSON.parse(changedTerminal.stdout), { status: "REJECTED", reason: "HANDOFF_DIGEST_MISMATCH" });
  assert.match(changedTerminal.stderr, /does not match the trusted SHA-256/);
  const changedPreparation = run(python, ["-E", "-S", "-B", "-m", "integrations.jiuwenswarm.prepare_config_save",
    changedDownload, intent.file, "--handoff-sha256", downloadedInitial.hash, "--scope", supplementScope]);
  assert.deepEqual([changedPreparation.exit, changedPreparation.stdout, JSON.parse(changedPreparation.stderr)],
    [3, "", { status: "REJECTED", reason: "HANDOFF_DIGEST_MISMATCH" }]);
  assert.deepEqual((await readdir(supplementParent)).sort(), existingRegistrations);
  const supplementPreparation = { prepared: 2, originalAndAdditionalBytes: true, rejectedWrongTarget: true, provider: 0 };
  t.diagnostic("RPF-266 " + JSON.stringify(supplementPreparation));
  const downloadsResult = { downloads: 2, exactBytes: true, verificationRequests: 0, changedFileRejected: true, provider: 0 };
  t.diagnostic("RPF-268 " + JSON.stringify(downloadsResult));
  const terminalHandoff = { anchoredExits: [originalNote.exit, updatedNote.exit, terminal.exit], changedExit: changedTerminal.exit,
    changedReason: JSON.parse(changedTerminal.stdout).reason, provider: 0 };
  t.diagnostic("RPF-270 " + JSON.stringify(terminalHandoff));
  for (const before of [intent, snapshot, later, wrongRequest, wrongTarget]) {
    const after = await readEvidence(before.file);
    assert.equal(after.hash, before.hash);
    assert.equal(after.mtime, before.mtime);
  }
  const result = { browser: browser.product, received: true, compared: true, delayed: true, refusedCopy: true,
    terminalExits: [2, 0], widths: [390, 1280], externalRequests, provider: 0 };
  await writeFile(join(scratch, "config-handoff-browser.json"), JSON.stringify({ ...result, sent, latest,
    supplementPreparation, downloadsResult, importResult, terminalHandoff, downloadedInitial, downloadedUpdate,
    pins: { intent: intent.hash, snapshot: snapshot.hash, later: later.hash,
      wrongRequest: wrongRequest.hash, wrongTarget: wrongTarget.hash } }, null, 2));
  t.diagnostic("RPF-260 " + JSON.stringify(result));
});

test("browser downloads and copied commands preserve same-session evidence identity offline", { timeout: 75000 }, async t => {
  const browserExe = executable("RPF209_BROWSER");
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const { build, scratch, downloads } = await browserScratch("rpf-209");
  const capability = prepareEvidence(python, scratch);
  const original = await readEvidence(join(scratch, "original.json"));
  const current = await readEvidence(join(scratch, "current.json"));
  const id = original.data.session.session_id;
  assert.equal(current.data.session.session_id, id);
  assert.notEqual(current.hash, original.hash);
  assert.equal(capability.provider_reservations, 0);

  const replies = evidenceReplies(capability, original);
  const fixtureServer = await serveFixture(t, build, replies);
  const { browser, page, events, evaluate, click, visit, copy, download, hasText } =
    await evidenceBrowser(t, browserExe, scratch, downloads, fixtureServer);

  await visit(fixtureServer.origin + route + "?session=" + id);
  await until("the original readback", () => hasText("Effect could not be confirmed in this readback"));
  const originalFile = await download("Download investigation", reportFilename(original), original.bytes, 0, "handoff report.json");
  await click(".competition-agent summary", "Manual handoff summary");
  const handoff = await copy("Copy handoff summary");
  const handoffMatch = handoff.match(/^Handoff link (\S+)$/m);
  assert.ok(handoffMatch, "the copied summary did not contain a handoff link");
  const link = new URL(handoffMatch[1]);
  assert.equal(link.origin + link.pathname, fixtureServer.origin + route);
  assert.equal(link.searchParams.get("session"), id);
  assert.equal(link.searchParams.get("owner"), original.data.session.owner_id);
  assert.equal(link.searchParams.get("report_sha256"), original.hash);

  replies.set(api + "/investigation/" + id, current.bytes);
  await visit(link.href);
  await until("the two different fingerprints", () => hasText("The current investigation has a different fingerprint."));
  const operation = current.data.summary.domains.find(domain => domain.domain === "ops").operation;
  const write = current.data.session.events.find(event => event.kind === "WRITE_INTENT" && event.data.action_id === operation);
  assert.ok(write, "the configuration write intent is in the original session");
  const requestsBeforeJump = fixtureServer.requests.length;
  assert.match(handoff, /Unknown refund outcome #6 .*Verified refund feedback #8 .*Next Agent observation #10/);
  const configTrace = "Configuration proposal #11 · Controller approved #12 · Write intent #13 · No tool return recorded";
  assert.ok(handoff.includes(configTrace));
  assert.ok(await hasText(configTrace));
  const refundGroup = '[aria-label="Original refund feedback"] button';
  for (const title of ["Unknown refund outcome #6", "Authority readback #7", "Verified refund feedback #8",
    "Replanning started #9", "Next Agent observation #10"]) {
    await click(refundGroup, title);
    const seq = title.split("#")[1];
    await until("refund event focused: " + seq, () => evaluate(
      "document.activeElement===document.querySelector('.ca-events [aria-current=step]')"
      + "&&document.activeElement.id==='ca-event-" + seq + "'"));
    const selected = new URL(await evaluate("location.href"));
    assert.equal(selected.searchParams.get("report_sha256"), original.hash);
    assert.equal(selected.searchParams.get("event"), seq);
  }
  assert.equal(fixtureServer.requests.length, requestsBeforeJump);
  t.diagnostic("RPF-576 located five original refund events without another request");
  await click('[aria-label="Configuration events in the original session"] button', "View write intent");
  await until("the original configuration write intent is selected and focused",
    () => evaluate("document.activeElement===document.querySelector('.ca-events [aria-current=step]')"
      + "&&document.activeElement.id===" + JSON.stringify("ca-event-" + write.seq)));
  const eventLink = new URL(await evaluate("location.href"));
  assert.equal(eventLink.searchParams.get("session"), id);
  assert.equal(eventLink.searchParams.get("owner"), original.data.session.owner_id);
  assert.equal(eventLink.searchParams.get("report_sha256"), original.hash);
  assert.equal(eventLink.searchParams.get("event"), String(write.seq));
  assert.equal(fixtureServer.requests.length, requestsBeforeJump);
  const currentFile = await download("Download investigation", reportFilename(current), current.bytes, 0, "current report.json");
  const savedTimes = () => Promise.all([originalFile, currentFile].map(async file => (await stat(file, { bigint: true })).mtimeNs));
  const originalTimes = await savedTimes();
  const { root: document } = await page("DOM.getDocument");
  const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#ca-handoff-original" });
  assert.ok(nodeId);
  const requestsBeforeComparison = fixtureServer.requests.length;
  await page("DOM.setFileInputFiles", { nodeId, files: [originalFile] });
  await until("browser comparison of the saved handoff file", () => hasText("The selected file matches the handoff SHA-256."));
  const pageReadback = await evaluate(`(() => {
    const group = [...document.querySelectorAll('.ca-handoff-table tbody')].find(body =>
      body.rows[0].querySelector('code')?.textContent === ${JSON.stringify(operation)});
    const receipt = [...group.rows].find(row => row.cells[0].innerText === 'Receipt count');
    const progress = [...group.rows].find(row => row.cells[0].innerText === 'Original session progress');
    return {
      progress: Array.from(progress.cells, cell => cell.innerText).slice(1),
      notice: group.rows[0].querySelector('small')?.textContent,
      differenceLabels: group.querySelectorAll('th[scope="row"] small').length,
      receipts: Array.from(receipt.cells, cell => cell.innerText).slice(1),
    };
  })()`);
  assert.equal(pageReadback.notice, "Comparison unavailable without both readbacks");
  assert.equal(pageReadback.differenceLabels, 0);
  assert.deepEqual(pageReadback.receipts, ["Unknown in this readback", "1"]);
  assert.deepEqual(pageReadback.progress, [configTrace, configTrace]);
  const comparisonRequests = fixtureServer.requests.length - requestsBeforeComparison;
  assert.equal(comparisonRequests, 0);
  await click("#ca-handoff-verification summary", "Verify the two investigation files");
  const copiedOriginal = await copy("Copy the handoff report command");
  const copiedCurrent = await copy("Copy the current report command");
  const pairButton = "Copy the comparison command";
  const copiedPair = await copy(pairButton);
  const flag = await evaluate("[...document.querySelectorAll('#ca-handoff-verification code')]"
    + ".find(el=>el.textContent.startsWith('--summary'))?.textContent");
  assert.equal(flag, "--summary en-US");
  const requests = fixtureServer.requests.length;
  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await evaluate("navigator.clipboard.writeText=async()=>{throw new Error('fixture clipboard denied')};true");
  await click("#ca-handoff-verification button", pairButton);
  await until("manual comparison command fallback", () => hasText("Clipboard unavailable. Select and copy the command manually."));
  assert.equal(await evaluate(`(() => {
    const button = [...document.querySelectorAll('#ca-handoff-verification button')].find(el => el.textContent === ${JSON.stringify(pairButton)});
    const pre = button.parentElement.querySelector('pre');
    return pre.textContent === ${JSON.stringify(copiedPair)} && pre.scrollWidth <= pre.clientWidth
      && document.documentElement.scrollWidth <= document.documentElement.clientWidth;
  })()`), true);
  assert.equal(fixtureServer.requests.length, requests);

  replies.delete(api + "/capability");
  await visit(link.href);
  await until("handoff command when the current report is unavailable", () => evaluate(
    "document.querySelector('#ca-handoff-verification')?.textContent.includes('Other saved report')"));
  assert.deepEqual(fixtureServer.requests.slice(requests), [{ method: "GET", path: api + "/capability" }]);
  await click(".locale-switcher button", "中文");
  await click("#ca-handoff-verification summary", "独立复核两份报告");
  const copiedFallbackPair = await copy("复制两份报告的对照命令");
  const finalRequests = fixtureServer.requests.length;
  assert.equal(finalRequests, requests + 1);
  assert.ok(fixtureServer.requests.every(request => request.method === "GET"));
  assert.ok(fixtureServer.requests.every(request => [api + "/capability", api + "/session/" + id, api + "/investigation/" + id].includes(request.path)));
  assert.equal(fixtureServer.requests.filter(request => request.path === api + "/investigation/" + id).length, 2);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  await browser.close();
  await fixtureServer.close();

  // Treat copied shell text as data until it matches the known command for this evidence.
  assert.equal(copiedOriginal, "& $py -B -m " + module + " $handoffFile --expected-sha256 " + original.hash);
  assert.equal(copiedCurrent, "& $py -B -m " + module + " $currentFile --expected-sha256 " + current.hash);
  assert.equal(copiedPair, copiedOriginal + " --compare $currentFile --compare-sha256 " + current.hash + " --summary en-US");
  assert.equal(copiedFallbackPair, copiedOriginal + " --compare $currentFile --summary zh-CN");
  function verify(command, { handoffFile = originalFile, otherFile = currentFile, options = "" } = {}) {
    return verifyCopiedCommand(pwsh, python, { handoffFile, currentFile: otherFile }, options ? command + " " + options : command);
  }
  const checkedOriginal = verify(copiedOriginal, { options: flag });
  assert.equal(checkedOriginal.exit, 0, checkedOriginal.stderr || checkedOriginal.stdout);
  for (const required of ["VERIFIED_ANCHORED", original.hash, id, "Order refund · Effect confirmed [COMMITTED]",
    "Configuration · Effect unconfirmed [UNCONFIRMED]", "TARGET_UNREADABLE", "MANUAL_REVIEW_NO_REPLAY", "Pause further writes"]) {
    assert.ok(checkedOriginal.stdout.includes(required), "offline handoff summary missing " + required);
  }
  const originalEvents = original.data.session.events;
  const proposal = originalEvents.find(event => event.kind === "AGENT_INTENT" && event.data.intent?.action_id === operation);
  assert.ok(proposal);
  const decision = originalEvents.find(event => event.seq === proposal.seq + 1 && event.kind === "GATE_DECISION");
  const originalWrite = originalEvents.find(event => event.kind === "WRITE_INTENT" && event.data.action_id === operation);
  assert.ok(decision);
  assert.equal(originalWrite?.seq, write.seq);
  const summaryLines = checkedOriginal.stdout.split(/\r?\n/);
  const operationLine = summaryLines.indexOf("Configuration · Effect unconfirmed [UNCONFIRMED] · Operation " + operation);
  assert.ok(operationLine >= 0);
  assert.equal(summaryLines[operationLine + 1], "  Original session events · Agent proposal #" + proposal.seq
    + " · Controller decision #" + decision.seq + " [APPROVED] · Write intent #" + originalWrite.seq);
  const unavailableReadback = summaryLines[operationLine + 3]?.trim();
  assert.equal(summaryLines[operationLine + 2], "  Execution readback · No verified readback recorded");
  assert.equal(unavailableReadback, "Saved investigation readback · Readback unavailable");
  const checkedCurrent = verify(copiedCurrent);
  assert.equal(checkedCurrent.exit, 0, checkedCurrent.stderr || checkedCurrent.stdout);
  const resumed = JSON.parse(checkedCurrent.stdout);
  assert.deepEqual([resumed.status, resumed.sha256, resumed.session_id, resumed.assessment.next],
    ["VERIFIED_ANCHORED", current.hash, id, "MANUAL_REVIEW_NO_REPLAY"]);
  assert.deepEqual(resumed.assessment.domains.map(domain => domain.effect), ["COMMITTED", "COMMITTED"]);
  const checkedCurrentSummary = verify(copiedCurrent, { options: flag });
  assert.equal(checkedCurrentSummary.exit, 0);
  const currentLines = checkedCurrentSummary.stdout.split(/\r?\n/);
  const currentOperation = currentLines.indexOf("Configuration · Effect confirmed [COMMITTED] · Operation " + operation);
  assert.ok(currentOperation >= 0);
  assert.equal(currentLines[currentOperation + 2], "  Execution readback · No verified readback recorded");
  const restoredReadback = currentLines[currentOperation + 3]?.trim();
  assert.equal(restoredReadback, 'Saved investigation readback · Configuration version "release-v2" · Revision 1 · Receipts 1');
  const compared = verify(copiedPair.slice(0, -(flag.length + 1)));
  assert.equal(compared.exit, 0, compared.stderr || compared.stdout);
  const pair = JSON.parse(compared.stdout);
  assert.deepEqual([pair.status, pair.session_id, pair.first.sha256, pair.second.sha256],
    ["COMPARED", id, original.hash, current.hash]);
  assert.deepEqual([pair.first.status, pair.second.status], ["VERIFIED_ANCHORED", "VERIFIED_ANCHORED"]);
  const configuration = pair.domains.find(domain => domain.operation === operation);
  assert.deepEqual(configuration, { domain: "ops", operation, status: "UNAVAILABLE", changes: [],
    first: { effect: "UNCONFIRMED", readback: null, error: "TARGET_UNREADABLE" },
    second: { effect: "COMMITTED", readback: { value: "release-v2", revision: 1, receipt_count: 1 }, error: null },
  });

  function comparedFiles(process) {
    assert.equal(process.exit, 0, process.stderr || process.stdout);
    return [...process.stdout.matchAll(/^(?:Report|报告) [AB] · SHA-256 ([a-f0-9]{64}) · .+ \[([A-Z_]+)\]$/gm)]
      .map(([, hash, status]) => ({ hash, status }));
  }
  const bothAnchored = [original.hash, current.hash].map(hash => ({ hash, status: "VERIFIED_ANCHORED" }));
  const checkedPair = verify(copiedPair);
  assert.equal(checkedPair.stdout.match(/Controller decision #12 \[APPROVED\] · Write intent #13/g)?.length, 2);
  assert.equal(checkedPair.stdout.match(/No tool return recorded after configuration write intent #13/g)?.length, 2);
  t.diagnostic("RPF-578 preserved the missing tool return across unknown and confirmed configuration readbacks");
  const pairFiles = comparedFiles(checkedPair);
  assert.deepEqual(pairFiles, bothAnchored);
  assert.match(checkedPair.stdout, /Comparison unavailable/);
  assert.match(checkedPair.stdout, /Pause further writes/);
  const fallbackPair = verify(copiedFallbackPair);
  const fallbackFiles = comparedFiles(fallbackPair);
  assert.deepEqual(fallbackFiles, [bothAnchored[0], { hash: current.hash, status: "CONTENT_CHECKED_LOCAL" }]);
  assert.match(fallbackPair.stdout, /读回缺失，无法比较/);
  const fallbackWithAnchor = verify(copiedFallbackPair, { options: "--compare-sha256 " + current.hash });
  assert.deepEqual(comparedFiles(fallbackWithAnchor), bothAnchored);

  const swapped = verify(copiedPair, { handoffFile: currentFile, otherFile: originalFile });
  const wrongSecond = verify(copiedPair, { otherFile: originalFile });
  for (const [refused, report] of [[swapped, "first"], [wrongSecond, "second"]]) {
    assert.equal(refused.exit, 3, refused.stderr || refused.stdout);
    assert.deepEqual(JSON.parse(refused.stdout), { status: "REJECTED", reason: "WITNESS_DIGEST", report });
  }

  const wrongReport = verify(copiedOriginal, { handoffFile: currentFile, options: flag });
  assert.equal(wrongReport.exit, 3, wrongReport.stderr || wrongReport.stdout);
  assert.deepEqual(JSON.parse(wrongReport.stdout), { status: "REJECTED", reason: "WITNESS_DIGEST" });
  assert.match(wrongReport.stderr, /Choose the file that matches the SHA-256 saved in the trusted handoff record/);
  assert.equal(fixtureServer.requests.length, finalRequests);
  assert.deepEqual(await readFile(originalFile), original.bytes);
  assert.deepEqual(await readFile(currentFile), current.bytes);
  assert.deepEqual(await savedTimes(), originalTimes);
  const receipt = {
    browser: browser.product, node: process.version, getRequests: requests, offlineRequests: 0, providerReservations: 0,
    session: id, original: {file: originalFile, sha256: original.hash, exit: checkedOriginal.exit, status: "VERIFIED_ANCHORED", followup: "MANUAL_REVIEW_NO_REPLAY"},
    current: {file: currentFile, sha256: current.hash, exit: checkedCurrent.exit, status: resumed.status},
    timeline: { operation, event: write.seq, kind: write.kind, addedRequests: 0 },
    offlineTrace: { operation, proposal: proposal.seq, decision: decision.seq, write: originalWrite.seq },
    offlineReadback: { operation, original: unavailableReadback, current: restoredReadback },
    pageComparison: { operation, ...pageReadback, addedRequests: comparisonRequests },
    offlineComparison: { operation, status: configuration.status, first: pair.first.sha256, second: pair.second.sha256 },
    copiedComparison: { files: pairFiles, exit: checkedPair.exit, viewport: 390, clipboardFallback: true,
      noCurrentReportRequests: finalRequests - requests, fallbackFiles, fallbackExit: fallbackPair.exit, optionalAnchorExit: fallbackWithAnchor.exit,
      swapped: { exit: swapped.exit, ...JSON.parse(swapped.stdout) }, wrongSecond: { exit: wrongSecond.exit, ...JSON.parse(wrongSecond.stdout) } },
    wrongReport: {exit: wrongReport.exit, reason: "WITNESS_DIGEST"},
  };
  const offline = { original: checkedOriginal, current: checkedCurrent, compared, wrongReport,
    checkedPair, fallbackPair, fallbackWithAnchor, swapped, wrongSecond };
  await writeFile(join(scratch, "result.json"), JSON.stringify({ ...receipt, offline }, null, 2));
  t.diagnostic("RPF-209 " + JSON.stringify(receipt));
});

async function checkSessionRegression({ tab, python, location, received, line, select, shown }) {
  const area = "#wb-sessions .wb-regression";
  await tab.click(area + " summary", "用这组调查复测多版判断");
  await tab.click(area + " summary", "保存判断或填写答卷");
  const local = join(location, ".local");
  const blank = join(local, "answer blank.json");
  const template = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "integrations.openjiuwen.session_regression",
    received, line, "--template", blank], 15000, location);
  assert.equal(template.exit, 0, template.stderr || template.stdout);
  const downloaded = await tab.download("下载空白答卷", "session-decisions.json", await readFile(blank),
    0, "blank-decisions.json", area + " button");
  const expected = join(local, "verified decisions.json");
  const wrong = join(local, "first answer.json");
  const replay = (script, inputs) => verifyCopiedCommand(executable("RPF209_PWSH"), python, { received, wrong, expected },
    "$paths = [Collections.Generic.Queue[string]]::new(); @($received," + inputs + ") "
    + "| ForEach-Object { $paths.Enqueue($_) }; function Read-Host { param($Prompt) $paths.Dequeue() }\n" + script, location);
  const saved = replay(await tab.copy("复制保存判断命令", area + " button"), "$expected");
  assert.equal(saved.exit, 0, saved.stderr || saved.stdout);
  const reference = await readEvidence(expected);
  assert.equal(JSON.parse(saved.stdout).sha256, reference.hash);
  const answer = reference.data;
  assert.equal(answer.group.manual, true);
  assert.equal(answer.operations.filter(row => row.manual).length, 4);
  const missed = answer.operations.find(row => row.manual);
  const extra = answer.operations.find(row => !row.manual);
  missed.manual = false;
  extra.manual = true;
  await writeFile(wrong, JSON.stringify(answer));
  const input = ".wb-regression input[type=file]";
  await select(input, [wrong]);
  await until("equal totals different actions", () => shown("第 1 版 · 偏差 2"));
  assert.ok(await shown("漏拦"));
  assert.ok(await shown("误拦"));
  await select(input, [expected]);
  await until("second version fixed both", () => shown("新增 0 · 修复 2"));
  const replayed = replay(await tab.copy("复制批量复测命令", area + " button"), "$wrong,$expected");
  assert.equal(replayed.exit, 2, replayed.stderr || replayed.stdout);
  for (const marker of ["整组需人工", "漏拦 · " + missed.operation, "误拦 · " + extra.operation,
    "新增 0 · 修复 2", "最后一版 MATCH"]) assert.ok(replayed.stdout.includes(marker), replayed.stdout);
  await select(input, [downloaded]);
  await until("blank rejected", () => shown("本次选择未加入"));
  assert.equal(await shown("复制批量复测命令"), false);
  await tab.click(area + " button", "清空答卷");
  assert.equal(await shown("第 1 版 · 偏差 2"), false);
  await select(input, [expected]);
  await until("review retained", () => shown("第 1 版 · 偏差 0"));
  assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
}

async function checkSessionSuite({ tab, python, location, received, line, select, shown }) {
  const area = "#wb-sessions .wb-suite";
  const local = join(location, ".local"), root = join(local, "suite run");
  const registry = join(local, "cases.json");
  const [before, after, scope] = line.split(" ").map(pair => pair.split("=")[1]);
  const reverse = "before=" + after + " review=" + before + " scope=" + scope;
  const cli = (module, ...args) => run(python, ["-E", "-S", "-B", "-X", "utf8", "-m",
    "integrations.openjiuwen." + module, ...args], 15000, location);
  const registered = cli("session_suite", "register", "--case", "checkout", line,
    "--case", "reverse", reverse, "--output", registry);
  assert.equal(registered.exit, 0, registered.stderr || registered.stdout);
  for (const name of ["checkout", "reverse"]) await cp(received, join(root, "evidence", name), { recursive: true });
  const original = join(local, "verified decisions.json"), wrong = join(local, "first answer.json");
  for (const v of ["old", "new"]) {
    const folder = join(root, "answers", v);
    await mkdir(folder, { recursive: true });
    await cp(v === "old" ? wrong : original, join(folder, "checkout.json"));
  }
  const second = cli("session_regression", received, reverse, "--record", join(root, "answers", "old", "reverse.json"));
  assert.equal(second.exit, 0, second.stderr || second.stdout);
  await tab.click(area + " summary", "多事故批量复测");
  await select(".wb-suite input[type=file]:not([multiple])", [registry]);
  const type = async (index, text) => {
    await tab.evaluate("document.querySelectorAll('.wb-suite input[type=text]')[" + index + "].select();true");
    await tab.page("Input.insertText", { text });
  };
  await type(0, JSON.parse(registered.stdout).sha256);
  await type(1, "old new");
  await select(".wb-suite input[webkitdirectory]", [root]);
  await until("suite selected", () => tab.evaluate("document.querySelector('.wb-suite input[multiple]').files.length>0"));
  await tab.click(area + " button", "核对整个测试集");
  await until("missing suite answer", () => shown("reverse · 缺答卷"));
  assert.ok(await shown("可比 1 组 · 新增 0 · 修复 2"));
  const script = await tab.copy("复制测试集核验命令", area + " button");
  const replay = () => verifyCopiedCommand(executable("RPF209_PWSH"), python, { registry, root },
    "$paths = [Collections.Generic.Queue[string]]::new(); $paths.Enqueue($registry); $paths.Enqueue($root); "
    + "function Read-Host { param($Prompt) $paths.Dequeue() }\n" + script, location);
  const result = replay();
  assert.equal(result.exit, 3, result.stderr || result.stdout);
  for (const marker of ["reverse · 缺答卷", "可比 1 组 · 新增 0 · 修复 2", "MISSED_HOLD", "EXTRA_HOLD", "INCOMPLETE"]) {
    assert.ok(result.stdout.includes(marker), result.stdout);
  }
  await cp(join(root, "answers/old/reverse.json"), join(root, "answers/new/reverse.json"));
  const changed = replay();
  assert.equal(changed.exit, 3);
  assert.equal(JSON.parse(changed.stdout).reason, "ANSWER_SELECTION_CHANGED");
  assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
  await type(1, "old");
  await until("stale suite cleared", async () => !(await shown("复制测试集核验命令")));
  const exam = area + " .wb-exam";
  await tab.click(exam + " summary", "给第三方 Agent 发题与批改");
  await tab.click(exam + " button", "生成发题命令");
  await until("exam command ready", () => shown("复制发题命令"));
  const prepare = await tab.copy("复制发题命令", exam + " button");
  const packet = join(local, "exam");
  const invoke = (command, paths) => verifyCopiedCommand(executable("RPF209_PWSH"), python, paths,
    "$paths = [Collections.Generic.Queue[string]]::new(); "
    + Object.keys(paths).map(name => "$paths.Enqueue($" + name + "); ").join("")
    + "function Read-Host { param($Prompt) $paths.Dequeue() }\n" + command, location);
  const inputs = { registry, sourceDir: join(root, "evidence") };
  const posted = invoke(prepare, { ...inputs, packet });
  assert.equal(posted.exit, 0, posted.stderr || posted.stdout);
  assert.deepEqual((await readdir(packet)).sort(), ["questions.json", "reply.json"]);
  const facts = await readFile(join(packet, "questions.json"));
  assert.equal(digest(facts), JSON.parse(posted.stdout).exam_sha256);
  assert.doesNotMatch(facts.toString(), /"manual"|checkout|reverse|[0-9a-f]{32}/);
  const submitted = JSON.parse(await readFile(join(packet, "reply.json"), "utf8"));
  for (const item of submitted.cases) {
    for (const row of [item.group, ...item.operations]) row.manual = false;
  }
  const v1 = join(local, "v1.json"), v2 = join(local, "v2.json");
  await writeFile(v1, JSON.stringify(submitted));
  await writeFile(v2, JSON.stringify(submitted, null, 2));
  const panel = exam + " .wb-feedback";
  await type(2, "v2");
  await select(".wb-exam input[multiple]", [v2]);
  await tab.click(exam + " button", "生成批改命令");
  await tab.click(panel + " summary", "仅反馈错题位置");
  const issue = await tab.copy("复制错题反馈命令", panel + " button");
  const noticePath = join(local, "feedback positions.json");
  const issued = invoke(issue, { ...inputs, v2, noticePath });
  assert.equal(issued.exit, 0, issued.stderr || issued.stdout);
  const publicBytes = await readFile(noticePath);
  const notice = JSON.parse(publicBytes);
  assert.deepEqual(Object.keys(notice).sort(), ["exam_sha256", "first_sha256", "positions", "schema"]);
  assert.equal(notice.first_sha256, digest(await readFile(v2)));
  assert.equal(notice.exam_sha256, digest(facts));
  assert.ok(notice.positions.length && notice.positions.every(id => /^q[a-f0-9]{24}(-[1-9][0-9]*)?$/.test(id)));
  const anchor = JSON.parse(issued.stdout).feedback_sha256;
  assert.equal(digest(publicBytes), anchor);
  await type(2, "v2 v1");
  await select(".wb-exam input[multiple]", [v1, v2]);
  await tab.click(exam + " button", "生成批改命令");
  await until("grade command ready", () => shown("复制批改命令"));
  const grade = await tab.copy("复制批改命令", exam + " button");
  const output = join(local, "private grade.json");
  const graded = invoke(grade, { ...inputs, v2, v1, output });
  assert.equal(graded.exit, 2, graded.stderr || graded.stdout);
  assert.ok(graded.stdout.includes("MISSED_HOLD"), graded.stdout);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.deepEqual(report.versions.map(v => v.version), ["v2", "v1"]);
  assert.equal(report.exam_sha256, submitted.exam_sha256);
  await tab.click(panel + " summary", "按原反馈复测修订卷");
  assert.equal(await shown("复制错题反馈命令"), false);
  await type(3, anchor);
  await until("feedback digest bound", () => shown("复制反馈复测命令"));
  const retest = await tab.copy("复制反馈复测命令", panel + " button");
  const privatePath = join(local, "retest report.json");
  const checked = invoke(retest, { ...inputs, v2, noticePath, v1, privatePath });
  assert.equal(checked.exit, 2, checked.stderr || checked.stdout);
  assert.ok(checked.stdout.includes("仍错 " + notice.positions.length), checked.stdout);
  const comparison = JSON.parse(await readFile(privatePath, "utf8"));
  assert.deepEqual(comparison.still_wrong, notice.positions);
  assert.deepEqual(comparison.corrected, []);
  assert.deepEqual(comparison.new_errors, []);
  const transfer = exam + " .wb-transfer";
  await tab.click(transfer + " summary", "换一套题，检查两卷是否共用记录");
  await type(4, anchor);
  await type(5, JSON.parse(registered.stdout).sha256);
  await type(6, notice.first_sha256);
  await until("comparison pins bound", () => shown("复制跨卷核对命令"));
  const compare = await tab.copy("复制跨卷核对命令", transfer + " button");
  const compared = join(local, "cross exam.json");
  const comparePaths = { ...inputs, v2, noticePath, v1, other: registry, folder: inputs.sourceDir };
  const sameHistory = invoke(compare, { ...comparePaths, candidate: v2, compared });
  assert.equal(sameHistory.exit, 2, sameHistory.stderr || sameHistory.stdout);
  assert.ok(sameHistory.stdout.includes("没有可单列的无重合案例"), sameHistory.stdout);
  const cross = JSON.parse(await readFile(compared, "utf8"));
  assert.equal(cross.status, "NO_SEPARATE_CASES");
  assert.equal(cross.separate_matches, null);
  assert.equal(cross.excluded, 2);
  assert.ok(cross.cases.every(row => row.kind === "SAME_INPUTS"));
  assert.deepEqual(cross.correction.still_wrong, notice.positions);
  const swapped = invoke(compare, { ...comparePaths, candidate: v1, compared: join(local, "swapped.json") });
  assert.equal(swapped.exit, 3);
  assert.match(JSON.parse(swapped.stdout).reason, /REPLY_later_.*MISMATCH/);
  await type(6, "invalid");
  await until("stale comparison cleared", async () => !(await shown("复制跨卷核对命令")));
  console.log("RPF-597 repeated exams excluded, original correction retained and swapped reply rejected");
  await type(3, "invalid");
  await until("old retest cleared", async () => !(await shown("复制反馈复测命令")));
  await writeFile(noticePath, Buffer.concat([publicBytes, Buffer.from("\n")]));
  const stale = invoke(retest, { ...inputs, v2, noticePath, v1, privatePath: join(local, "must not exist.json") });
  assert.equal(stale.exit, 3);
  assert.equal(JSON.parse(stale.stdout).reason, "BATCH_REPORT_DIGEST_MISMATCH");
  console.log("RPF-596 feedback positions only, unchanged answers retained and stale feedback rejected");
  const trace = exam + " .wb-readback";
  await tab.click(trace + " summary", "从答卷追查配置与退款分歧");
  const audit = await tab.copy("复制配置与退款核对命令", trace + " button");
  const reportPath = join(local, "refund audit.json");
  const audited = invoke(audit, { ...inputs, v2, v1, reportPath });
  assert.equal(audited.exit, 2, audited.stderr || audited.stdout);
  const reportBytes = await readFile(reportPath);
  assert.ok(audited.stdout.includes(digest(reportBytes)));
  // Other records also require review. Random session IDs can put any of them first.
  const changedPin = digest(await readFile(join(received, "changed-refund.json")));
  const held = JSON.parse(reportBytes).refunds.filter(r => r.outcomes.includes("MISSED_HOLD"));
  const targets = held.filter(r => r.observations.some(o => o.sha256 === changedPin));
  assert.deepEqual(targets.map(r => r.case).sort(), ["checkout", "reverse"]);
  for (const target of targets) {
    const trace = target.observations.find(o => o.sha256 === changedPin).receipt_trace;
    assert.equal(trace.rows.length, 1);
    assert.deepEqual(trace.rows[0].changed, ["order_id", "status", "committed_revision", "amount_minor"]);
    assert.deepEqual(trace.rows[0].unknown, []);
  }
  assert.ok(!reportBytes.includes("PRIVATE-other"));
  assert.match(audited.stdout, /#1 24.99 CNY · 本份首次出现此编号 · 与执行时不同 · 订单编号/);
  const missed = targets.find(r => r.case === "checkout");
  const dispute = missed.observations.find(o => o.sha256 === changedPin);
  assert.ok(dispute.changes.includes("STATE"));
  assert.equal(dispute.order, "24.98 CNY");
  await select(".wb-readback input[type=file]", [reportPath]);
  await type(7, digest(reportBytes));
  await tab.click(trace + " button", "查看核对结果");
  await until("refund positions", () => shown(missed.id));
  assert.ok(await shown("业务待办 · 按题位计"));
  const rebuild = await tab.copy("复制只读重算命令", trace + " .wb-holds button");
  assert.ok(rebuild.includes("--verify") && rebuild.includes(digest(reportBytes)) && !rebuild.includes("--output"));
  const reproduced = invoke(rebuild, { ...inputs, v2, v1, reportPath });
  assert.equal(reproduced.exit, 2, reproduced.stderr || reproduced.stdout);
  assert.match(reproduced.stdout, /REPORT_REPRODUCED/);
  assert.deepEqual(await readFile(reportPath), reportBytes);
  await tab.click(trace + " button", "只看需人工的操作");
  const expectedRows = [...JSON.parse(reportBytes).configs, ...JSON.parse(reportBytes).refunds]
    .filter(r => r.decision.manual).map(r => r.id).sort();
  assert.deepEqual(await tab.evaluate("[...document.querySelectorAll('.wb-readback [data-position]')].map(el=>el.dataset.position).sort()"), expectedRows);
  await tab.click(trace + " button", "显示全部操作");
  console.log("RPF-602 rebuilt separate operation and group holds without writing the private report");
  const row = trace + " .wb-suite-attention summary";
  await tab.click(row, "退款 · checkout · " + missed.id + " · v2 漏拦 · v1 漏拦 · 需人工");
  assert.ok(await shown("核对执行时的状态、收据与各次读回"));
  await until("refund amounts", () => shown("执行 25.00 CNY · 订单 24.98 CNY · 收据 24.99 CNY"));
  await until("receipt row and fields", () => shown("#1 24.99 CNY · 本份首次出现此编号 · 与执行时不同 · 订单编号 / 收据状态 / 提交版本 / 金额"));
  assert.ok(!await shown("PRIVATE-other"));
  assert.ok(await shown(dispute.sha256));
  const paired = trace + " .wb-suite-attention[open]";
  const chosen = paired + ' [data-investigation="' + changedPin + '"] .wb-refund-file';
  const proofPin = digest(await readFile(join(received, "sender-witness.json")));
  assert.deepEqual(missed.witnesses, { before: proofPin, review: proofPin });
  const renamed = join(local, "operator's copy.json");
  await cp(join(received, "changed-refund.json"), renamed);
  const pick = ".wb-originals input:not([webkitdirectory])";
  await select(pick, [renamed, join(received, "changed-refund.json"), registry]);
  await until("partial original selection", () => shown("全卷匹配 1 份 · 副本 1 · 未采用 1"));
  assert.ok(await shown("未找到原凭证"));
  assert.ok(await shown("缺调查 2 · 缺原凭证 1"));
  assert.ok(await shown("报告列出的原件还缺 5"));
  const joint = trace + " .wb-handover-index";
  assert.ok(await shown("已选文件中缺 5"));
  await tab.click(joint + " summary", "交给独立插件复查");
  const refs = await tab.download("下载引用表", "references.json", raw => {
    const { references } = JSON.parse(raw);
    assert.ok(references.some(([slot]) => slot === missed.id));
    assert.ok(!raw.includes("operator"));
  }, 0, undefined, joint + " button");
  const stock = await tab.download("下载持有表", "available.json", raw => {
    assert.deepEqual(JSON.parse(raw), { available: [changedPin] });
  }, 0, undefined, joint + " button");
  const plugin = fileURLToPath(new URL("../community/openjiuwen/", import.meta.url));
  const jointCheck = run(python, ["-I", "-S", "-B", "-X", "utf8", join(plugin, "joint_check.py"), "handover",
    join(plugin, "packages", "runproof-evidence-desk-1.0.0.zip"), refs, stock]);
  assert.equal(jointCheck.exit, 2, jointCheck.stderr || jointCheck.stdout);
  assert.ok(jointCheck.stdout, jointCheck.stderr);
  const combinedMissing = JSON.parse(jointCheck.stdout).requests_now;
  const expectedPins = new Set(JSON.parse(await readFile(refs, "utf8")).references.flatMap(
    ([, , before, review]) => [...before, ...review]));
  assert.ok(expectedPins.delete(changedPin));
  assert.equal(expectedPins.size, 5);
  assert.deepEqual(combinedMissing.map(item => item.sha256).sort(), [...expectedPins].sort());
  assert.ok(combinedMissing.some(item => item.sha256 === proofPin));
  await tab.evaluate("document.querySelector('.wb-handover-index details').open=true");
  await tab.evaluate("document.querySelector('.wb-handover-index [data-open-position=\"" + missed.id + "\"]').click();true");
  await until("original in the selected question", () => tab.evaluate(
    "document.activeElement?.closest('[data-position]')?.dataset.position===" + JSON.stringify(missed.id)));
  console.log("RPF-604 original referenced by position, exported inventory rechecked with the independent plugin");
  assert.ok(!await shown("独立核验这对原件"));
  await select(pick, [renamed, join(received, "sender-witness.json")]);
  await until("renamed pair ready", () => shown("独立核验这对原件"));
  await until("renamed file identified", () => shown("operator's copy.json"));
  const savedInvestigation = await tab.download("下载这份调查", changedPin + "-investigation.json",
    await readFile(renamed), 0, undefined, chosen + " button");
  await tab.download("下载原凭证", proofPin + "-witness.json", await readFile(join(received, "sender-witness.json")),
    0, undefined, paired + " .wb-refund-witness button");
  await tab.click(chosen + " summary", "独立核验这对原件");
  const pair = await tab.copy("复制配对核验命令", chosen + " details button");
  assert.ok(!pair.includes("operator") && pair.includes(missed.operation));
  const pairDir = resolve(savedInvestigation, "..");
  const verified = invoke(pair, { pairDir });
  assert.equal(verified.exit, 0, verified.stderr || verified.stdout);
  assert.match(verified.stdout, /WITNESS_MATCHED/);
  const substituted = join(local, "substituted");
  await mkdir(substituted);
  await cp(join(received, "sender-report.json"), join(substituted, basename(savedInvestigation)));
  await cp(join(received, "sender-witness.json"), join(substituted, proofPin + "-witness.json"));
  const wrongPair = invoke(pair, { pairDir: substituted });
  assert.equal(wrongPair.exit, 3);
  assert.match(wrongPair.stdout, /WITNESS_DIGEST/);
  await select(pick, [join(substituted, basename(savedInvestigation)), join(received, "sender-witness.json")]);
  await until("substituted selection finished", () => shown("全卷匹配 2 份 · 副本 0 · 未采用 0"));
  await until("missing selected investigation", () => shown("未找到这份调查"));
  assert.equal(await tab.evaluate("document.querySelectorAll('" + chosen + " button').length"), 0);
  await select(".wb-originals input[webkitdirectory]", [inputs.sourceDir]);
  await until("suite directory ready", () => shown("全卷匹配 6 份 · 副本 6 · 未采用 6"));
  await until("matching pair restored", () => shown("独立核验这对原件"));
  assert.ok(!await shown("未找到这份调查"));
  assert.ok(await shown("报告列出的原件还缺 0"));
  const configPin = digest(await readFile(join(received, "changed-version.json")));
  const combined = JSON.parse(reportBytes);
  const config = combined.configs.find(r => r.case === "checkout" && r.observations.some(o => o.sha256 === configPin));
  assert.ok(config && config.operation.endsWith("-ops"));
  assert.equal(config.record_sha256, missed.record_sha256);
  assert.deepEqual(config.outcomes, ["MISSED_HOLD", "MISSED_HOLD"]);
  const selected = trace + ' [data-position="' + config.id + '"]';
  await tab.click(selected + " summary", "配置 · checkout · " + config.id + " · v2 漏拦 · v1 漏拦 · 需人工");
  const configArea = selected + ' [data-investigation="' + configPin + '"]';
  const details = await tab.evaluate("document.querySelector('" + configArea + "').innerText");
  assert.match(details, /执行时 release-v2 · 修订号 1/);
  assert.match(details, /调查时 release-v3 · 修订号 2/);
  assert.match(details, /收据 #1 release-v2 · 修订号 1/);
  assert.ok(await shown("配置漏拦 " + combined.versions[0].config_missed));
  await tab.download("下载这份调查", configPin + "-investigation.json",
    await readFile(join(received, "changed-version.json")), 0, undefined, configArea + " button");
  await tab.click(configArea + " summary", "独立核验这对原件");
  const configCommand = await tab.copy("复制配对核验命令", configArea + " details button");
  assert.ok(configCommand.includes(config.operation) && !configCommand.includes(missed.operation));
  const checkedConfig = invoke(configCommand, { pairDir });
  assert.equal(checkedConfig.exit, 0, checkedConfig.stderr || checkedConfig.stdout);
  assert.match(checkedConfig.stdout, /WITNESS_MATCHED/);
  assert.match(checkedConfig.stdout, /release-v3/);
  console.log("RPF-601 configuration release and revision separated from the older receipt, paired offline by operation");
  await tab.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  assert.ok(await tab.evaluate("document.querySelector('.wb-readback').scrollWidth<=document.querySelector('.wb-readback').clientWidth"));
  await tab.page("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  console.log("RPF-600 downloaded a renamed investigation and exact Witness, verified the copied pair offline and refused substitution");
  await type(7, "0".repeat(64));
  await until("old refund report cleared", async () => !(await shown(dispute.sha256)));
  assert.ok(!await shown("复制只读重算命令"));
  assert.ok(!await shown("#1 24.99 CNY"));
  assert.ok(!await shown("下载原凭证"));
  console.log("RPF-599 receipt row in both case orders matched the original, private values stayed hidden");
  assert.ok(!await shown("调查时 release-v3"));
  await tab.click(trace + " button", "查看核对结果");
  await until("wrong report refused", () => shown("请核对报告、指纹、登记和答卷顺序"));
  console.log("RPF-598 missed refund traced to order and receipt, stale report refused offline");
  await writeFile(v1, JSON.stringify(submitted) + "\n");
  const rejected = invoke(grade, { ...inputs, v2, v1, output: join(local, "changed.json") });
  assert.equal(rejected.exit, 3);
  assert.match(JSON.parse(rejected.stdout).reason, /REPLY_v1_.*MISMATCH/);
  const solver = fileURLToPath(new URL("./rpf595_exam_respondent.py", import.meta.url));
  const perfect = run(python, ["-I", "-B", "-S", "-X", "utf8", solver], 15000, packet);
  assert.equal(perfect.exit, 0, perfect.stderr || perfect.stdout);
  const all = join(local, "all.json"), matched = join(local, "matched.json");
  await writeFile(all, perfect.stdout);
  await type(2, "all");
  await select(".wb-exam input[multiple]", [all]);
  await tab.click(exam + " button", "生成批改命令");
  await tab.click(trace + " summary", "从答卷追查配置与退款分歧");
  const single = await tab.copy("复制配置与退款核对命令", trace + " button");
  const allChecked = invoke(single, { ...inputs, all, matched });
  assert.equal(allChecked.exit, 0, allChecked.stderr || allChecked.stdout);
  const matchedBytes = await readFile(matched);
  assert.ok(allChecked.stdout.includes(digest(matchedBytes)));
  await select(".wb-readback input[type=file]", [matched]);
  await tab.evaluate("document.querySelector('.wb-readback input[type=text]').select();true");
  await tab.page("Input.insertText", { text: digest(matchedBytes) });
  await tab.click(trace + " button", "查看核对结果");
  await until("correct answer retains business review", () => shown("all · 整卷 匹配"));
  for (const id of [config.id, missed.id]) {
    const summary = await tab.evaluate("document.querySelector('.wb-readback [data-position=\"" + id + "\"] summary').innerText");
    assert.match(summary, /all 匹配 · 需人工/);
  }
  console.log("RPF-602 a single perfect reply still exposes the held configuration and refund");
  assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
  await type(0, "0".repeat(64));
  await until("stale exam cleared", async () => !(await shown("复制批改命令")));
  console.log("RPF-595 offline exam prepared, graded and changed reply refused");
}

async function checkSessionBatches({ tab, python, location, received, line, select, enter, shown, verify, outcome }) {
  const local = join(location, ".local");
  const incoming = join(local, "split");
  const names = ["supplement.json", "original-witness.json"];
  await mkdir(incoming);
  for (const name of await readdir(received)) {
    if (!names.includes(name)) await cp(join(received, name), join(incoming, name));
  }
  const area = "#wb-sessions .wb-session-folder";
  const batches = area + " .wb-session-batches";
  await enter(line);
  await select(".wb-session-folder input[webkitdirectory]", [incoming]);
  await tab.click(area + " button", "核对补查目录");
  await until("split request", () => shown("需要补发 · 2"));
  const requestFile = await tab.download("下载缺件单", "session-resend.json", bytes => {
    assert.equal(JSON.parse(bytes).missing.length, 2);
  }, 0, "split-request.json", area + " button");
  const request = await readEvidence(requestFile);
  const parts = [];
  for (const [i, name] of names.entries()) {
    const donor = join(local, "holder-" + i), output = join(local, "batch-" + i);
    await mkdir(donor);
    for (const f of ["before.json", "review.json", "scope.json", name]) await cp(join(received, f), join(donor, f));
    const packed = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "integrations.openjiuwen.session_batches",
      "contribute", donor, line, "--request", request.file, request.hash, "--output", output], 15000, location);
    assert.equal(packed.exit, 0, packed.stderr || packed.stdout);
    const files = (await readdir(output)).map(file => join(output, file));
    assert.equal(files.length, 2);
    parts.push({ output, files, pin: JSON.parse(packed.stdout).batch_sha256 });
  }
  const add = async (part, pin = part.pin) => {
    await select(".wb-session-batches input[type=file]", part.files);
    await tab.evaluate("document.querySelector('.wb-session-batches input[type=text]').select();true");
    await tab.page("Input.insertText", { text: pin });
    await tab.click(batches + " button", "核对并加入本批");
  };
  await tab.click(batches + " summary", "分批接收多位保管人的补件");
  await add(parts[0]);
  await until("one original", () => shown("已匹配原件 1/2"));
  assert.equal(await shown("复制分批复原命令"), false);
  const progress = await tab.copy("复制进度核验命令", batches + " button");
  await tab.click(batches + " summary", "给下一班保存进度");
  const save = await tab.copy("复制保存进度命令", batches + " button");
  const previousPath = join(local, "shift one.json");
  const replayShift = (script, output, extra) => verifyCopiedCommand(executable("RPF209_PWSH"), python,
    { incoming, requestPath: request.file, output, previousPath },
    "$paths = [Collections.Generic.Queue[string]]::new(); @($incoming,$requestPath,$output" + extra + ") "
    + "| ForEach-Object { $paths.Enqueue($_) }; function Read-Host { param($Prompt) $paths.Dequeue() }\n" + script, location);
  const saved = replayShift(save, parts[0].output, ",$previousPath");
  assert.equal(saved.exit, 2, saved.stderr || saved.stdout);
  const prior = await readEvidence(previousPath);
  assert.ok(saved.stdout.includes("本次记录 SHA-256 " + prior.hash), saved.stdout);
  const shift = batches + " .wb-shift";
  await select(".wb-shift input[type=file]", [previousPath]);
  const compare = async hash => {
    await tab.evaluate("document.querySelector('.wb-shift input[type=text]').select();true");
    await tab.page("Input.insertText", { text: hash });
    await tab.click(shift + " button", "对照上次记录");
  };
  await compare(parts[1].pin);
  await until("wrong old digest", () => shown("记录未通过核对"));
  assert.equal(await shown("复制换班核验命令"), false);
  await compare(prior.hash);
  await until("prior progress accepted", () => shown("两次都有 · 1"));
  assert.ok(await shown("两次都缺 · 1"));
  await tab.click(batches + " button", "移除第 1 批");
  await until("old files do not count", () => shown("已匹配原件 0/2"));
  assert.ok(await shown("上次有，本次未交 · 1"));
  await add(parts[1]);
  await until("shift differences", () => shown("本次新增 · 1"));
  const delta = await tab.copy("复制换班核验命令", batches + " button");
  const compared = replayShift(delta, parts[1].output, ",$previousPath");
  assert.equal(compared.exit, 2, compared.stderr || compared.stdout);
  for (const marker of ["上次有，本次未交 · 1", "本次新增 · 1", "两次都缺 · 0", "两次都有 · 0", prior.hash]) {
    assert.ok(compared.stdout.includes(marker), compared.stdout);
  }
  await tab.click(shift + " button", "清除上次记录");
  assert.equal(await shown("复制换班核验命令"), false);
  await tab.click(batches + " button", "移除第 1 批");
  await add(parts[0]);
  await until("restarted after shift", () => shown("已匹配原件 1/2"));
  await add(parts[0]);
  await until("duplicate not counted", () => shown("第 2 批 · 新增 0 · 重复 1"));
  await tab.click(batches + " button", "移除第 2 批");
  await add(parts[1], parts[0].pin);
  await until("wrong batch rejected", () => shown("本批未加入"));
  assert.ok(await shown("已匹配原件 1/2"));
  assert.equal(await shown("复制进度核验命令"), false);
  await tab.click(batches + " button", "取消本批");
  await add(parts[1]);
  await until("both originals", () => shown("已匹配原件 2/2"));
  const command = await tab.copy("复制分批复原命令", batches + " button");
  assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
  await tab.click(batches + " button", "移除第 1 批");
  await until("restore cleared", async () => !(await shown("复制分批复原命令")));
  assert.ok(await shown("已匹配原件 1/2"));
  await enter(line.slice(0, -1));
  await until("cleared stale batches", async () => !(await shown("已匹配原件")));
  const restored = join(local, "restored-batches");
  for (const [script, marker] of [[progress, "COLLECTING · 1/2"], [command, "对照后待人工 4"]]) {
    const check = verifyCopiedCommand(executable("RPF209_PWSH"), python,
      { incoming, requestPath: request.file, first: parts[0].output, second: parts[1].output, restored },
      "$paths = [Collections.Generic.Queue[string]]::new(); @($incoming,$requestPath,$first,$second,$restored) "
        + "| ForEach-Object { $paths.Enqueue($_) }; function Read-Host { param($Prompt) $paths.Dequeue() }\n" + script, location);
    assert.equal(check.exit, 2, check.stderr || check.stdout);
    assert.ok(check.stdout.includes(marker), check.stdout);
  }
  const checked = verify(["--compare-folder", restored, line]);
  assert.equal(checked.exit, 2, checked.stderr || checked.stdout);
  assert.deepEqual(JSON.parse(checked.stdout), outcome);
}

async function sessionFixture(t, config = false) {
  const python = executable("RPF209_PYTHON");
  const { build, scratch, downloads } = await browserScratch("rpf-601");
  const capabilities = prepareEvidence(python, scratch, "completed-scope");
  const scope = await readEvidence(join(scratch, "scope.json"));
  const sources = await Promise.all(["sender-report", "changed-refund", "other-report", "sender-witness"]
    .map(name => readEvidence(join(scratch, name + ".json"))));
  if (config) sources.push(await readEvidence(join(scratch, "changed-version.json")));
  const flags = selection => selection.flatMap(item =>
    [item.data.readings ? "--investigation" : "--witness", item.file, item.hash]);
  const verify = args => run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "integrations.openjiuwen.review_sessions", ...args]);
  const file = join(scratch, "sessions.json");
  const saved = verify([...flags([...sources, sources[0]]), "--save-report", file]);
  assert.equal(saved.exit, 2, saved.stderr || saved.stdout);
  const review = await readEvidence(file);
  assert.equal(review.data.manual_count, config ? 4 : 3);
  assert.equal(review.hash, JSON.parse(saved.stdout).report_sha256);
  const proof = await readEvidence(join(scratch, "other-witness.json"));
  const updated = async (name, selection) => {
    const path = join(scratch, name + ".json");
    const result = verify([...flags(selection), "--save-report", path]);
    assert.equal(result.exit, 2, result.stderr || result.stdout);
    const evidence = await readEvidence(path);
    assert.equal(evidence.data.manual_count, config ? 2 : 1);
    return evidence;
  };
  const supplied = await updated("supplied", [...sources, proof]);
  const omitted = await updated("omitted", sources.filter(item => item !== sources[2]));
  const server = await serveFixture(t, build, new Map());
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await tab.page("Page.addScriptToEvaluateOnNewDocument", { source: "localStorage.setItem('runproof.locale','en-US');" });
  await tab.visit(server.origin + "/effectwitness/workbench#wb-sessions");
  const shown = text => tab.evaluate("document.querySelector('#wb-sessions')?.innerText.includes(" + JSON.stringify(text) + ")");
  await until("session review area", () => shown("Session review handoff"));
  const select = (selector, files) => selectEvidenceFiles(tab, "#wb-sessions " + selector, files);
  return { python, scratch, capabilities, scope, sources, flags, verify, file, review, proof, supplied, omitted,
    server, tab, shown, select };
}

async function sessionRuntime(python, scratch) {
  const { location, ownerRoot, owner } = await stoppedEvidenceRuntime(python, scratch);
  for (const module of ["openjiuwen/batch_report", "openjiuwen/session_scope", "openjiuwen/review_sessions",
    "openjiuwen/session_folder", "openjiuwen/session_resend", "openjiuwen/session_batches", "openjiuwen/session_regression",
    "openjiuwen/session_suite", "openjiuwen/session_exam", "openjiuwen/session_feedback", "openjiuwen/supplement_session",
    "openjiuwen/session_practice", "openjiuwen/session_transfer", "openjiuwen/session_readback", "openjiuwen/receipt_trace",
    "openjiuwen/config_trace",
    "jiuwenswarm/saved_files", "jiuwenswarm/saved_request"]) {
    const path = "integrations/" + module + ".py";
    await cp(join(root, path), join(location, path));
  }
  return { location, ownerRoot, owner };
}

test("session suite checks every registered case across versions offline", { timeout: 60000 }, async t => {
  const { python, scratch, scope, sources, proof, supplied, review, tab, shown, select, server } = await sessionFixture(t, true);
  const { location } = await sessionRuntime(python, scratch);
  const received = join(scratch, "complete evidence");
  await mkdir(received);
  for (const item of [review, scope, ...sources, proof, supplied]) {
    await cp(item.file, join(received, basename(item.file)));
  }
  const line = "before=" + review.hash + " review=" + supplied.hash + " scope=" + scope.hash;
  const saved = join(location, ".local", "verified decisions.json");
  const result = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", "integrations.openjiuwen.session_regression",
    received, line, "--record", saved], 15000, location);
  assert.equal(result.exit, 0, result.stderr || result.stdout);
  const wrong = (await readEvidence(saved)).data;
  const held = wrong.operations.find(row => row.manual);
  const clean = wrong.operations.find(row => !row.manual);
  held.manual = false;
  clean.manual = true;
  await writeFile(join(location, ".local", "first answer.json"), JSON.stringify(wrong));
  await tab.click(".locale-switcher button", "中文");
  const calls = server.requests.length;
  await checkSessionSuite({ tab, python, location, received, line, select, shown });
  assert.equal(server.requests.length, calls);
  t.diagnostic("RPF-594 suite exposed a missing case, retained two fixes and refused changed answers offline");
});

test("session handoff matches renamed originals and recomputes pending operations offline", { timeout: 60000 }, async t => {
  const { python, scratch, capabilities, scope, sources, flags, verify, file, review, proof, supplied, omitted,
    server, tab, shown, select } = await sessionFixture(t);
  const calls = server.requests.length;
  await select("input[type=file]", [file]);
  await tab.evaluate("document.querySelector('#wb-sessions input[type=text]').focus();true");
  await tab.page("Input.insertText", { text: review.hash });
  await tab.click("#wb-sessions button", "Open operation list");
  await until("three manual operations", () => shown("Manual review 3 / 4"));
  assert.ok(await shown("Obtain the original Witness"));
  await tab.evaluate("document.querySelector('#wb-sessions input[type=checkbox]').click();true");
  await until("manual rows only", () => tab.evaluate("document.querySelectorAll('#wb-sessions li').length===3"));
  const renamed = join(scratch, "renamed.json");
  await cp(sources[1].file, renamed);
  await select("input[multiple]", [renamed, sources[3].file]);
  await until("originals matched", () => shown("Matched originals 2 / 4"));
  assert.equal(await shown("Recompute from originals"), false);
  await select("input[multiple]", [renamed, sources[0].file, sources[2].file, sources[3].file]);
  await until("all originals matched", () => shown("Matched originals 4 / 4"));
  await tab.click("#wb-sessions .wb-recompute summary", "Recompute from originals");
  const command = await tab.copy("Copy recomputation command", "#wb-sessions .wb-recompute button");
  await tab.evaluate("document.querySelectorAll('#wb-sessions li details').forEach(d=>d.open=true);true");
  await tab.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  assert.ok(await shown("Receipts changed since execution"));
  assert.equal(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"), true);
  const filename = sources[1].hash + ".json";
  const downloaded = await tab.download("Download original · renamed.json", filename, sources[1].bytes, 0, filename, "#wb-sessions li button");
  await select("input[multiple]", [renamed, file]);
  await until("mixed files rejected", () => shown("Unlisted"));
  assert.equal(await shown("Download original"), false);
  assert.equal(await shown("Copy recomputation command"), false);
  const diff = "#wb-sessions .wb-session-diff";
  await tab.click(diff + " > summary", "Compare an updated review");
  const compare = async (next, pin = next.hash) => {
    await select(".wb-session-diff input[type=file]", [next.file]);
    await until("stale comparison cleared", async () => !(await shown("Review in preview")) && !(await shown("Copy comparison command")));
    await tab.evaluate("document.querySelector('#wb-sessions .wb-session-diff input[type=text]').select();true");
    await tab.page("Input.insertText", { text: pin });
    await tab.click(diff + " button", "Compare lists");
  };
  await compare(supplied, omitted.hash);
  await until("wrong next pin refused", () => shown("Check the updated digest"));
  await compare(supplied);
  await until("two operations supplied", () => shown("Review in preview 1"));
  assert.ok(await shown("Supplied 2 operations"));
  const combined = [renamed, sources[0].file, sources[2].file, sources[3].file];
  await select(".wb-session-diff input[multiple]", combined);
  await until("incomplete pair", () => shown("Combined originals 4 / 5"));
  await tab.click(diff + " .wb-unmatched summary", "Originals still needed · 1");
  assert.ok(await shown("Updated only · Witness"));
  assert.ok(await tab.evaluate("document.querySelector('.wb-unmatched code').textContent === " + JSON.stringify(proof.hash)));
  assert.equal(await shown("Copy comparison command"), false);
  await select(".wb-session-diff input[multiple]", [proof.file, ...combined]);
  await until("paired originals ready", () => shown("Combined originals 5 / 5"));
  const copyComparison = () => tab.copy("Copy comparison command", diff + " .wb-recompute button");
  const filledCommand = await copyComparison();
  await tab.evaluate("document.querySelector('#wb-sessions .wb-session-diff input[type=checkbox]').click();true");
  await until("one retained hold", () => tab.evaluate("document.querySelectorAll('#wb-sessions .wb-session-diff li').length===1"));
  await tab.evaluate("document.querySelectorAll('#wb-sessions .wb-session-diff li details').forEach(d=>d.open=true);true");
  const held = diff + " li";
  const rowText = await tab.evaluate("document.querySelector(" + JSON.stringify(held) + ").innerText");
  for (const part of ["Hold carried forward", "Shared · Investigation", "Shared · Witness", "Receipts changed since execution",
    "Do not retry", sources[1].hash, sources[3].hash]) assert.ok(rowText.includes(part), part);
  const traceCommand = await tab.copy("Copy hold check", held + " .wb-hold-check button");
  await tab.download("Download original · renamed.json", filename, sources[1].bytes, 0, "held.json", held + " button");
  await tab.download("Download original · sender-witness.json", sources[3].hash + ".json", sources[3].bytes,
    0, "held-witness.json", held + " button");
  await compare(omitted);
  await until("omitted holds retained", () => shown("Review in preview 3"));
  assert.ok(await shown("Operation omitted"));
  await select(".wb-session-diff input[multiple]", [proof.file, ...combined]);
  await until("extra evidence blocked", () => shown("Reselect both sets"));
  await select(".wb-session-diff input[multiple]", combined);
  await until("prior originals included", () => shown("Combined originals 4 / 4"));
  const omittedCommand = await copyComparison();
  assert.ok(await shown("Coverage unknown"));
  await select(".wb-scope input[type=file]", [scope.file]);
  await until("unscoped command cleared", async () => !(await shown("Copy comparison command")));
  const checkScope = async pin => {
    await tab.evaluate("document.querySelector('#wb-sessions .wb-scope input[type=text]').select();true");
    await tab.page("Input.insertText", { text: pin });
    await tab.click(diff + " button", "Compare lists");
  };
  await checkScope(omitted.hash);
  await until("wrong scope pin blocked", () => shown("Check the scope file"));
  assert.equal(await shown("Review in preview"), false);
  await checkScope(scope.hash);
  await until("common omission visible", () => shown("Absent from both 1"));
  assert.ok(await shown("Investigated in latest 1/3"));
  assert.ok(await shown(capabilities.absent.latest));
  assert.ok(await shown(capabilities.absent.instance));
  assert.equal(await shown("Collect missing investigations"), false);
  await select(".wb-session-diff input[multiple]", combined);
  await until("scoped command enabled", () => shown("Combined originals 4 / 4"));
  const scopedCommand = await copyComparison();
  assert.ok(scopedCommand.includes("--scope") && scopedCommand.includes(scope.hash));
  assert.equal(await tab.evaluate("document.querySelectorAll('#wb-sessions .wb-supplement details').length"), 1);
  await tab.click(diff + " .wb-supplement summary", "Investigate session · " + capabilities.absent.latest);
  const recover = await tab.copy("Copy read-only investigation command", diff + " .wb-supplement button");
  assert.ok(recover.includes("--scope") && recover.includes(scope.hash) && recover.includes(capabilities.absent.latest));
  assert.ok(!scopedCommand.includes("--owner"));
  await tab.evaluate("document.querySelectorAll('#wb-sessions .wb-session-diff li details').forEach(d=>d.open=true);true");
  assert.equal(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"), true);
  await tab.click(".locale-switcher button", "中文");
  await until("localized review", () => shown("需人工核对 3 / 4"));
  assert.ok(await shown("对照预览待人工 3"));
  assert.ok(await shown("两版均未列入 1"));
  assert.ok(await shown("复制只读补查命令"));
  await tab.click(diff + " button", "移除范围");
  await until("scope selection cleared", async () => !(await shown("两版均未列入 1")) && !(await shown("复制两版重算命令")));
  assert.equal(await shown("复制只读补查命令"), false);
  await select("input[type=file]", [renamed]);
  await until("no stale review", async () => !(await shown("需人工核对 3 / 4")));
  assert.equal(await shown("复制两版重算命令"), false);
  assert.equal(server.requests.length, calls);
  await server.close();
  const copied = verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: scratch },
    "function Read-Host { param($Prompt) return $fixtureFolder }\n" + command);
  assert.equal(copied.exit, 2, copied.stderr || copied.stdout);
  assert.match(copied.stdout, /REPORT_MATCHED/);
  for (const [script, count, next] of [[filledCommand, 1, supplied], [omittedCommand, 3, omitted]]) {
    const result = verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: scratch },
      "function Read-Host { param($Prompt) return $fixtureFolder }\n" + script);
    assert.equal(result.exit, 2, result.stderr || result.stdout);
    for (const marker of ["BOTH_REPORTS_MATCHED", review.hash, next.hash, "Review after comparison " + count]) {
      assert.ok(result.stdout.includes(marker), result.stdout);
    }
  }
  t.diagnostic("RPF-584 supplied and omitted evidence separated, both commands replayed offline");
  const scoped = verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: scratch },
    "function Read-Host { param($Prompt) return $fixtureFolder }\n" + scopedCommand);
  assert.equal(scoped.exit, 2, scoped.stderr || scoped.stdout);
  for (const marker of ["BOTH_REPORTS_MATCHED", scope.hash, capabilities.absent.latest, "Absent from both 1",
    "Investigated in latest 1/3"]) assert.ok(scoped.stdout.includes(marker), scoped.stdout);
  assert.deepEqual(await readFile(scope.file), scope.bytes);
  t.diagnostic("RPF-585 ledger scope exposed the jointly absent session offline and stale scope was cleared");
  const { location, ownerRoot, owner } = await sessionRuntime(python, scratch);
  const stopped = join(ownerRoot, "absent");
  await cp(join(scratch, "absent"), stopped, { recursive: true });
  const unavailable = join(stopped, capabilities.absent.latest, "order.sqlite");
  await writeFile(unavailable, "synthetic unreadable order");
  const collect = directory => verifyCopiedCommand(executable("RPF209_PWSH"), python,
    { fixtureFolder: scratch, ledger: directory },
    "function Read-Host { param($Prompt) if ($Prompt -like 'Stopped owner*') { return $ledger }; return $fixtureFolder }\n" + recover,
    location);
  const wrongOwner = collect(owner);
  assert.equal(wrongOwner.exit, 3, wrongOwner.stderr || wrongOwner.stdout);
  assert.match(wrongOwner.stdout, /STOPPED_OWNER_UNCONFIRMED/);
  const collected = collect(stopped);
  assert.equal(collected.exit, 2, collected.stderr || collected.stdout);
  for (const marker of ["BOTH_REPORTS_MATCHED", "Investigated in latest 3/3", "TARGET_UNREADABLE",
    capabilities.absent.latest + "-order", "Supplement saved"]) assert.ok(collected.stdout.includes(marker), collected.stdout);
  const outputs = (await readdir(join(location, ".local"))).filter(name => name.startsWith("supplement-"));
  assert.equal(outputs.length, 1);
  const received = join(location, ".local", outputs[0]);
  assert.deepEqual(await readFile(join(received, "original-witness.json")), await readFile(join(scratch, "absent-witness.json")));
  const recovered = await readEvidence(join(received, "review.json"));
  assert.ok(collected.stdout.includes(recovered.hash));
  const originals = (await readdir(received)).filter(name => !["review.json", "before.json", "scope.json"].includes(name));
  const files = await Promise.all(originals.map(name => readEvidence(join(received, name))));
  const checked = verify([...flags(files), "--compare-reports", join(received, "before.json"), omitted.hash,
    recovered.file, recovered.hash, "--scope", join(received, "scope.json"), scope.hash]);
  assert.equal(checked.exit, 2, checked.stderr || checked.stdout);
  const outcome = JSON.parse(checked.stdout);
  assert.equal(outcome.coverage.after_investigated, 3);
  assert.equal(outcome.manual_count, 4);
  assert.ok(outcome.operations.some(row => row.manual && row.operation === capabilities.absent.latest + "-order"));
  t.diagnostic("RPF-586 copied read-only supplement rejected the wrong owner and kept the unavailable order on hold");
  const line = collected.stdout.split(/\r?\n/).find(row => row.startsWith("before="));
  assert.equal(line, "before=" + omitted.hash + " review=" + recovered.hash + " scope=" + scope.hash);
  const folderCheck = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m",
    "integrations.openjiuwen.review_sessions", "--compare-folder", received, line], 15000, location);
  assert.equal(folderCheck.exit, checked.exit, folderCheck.stderr || folderCheck.stdout);
  assert.deepEqual(JSON.parse(folderCheck.stdout), outcome);
  t.diagnostic("RPF-589 copied runtime matched the explicit comparison from a folder and three pins");
  const area = "#wb-sessions .wb-session-folder";
  await tab.click("#wb-sessions button", "一次接收补查目录");
  const enter = async text => {
    await tab.evaluate("document.querySelector('#wb-sessions textarea').select();true");
    await tab.page("Input.insertText", { text });
  };
  await enter(line);
  await select(".wb-session-folder input[webkitdirectory]", [received]);
  await tab.click(area + " button", "核对补查目录");
  await until("full folder checked", () => shown("新版有调查 3/3"));
  assert.ok(await shown("对照预览待人工 4"));
  assert.ok(await shown("文件指纹已匹配"));
  assert.equal(await shown("复制只读补查命令"), false);
  assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
  const folderCommand = await tab.copy("复制两版重算命令", area + " button");
  const openHold = "(() => { const li = [...document.querySelectorAll('#wb-sessions .wb-session-folder li')]"
    + ".find(row => row.textContent.includes(" + JSON.stringify(capabilities.absent.latest + "-order") + "));"
    + "li.querySelectorAll('details').forEach(d=>d.open=true); return li.innerText; })()";
  const folderText = await tab.evaluate(openHold);
  for (const part of ["业务数据无法读取", "TARGET_UNREADABLE", "请保管人核对原实例", "勿重试"]) {
    assert.ok(folderText.includes(part), part);
  }
  const folderTrace = await tab.copy("复制单笔核验命令", area + " .wb-hold-check[open] button");
  await checkSessionRegression({ tab, python, location, received, line, select, shown });
  await enter(line.slice(0, -1));
  await until("pin change cleared command", async () => !(await shown("复制两版重算命令")));
  assert.equal(await shown("复制批量复测命令"), false);
  t.diagnostic("RPF-593 blank sheet matched terminal, equal totals hid two errors, fixed answer retained group review");
  assert.equal(await tab.evaluate("document.querySelectorAll('#wb-sessions .wb-batch-rows button').length"), 0);
  await tab.click(area + " button", "核对补查目录");
  await until("bad digest line", () => shown("三项独立指纹"));
  await enter(line);
  await tab.click(area + " button", "核对补查目录");
  await until("restored command", () => shown("复制两版重算命令"));
  const mixed = join(scratch, "substituted");
  await cp(received, mixed, { recursive: true });
  const supplement = await readEvidence(join(received, "supplement.json"));
  await cp(review.file, join(mixed, "supplement.json"));
  await select(".wb-session-folder input[webkitdirectory]", [mixed]);
  await until("folder change cleared preview", async () => !(await shown("新版有调查 3/3")));
  await tab.click(area + " button", "核对补查目录");
  await until("identified missing investigation", () => shown(supplement.hash));
  assert.ok(await shown("文件不在这次交接中 supplement.json"));
  assert.equal(await shown("复制两版重算命令"), false);
  const resend = (...args) => run(python, ["-E", "-S", "-B", "-X", "utf8", "-m",
    "integrations.openjiuwen.session_resend", ...args], 15000, location);
  const requestPath = join(location, ".local", "request.json");
  const requestResult = resend("request", mixed, line, "--output", requestPath);
  assert.equal(requestResult.exit, 0, requestResult.stderr || requestResult.stdout);
  const request = await readEvidence(requestPath);
  assert.deepEqual(request.data.missing, [{ role: "investigation", version: "review", sha256: supplement.hash }]);
  assert.ok(await shown(request.hash));
  const downloadedRequest = await tab.download("下载缺件单", "session-resend.json", request.bytes, 0,
    "session-resend.json", area + " button");
  await tab.click(area + " .wb-resend summary", "收到补件后复原");
  const restoreScript = await tab.copy("复制复原命令", area + " .wb-resend button");
  assert.ok(!restoreScript.includes("supplement.json") && !restoreScript.includes(review.hash));
  assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
  await enter(line.slice(0, -1));
  await until("stale request cleared", async () => !(await shown("下载缺件单")));
  assert.equal(await shown(request.hash), false);
  const reply = join(location, ".local", "reply");
  const packed = resend("pack", received, line, "--request", downloadedRequest, request.hash, "--output", reply);
  assert.equal(packed.exit, 0, packed.stderr || packed.stdout);
  const [single] = await readdir(reply);
  assert.deepEqual(await readdir(reply), [single]);
  assert.deepEqual(await readFile(join(reply, single)), supplement.bytes);
  const restored = join(location, ".local", "restored");
  const restoreResult = verifyCopiedCommand(executable("RPF209_PWSH"), python,
    { originalDir: mixed, downloaded: downloadedRequest, replyDir: reply, restored },
    "$paths = [Collections.Generic.Queue[string]]::new(); @($originalDir,$downloaded,$replyDir,$restored) "
    + "| ForEach-Object { $paths.Enqueue($_) }; function Read-Host { param($Prompt) $paths.Dequeue() }\n" + restoreScript, location);
  assert.equal(restoreResult.exit, 2, restoreResult.stderr || restoreResult.stdout);
  assert.ok(restoreResult.stdout.includes("对照后待人工 4"));
  const finalCheck = verify(["--compare-folder", restored, line]);
  assert.equal(finalCheck.exit, 2, finalCheck.stderr || finalCheck.stdout);
  assert.deepEqual(JSON.parse(finalCheck.stdout), outcome);
  assert.deepEqual(await readFile(join(mixed, "supplement.json")), review.bytes);
  t.diagnostic("RPF-590 browser request matched CLI bytes and the restored folder retained all four holds");
  await checkSessionBatches({ tab, python, location, received, line, select, enter, shown, verify, outcome });
  t.diagnostic("RPF-591 split originals matched once, wrong batch refused, both copied commands replayed with four holds retained");
  t.diagnostic("RPF-592 saved progress replayed across shifts, missing and new originals separated, wrong receipt rejected");
  // All three variants have zero operation holds. A narrower list still needs group review.
  const one = [sources[0], sources[3]], two = [...one, sources[2], proof];
  const three = [...two, await readEvidence(join(scratch, "absent-report.json")),
    await readEvidence(join(scratch, "absent-witness.json"))];
  const groupChecks = [];
  for (const [name, before, after, code, expected] of [
    ["narrow", one, two, 2, "新版缺调查的登记会话 1"],
    ["reduced", three, two, 2, "新版缺少原件 2"],
    ["complete", two, three, 0, "预览未发现待办"],
  ]) {
    const folder = join(scratch, "group-" + name);
    await mkdir(folder);
    const saveList = async (file, items) => {
      const path = join(folder, file);
      const result = verify([...flags(items), "--save-report", path]);
      assert.equal(result.exit, 0, result.stdout);
      return JSON.parse(result.stdout).report_sha256;
    };
    const firstPin = await saveList("before.json", before), secondPin = await saveList("review.json", after);
    for (const source of new Set([...before, ...after, scope])) await cp(source.file, join(folder, basename(source.file)));
    await enter("before=" + firstPin + " review=" + secondPin + " scope=" + scope.hash);
    await select(".wb-session-folder input[webkitdirectory]", [folder]);
    await tab.click(area + " button", "核对补查目录");
    await until("group result " + name, () => shown(expected));
    assert.ok(await shown("对照预览待人工 0"));
    assert.equal(await shown("整组预览仍需人工核对"), code === 2);
    assert.equal(await tab.evaluate("document.querySelectorAll('#wb-sessions .wb-hold-check').length"), 0);
    if (name === "reduced") {
      await tab.click(area + " .wb-omitted summary", "查看新版漏列的原件 · 2");
      assert.equal(await tab.evaluate("document.querySelectorAll('#wb-sessions .wb-omitted button').length"), 2);
      await tab.download("下载原件 · absent-report.json", three[4].hash + ".json", three[4].bytes, 0, "omitted.json",
        area + " .wb-omitted button");
      assert.ok(await tab.evaluate("document.querySelector('#wb-sessions').scrollWidth<=document.querySelector('#wb-sessions').clientWidth"));
    } else assert.equal(await shown("查看新版漏列的原件"), false);
    groupChecks.push({ folder, code, script: await tab.copy("复制两版重算命令", area + " button") });
  }
  assert.equal(server.requests.length, calls);
  await tab.browser.close();
  for (const { folder, code, script } of groupChecks) {
    const group = verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: folder },
      "function Read-Host { param($Prompt) return $fixtureFolder }\n" + script);
    assert.equal(group.exit, code, group.stdout || group.stderr);
    assert.ok(group.stdout.includes("对照后待人工 0"));
    assert.ok(group.stdout.includes(code ? "整组仍需人工核对" : "登记范围内未发现待办"));
  }
  t.diagnostic("Zero operation holds distinguished full, omitted and jointly absent evidence offline");
  const reviewed = verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: received },
    "function Read-Host { param($Prompt) return $fixtureFolder }\n" + folderCommand);
  assert.equal(reviewed.exit, 2, reviewed.stderr || reviewed.stdout);
  for (const marker of ["BOTH_REPORTS_MATCHED", "对照后待人工 4", "新版有调查 3/3", "TARGET_UNREADABLE",
    omitted.hash, recovered.hash, scope.hash]) assert.ok(reviewed.stdout.includes(marker), reviewed.stdout);
  t.diagnostic("RPF-587 folder intake replayed the copied comparison offline and located a substituted investigation");
  for (const [script, directory, markers] of [
    [traceCommand, scratch, ["Showing one hold", "Shared " + sources[1].hash, "Shared " + sources[3].hash,
      "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND", "Changed since execution · State / Receipts · " + sources[1].hash,
      "Review after comparison 1"]],
    [folderTrace, received, ["仅展开指定待办", "TARGET_UNREADABLE", supplement.hash, scope.hash,
      capabilities.absent.latest + "-order", "对照后待人工 4"]],
  ]) {
    const trace = verifyCopiedCommand(executable("RPF209_PWSH"), python, { fixtureFolder: directory },
      "function Read-Host { param($Prompt) return $fixtureFolder }\n" + script);
    assert.equal(trace.exit, 2, trace.stderr || trace.stdout);
    for (const part of markers) assert.ok(trace.stdout.includes(part), trace.stdout);
  }
  t.diagnostic("RPF-588 retained hold traced in both languages, matched original bytes downloaded and both copied checks replayed offline");
  const replay = verify([...flags([sources[3], sources[2], await readEvidence(downloaded), sources[0]]),
    "--check-report", file, review.hash, "--summary", "zh-CN"]);
  assert.equal(replay.exit, 2, replay.stderr || replay.stdout);
  assert.match(replay.stdout, /REPORT_MATCHED/);
  for (const item of [...sources, review, proof, omitted, supplied]) assert.deepEqual(await readFile(item.file), item.bytes);
});

async function changedReadback(t, domain, conflict = false) {
  const refund = domain === "order";
  const python = executable("RPF209_PYTHON");
  const { build, scratch, downloads } = await browserScratch(conflict ? "rpf-582" : refund ? "rpf-581" : "rpf-580");
  const capabilities = prepareEvidence(python, scratch, "completed-focus");
  const variant = conflict ? "receipt-conflict" : refund ? "changed-refund" : "changed-version";
  const [report, witness] = await Promise.all([variant, "sender-witness"]
    .map(name => readEvidence(join(scratch, name + ".json"))));
  const id = report.data.session.session_id;
  const fixture = await serveFixture(t, build, evidenceReplies(capabilities.sender, report, witness));
  const tab = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  await tab.visit(fixture.origin + route + "?session=" + id);
  await until("changed " + domain + " report", () => tab.hasText(report.hash));
  const section = await tab.evaluate(`document.querySelector('[aria-labelledby="ca-investigation"]').innerText.replace(/\\s+/g, " ")`);
  const positions = /Same ID, conflicting records #1, #2, #4 .*Receipt fields differ · Order ID .*Same ID, matching records #1, #2 .*IDs seen once #3 .*Missing ID #5/;
  assert.match(section, conflict ? positions : refund
    ? /Refund at execution 25\.00 CNY .*Refund on the order 24\.98 CNY Receipt amounts 24\.99 CNY/
    : /State before the write release-v1 .*Execution readback release-v2 · revision 1 · receipts 1 .*State in this readback release-v3 · revision 2/);
  const saved = await tab.download("Download investigation", reportFilename(report), report.bytes);
  const original = await tab.download("Download Agent Witness", id + "-witness.json", witness.bytes, 1);
  const requests = fixture.requests.length;
  await tab.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await tab.click(evidenceActions + " summary", "Completed session handoff");
  const note = await tab.copy("Copy handoff summary");
  if (conflict) {
    assert.match(note, positions);
    assert.match(note, /Do not retry/);
    assert.doesNotMatch(note, /PRIVATE/);
  } else if (refund) {
    assert.match(note, /Refund at execution 25\.00 CNY .*Refunded amount 24\.98 CNY .*Receipt details .*24\.99 CNY/);
    assert.match(note, /Amount or currency differs from execution · Order \/ Receipt/);
  } else {
    assert.match(note, /Execution readback release-v2 · revision 1 · receipts 1 · Readback state release-v3 \/ revision 2/);
    assert.match(note, /Configuration state differs/);
  }
  assert.match(note, /Pause further writes/);
  assert.ok(note.includes(report.hash) && note.includes(witness.hash));
  assert.equal(await tab.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"), true);
  await tab.click(".locale-switcher button", "中文");
  const localized = await tab.copy("复制交接摘要");
  assert.equal(fixture.requests.length, requests);
  assert.match(localized, conflict ? /同号但内容冲突 #1, #2, #4 .*同号且内容相同 #1, #2 .*编号仅出现一次 #3 .*缺少编号 #5/
    : refund ? /执行时退款金额 25\.00 CNY .*退款金额 24\.98 CNY .*收据详情 .*24\.99 CNY/
    : /执行时读回 release-v2 .*读回状态 release-v3 .*配置状态不同，收据记录相同/);
  assert.ok(fixture.requests.every(request => request.method === "GET"));
  await tab.browser.close();
  await fixture.close();
  const result = run(python, ["-E", "-S", "-B", "-X", "utf8", "-m", module, saved, "--expected-sha256", report.hash,
    "--witness", original, "--witness-sha256", witness.hash, "--summary", "en-US", "--operation", id + "-" + domain]);
  assert.equal(result.exit, 0, result.stderr || result.stdout);
  if (conflict) {
    assert.match(result.stdout, positions);
    assert.doesNotMatch(result.stdout, /PRIVATE/);
    assert.match(result.stdout, /Do not retry/);
  } else if (refund) {
    assert.match(result.stdout, /Refund at execution 25\.00 CNY · Refund on the order 24\.98 CNY · Receipt amounts 24\.99 CNY/);
    for (const text of [section, note, result.stdout]) {
      assert.match(text, /Receipt differs from execution · Order ID \/ Status \/ Committed revision/);
      assert.doesNotMatch(text, /PRIVATE|Order differs from execution/);
    }
    assert.match(localized, /收据与执行时不同 · 订单编号 \/ 状态 \/ 提交修订号/);
    assert.doesNotMatch(localized, /PRIVATE/);
    assert.match(result.stdout, /Readback differences · Business state · Receipt records$/m);
    assert.match(result.stdout, /Pause further writes/);
  } else {
    assert.match(result.stdout, /Execution readback · Configuration version "release-v2" · Revision 1/);
    assert.match(result.stdout, /Saved investigation readback · Configuration version "release-v3" · Revision 2/);
    assert.match(result.stdout, /Readback differences · Business state$/m);
  }
  assert.match(result.stdout, /STATE_RECEIPT_MISMATCH/);
  assert.deepEqual(await readFile(saved), report.bytes);
  assert.deepEqual(await readFile(original), witness.bytes);
}

test("configuration handoff separates a changed version from the retained execution receipt",
  { timeout: 45000 }, t => changedReadback(t, "ops"));
test("refund handoff distinguishes execution, order and receipt amounts after offline verification",
  { timeout: 45000 }, t => changedReadback(t, "order"));
test("refund handoff locates conflicting and missing receipt IDs without retrying",
  { timeout: 45000 }, t => changedReadback(t, "order", true));

test("completed-session handoff pairs the downloaded investigation and original Witness", { timeout: 75000 }, async t => {
  const browserExe = executable("RPF209_BROWSER");
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const { build, scratch, downloads } = await browserScratch("rpf-212");
  const capabilities = prepareEvidence(python, scratch, "completed");
  const [report, witness, refreshed, otherReport, otherWitness] = await Promise.all(
    ["sender-report", "sender-witness", "refreshed-report", "other-report", "other-witness"]
      .map(name => readEvidence(join(scratch, name + ".json"))));
  const id = report.data.session.session_id;
  const otherId = otherReport.data.session.session_id;
  assert.notEqual(id, otherId);
  assert.notEqual(report.hash, refreshed.hash);
  assert.ok(Object.values(capabilities).every(capability => capability.provider_reservations === 0));
  const witnessName = id + "-witness.json";
  const readPath = api + "/investigation/" + id;
  const witnessPath = api + "/witness/" + id;
  const replies = evidenceReplies(capabilities.sender, report, witness);
  const fixtureServer = await serveFixture(t, build, replies);
  const { browser, page, events, evaluate, click, visit, copy, download, hasText } =
    await evidenceBrowser(t, browserExe, scratch, downloads, fixtureServer);
  const summaryTitle = "Completed session handoff";

  function pairedFiles(text, investigation, original) {
    const entries = [...text.matchAll(/^(?:Suggested filename|建议文件名) (\S+)\nSHA-256 ([a-f0-9]{64})$/gm)]
      .map(([, name, hash]) => ({ name, hash }));
    assert.deepEqual(entries, [
      { name: reportFilename(investigation), hash: investigation.hash },
      { name: original.data.session.session_id + "-witness.json", hash: original.hash },
    ]);
    assert.ok(text.includes(investigation.data.session.session_id));
    return entries;
  }

  await visit(fixtureServer.origin + route + "?session=" + id);
  await until("verified completed investigation", () => hasText(report.hash));
  assert.equal(await hasText(summaryTitle), false);
  const savedReport = await download("Download investigation", reportFilename(report), report.bytes);
  const savedWitness = await download("Download Agent Witness", witnessName, witness.bytes, 1);
  await click(evidenceActions + " summary", summaryTitle);
  const copied = await copy("Copy handoff summary");
  assert.match(copied, /Investigation report \(business readback\)/);
  assert.match(copied, /Next Agent observation #10 .*matches the refund feedback/);
  assert.ok(copied.includes("Controller approved #12 · Write intent #13 · Tool returned #14"));
  assert.match(copied, /cannot prove earlier feedback delivery or authorize a retry/);
  assert.match(copied, /Original Agent Witness \(completion recorded during execution\)/);
  assert.match(copied, /Attach both JSON files/);
  const [reportPin, witnessPin] = pairedFiles(copied, report, witness);

  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await evaluate("navigator.clipboard.writeText=async()=>{throw new Error('fixture clipboard denied')};true");
  const fallbackRequests = fixtureServer.requests.length;
  await click(evidenceActions + " button", "Copy handoff summary");
  await until("the manual copy fallback", () => hasText("Clipboard unavailable. Select and copy the summary manually."));
  assert.equal(fixtureServer.requests.length, fallbackRequests);
  assert.equal(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"), true);
  assert.equal(await evaluate("[...document.querySelectorAll(" + JSON.stringify(evidenceActions + " details[open] > pre")
    + ")].some(el=>el.innerText===" + JSON.stringify(copied) + "&&el.scrollWidth<=el.clientWidth)"), true);
  await evaluate("navigator.clipboard.writeText=async text=>handoffCopies.push(text);true");

  const pendingReport = Promise.withResolvers();
  replies.set(readPath, pendingReport.promise);
  await click(".competition-agent button", "Refresh read-only results");
  await until("refresh investigation request", () => fixtureServer.requests.filter(request => request.path === readPath).length === 2);
  await until("loading investigation", () => hasText("Loading investigation evidence."));
  assert.equal(await hasText(summaryTitle), false);
  assert.equal(await hasText(report.hash), false);
  const savedRefreshedWitness = await download("Download Agent Witness", witnessName, witness.bytes, 1, "refreshed-" + witnessName);
  assert.equal(await hasText(summaryTitle), false, "a pending investigation has no paired summary");
  replies.set(readPath, refreshed.bytes);
  pendingReport.resolve(refreshed.bytes);
  await until("the refreshed investigation fingerprint", () => hasText(refreshed.hash));
  const unconfirmedOperation = refreshed.data.summary.domains.find(domain => domain.effect === "UNCONFIRMED").operation;
  assert.equal(await hasText("Send unresolved effects for manual review and pause further writes."), true);
  assert.equal(await evaluate(`Boolean([...document.querySelectorAll('section[aria-labelledby="ca-investigation"] dd code')]
    .find(code => code.textContent === ${JSON.stringify(unconfirmedOperation)}))`), true);
  const savedRefreshed = await download("Download investigation", reportFilename(refreshed), refreshed.bytes);
  await click(evidenceActions + " summary", summaryTitle);
  const copiedRefreshed = await copy("Copy handoff summary");
  const [refreshedPin] = pairedFiles(copiedRefreshed, refreshed, witness);
  assert.ok(!copiedRefreshed.includes(report.hash));

  await page("Network.enable");
  const late = Promise.withResolvers();
  replies.set(witnessPath, late.promise);
  const pendingEvents = events.length;
  await click(evidenceActions + " button", "Download Agent Witness");
  await until("the old session's held Witness request", () => fixtureServer.requests.filter(request => request.path === witnessPath).length === 3);
  for (const [path, body] of evidenceReplies(capabilities.other, otherReport, otherWitness)) replies.set(path, body);
  await evaluate("document.querySelector('#ca-lookup-id').focus();document.querySelector('#ca-lookup-id').select();true");
  await page("Input.insertText", { text: otherId });
  await click(".competition-agent button", "Find session");
  await until("the other session's investigation", () => hasText(otherReport.hash));
  await until("the obsolete Witness request closes", () => fixtureServer.aborted.some(call => call.path === witnessPath), 4000);
  late.resolve(witness.bytes);
  assert.equal(await hasText(summaryTitle), false);
  await click(".locale-switcher button", "中文");
  assert.equal(await hasText("完成会话交接摘要"), false);
  const savedOtherReport = await download("下载调查报告", reportFilename(otherReport), otherReport.bytes);
  const savedOtherWitness = await download("下载 Agent Witness", otherId + "-witness.json", otherWitness.bytes, 1);
  await click(evidenceActions + " summary", "完成会话交接摘要");
  const copiedOther = await copy("复制交接摘要");
  const [otherReportPin, otherWitnessPin] = pairedFiles(copiedOther, otherReport, otherWitness);
  assert.ok(!copiedOther.includes(id) && !copiedOther.includes(witness.hash));
  assert.deepEqual(events.slice(pendingEvents).filter(event => event.method === "Browser.downloadWillBegin")
    .map(event => event.params.suggestedFilename), [reportFilename(otherReport), otherId + "-witness.json"]);

  const copies = [[savedReport, report], [savedWitness, witness], [savedRefreshed, refreshed], [savedRefreshedWitness, witness],
    [savedOtherReport, otherReport], [savedOtherWitness, otherWitness]];
  const savedTimes = () => Promise.all(copies.map(async ([file]) => (await stat(file, { bigint: true })).mtimeNs));
  const times = await savedTimes();
  const handoffRequests = fixtureServer.requests.length;
  assert.equal(handoffRequests, 13);
  assert.ok(fixtureServer.requests.every(request => request.method === "GET" && replies.has(request.path)));
  replies.delete(api + "/capability");
  await visit(fixtureServer.origin + route);
  await click(".locale-switcher button", "中文");
  await click("#ca-saved-evidence summary", "使用已保存的证据");
  await click("#ca-saved-evidence-manual > summary", "手动命令与其他核对");
  await until("the ordinary page's capability request", () => fixtureServer.requests.length === handoffRequests + 1);
  const ordinaryCommand = await copy("复制两份报告的对照命令");
  const pairedWitnessCommand = await copy("复制调查与原凭证核验命令");
  const operationCheckCommand = await copy("复制操作核验命令");
  const receiptCheckCommand = await copy("复制收据核验命令");
  const reportInvestigationCommand = await copy("复制重新只读调查命令");
  const witnessInvestigationCommand = await copy("复制凭证调查命令");
  await click(".locale-switcher button", "EN");
  const englishWitnessInvestigation = await copy("Copy the Witness investigation command");
  const englishOperationCheck = await copy("Copy the operation check command");
  const englishReceiptCheck = await copy("Copy the receipt check command");
  assert.match(operationCheckCommand, /--summary zh-CN @verifyArgs --operation \$operation$/);
  assert.match(englishOperationCheck, /--summary en-US @verifyArgs --operation \$operation$/);
  assert.match(receiptCheckCommand, /--summary zh-CN @verifyArgs --receipt \$receipt$/);
  assert.match(englishReceiptCheck, /--summary en-US @verifyArgs --receipt \$receipt$/);
  assert.ok(reportInvestigationCommand.includes("if ($commit) { $verifyArgs += @('--source-commit', $commit) }"));
  assert.ok(reportInvestigationCommand.includes("'--expected-sha256', $anchor.ToLowerInvariant()"));
  assert.equal(reportInvestigationCommand.split("\n").at(-1),
    "& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_investigate --owner $owner --from-report $file @verifyArgs --output $newReport --summary zh-CN");
  assert.ok(witnessInvestigationCommand.includes("'--expected-sha256', $witnessAnchor.ToLowerInvariant()"));
  assert.ok(witnessInvestigationCommand.includes("if ($commit) { $verifyArgs += @('--source-commit', $commit) }"));
  assert.equal(witnessInvestigationCommand.split("\n").at(-1),
    "& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_investigate --owner $owner --from-witness $witness @verifyArgs --output $newReport --summary zh-CN");
  assert.equal(englishWitnessInvestigation, witnessInvestigationCommand.replace("--summary zh-CN", "--summary en-US"));
  assert.equal(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth"), true);
  assert.equal(await evaluate("location.search"), "");
  assert.equal(await evaluate("document.querySelector('#ca-handoff-verification')"), null);
  assert.deepEqual(fixtureServer.requests.slice(handoffRequests), [{ method: "GET", path: api + "/capability" }]);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  await browser.close();
  await fixtureServer.close();

  const offline = {};
  function verify(key, file, pin, session, expected = 0) {
    const args = ["-E", "-S", "-B", "-m", module, file, "--expected-sha256", pin.hash];
    const result = run(python, args);
    assert.equal(result.exit, expected, result.stderr || result.stdout);
    const verified = JSON.parse(result.stdout);
    if (expected === 0) {
      assert.deepEqual([verified.status, verified.sha256, verified.session_id], ["VERIFIED_ANCHORED", pin.hash, session]);
    } else {
      assert.deepEqual(verified, { status: "REJECTED", reason: "WITNESS_DIGEST" });
    }
    offline[key] = { exe: python, args, ...result };
    return verified;
  }
  verify("investigation", savedReport, reportPin, id);
  verify("witness", savedWitness, witnessPin, id);
  const refreshedResult = verify("refreshed", savedRefreshed, refreshedPin, id);
  assert.deepEqual(refreshedResult.assessment.domains.map(domain => domain.effect), ["COMMITTED", "UNCONFIRMED"]);
  verify("refreshedWitness", savedRefreshedWitness, witnessPin, id);
  verify("otherInvestigation", savedOtherReport, otherReportPin, otherId);
  verify("otherWitness", savedOtherWitness, otherWitnessPin, otherId);
  verify("witnessAsReport", savedWitness, reportPin, id, 3);
  verify("reportAsWitness", savedReport, witnessPin, id, 3);
  verify("oldInvestigation", savedReport, refreshedPin, id, 3);

  assert.equal(ordinaryCommand, "& $py -B -m " + module + " $firstFile --compare $secondFile --summary zh-CN");
  const compare = (secondFile, firstFile = savedReport) =>
    verifyCopiedCommand(pwsh, python, { firstFile, secondFile }, ordinaryCommand);
  const ordinary = compare(savedRefreshed);
  const expected = [
    "报告 A · SHA-256 " + report.hash + " · 文件内容通过核验 [CONTENT_CHECKED_LOCAL]",
    "报告 B · SHA-256 " + refreshed.hash + " · 文件内容通过核验 [CONTENT_CHECKED_LOCAL]",
  ];
  assert.equal(ordinary.exit, 0, ordinary.stderr || ordinary.stdout);
  assert.deepEqual(ordinary.stdout.split(/\r?\n/).filter(line => /^报告 [AB] · SHA-256/.test(line)), expected);
  assert.match(ordinary.stdout, /读回缺失，无法比较/);
  const nonmatching = compare(savedOtherReport);
  assert.equal(nonmatching.exit, 3, nonmatching.stderr || nonmatching.stdout);
  assert.deepEqual(JSON.parse(nonmatching.stdout), { status: "REJECTED", reason: "REPORT_PAIR_MISMATCH" });
  const firstClue = `报告 A SHA-256 ${report.hash} · 会话编号 ${id}`;
  const otherClue = `报告 B SHA-256 ${otherReport.hash} · 会话编号 ${otherId}`;
  assert.ok(nonmatching.stderr.includes(firstClue) && nonmatching.stderr.includes(otherClue));
  assert.match(nonmatching.stderr, /属于不同会话.+可信交接记录/);
  assert.doesNotMatch(nonmatching.stderr, /业务读回|收据编号/);
  const missingFile = join(scratch, "not received report.json");
  const missingSecondReport = compare(missingFile);
  assert.equal(missingSecondReport.exit, 3, missingSecondReport.stderr);
  assert.deepEqual(JSON.parse(missingSecondReport.stdout),
    { status: "INVALID_INPUT", reason: "ARTIFACT_UNREADABLE", report: "second" });
  assert.ok(missingSecondReport.stderr.includes(firstClue));
  assert.match(missingSecondReport.stderr, /报告 B · 本机此路径未找到文件/);
  assert.doesNotMatch(missingSecondReport.stderr, /报告 B SHA-256/);
  const missingFirstReport = compare(savedOtherReport, missingFile);
  assert.equal(missingFirstReport.exit, 3, missingFirstReport.stderr);
  assert.deepEqual(JSON.parse(missingFirstReport.stdout),
    { status: "INVALID_INPUT", reason: "ARTIFACT_UNREADABLE", report: "first" });
  assert.match(missingFirstReport.stderr, /报告 B · 本次尚未核验/);
  assert.doesNotMatch(missingFirstReport.stderr, /SHA-256|会话编号/);
  const correctedPair = compare(savedRefreshed);
  assert.deepEqual([correctedPair.exit, correctedPair.stdout, correctedPair.stderr], [0, ordinary.stdout, ""]);
  const witnessInSecond = compare(savedWitness);
  assert.equal(witnessInSecond.exit, 3, witnessInSecond.stderr || witnessInSecond.stdout);
  assert.deepEqual(JSON.parse(witnessInSecond.stdout), { status: "REJECTED", reason: "INVESTIGATION_REQUIRED", report: "second" });
  assert.match(witnessInSecond.stderr, /报告 B.+保存的 v2 调查报告/);
  assert.ok(witnessInSecond.stderr.includes(firstClue) && !witnessInSecond.stderr.includes(witness.hash));
  function checkHandoff(overrides = {}) {
    return verifyCopiedCommand(pwsh, python, { file: savedRefreshed, witness: savedWitness, anchor: refreshed.hash,
      witnessAnchor: witness.hash, commit: null, ...overrides }, pairedWitnessCommand);
  }
  const paired = checkHandoff();
  assert.equal(paired.exit, 0, paired.stderr || paired.stdout);
  assert.match(paired.stdout, /已核验本会话的原执行凭证 \[WITNESS_MATCHED\]/);
  assert.match(paired.stdout, /效果暂无法确认 \[UNCONFIRMED\]/);
  assert.match(paired.stdout, new RegExp("原 Agent Witness SHA-256 " + witness.hash));
  assert.ok(paired.stdout.indexOf("调查报告 SHA-256 " + refreshed.hash) >= 0);
  assert.ok(paired.stdout.indexOf("原 Agent Witness SHA-256 " + witness.hash) < paired.stdout.indexOf("已保存调查中的业务读回"));
  const reportOnly = checkHandoff({ witness: null, witnessAnchor: "0".repeat(64) });
  assert.deepEqual([reportOnly.exit, reportOnly.stderr], [0, ""]);
  assert.ok(reportOnly.stdout.startsWith("调查报告 · "));
  assert.match(reportOnly.stdout, /\[REQUIRES_SUCCESS_WITNESS\]/);
  assert.ok(reportOnly.stdout.includes(refreshed.hash) && !reportOnly.stdout.includes(witness.hash));
  const witnessOnly = checkHandoff({ file: null, anchor: "0".repeat(64) });
  assert.deepEqual([witnessOnly.exit, witnessOnly.stderr], [0, ""]);
  assert.ok(witnessOnly.stdout.startsWith("原 Agent Witness · "));
  assert.match(witnessOnly.stdout, /请向交接人索取对应调查报告/);
  assert.ok(witnessOnly.stdout.includes(witness.hash) && !witnessOnly.stdout.includes(refreshed.hash));
  function checkFocus(command, overrides) {
    return verifyCopiedCommand(pwsh, python, { file: savedRefreshed, witness: savedWitness, anchor: refreshed.hash,
      witnessAnchor: witness.hash, commit: null, ...overrides }, command);
  }
  const [refundOperation, configOperation] = report.data.summary.domains.map(domain => domain.operation);
  const [refundReceipt, configReceipt] = report.data.readings.map(reading => reading.snapshot.receipts[0].receipt_id);
  assert.match(witnessOnly.stdout, /执行时的记录，未查询当前业务状态/);
  assert.doesNotMatch(witnessOnly.stdout, /COMMITTED|调查报告读回/);
  assert.ok(!witnessOnly.stdout.includes(refundReceipt) && !witnessOnly.stdout.includes(configReceipt));
  const discovered = [...witnessOnly.stdout.matchAll(/操作编号 (\S+)\r?\n  执行时读回 · .*收据数 1/g)]
    .map(([, operation]) => operation);
  assert.deepEqual(discovered, [refundOperation, configOperation]);
  const focusedRefund = checkFocus(operationCheckCommand, { operation: refundOperation });
  assert.deepEqual([focusedRefund.exit, focusedRefund.stderr], [0, ""]);
  assert.match(focusedRefund.stdout, /\[WITNESS_MATCHED\]/);
  assert.ok(focusedRefund.stdout.includes(refundOperation) && focusedRefund.stdout.includes(refundReceipt));
  assert.ok(!focusedRefund.stdout.includes(configOperation) && focusedRefund.stdout.includes("查清前暂停再次写入"));
  const focusedConfig = checkFocus(englishOperationCheck, { operation: configOperation, witness: null });
  assert.deepEqual([focusedConfig.exit, focusedConfig.stderr], [0, ""]);
  assert.ok(focusedConfig.stdout.includes(configOperation) && focusedConfig.stdout.includes(configReceipt));
  assert.match(focusedConfig.stdout, /Saved investigation readback · Readback unavailable/);
  assert.ok(!focusedConfig.stdout.includes(refundReceipt) && !focusedConfig.stdout.includes(refundOperation));
  const focusedWitness = checkFocus(englishOperationCheck, { operation: discovered[1], file: null });
  assert.deepEqual([focusedWitness.exit, focusedWitness.stderr], [0, ""]);
  assert.match(focusedWitness.stdout, /Write intent #\d+/);
  assert.ok(focusedWitness.stdout.includes(configReceipt));
  assert.doesNotMatch(focusedWitness.stdout, /Saved investigation readback/);
  const wrongOperation = checkFocus(operationCheckCommand, { operation: otherId + "-ops" });
  assert.equal(wrongOperation.exit, 3);
  assert.deepEqual(JSON.parse(wrongOperation.stdout), { status: "REJECTED", reason: "OPERATION_NOT_FOUND" });
  assert.match(wrongOperation.stderr, /完整编号/);
  const refundFromReceipt = checkFocus(receiptCheckCommand, { receipt: refundReceipt });
  assert.deepEqual([refundFromReceipt.exit, refundFromReceipt.stderr], [0, ""]);
  assert.ok(refundFromReceipt.stdout.includes(`找到收据编号 "${refundReceipt}" · 执行时读回 · 调查报告读回`));
  assert.ok(refundFromReceipt.stdout.includes(refundOperation) && refundFromReceipt.stdout.includes("查清前暂停再次写入"));
  assert.ok(!refundFromReceipt.stdout.includes(configOperation));
  const configFromReceipt = checkFocus(englishReceiptCheck, { receipt: configReceipt, witness: null });
  assert.deepEqual([configFromReceipt.exit, configFromReceipt.stderr], [0, ""]);
  assert.ok(configFromReceipt.stdout.split(/\r?\n/).includes(`Matching receipt "${configReceipt}" · Execution readback`));
  assert.match(configFromReceipt.stdout, /Saved investigation readback · Readback unavailable/);
  assert.ok(configFromReceipt.stdout.includes(configOperation) && !configFromReceipt.stdout.includes(refundOperation));
  const discoveredReceipt = JSON.parse(focusedWitness.stdout.match(/Receipt IDs ("[^"]+")/)[1]);
  assert.equal(discoveredReceipt, configReceipt);
  const witnessFromReceipt = checkFocus(englishReceiptCheck, { receipt: discoveredReceipt, file: null });
  assert.deepEqual([witnessFromReceipt.exit, witnessFromReceipt.stderr], [0, ""]);
  assert.ok(witnessFromReceipt.stdout.split(/\r?\n/).includes(`Matching receipt "${configReceipt}" · Execution readback`));
  assert.doesNotMatch(witnessFromReceipt.stdout, /Saved investigation readback/);
  assert.ok(witnessFromReceipt.stdout.includes(discovered[1]));
  t.diagnostic("RPF-579 found both operations and traced the configuration receipt offline from the Witness alone");
  const wrongReceipt = checkFocus(receiptCheckCommand, { receipt: otherReport.data.readings[1].snapshot.receipts[0].receipt_id });
  assert.equal(wrongReceipt.exit, 3);
  assert.deepEqual(JSON.parse(wrongReceipt.stdout), { status: "REJECTED", reason: "RECEIPT_NOT_FOUND" });
  assert.match(wrongReceipt.stderr, /核对完整编号/);
  const missingWitness = checkHandoff({ witness: join(scratch, "not received.json") });
  assert.equal(missingWitness.exit, 3);
  assert.deepEqual(JSON.parse(missingWitness.stdout),
    { status: "INVALID_INPUT", reason: "ARTIFACT_UNREADABLE", report: "original_witness" });
  assert.match(missingWitness.stderr, /本机此路径未找到文件/);
  assert.ok(missingWitness.stderr.includes(refreshed.hash) && !missingWitness.stderr.includes(witness.hash));
  const wrongWitnessDigest = checkHandoff({ witness: savedOtherWitness });
  assert.equal(wrongWitnessDigest.exit, 3);
  assert.deepEqual(JSON.parse(wrongWitnessDigest.stdout),
    { status: "REJECTED", reason: "WITNESS_DIGEST", report: "original_witness" });
  assert.ok(wrongWitnessDigest.stderr.includes(refreshed.hash) && !wrongWitnessDigest.stderr.includes(otherWitness.hash));
  const conflictingWitness = checkHandoff({ witness: savedOtherWitness, witnessAnchor: otherWitness.hash });
  assert.equal(conflictingWitness.exit, 3, conflictingWitness.stderr || conflictingWitness.stdout);
  assert.deepEqual(JSON.parse(conflictingWitness.stdout), { status: "REJECTED", reason: "WITNESS_PAIR_MISMATCH" });
  assert.ok(conflictingWitness.stderr.includes("会话编号 " + id) && conflictingWitness.stderr.includes("会话编号 " + otherId));
  assert.ok(conflictingWitness.stderr.includes(refreshed.hash) && conflictingWitness.stderr.includes(otherWitness.hash));
  assert.doesNotMatch(conflictingWitness.stderr, /\[WITNESS_MATCHED\]/);
  const preparationParent = join(root, ".local", "rpf-265", "jiuwenswarm");
  function prepareSavedRequest(file, anchor, originalFile, originalAnchor) {
    return run(python, ["-E", "-S", "-B", "-m", "integrations.jiuwenswarm.prepare_saved_request", file,
      "--investigation-sha256", anchor, "--witness", originalFile, "--witness-sha256", originalAnchor, "--scope", "rpf-265"]);
  }
  const registrations = [];
  for (const [saved, investigation, pin, originalFile, original, originalPin] of [
    [savedReport, report, reportPin, savedWitness, witness, witnessPin],
    [savedOtherReport, otherReport, otherReportPin, savedOtherWitness, otherWitness, otherWitnessPin],
  ]) {
    const prepared = prepareSavedRequest(saved, pin.hash, originalFile, originalPin.hash);
    assert.equal(prepared.exit, 0, prepared.stderr);
    const entry = JSON.parse(prepared.stdout);
    assert.match(relative(preparationParent, entry.cwd), /^[a-f0-9]{32}$/);
    assert.ok(entry.args.includes("--request-id=" + investigation.data.session.request_id));
    assert.deepEqual(await readFile(join(entry.cwd, "investigation.json")), investigation.bytes);
    assert.deepEqual(await readFile(join(entry.cwd, "witness.json")), original.bytes);
    registrations.push(entry.cwd);
  }
  assert.notEqual(registrations[0], registrations[1]);
  const beforeRejection = (await readdir(preparationParent)).sort();
  const mixedRegistration = prepareSavedRequest(savedReport, reportPin.hash, savedOtherWitness, otherWitnessPin.hash);
  assert.deepEqual([mixedRegistration.exit, mixedRegistration.stdout, JSON.parse(mixedRegistration.stderr)],
    [3, "", { status: "REJECTED", reason: "WITNESS_PAIR_MISMATCH" }]);
  assert.deepEqual((await readdir(preparationParent)).sort(), beforeRejection);
  assert.deepEqual(await readFile(join(registrations[0], "investigation.json")), report.bytes);
  const preparation = { prepared: 2, downloadedBytes: true, rejectedMixed: true, provider: 0 };
  t.diagnostic("RPF-265 " + JSON.stringify(preparation));

  const saveConflict = verifyCopiedCommand(pwsh, python,
    { file: savedReport, owner: join(scratch, "sender"), anchor: report.hash, commit: "", newReport: savedWitness },
    reportInvestigationCommand);
  function guidedFailure(result, status, reason, expected) {
    assert.deepEqual([result.exit, result.stdout], [3, ""]);
    const lines = result.stderr.split(/\r?\n/);
    assert.equal(lines.length, 2);
    assert.deepEqual(JSON.parse(lines[0]), { status, reason });
    assert.match(lines[1], expected);
  }
  guidedFailure(saveConflict, "EVIDENCE_SAVE_UNAVAILABLE", "OUTPUT_EXISTS", /选一个新文件名/);
  const missingDirectoryArgs = { owner: join(root, ".local", "rpf-100-product", "missing-" + id),
    witness: savedWitness, witnessAnchor: witness.hash, commit: null, newReport: join(scratch, "unavailable readback.json") };
  const witnessMissingOwner = verifyCopiedCommand(pwsh, python, missingDirectoryArgs, witnessInvestigationCommand);
  guidedFailure(witnessMissingOwner, "INVESTIGATION_UNAVAILABLE", "LEDGER_UNREADABLE", /ledger\.sqlite 和 owner\.json/);
  const reportInsteadOfWitness = verifyCopiedCommand(pwsh, python,
    { ...missingDirectoryArgs, witness: savedReport, witnessAnchor: report.hash }, witnessInvestigationCommand);
  guidedFailure(reportInsteadOfWitness, "INVESTIGATION_UNAVAILABLE", "WITNESS_REQUIRED", /--from-report/);
  const wrongVersion = verifyCopiedCommand(pwsh, python,
    { ...missingDirectoryArgs, commit: "8065f220aa1505465dfbff477e070a99867e1acd" }, englishWitnessInvestigation);
  guidedFailure(wrongVersion, "INVESTIGATION_UNAVAILABLE", "SOURCE_COMMIT_MISMATCH", /competition_agent_source_match.*--source-commit/);
  await assert.rejects(stat(missingDirectoryArgs.newReport), { code: "ENOENT" });
  assert.equal(fixtureServer.requests.length, handoffRequests + 1);
  Object.assign(offline, { ordinary, nonmatching, missingFirstReport, missingSecondReport, correctedPair,
    witnessInSecond, paired, reportOnly, witnessOnly,
    missingWitness, wrongWitnessDigest, conflictingWitness, saveConflict, witnessMissingOwner, reportInsteadOfWitness, wrongVersion,
    focusedRefund, focusedConfig, focusedWitness, wrongOperation, refundFromReceipt, configFromReceipt,
    witnessFromReceipt, wrongReceipt });
  for (const [saved, evidence] of copies) {
    assert.deepEqual(await readFile(saved), evidence.bytes);
    assert.deepEqual(await readFile(evidence.file), evidence.bytes);
    assert.equal((await stat(evidence.file, { bigint: true })).mtimeNs, evidence.mtime);
  }
  assert.deepEqual(await savedTimes(), times);
  const receipt = { browser: browser.product, session: id, otherSession: otherId,
    report: reportPin, witness: witnessPin, refreshed: refreshedPin, otherReport: otherReportPin, otherWitness: otherWitnessPin,
    accepted: 6, refused: 3, getRequests: handoffRequests, offlineRequests: 0, providerReservations: 0,
    lateWitnessIgnored: true, clipboardFallback: true, viewports: [1280, 390],
    preparation,
    ordinaryComparison: {
      capabilityRequests: fixtureServer.requests.length - handoffRequests, exit: ordinary.exit,
      first: report.hash, second: refreshed.hash, status: "CONTENT_CHECKED_LOCAL", summary: "zh-CN",
      otherSession: { exit: nonmatching.exit, ...JSON.parse(nonmatching.stdout) },
      witness: { exit: witnessInSecond.exit, ...JSON.parse(witnessInSecond.stdout) },
    } };
  await writeFile(join(scratch, "result.json"),
    JSON.stringify({ ...receipt, copies: [copied, copiedRefreshed, copiedOther], reportInvestigationCommand,
      pairedWitnessCommand, operationCheckCommand, englishOperationCheck, receiptCheckCommand, englishReceiptCheck, witnessInvestigationCommand,
      englishWitnessInvestigation, offline }, null, 2));
  t.diagnostic("RPF-212 " + JSON.stringify(receipt));
  t.diagnostic("RPF-237 " + JSON.stringify({ browser: browser.product, provider: 0,
    copiedWitnessPair: true, retainedUnconfirmedReadback: true, pairExit: paired.exit,
    conflictingWitnessExit: conflictingWitness.exit, report: refreshed.hash, witness: witness.hash }));
  t.diagnostic("RPF-238 " + JSON.stringify({ browser: browser.product, provider: 0,
    copiedReportInvestigation: true, originalReportInput: true, separateOutput: true, offlineRequests: 0 }));
  t.diagnostic("RPF-239 " + JSON.stringify({ browser: browser.product, provider: 0,
    copiedSave: true, existingOutputExit: saveConflict.exit, reason: "OUTPUT_EXISTS",
    witnessBytesPreserved: true, offlineRequests: 0 }));
  t.diagnostic("RPF-240 " + JSON.stringify({ browser: browser.product, provider: 0,
    pairExit: paired.exit, reportOnlyExit: reportOnly.exit, witnessOnlyExit: witnessOnly.exit,
    missingWitnessExit: missingWitness.exit, wrongDigestExit: wrongWitnessDigest.exit,
    conflictingWitnessExit: conflictingWitness.exit, retainedVerifiedReport: true, sessionBindingExplained: true,
    offlineRequests: 0 }));
  t.diagnostic("RPF-241 " + JSON.stringify({ browser: browser.product, provider: 0, copiedWitnessInvestigation: true,
    missingOwnerExit: witnessMissingOwner.exit, wrongTypeExit: reportInsteadOfWitness.exit,
    originalWitnessStillVerified: true, noNewReport: true, offlineRequests: 0 }));
  t.diagnostic("RPF-242 " + JSON.stringify({ browser: browser.product, provider: 0, guideLocales: ["zh-CN", "en-US"],
    missingOwnerExit: witnessMissingOwner.exit, wrongVersionExit: wrongVersion.exit, unconfirmedOperation,
    noNewReport: true, offlineRequests: 0 }));
  t.diagnostic("RPF-244 " + JSON.stringify({ browser: browser.product, provider: 0, operations: [refundOperation, configOperation],
    receiptIds: [refundReceipt, configReceipt], exits: [focusedRefund.exit, focusedConfig.exit, focusedWitness.exit],
    rejectedOperation: wrongOperation.exit, savedReadbackUnavailable: true, wholeReportPause: true, offlineRequests: 0 }));
  t.diagnostic("RPF-245 " + JSON.stringify({ browser: browser.product, provider: 0, operations: [refundOperation, configOperation],
    receiptIds: [refundReceipt, configReceipt], exits: [refundFromReceipt.exit, configFromReceipt.exit, witnessFromReceipt.exit],
    wrongReceiptExit: wrongReceipt.exit, receiptLocations: true, savedReadbackUnavailable: true, wholeReportPause: true,
    offlineRequests: 0 }));
  t.diagnostic("RPF-246 " + JSON.stringify({ browser: browser.product, provider: 0,
    verifiedSessions: [id, otherId], reportDigests: [report.hash, otherReport.hash],
    wrongPairExit: nonmatching.exit, missingFirstExit: missingFirstReport.exit, missingSecondExit: missingSecondReport.exit,
    correctedPairExit: correctedPair.exit, uncheckedSecondIdentified: true, offlineRequests: 0 }));
});

test("ordinary evidence command prepares the received files without editing terminal arguments", { timeout: 75000 }, async t => {
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const { build, scratch, downloads } = await browserScratch("rpf-212");
  const capabilities = prepareEvidence(python, scratch, "completed");
  assert.ok(Object.values(capabilities).every(capability => capability.provider_reservations === 0));
  const [report, witness, refreshed, other] = await Promise.all(
    ["sender-report", "sender-witness", "refreshed-report", "other-report"]
      .map(name => readEvidence(join(scratch, name + ".json"))));
  const id = report.data.session.session_id;
  const readPath = api + "/investigation/" + id;
  const replies = evidenceReplies(capabilities.sender, report, witness);
  const fixture = await serveFixture(t, build, replies);
  const { browser, page, events, evaluate, visit, click, copy, download, hasText } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  await visit(fixture.origin + route + "?session=" + id);
  await until("the initial investigation", () => hasText(report.hash));
  const first = await download("Download investigation", reportFilename(report), report.bytes, 0, "team’s original 'report A'.json");
  const original = await download("Download Agent Witness", id + "-witness.json", witness.bytes, 1);
  replies.set(readPath, refreshed.bytes);
  await click(".competition-agent button", "Refresh read-only results");
  await until("the new investigation", () => hasText(refreshed.hash));
  const second = await download("Download investigation", reportFilename(refreshed), refreshed.bytes, 0, "team’s later report B.json");
  const received = [[first, report], [second, refreshed], [original, witness], [other.file, other]];
  const facts = () => Promise.all(received.map(async ([path]) => ({
    hash: digest(await readFile(path)), time: (await stat(path, { bigint: true })).mtimeNs.toString(),
  })));
  const before = await facts();
  assert.deepEqual(before.map(item => item.hash), received.map(([, file]) => file.hash));

  const { location: offlineRuntime, ownerRoot, owner } = await stoppedEvidenceRuntime(python, scratch);
  const otherOwner = join(ownerRoot, "other");
  const unreadableOwner = join(ownerRoot, "copy with unreadable configuration", "sender");
  await cp(join(scratch, "other"), otherOwner, { recursive: true });
  await cp(owner, unreadableOwner, { recursive: true });
  await writeFile(join(unreadableOwner, id, "ops.sqlite"), "synthetic unreadable configuration");
  const occupied = join(downloads, "already saved report.json");
  await writeFile(occupied, refreshed.bytes, { flag: "wx" });
  const ownerFacts = async () => {
    const entries = await readdir(ownerRoot, { recursive: true, withFileTypes: true });
    const files = entries.filter(item => item.isFile()).map(item => join(item.parentPath, item.name)).sort();
    return Promise.all([occupied, ...files].map(async file => [file, digest(await readFile(file)),
      (await stat(file, { bigint: true })).mtimeNs.toString()]));
  };
  const stoppedBefore = await ownerFacts();

  const sessionRequests = fixture.requests.length;
  replies.delete(api + "/capability");
  await visit(fixture.origin + route);
  await until("the ordinary capability request", () => fixture.requests.length === sessionRequests + 1);
  await click(".locale-switcher button", "中文");
  await click("#ca-saved-evidence > summary", "使用已保存的证据");
  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  assert.equal(await evaluate("location.search"), "");
  assert.equal(await evaluate("document.querySelector('#ca-saved-evidence-manual').open"), false);

  const preparedButton = ".ca-prepared-evidence button";
  const fieldValue = name => evaluate("document.getElementById(" + JSON.stringify("ca-prepared-" + name) + ")?.value");
  const fill = (name, value) => fillPreparedField(page, evaluate, name, value);
  async function nextMaterial(expected) {
    await evaluate("document.getElementById('ca-prepared-mode').focus(); true");
    for (const type of ["keyDown", "keyUp"]) {
      await page("Input.dispatchKeyEvent", { type, key: "ArrowDown", code: "ArrowDown", windowsVirtualKeyCode: 40 });
    }
    await until("the next material selected by keyboard", async () => (await fieldValue("mode")) === expected);
    assert.equal(await evaluate("document.activeElement.id"), "ca-prepared-mode");
    assert.deepEqual(await Promise.all(["firstPath", "firstDigest", "secondPath", "secondDigest", "ownerPath",
      "outputPath", "sourceCommit", "pythonPath"].map(async name => await fieldValue(name) ?? "")),
    ["", "", "", "", "", "", "", '"' + python + '"']);
    assert.equal(await evaluate("document.querySelector(" + JSON.stringify(preparedButton) + ")"), null);
  }
  async function layout(width) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: false });
    const layout = await evaluate("(() => { const panel=document.querySelector('#ca-saved-evidence');"
      + "const buttons=[...panel.querySelectorAll('button')].filter(b=>b.getClientRects().length&&b.innerText.trim());"
      + "return {buttons: buttons.length, height: Math.round(panel.getBoundingClientRect().height),"
      + "copyAbovePreview:buttons[0].getBoundingClientRect().bottom<=panel.querySelector('.ca-prepared-evidence pre').getBoundingClientRect().top,"
      + "fits:document.documentElement.scrollWidth<=document.documentElement.clientWidth}; })()");
    assert.deepEqual([layout.buttons, layout.fits, layout.copyAbovePreview], [1, true, true]);
    return layout;
  }

  assert.equal(await evaluate("document.querySelector(" + JSON.stringify(preparedButton) + ")"), null);
  await fill("pythonPath", '"' + python + '"');
  await fill("firstPath", '"' + first + '"');
  await fill("firstDigest", "123");
  assert.equal(await evaluate("document.querySelector(" + JSON.stringify(preparedButton) + ")"), null);
  assert.equal(await evaluate("document.getElementById('ca-prepared-firstDigest').getAttribute('aria-invalid')"), "true");
  await fill("firstDigest", report.hash.toUpperCase());
  const commands = { report: await copy("复制准备好的命令", preparedButton) };
  const layouts = { 390: await layout(390), 1280: await layout(1280) };
  await layout(390);
  await evaluate("navigator.clipboard.writeText=async()=>{throw new Error('fixture clipboard denied')};true");
  await click(preparedButton, "复制准备好的命令");
  await until("prepared command clipboard fallback", () => hasText("剪贴板不可用。请选中命令手动复制。"));
  assert.equal(await evaluate("document.querySelector('.ca-prepared-evidence pre').textContent"), commands.report);
  await evaluate("navigator.clipboard.writeText=async text=>handoffCopies.push(text);true");

  await fill("firstPath", original);
  await fill("firstDigest", "");
  await click(".locale-switcher button", "EN");
  commands.witness = await copy("Copy the prepared command", preparedButton);
  await nextMaterial("compare");
  await fill("firstPath", first);
  await fill("secondPath", second);
  commands.unanchored = await copy("Copy the prepared command", preparedButton);
  await fill("secondDigest", refreshed.hash);
  commands.onlyB = await copy("Copy the prepared command", preparedButton);
  await fill("firstDigest", report.hash);
  commands.both = await copy("Copy the prepared command", preparedButton);
  await fill("secondDigest", report.hash);
  commands.wrongB = await copy("Copy the prepared command", preparedButton);
  await fill("secondDigest", refreshed.hash);
  commands.corrected = await copy("Copy the prepared command", preparedButton);
  await fill("secondPath", other.file);
  await fill("secondDigest", other.hash);
  commands.unrelated = await copy("Copy the prepared command", preparedButton);
  await fill("secondPath", original);
  await fill("secondDigest", witness.hash);
  commands.wrongType = await copy("Copy the prepared command", preparedButton);

  await nextMaterial("witness");
  await fill("firstPath", first);
  await fill("firstDigest", report.hash);
  await fill("secondPath", original);
  await fill("secondDigest", witness.hash);
  commands.pair = await copy("Copy the prepared command", preparedButton);
  await click(".ca-prepared-evidence summary", "Use a matching older version");
  await fill("sourceCommit", "0000");
  assert.equal(await evaluate("document.querySelector(" + JSON.stringify(preparedButton) + ")"), null);
  const knownSource = "24fdeb2b5fdeaf08e0a98ba05b6d774b65138301";
  await fill("sourceCommit", knownSource);
  commands.matchedSource = await copy("Copy the prepared command", preparedButton);
  assert.match(commands.matchedSource, new RegExp("--source-commit " + knownSource));

  const reportOutput = join(downloads, "team’s new 'report'.json");
  const witnessOutput = join(downloads, "new report from Witness.json");
  const missingOutput = join(downloads, "failed readback.json");
  const partialOutput = join(downloads, "readback with a gap.json");
  const recheckCommands = {};
  await nextMaterial("from-report");
  assert.equal(await evaluate("document.querySelector('#ca-prepared-mode option:checked').textContent"),
    "Investigate again from a saved report");
  await fill("firstPath", first);
  await fill("firstDigest", report.hash);
  await fill("ownerPath", '"' + owner + '"');
  assert.equal(await evaluate("document.querySelector(" + JSON.stringify(preparedButton) + ")"), null);
  await fill("outputPath", occupied);
  recheckCommands.occupied = await copy("Copy the prepared command", preparedButton);
  await fill("outputPath", '"' + reportOutput + '"');
  recheckCommands.report = await copy("Copy the prepared command", preparedButton);
  const recheckLayouts = { 390: await layout(390), 1280: await layout(1280) };
  await nextMaterial("from-witness");
  assert.equal(await evaluate("document.querySelector('#ca-prepared-mode option:checked').textContent"),
    "Investigate again from the original Witness");
  await fill("firstPath", original);
  await fill("firstDigest", witness.hash);
  await fill("ownerPath", otherOwner);
  await fill("outputPath", missingOutput);
  recheckCommands.wrongOwner = await copy("Copy the prepared command", preparedButton);
  await fill("ownerPath", owner);
  await fill("firstDigest", report.hash);
  recheckCommands.wrongDigest = await copy("Copy the prepared command", preparedButton);
  await fill("firstDigest", witness.hash);
  await fill("outputPath", witnessOutput);
  if (!await evaluate("document.querySelector('.ca-prepared-evidence details').open")) {
    await click(".ca-prepared-evidence summary", "Use a matching older version");
  }
  await fill("sourceCommit", "8065f220aa1505465dfbff477e070a99867e1acd");
  recheckCommands.wrongSource = await copy("Copy the prepared command", preparedButton);
  await fill("sourceCommit", knownSource);
  recheckCommands.witness = await copy("Copy the prepared command", preparedButton);
  await fill("sourceCommit", "");
  await fill("ownerPath", unreadableOwner);
  await fill("outputPath", partialOutput);
  await click(".locale-switcher button", "中文");
  assert.equal(await evaluate("document.querySelector('#ca-prepared-mode option:checked').textContent"), "凭原凭证重新只读调查");
  recheckCommands.partial = await copy("复制准备好的命令", preparedButton);
  assert.deepEqual(fixture.requests.slice(sessionRequests), [{ method: "GET", path: api + "/capability" }]);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  await browser.close();
  await fixture.close();

  const offline = Object.fromEntries(Object.entries(commands).map(([name, command]) => [name, runPowerShell(pwsh, command)]));
  for (const name of ["report", "witness", "unanchored", "onlyB", "both", "corrected", "pair", "matchedSource"]) {
    assert.deepEqual([offline[name].exit, offline[name].stderr], [0, ""], name + ": " + offline[name].stderr);
  }
  assert.match(offline.report.stdout, /调查报告.+VERIFIED_ANCHORED/);
  assert.match(offline.witness.stdout, /Original Agent Witness.+CONTENT_CHECKED_LOCAL/);
  assert.match(offline.unanchored.stdout, /Report B.+CONTENT_CHECKED_LOCAL/);
  assert.match(offline.onlyB.stdout, /Report A.+CONTENT_CHECKED_LOCAL/);
  assert.match(offline.onlyB.stdout, /Report B.+VERIFIED_ANCHORED/);
  for (const where of ["A", "B"]) assert.match(offline.both.stdout, new RegExp("Report " + where + ".+VERIFIED_ANCHORED"));
  assert.equal(offline.corrected.stdout, offline.both.stdout);
  assert.match(offline.pair.stdout, /\[WITNESS_MATCHED\]/);
  assert.match(offline.matchedSource.stdout, /\[WITNESS_MATCHED\]/);
  for (const [name, reason, reportRole] of [
    ["wrongB", "WITNESS_DIGEST", "second"], ["wrongType", "INVESTIGATION_REQUIRED", "second"],
    ["unrelated", "REPORT_PAIR_MISMATCH", undefined],
  ]) {
    assert.equal(offline[name].exit, 3, offline[name].stderr);
    assert.deepEqual(JSON.parse(offline[name].stdout),
      { status: "REJECTED", reason, ...(reportRole ? { report: reportRole } : {}) });
  }
  assert.deepEqual(await facts(), before);
  const recheck = {};
  for (const [name, reason, absent] of [
    ["occupied", "OUTPUT_EXISTS"], ["wrongOwner", "WITNESS_OWNER_MISMATCH", missingOutput],
    ["wrongDigest", "WITNESS_DIGEST", missingOutput], ["wrongSource", "SOURCE_COMMIT_MISMATCH", witnessOutput],
  ]) {
    const result = recheck[name] = runPowerShell(pwsh, recheckCommands[name], offlineRuntime);
    assert.deepEqual([result.exit, result.stdout], [3, ""], name + ": " + result.stderr);
    assert.equal(JSON.parse(result.stderr.split(/\r?\n/, 1)[0]).reason, reason);
    if (absent) await assert.rejects(stat(absent), { code: "ENOENT" });
  }
  for (const name of ["report", "witness", "partial"]) {
    const result = recheck[name] = runPowerShell(pwsh, recheckCommands[name], offlineRuntime);
    assert.equal(result.exit, 0, result.stderr || result.stdout);
  }
  assert.match(recheck.report.stdout, /Report A.+VERIFIED_ANCHORED/);
  assert.match(recheck.report.stdout, /Report B.+CONTENT_CHECKED_LOCAL/);
  assert.match(recheck.witness.stdout, /\[WITNESS_MATCHED\]/);
  assert.match(recheck.witness.stdout, /Original Agent Witness.+VERIFIED_ANCHORED/);
  assert.match(recheck.partial.stdout, /\[WITNESS_MATCHED\]/);
  assert.match(recheck.partial.stderr, /UNCONFIRMED/);
  assert.deepEqual(await readFile(reportOutput), report.bytes);
  assert.deepEqual(await readFile(witnessOutput), report.bytes);
  assert.deepEqual(await readFile(partialOutput), refreshed.bytes);
  assert.deepEqual(await ownerFacts(), stoppedBefore);
  assert.deepEqual(await facts(), before);
  const recheckReceipt = { browser: browser.product, provider: 0, layouts: recheckLayouts, offlineRequests: 0,
    exits: Object.fromEntries(Object.entries(recheck).map(([name, result]) => [name, result.exit])),
    occupiedPreserved: true, ownersPreserved: true, originalsPreserved: true,
    reportSha256: report.hash, originalWitnessSha256: witness.hash, partialSha256: refreshed.hash };
  await writeFile(join(scratch, "prepared investigation result.json"), JSON.stringify({
    ...recheckReceipt, commands: recheckCommands, offline: recheck,
  }, null, 2));
  t.diagnostic("RPF-248 " + JSON.stringify(recheckReceipt));
  const receipt = { browser: browser.product, provider: 0, layouts, offlineRequests: 0,
    modes: ["single report", "single Witness", "two reports", "report and Witness"],
    correct: ["report", "witness", "unanchored", "onlyB", "both", "corrected", "pair", "matchedSource"].map(key => offline[key].exit),
    wrong: ["wrongB", "wrongType", "unrelated"].map(key => offline[key].exit),
    clipboardFallback: true, invalidDigestBlocked: true, modeClearedFiles: true, receivedBytesPreserved: true };
  await writeFile(join(scratch, "prepared evidence result.json"), JSON.stringify({ ...receipt, commands, offline }, null, 2));
  t.diagnostic("RPF-247 " + JSON.stringify(receipt));
});

test("prepared evidence checks find one operation or receipt offline", { timeout: 75000 }, async t => {
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const { build, scratch, downloads } = await browserScratch("rpf-212");
  const capabilities = prepareEvidence(python, scratch, "completed-focus");
  assert.equal(capabilities.sender.provider_reservations, 0);
  const [full, witness, partial, shared, multiline] = await Promise.all(
    ["sender-report", "sender-witness", "refreshed-report", "shared-receipt", "multiline-receipt"]
      .map(name => readEvidence(join(scratch, name + ".json"))));
  const [refund, config] = full.data.readings;
  const refundReceipt = refund.snapshot.receipts[0].receipt_id;
  const configReceipt = config.snapshot.receipts[0].receipt_id;
  const exactReceipt = multiline.data.readings[1].snapshot.receipts[0].receipt_id;
  const { location, owner } = await stoppedEvidenceRuntime(python, scratch);
  const ownerEntries = await readdir(owner, { recursive: true, withFileTypes: true });
  const ownerFiles = ownerEntries.filter(item => item.isFile()).map(item => join(item.parentPath, item.name)).sort();
  const protectedFiles = [...[full, witness, partial, shared, multiline].map(file => file.file), ...ownerFiles];
  const facts = () => Promise.all(protectedFiles.map(async file => [digest(await readFile(file)),
    (await stat(file, { bigint: true })).mtimeNs.toString()]));
  const before = await facts();

  const fixture = await serveFixture(t, build, new Map());
  const { browser, page, events, evaluate, visit, click, copy, hasText } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  await visit(fixture.origin + route);
  await until("the ordinary capability lookup", () => fixture.requests.length === 1);
  await click(".locale-switcher button", "EN");
  await click("#ca-saved-evidence > summary", "Use saved evidence");
  const preparedButton = ".ca-prepared-evidence button";
  const fill = (name, value) => fillPreparedField(page, evaluate, name, value);
  const value = name => evaluate("document.getElementById(" + JSON.stringify("ca-prepared-" + name) + ")?.value");
  async function select(name, expected) {
    const id = JSON.stringify("ca-prepared-" + name);
    const index = await evaluate("(() => {const select=document.getElementById(" + id + ");select.focus();"
      + "return [...select.options].findIndex(option=>option.value===" + JSON.stringify(expected) + ");})()");
    assert.ok(index >= 0);
    for (const [key, keyCode] of [["Home", 36], ...Array.from({ length: index }, () => ["ArrowDown", 40])]) {
      for (const type of ["keyDown", "keyUp"]) {
        await page("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: keyCode });
      }
    }
    await until("the selected " + name, async () => (await value(name)) === expected);
  }
  async function first(file) {
    await fill("firstPath", file.file);
    await fill("firstDigest", file.hash);
  }
  async function second(file) {
    await fill("secondPath", file.file);
    await fill("secondDigest", file.hash);
  }
  async function focus(kind, id) {
    await select("focus", kind);
    assert.equal(await value("focusId"), "");
    assert.equal(await evaluate("document.querySelector(" + JSON.stringify(preparedButton) + ")"), null);
    assert.equal(await evaluate("document.querySelector('#ca-prepared-handoff').checked"), false);
    await fill("focusId", id);
  }
  async function includeHandoff(label = "Include handoff instructions on success") {
    await click("label[for='ca-prepared-handoff']", label);
    assert.equal(await evaluate("document.querySelector('#ca-prepared-handoff').checked"), true);
  }
  const prepared = (label = "Copy the prepared command") => copy(label, preparedButton);
  const commands = {};
  const handoffs = {};
  await fill("pythonPath", python);
  await first(partial);
  await focus("operation", refund.operation);
  commands.operation = await prepared();
  await includeHandoff();
  handoffs.operation = await prepared();
  for (const width of [390, 1280]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: false });
    assert.equal(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), true);
  }
  await fill("focusId", "missing-operation");
  commands.missingOperation = await prepared();
  await focus("receipt", configReceipt);
  await first(witness);
  commands.witness = await prepared();
  await includeHandoff();
  handoffs.witness = await prepared();

  await select("mode", "compare");
  assert.equal(await value("focus"), "");
  assert.equal(await value("focusId"), undefined);
  assert.equal(await evaluate("document.querySelector('#ca-prepared-handoff')"), null);
  assert.equal(await value("pythonPath"), python);
  await first(full);
  await second(multiline);
  await focus("receipt", exactReceipt);
  commands.compare = await prepared();
  const matchingCommit = "24fdeb2b5fdeaf08e0a98ba05b6d774b65138301";
  await click(".ca-prepared-evidence details > summary", "Use a matching older version");
  await fill("sourceCommit", matchingCommit);
  await includeHandoff();
  handoffs.compare = await prepared();
  await fill("secondDigest", full.hash);
  await fill("focusId", "missing-receipt");
  commands.wrongDigest = await prepared();

  await select("mode", "witness");
  await first(partial);
  await second(witness);
  await focus("receipt", configReceipt);
  await click(".locale-switcher button", "中文");
  assert.ok(await hasText("完整收据编号"));
  assert.equal(await value("focusId"), configReceipt);
  commands.pair = await prepared("复制准备好的命令");
  await includeHandoff("在成功结果中附上交接说明");
  handoffs.pair = await prepared("复制准备好的命令");
  await click(".locale-switcher button", "EN");

  await select("mode", "single");
  await first(shared);
  await focus("receipt", refundReceipt);
  await includeHandoff();
  commands.ambiguous = await prepared();

  const fresh = join(downloads, "receiver’s new report.json");
  await select("mode", "from-witness");
  await first(witness);
  await fill("ownerPath", owner);
  await fill("outputPath", fresh);
  await focus("receipt", "missing-receipt");
  assert.ok(await hasText("check the saved report again with the correct ID"));
  commands.freshMissing = await prepared();
  await select("mode", "single");
  await fill("firstPath", fresh);
  await focus("receipt", refundReceipt);
  commands.freshRetry = await prepared();
  await includeHandoff();
  handoffs.freshRetry = await prepared();
  await select("focus", "");
  assert.equal(await value("focusId"), undefined);
  const fullCommand = await prepared();
  assert.doesNotMatch(fullCommand, /--(?:receipt=|operation=|handoff\b)/);
  assert.deepEqual(fixture.requests, [{ method: "GET", path: api + "/capability" }]);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  await browser.close();
  await fixture.close();

  const offline = {};
  for (const [name, command] of Object.entries(commands)) {
    offline[name] = runPowerShell(pwsh, command, name === "freshMissing" ? location : root);
  }
  for (const name of ["operation", "witness", "compare", "pair", "freshRetry"]) {
    assert.deepEqual([offline[name].exit, offline[name].stderr], [0, ""], name + ": " + offline[name].stderr);
  }
  assert.match(offline.operation.stdout, /Write intent #[0-9]+/);
  assert.ok(offline.operation.stdout.includes(refund.operation));
  assert.ok(!offline.operation.stdout.includes(config.operation));
  assert.match(offline.operation.stdout, /Pause further writes/);
  assert.match(offline.witness.stdout, /Matching receipt.+Execution readback/);
  assert.doesNotMatch(offline.witness.stdout, /Saved investigation readback/);
  assert.match(offline.compare.stdout, /Matching receipt.+\\n follow-up.+Report B/);
  assert.ok(offline.compare.stdout.includes(config.operation));
  assert.match(offline.pair.stdout, /\[WITNESS_MATCHED\]/);
  assert.match(offline.pair.stdout, /找到收据编号.+执行时读回/);
  assert.match(offline.pair.stdout, /UNCONFIRMED/);
  assert.match(offline.freshRetry.stdout, /Matching receipt.+Saved investigation readback/);
  assert.deepEqual(await readFile(fresh), full.bytes);
  for (const [name, reason, reportRole] of [
    ["missingOperation", "OPERATION_NOT_FOUND"], ["wrongDigest", "WITNESS_DIGEST", "second"],
    ["ambiguous", "RECEIPT_AMBIGUOUS"], ["freshMissing", "RECEIPT_NOT_FOUND"],
  ]) {
    assert.equal(offline[name].exit, 3, offline[name].stderr);
    assert.deepEqual(JSON.parse(offline[name].stdout),
      { status: "REJECTED", reason, ...(reportRole ? { report: reportRole } : {}) });
    assert.doesNotMatch(offline[name].stderr, /Repeat this file check|交接复核/);
  }
  assert.match(offline.ambiguous.stderr, /multiple operations/);

  const receiver = join(scratch, "recipient files");
  await mkdir(receiver);
  const relocated = await Promise.all([partial.file, witness.file, full.file, multiline.file, fresh].map(async (file, index) => {
    const saved = join(receiver, "renamed copy " + index + ".json");
    await cp(file, saved);
    return saved;
  }));
  const [receivedPartial, receivedWitness, receivedFull, receivedMultiline, receivedFresh] = relocated;
  const relayed = {};
  for (const [name, file, otherFile] of [
    ["operation", receivedPartial], ["witness", receivedWitness], ["compare", receivedFull, receivedMultiline],
    ["pair", receivedPartial, receivedWitness], ["freshRetry", receivedFresh],
  ]) {
    const sender = runPowerShell(pwsh, handoffs[name]);
    assert.deepEqual([sender.exit, sender.stderr], [0, ""], name + ": " + sender.stderr);
    const heading = name === "pair" ? "交接复核" : "Repeat this file check";
    const [summary, note] = sender.stdout.split(new RegExp("\\r?\\n\\r?\\n" + heading + "\\r?\\n"));
    assert.ok(note, sender.stdout);
    assert.equal(summary, offline[name].stdout);
    assert.ok(!note.includes(scratch) && !note.includes(python));
    const command = note.split(/\r?\n/).at(-1);
    assert.match(command, /^& \$py -B -m .+competition_agent_verify_file /);
    const check = verifyCopiedCommand(pwsh, python, { file, ...(otherFile ? { otherFile } : {}) }, command);
    assert.deepEqual([check.exit, check.stderr], [0, ""], name + ": " + check.stderr);
    if (name === "freshRetry") {
      assert.match(summary, /CONTENT_CHECKED_LOCAL/);
      const details = text => text.split(/\r?\n(?=Matching receipt)/).at(-1);
      assert.equal(details(check.stdout), details(summary));
    } else {
      assert.equal(check.stdout, summary);
    }
    relayed[name] = { sender, check, command };
  }
  assert.ok(relayed.compare.sender.stdout.includes("Matching local source commit " + matchingCommit));
  assert.ok(relayed.compare.command.includes("--source-commit " + matchingCommit));
  assert.match(relayed.compare.check.stdout, /Matching receipt.+\\n follow-up.+Report B/);
  assert.match(relayed.pair.check.stdout, /UNCONFIRMED/);
  assert.match(relayed.pair.check.stdout, /查清前暂停再次写入/);
  const wrongFile = verifyCopiedCommand(pwsh, python, { file: receivedFull, otherFile: receivedWitness }, relayed.pair.command);
  assert.deepEqual([wrongFile.exit, JSON.parse(wrongFile.stdout).reason], [3, "WITNESS_DIGEST"]);
  const missingFile = verifyCopiedCommand(pwsh, python, { file: receivedPartial, otherFile: join(receiver, "missing.json") },
    relayed.pair.command);
  assert.deepEqual([missingFile.exit, JSON.parse(missingFile.stdout).reason], [3, "ARTIFACT_UNREADABLE"]);
  assert.deepEqual(await facts(), before);
  const handoffReceipt = { browser: browser.product, provider: 0, offlineRequests: 0, viewports: [390, 1280],
    receiverExits: Object.fromEntries(Object.entries(relayed).map(([name, item]) => [name, item.check.exit])),
    wrongFileExit: wrongFile.exit, missingFileExit: missingFile.exit, matchingCommit,
    sameFocusedResults: true, senderPathsOmitted: true, filesPreserved: true, failureHasNoHandoff: true };
  await writeFile(join(scratch, "focused handoff result.json"), JSON.stringify({
    ...handoffReceipt, relayed, wrongFile, missingFile,
  }, null, 2));
  t.diagnostic("RPF-250 " + JSON.stringify(handoffReceipt));
  const receipt = { browser: browser.product, provider: 0, offlineRequests: 0, viewports: [390, 1280],
    exits: Object.fromEntries(Object.entries(offline).map(([name, check]) => [name, check.exit])),
    filesPreserved: true, scopeReset: true, exactMultilineId: true, pauseGuidance: true,
    freshReportSha256: digest(await readFile(fresh)) };
  await writeFile(join(scratch, "prepared focus result.json"), JSON.stringify({ ...receipt, commands, offline }, null, 2));
  t.diagnostic("RPF-249 " + JSON.stringify(receipt));
});

test("completed handoff keeps unresolved readbacks and the original comparison link", { timeout: 75000 }, async t => {
  const python = executable("RPF209_PYTHON");
  const pwsh = executable("RPF209_PWSH");
  const { build, scratch, downloads } = await browserScratch("rpf-212");
  const capabilities = prepareEvidence(python, scratch, "completed-review");
  const [unreadable, restored, conflict, witness] = await Promise.all(
    ["refreshed-report", "sender-report", "conflict-report", "sender-witness"]
      .map(name => readEvidence(join(scratch, name + ".json"))));
  const { session_id: session, owner_id: owner } = unreadable.data.session;
  const operation = unreadable.data.summary.domains[1].operation;
  const effects = [unreadable, restored, conflict].map(report => report.data.summary.domains[1].effect);
  assert.equal(operation, session + "-ops");
  assert.deepEqual(effects, ["UNCONFIRMED", "COMMITTED", "STATE_RECEIPT_MISMATCH"]);
  assert.ok(Object.values(capabilities).every(capability => capability.provider_reservations === 0));
  const reportPath = api + "/investigation/" + session;
  const replies = evidenceReplies(capabilities.sender, unreadable, witness);
  const fixture = await serveFixture(t, build, replies);
  const { browser, page, events, visit, click, download, copy, hasText, evaluate } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  const summaryTitle = "Completed session handoff";
  const expectedLink = hash => fixture.origin + route + "?" + new URLSearchParams({ session, owner, report_sha256: hash });
  const witnessName = session + "-witness.json";
  function links(text) { return [...text.matchAll(/http:\/\/127\.0\.0\.1:\d+\/[^\s]+/g)].map(match => match[0]); }

  async function handoff(report, name) {
    await until(name + " fingerprint", () => hasText(report.hash));
    const file = await download("Download investigation", reportFilename(report), report.bytes, 0, name + " report.json");
    const savedWitness = await download("Download Agent Witness", witnessName, witness.bytes, 1, name + " witness.json");
    await click(evidenceActions + " summary", summaryTitle);
    const text = await copy("Copy handoff summary");
    assert.ok(text.includes(`Suggested filename ${reportFilename(report)}\nSHA-256 ${report.hash}`));
    assert.ok(text.includes(`Suggested filename ${witnessName}\nSHA-256 ${witness.hash}`));
    return { file, savedWitness, text, report };
  }

  async function choose(file, message) {
    const count = fixture.requests.length;
    const { root: document } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#ca-handoff-original" });
    assert.ok(nodeId);
    await page("DOM.setFileInputFiles", { nodeId, files: [file] });
    await until(message, () => hasText(message));
    assert.equal(fixture.requests.length, count);
  }

  await visit(fixture.origin + route + "?session=" + session);
  const first = await handoff(unreadable, "unreadable");
  assert.deepEqual(links(first.text), [expectedLink(unreadable.hash)]);
  assert.match(first.text, new RegExp(`${operation}.*Receipt count unknown in this readback.*TARGET_UNREADABLE`));
  assert.match(first.text, /Pause further writes/);

  replies.set(reportPath, restored.bytes);
  await visit(links(first.text)[0]);
  const second = await handoff(restored, "restored");
  assert.ok(second.text.includes("The original report has yet to be checked here."));
  assert.doesNotMatch(second.text, /TARGET_UNREADABLE|Pause further writes/);
  const accepted = "The selected file matches the handoff SHA-256.";
  await choose(first.file, accepted);
  const carried = await copy("Copy handoff summary");
  assert.deepEqual(links(carried), [expectedLink(unreadable.hash), expectedLink(restored.hash)]);
  assert.ok(carried.includes(`Suggested filename ${reportFilename(unreadable)}\nSHA-256 ${unreadable.hash}`));
  const [prior, current] = carried.split("Investigation report (business readback)");
  assert.match(prior, new RegExp(`${operation}.*UNCONFIRMED|UNCONFIRMED.*${operation}`));
  assert.match(prior, /TARGET_UNREADABLE/);
  assert.match(current, new RegExp(`COMMITTED.*${operation}.*Receipts in this readback 1`));
  assert.doesNotMatch(current, /TARGET_UNREADABLE|Pause further writes/);

  await visit(links(carried)[0]);
  await until("the original comparison link reopened", () => hasText(restored.hash));
  const pending = Promise.withResolvers();
  replies.set(reportPath, pending.promise);
  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: false });
  await click(".competition-agent button", "Refresh read-only results");
  await until("checking the next readback", () => hasText("Loading investigation evidence."));
  assert.equal(await hasText(summaryTitle), false);
  replies.set(reportPath, conflict.bytes);
  pending.resolve(conflict.bytes);
  const third = await handoff(conflict, "conflict");
  assert.match(third.text, new RegExp(`STATE_RECEIPT_MISMATCH.*${operation}.*Receipts in this readback 0`));
  assert.match(third.text, /Pause further writes/);
  await choose(second.file, "The selected file's SHA-256 does not match the handoff.");
  assert.doesNotMatch(await copy("Copy handoff summary"), /TARGET_UNREADABLE/);
  await choose(first.file, accepted);
  await click("#ca-handoff-verification summary", "Verify the two investigation files");
  const compare = await copy("Copy the comparison command", "#ca-handoff-verification button");
  await click(".locale-switcher button", "中文");
  const localized = await copy("复制交接摘要");
  assert.deepEqual(links(localized), [expectedLink(unreadable.hash), expectedLink(conflict.hash)]);
  assert.ok(localized.includes("暂停再次发起写入") && localized.includes(operation));
  assert.equal(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), true);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  assert.ok(fixture.requests.every(request => request.method === "GET"));
  const requests = fixture.requests.length;
  await browser.close();
  await fixture.close();

  const paired = [first, second, third].map(saved => {
    const args = ["-B", "-m", module, saved.file, "--expected-sha256", saved.report.hash,
      "--witness", saved.savedWitness, "--witness-sha256", witness.hash];
    const result = run(python, args);
    assert.equal(result.exit, 0, result.stderr || result.stdout);
    assert.equal(JSON.parse(result.stdout).status, "WITNESS_MATCHED");
    return { args, ...result };
  });
  const compared = verifyCopiedCommand(pwsh, python, { handoffFile: first.file, currentFile: third.file }, compare);
  assert.equal(compared.exit, 0, compared.stderr || compared.stdout);
  assert.ok(compared.stdout.includes(operation) && compared.stdout.includes("STATE_RECEIPT_MISMATCH"));
  const wrong = verifyCopiedCommand(pwsh, python, { handoffFile: second.file, currentFile: third.file }, compare);
  assert.equal(wrong.exit, 3, wrong.stderr || wrong.stdout);
  assert.equal(JSON.parse(wrong.stdout).reason, "WITNESS_DIGEST");
  for (const item of [unreadable, restored, conflict, witness]) {
    assert.deepEqual(await readFile(item.file), item.bytes);
    assert.equal((await stat(item.file, { bigint: true })).mtimeNs, item.mtime);
  }
  const receipt = { browser: browser.product, provider: 0, session, operation, effects, requests,
    offlineRequests: fixture.requests.length - requests, originalLink: expectedLink(unreadable.hash),
    proof: [unreadable.hash, restored.hash, conflict.hash, witness.hash],
    pairedExits: paired.map(result => result.exit), compareExit: compared.exit, wrongFileExit: wrong.exit,
    rehandoffKeptOriginal: true, currentConflictPaused: true };
  assert.equal(receipt.offlineRequests, 0);
  await writeFile(join(scratch, "review-result.json"), JSON.stringify({ ...receipt,
    copiedSummaries: [first.text, second.text, carried, third.text, localized], paired, compared, wrong }, null, 2));
  t.diagnostic("RPF-243 " + JSON.stringify(receipt));
});

test("browser handoff shows configuration effects in state and receipts", { timeout: 75000 }, async t => {
  const python = executable("RPF209_PYTHON");
  const { build, scratch, downloads } = await browserScratch("rpf-226");
  const capability = prepareEvidence(python, scratch, "counts");
  const files = Object.fromEntries(await Promise.all(
    ["current", "state-count", "receipt-count", "missing-count", "zero-count"].map(async name =>
      [name, await readEvidence(join(scratch, name + ".json"))]),
  ));
  const id = files.current.data.session.session_id;
  const operation = files.current.data.summary.domains.find(domain => domain.domain === "ops").operation;
  const path = api + "/investigation/" + id;
  const replies = evidenceReplies(capability, files.current);
  const server = await serveFixture(t, build, replies);
  const { browser, page, evaluate, visit, click, copy, hasText, events } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);

  const comparisons = [];
  const cases = [
    { first: "current", second: "state-count", counts: ["1", "2"], stateDiff: true, receiptDiff: false },
    { first: "current", second: "receipt-count", counts: ["1", "1"], stateDiff: false, receiptDiff: true },
    { first: "missing-count", second: "zero-count", counts: ["Unknown in this readback", "0"], stateDiff: false, receiptDiff: false },
  ];
  for (const entry of cases) {
    const original = files[entry.first];
    const current = files[entry.second];
    replies.set(path, current.bytes);
    const params = new URLSearchParams({ session: id, owner: capability.instance, report_sha256: original.hash });
    await visit(server.origin + route + "?" + params);
    await until("the original-file choice", () => evaluate("!!document.querySelector('#ca-handoff-original')"));
    const { root: document } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#ca-handoff-original" });
    const beforePick = server.requests.length;
    await click(".competition-agent summary", "Manual handoff summary");
    const pending = await copy("Copy handoff summary");
    assert.match(pending, /The original report has yet to be checked here/);
    assert.doesNotMatch(pending, /Readback in the saved handoff report/);
    await page("DOM.setFileInputFiles", { nodeId, files: [original.file] });
    await until("the original report fingerprint", () => hasText("The selected file matches the handoff SHA-256."));
    const actual = await evaluate(`(() => {
      const group = [...document.querySelectorAll('.ca-handoff-table tbody')].find(body =>
        body.rows[0].querySelector('code')?.textContent === ${JSON.stringify(operation)});
      return Object.fromEntries(Array.from(group.rows).slice(1).map(row => [
        row.cells[0].firstChild.textContent, { different: !!row.cells[0].querySelector('small'),
          values: Array.from(row.cells).slice(1).map(cell => cell.innerText) },
      ]));
    })()`);
    assert.deepEqual(actual["Effect count"], { different: entry.stateDiff, values: entry.counts }, entry.second);
    assert.deepEqual(actual["Configuration version"], { different: false, values: ["release-v2", "release-v2"] });
    assert.deepEqual(actual["Receipt count"], { different: false, values: ["1", "1"] });
    const receipts = actual["Receipt details"];
    assert.equal(receipts.different, entry.receiptDiff);
    assert.ok(receipts.values[0].includes("effect count 1"));
    assert.ok(receipts.values[1].includes(entry.receiptDiff ? "effect count 2" : "effect count 1"));
    const forwarded = await copy("Copy handoff summary");
    assert.ok(forwarded.includes("Original handoff report SHA-256 " + original.hash));
    assert.ok(forwarded.includes("Current investigation SHA-256 " + current.hash));
    const [, savedText, currentText] = forwarded.split(/Readback in the saved handoff report\n|Readback in the current investigation\n/);
    assert.ok(savedText.includes("Refunded amount 25.00 CNY"));
    assert.ok(currentText.includes("Refunded amount 25.00 CNY"));
    assert.ok(savedText.includes("Effect count " + (entry.first === "missing-count" ? "Unknown" : entry.counts[0]) + " ·"));
    assert.ok(currentText.includes("Effect count " + entry.counts[1] + " ·"));
    assert.ok(savedText.includes("effect count 1"));
    assert.ok(currentText.includes(entry.receiptDiff ? "effect count 2" : "effect count 1"));
    assert.equal(server.requests.length, beforePick);
    comparisons.push({ first: original.hash, second: current.hash, counts: entry.counts,
      stateDiff: entry.stateDiff, receiptDiff: entry.receiptDiff });
  }
  assert.equal(capability.provider_reservations, 0);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  assert.deepEqual(server.requests.map(request => request.method), Array(9).fill("GET"));
  await browser.close();
  await server.close();

  for (const [index, { first, second, receiptDiff }] of cases.entries()) {
    const original = files[first];
    const current = files[second];
    const checked = run(python, ["-B", "-m", module, original.file, "--expected-sha256", original.hash,
      "--compare", current.file, "--compare-sha256", current.hash]);
    assert.equal(checked.exit, 0, checked.stderr);
    const row = JSON.parse(checked.stdout).domains.find(domain => domain.operation === operation);
    const changes = [receiptDiff ? "RECEIPTS" : "STATE"];
    assert.deepEqual(row.changes, changes);
    comparisons[index].changes = changes;
  }
  for (const original of Object.values(files)) {
    const saved = await readEvidence(original.file);
    assert.equal(saved.hash, original.hash);
    assert.equal(saved.mtime, original.mtime);
  }
  t.diagnostic("RPF-226 " + JSON.stringify({ browser: browser.product, comparisons, provider: 0, getRequests: 9, pickRequests: 0 }));
  t.diagnostic("RPF-227 " + JSON.stringify({ browser: browser.product, copiedPairs: comparisons.length, copyRequests: 0, provider: 0 }));
});

test("read-only refresh reports progress and recovers the bound investigation", { timeout: 75000 }, async t => {
  const python = executable("RPF209_PYTHON");
  const { build, scratch, downloads } = await browserScratch("rpf-209");
  const capability = prepareEvidence(python, scratch, "counts");
  const [original, previous, recovered] = await Promise.all(["original", "state-count", "current"]
    .map(name => readEvidence(join(scratch, name + ".json"))));
  const id = original.data.session.session_id;
  const capPath = api + "/capability";
  const sessionPath = api + "/session/" + id;
  const readPath = api + "/investigation/" + id;
  const replies = evidenceReplies(capability, previous);
  const server = await serveFixture(t, build, replies);
  const { browser, page, evaluate, visit, click, copy, download, hasText, events } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  const params = new URLSearchParams({ session: id, owner: capability.instance, report_sha256: original.hash });
  await visit(server.origin + route + "?" + params);
  await until("initial bound investigation", () => hasText(previous.hash));
  const refresh = () => click(".competition-agent button", "Refresh read-only results");
  const button = label => "[...document.querySelectorAll('.competition-agent button')].find(b=>b.textContent===" + JSON.stringify(label) + ")";
  const refreshButton = button("Refresh read-only results");
  const downloadButton = button("Download investigation");
  const start = server.requests.length;
  const capabilityReply = Promise.withResolvers();
  const investigationReply = Promise.withResolvers();
  const capabilityBytes = replies.get(capPath);
  replies.set(capPath, capabilityReply.promise);
  replies.set(readPath, investigationReply.promise);
  await refresh();
  await until("the refresh capability request", () => server.requests.length > start);
  assert.equal(await hasText("Looking up the session."), true);
  assert.equal(await hasText(previous.hash), false);
  assert.equal(await evaluate(refreshButton + ".disabled"), true);
  assert.equal(await evaluate(button("Find session") + ".disabled"), false);
  const repeat = () => evaluate(refreshButton + ".click();document.querySelector('.competition-agent form').requestSubmit();true");
  await repeat();
  replies.set(capPath, capabilityBytes);
  capabilityReply.resolve(capabilityBytes);
  await until("the investigation read", () => hasText("Loading investigation evidence."));
  assert.equal(await evaluate(refreshButton + ".disabled"), true);
  assert.equal(await evaluate(downloadButton + ".disabled"), true);
  await repeat();
  investigationReply.resolve({ status: 503, body: Buffer.from('{"error":"GATEWAY_UNAVAILABLE"}') });
  await until("the read-only service failure", () => hasText("The read-only service could not return the investigation."));
  assert.ok(await hasText("GATEWAY_503"));
  assert.equal(await evaluate(downloadButton + ".disabled"), true);
  assert.equal(await evaluate("!!document.querySelector('#ca-handoff-verification')"), true);
  assert.equal(await hasText(previous.hash), false);
  const failedReadGets = server.requests.slice(start).map(row => row.path);
  assert.deepEqual(failedReadGets, [capPath, sessionPath, readPath]);

  replies.set(readPath, { status: 200, body: recovered.bytes, hash: "0".repeat(64) });
  await refresh();
  await until("the response integrity failure", () => hasText("The received bytes do not match the reported SHA-256."));
  assert.ok(await hasText("WITNESS_HASH_MISMATCH"));
  assert.equal(await evaluate(downloadButton + ".disabled"), true);
  assert.equal(await hasText(recovered.hash), false);

  replies.set(readPath, original.bytes);
  await refresh();
  await until("the report with unavailable configuration readback", () => hasText("TARGET_UNREADABLE"));
  const partial = await download("Download investigation", reportFilename(original), original.bytes);
  assert.equal(await hasText("WITNESS_HASH_MISMATCH"), false);

  replies.set(readPath, recovered.bytes);
  await refresh();
  await until("the recovered fingerprint", () => hasText(recovered.hash));
  const file = await download("Download investigation", reportFilename(recovered), recovered.bytes);
  const { root: document } = await page("DOM.getDocument");
  const { nodeId } = await page("DOM.querySelector", { nodeId: document.nodeId, selector: "#ca-handoff-original" });
  await page("DOM.setFileInputFiles", { nodeId, files: [original.file] });
  await until("the original file fingerprint", () => hasText("The selected file matches the handoff SHA-256."));
  await click(".competition-agent summary", "Manual handoff summary");
  const text = await copy("Copy handoff summary");
  const operation = recovered.data.summary.domains.find(row => row.domain === "ops").operation;
  assert.ok(text.includes(operation) && text.includes("MANUAL_REVIEW_NO_REPLAY"));
  assert.ok(text.includes("Current investigation SHA-256 " + recovered.hash));
  assert.ok(text.includes("Original handoff report SHA-256 " + original.hash));
  assert.ok(!text.includes(previous.hash));
  assert.deepEqual(server.requests.map(row => row.method), Array(15).fill("GET"));
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  assert.equal(capability.provider_reservations, 0);
  await browser.close();
  await server.close();
  const effects = [];
  for (const [saved, source] of [[partial, original], [file, recovered]]) {
    const verified = run(python, ["-B", "-m", module, saved, "--expected-sha256", source.hash]);
    assert.equal(verified.exit, 0, verified.stderr);
    const result = JSON.parse(verified.stdout);
    assert.equal(result.status, "VERIFIED_ANCHORED");
    assert.equal(result.assessment.next, "MANUAL_REVIEW_NO_REPLAY");
    effects.push(result.assessment.domains.find(row => row.operation === operation).effect);
  }
  assert.deepEqual(effects, ["UNCONFIRMED", "COMMITTED"]);
  t.diagnostic("RPF-228 " + JSON.stringify({ browser: browser.product, failedReadGets: failedReadGets.length,
    getRequests: server.requests.length, effects, provider: capability.provider_reservations,
    previous: previous.hash, partial: original.hash, recovered: recovered.hash }));
});

test("abandoned directory, request, investigation and Witness reads close before their replies", { timeout: 90000 }, async t => {
  const python = executable("RPF209_PYTHON");
  const { build, scratch, downloads } = await browserScratch("rpf-212");
  const capabilities = prepareEvidence(python, scratch, "completed");
  const [oldReport, oldWitness, refreshed, other] = await Promise.all(
    ["sender-report", "sender-witness", "refreshed-report", "other-report"]
      .map(name => readEvidence(join(scratch, name + ".json"))),
  );
  const { session } = oldReport.data;
  const id = session.session_id;
  const otherId = other.data.session.session_id;
  const capPath = api + "/capability";
  const sessionPath = api + "/session/" + id;
  const requestPath = api + "/request/" + session.request_id;
  const reportPath = api + "/investigation/" + id;
  const witnessPath = api + "/witness/" + id;
  const initial = evidenceReplies(capabilities.sender, oldReport, oldWitness);
  const otherReplies = evidenceReplies(capabilities.other, other);
  const replies = new Map();
  const server = await serveFixture(t, build, replies);
  const { browser, page, evaluate, visit, click, copy, download, hasText, events } =
    await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, server);
  await page("Network.enable");
  const stages = [
    { stage: "directory", path: capPath, bytes: initial.get(capPath) },
    { stage: "request", path: requestPath, bytes: initial.get(sessionPath), split: true },
    { stage: "investigation", path: reportPath, bytes: oldReport.bytes, split: true },
    { stage: "refresh-witness", path: witnessPath, bytes: oldWitness.bytes, split: true },
  ];
  for (const { stage, path, bytes, split } of stages) {
    replies.clear();
    for (const [name, body] of initial) replies.set(name, body);
    const held = Promise.withResolvers();
    replies.set(path, split ? { body: bytes, tail: held.promise } : held.promise);
    const requestStart = server.requests.length;
    const abortStart = server.aborted.length;
    const eventStart = events.length;
    const params = new URLSearchParams(stage === "request"
      ? { request: session.request_id, owner: session.owner_id } : { session: id });
    await visit(server.origin + route + "?" + params);
    if (stage === "refresh-witness") {
      await until("a ready investigation before refreshing the same session", () => hasText(oldReport.hash));
      await click(evidenceActions + " button", "Download Agent Witness");
    }
    await until("old " + stage + " request", () => server.requests.slice(requestStart).some(call => call.path === path));
    if (split) await until("beginning of the old " + stage + " body", () => events.slice(eventStart).some(event =>
      event.method === "Network.responseReceived" && event.params.response.url === server.origin + path));
    if (stage === "refresh-witness") {
      replies.set(reportPath, refreshed.bytes);
      await click(".competition-agent button", "Refresh read-only results");
      await until("the new investigation for the same session", () => hasText(refreshed.hash));
    } else {
      for (const [name, body] of otherReplies) replies.set(name, body);
      if (stage === "request") await evaluate("document.querySelector('.competition-agent form select').value='session';"
        + "document.querySelector('.competition-agent form select').dispatchEvent(new Event('change',{bubbles:true}));true");
      await evaluate("document.querySelector('#ca-lookup-id').focus();document.querySelector('#ca-lookup-id').select();true");
      await page("Input.insertText", { text: otherId });
      await click(".competition-agent button", "Find session");
      await until("the new session's investigation", () => hasText(other.hash));
    }
    await until("the obsolete " + stage + " read closes before the request timeout", () =>
      server.aborted.slice(abortStart).some(call => call.path === path), 4000);
    const requests = server.requests.length;
    held.resolve(bytes);
    assert.equal(await hasText(oldReport.hash), false);
    assert.equal(await hasText("Could not download the Agent Witness."), false);
    assert.equal(await hasText("Investigation evidence unavailable."), false);
    assert.equal(await hasText("Completed session handoff"), false);
    assert.equal(server.requests.length, requests);
    assert.deepEqual(events.slice(eventStart).filter(event => event.method === "Browser.downloadWillBegin"), []);
  }
  replies.set(witnessPath, oldWitness.bytes);
  const reportFile = await download("Download investigation", reportFilename(refreshed), refreshed.bytes);
  const witnessFile = await download("Download Agent Witness", id + "-witness.json", oldWitness.bytes, 1);
  await click(evidenceActions + " summary", "Completed session handoff");
  const summary = await copy("Copy handoff summary");
  assert.ok(summary.includes(refreshed.hash) && summary.includes(oldWitness.hash));
  assert.ok(!summary.includes(oldReport.hash));
  assert.equal(server.requests.filter(call => call.path === sessionPath).length, 3);
  assert.deepEqual(server.requests.map(call => call.method), Array(23).fill("GET"));
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  assert.ok(Object.values(capabilities).every(value => value.provider_reservations === 0));
  await browser.close();
  await server.close();
  for (const [file, proof] of [[reportFile, refreshed], [witnessFile, oldWitness]]) {
    const checked = run(python, ["-B", "-m", module, file, "--expected-sha256", proof.hash]);
    assert.equal(checked.exit, 0, checked.stderr);
    const record = JSON.parse(checked.stdout);
    assert.equal(record.status, "VERIFIED_ANCHORED");
    assert.equal(record.session_id, id);
  }
  t.diagnostic("RPF-229 " + JSON.stringify({ browser: browser.product, provider: 0, getRequests: server.requests.length,
    canceled: server.aborted.length, stages: stages.map(row => row.stage), report: refreshed.hash, witness: oldWitness.hash }));
});

test("recover a truncated submission reply through tabs and the saved link", { timeout: 90000 }, async t => {
  const { build, scratch, downloads } = await browserScratch("rpf-212");
  const python = executable("RPF209_PYTHON");
  prepareEvidence(python, scratch, "completed");
  const [report, witness, other] = await Promise.all(["sender-report", "sender-witness", "other-report"].map(name =>
    readEvidence(join(scratch, name + ".json"))));
  const session = report.data.session;
  const { request_id: requestId, owner_id: ownerId, session_id: sessionId } = session;
  const capPath = api + "/capability";
  const requestPath = api + "/request/" + requestId;
  const postPath = api + "/session";
  const marker = "runproof-competition-agent-pending:" + ownerId;
  const idle = {
    instance: ownerId, owner: "synthetic recovery fixture", readonly: false, mode: session.mode,
    profile: session.profile, version: "reference", provider_reservations: 0, remaining: 1,
    blocked: false, latest: null, tools: ["refund_order", "apply_config"],
  };
  const encode = value => Buffer.from(JSON.stringify(value));
  const missing = { status: 404, body: encode({ error: "SESSION_NOT_FOUND" }) };
  const replies = new Map([[capPath, encode(idle)], [requestPath, missing]]);
  const drop = Promise.withResolvers();
  const posts = [];
  const fixture = await serveFixture(t, build, replies, async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    posts.push(JSON.parse(Buffer.concat(chunks)));
    if (posts.length !== 1) {
      response.writeHead(409).end();
      return;
    }
    const record = encode(session);
    response.writeHead(200, { "Content-Type": "application/json", "Content-Length": record.length });
    response.write(record.subarray(0, 8));
    await drop.promise;
    response.destroy();
  });
  const source = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
  const { browser, events } = source;
  const rootLink = fixture.origin + route;
  const originalLink = rootLink + "?" + new URLSearchParams({ request: requestId, owner: ownerId });
  const requestLink = rootLink + "?" + new URLSearchParams({ request: requestId });
  const runText = "Run controlled Agent experiment";
  const checkbox = "Confirm one local experiment";
  const readMarker = tab => tab.evaluate("localStorage.getItem(" + JSON.stringify(marker) + ")");
  const runButton = "[...document.querySelectorAll('.competition-agent button')].find(b=>b.textContent===" + JSON.stringify(runText) + ")";
  const readOnly = tab => tab.click(".competition-agent button", "Refresh read-only results");
  const second = await browser.openPage();
  const peer = evidencePage(second.page, events, fixture, downloads);
  await peer.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 850, deviceScaleFactor: 1, mobile: false });
  await source.visit(rootLink);
  await peer.visit(rootLink);
  for (const tab of [source, peer]) {
    await until("an empty controlled directory", () => tab.evaluate("!!document.querySelector('.competition-agent input[type=checkbox]:enabled')"));
  }
  await source.page("Network.enable");
  await source.evaluate("Object.defineProperty(crypto,'randomUUID',{value:()=>" + JSON.stringify(requestId) + "});true");
  await source.click(".competition-agent label", checkbox);
  await source.click(".competition-agent button", runText);
  await until("response headers before the simulated reply loss", () => events.find(event =>
    event.method === "Network.responseReceived" && event.params.response.url === fixture.origin + postPath));
  assert.deepEqual(posts, [{ mode: session.mode, request_id: requestId, owner_id: ownerId }]);
  assert.equal(await source.evaluate("location.href"), originalLink);
  await until("peer tab learned the original request", () => peer.hasText("Keep the original request"));
  const clipboard = await copyRequestHandoff(peer);
  assert.ok(clipboard.includes(originalLink));
  assert.equal(await readMarker(peer), requestId);
  assert.equal(await peer.evaluate(runButton + ".disabled"), true);
  await peer.evaluate(runButton + ".click();true");
  drop.resolve();
  await until("the original reply was incomplete", () => source.hasText("No verified submission reply was received."));
  await until("the missing request stayed pending in the source", () => source.hasText("RECONCILE_REQUIRED"));
  assert.equal(await readMarker(source), requestId);

  await browser.send("Target.closeTarget", { targetId: browser.targetId });
  const reopenedPage = await browser.openPage();
  const reopened = evidencePage(reopenedPage.page, events, fixture, downloads);
  replies.set(capPath, encode({ ...idle, latest: other.data.session.session_id }));
  const reopenStart = fixture.requests.length;
  await reopened.visit(rootLink);
  await until("reopening found the exact pending identity", () => reopened.hasText("Keep the original request"));
  assert.deepEqual(fixture.requests.slice(reopenStart).map(call => call.path), [capPath, requestPath]);
  assert.equal(await readMarker(reopened), requestId);
  assert.equal(await reopened.evaluate(runButton + ".disabled"), true);

  const { browserContextId } = await browser.send("Target.createBrowserContext");
  const freshPage = await browser.openPage(browserContextId);
  const fresh = evidencePage(freshPage.page, events, fixture, downloads);
  const capGate = Promise.withResolvers();
  replies.set(capPath, capGate.promise);
  const freshStart = fixture.requests.length;
  await fresh.visit(originalLink);
  await until("the shared link is checking the directory", () => fixture.requests.length > freshStart);
  const visibleWhileWaiting = await fresh.hasText("Keep the original request");
  assert.equal(visibleWhileWaiting, true);
  capGate.resolve(encode(idle));
  replies.set(capPath, encode(idle));
  const linkedReason = "RECONCILE_REQUIRED";
  await until("the fresh browser has no returned record", () => fresh.hasText(linkedReason));
  assert.deepEqual(fixture.requests.slice(freshStart).map(call => call.path), [capPath, requestPath]);
  assert.equal(await readMarker(fresh), null);
  assert.ok((await copyRequestHandoff(fresh)).includes(originalLink));
  assert.ok(await fresh.hasText("Pause further submissions until the outcome is reconciled."));

  const plainStart = fixture.requests.length;
  await fresh.visit(requestLink);
  await until("an ordinary unbound search reports not found", () => fresh.hasText("IDENTITY_NOT_FOUND"));
  assert.equal(await fresh.hasText("Keep the original request"), false);
  assert.deepEqual(fixture.requests.slice(plainStart).map(call => call.path), [capPath, requestPath]);
  replies.set(capPath, encode({ ...idle, instance: other.data.session.owner_id }));
  const wrongStart = fixture.requests.length;
  await fresh.visit(originalLink);
  await until("the original link refuses a different directory", () => fresh.hasText("HANDOFF_OWNER_MISMATCH"));
  assert.deepEqual(fixture.requests.slice(wrongStart).map(call => call.path), [capPath]);
  const wrongDirectoryHandoff = await copyRequestHandoff(fresh);
  assert.ok(wrongDirectoryHandoff.includes(originalLink));
  assert.ok(wrongDirectoryHandoff.includes("The open data directory differs from the original directory."));
  assert.ok(!wrongDirectoryHandoff.includes(other.data.session.owner_id));

  replies.set(capPath, { status: 503, body: encode({ error: "GATEWAY_UNAVAILABLE" }) });
  const downStart = fixture.requests.length;
  await readOnly(fresh);
  await until("the saved link survives a service interruption", () => fresh.hasText("GATEWAY_503"));
  assert.deepEqual(fixture.requests.slice(downStart).map(call => call.path), [capPath]);
  assert.ok((await copyRequestHandoff(fresh)).includes(originalLink));

  replies.set(capPath, encode(idle));
  replies.set(requestPath, encode(other.data.session));
  const wrongRecordStart = fixture.requests.length;
  await readOnly(fresh);
  await until("the original link rejects a nonmatching record", () => fresh.hasText("SESSION_IDENTITY"));
  assert.deepEqual(fixture.requests.slice(wrongRecordStart).map(call => call.path), [capPath, requestPath]);
  assert.equal(await fresh.hasText("Download investigation"), false);
  assert.ok((await copyRequestHandoff(fresh)).includes(originalLink));

  const ready = { ...idle, readonly: true, remaining: 0, blocked: true, latest: sessionId };
  for (const [path, body] of evidenceReplies(ready, report, witness)) replies.set(path, body);
  replies.set(requestPath, encode(session));
  await readOnly(reopened);
  await until("the reopened tab resolves the original request", () => reopened.hasText(report.hash));
  await until("the peer tab follows the cleared marker by GET", () => peer.hasText(report.hash));
  assert.equal(await readMarker(reopened), null);
  assert.equal(await readMarker(peer), null);
  await readOnly(fresh);
  await until("the copied link resolves the same investigation without a local marker", () => fresh.hasText(report.hash));
  assert.equal(await fresh.hasText("Keep the original request"), false);
  const reportFile = await reopened.download("Download investigation", reportFilename(report), report.bytes);
  const witnessFile = await reopened.download("Download Agent Witness", sessionId + "-witness.json", witness.bytes, 1);
  assert.deepEqual(posts, [{ mode: session.mode, request_id: requestId, owner_id: ownerId }]);
  assert.ok(fixture.requests.every(call => call.method === "GET" || (call.method === "POST" && call.path === postPath)));
  assert.equal(fixture.requests.filter(call => call.method === "POST").length, 1);
  assert.equal(fixture.aborted.filter(call => call.method === "POST" && call.path === postPath).length, 1);
  assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
  await browser.close();
  await fixture.close();
  const checked = [];
  for (const [file, expected] of [[reportFile, report], [witnessFile, witness]]) {
    const command = ["-B", "-m", module, file, "--expected-sha256", expected.hash];
    const result = run(python, command);
    assert.equal(result.exit, 0, result.stderr);
    assert.equal(JSON.parse(result.stdout).status, "VERIFIED_ANCHORED");
    assert.equal(JSON.parse(result.stdout).session_id, sessionId);
    checked.push({ command, result, hash: expected.hash });
  }
  const wrong = run(python, ["-B", "-m", module, reportFile, "--expected-sha256", witness.hash]);
  assert.equal(wrong.exit, 3);
  assert.equal(JSON.parse(wrong.stdout).reason, "WITNESS_DIGEST");
  for (const held of [report, witness, other]) {
    const again = await readEvidence(held.file);
    assert.equal(again.hash, held.hash);
    assert.equal(again.mtime, held.mtime);
  }
  const getRequests = fixture.requests.filter(call => call.method === "GET").length;
  assert.equal(getRequests, 25);
  t.diagnostic("RPF-230 " + JSON.stringify({ browser: browser.product, provider: 0,
    postRequests: posts.length, getRequests, visibleWhileWaiting, linkedReason,
    report: checked[0].hash, witness: checked[1].hash, wrongDigestExit: wrong.exit }));
});

test("separate preflight stops, a complete refusal and an interrupted reply with storage unavailable",
  { timeout: 90000 }, async t => {
    const { build, scratch, downloads } = await browserScratch("rpf-212");
    const python = executable("RPF209_PYTHON");
    prepareEvidence(python, scratch, "completed");
    const [report, witness, other] = await Promise.all(["sender-report", "sender-witness", "other-report"].map(name =>
      readEvidence(join(scratch, name + ".json"))));
    const session = report.data.session;
    const { request_id: requestId, owner_id: ownerId, session_id: sessionId } = session;
    const otherOwner = other.data.session.owner_id;
    const refusalId = "rpf231-refused-request";
    const availability = api + "/capability";
    const refusedRequest = api + "/request/" + refusalId;
    const originalRequest = api + "/request/" + requestId;
    const postPath = api + "/session";
    const encode = value => Buffer.from(JSON.stringify(value));
    const idle = { instance: ownerId, owner: "synthetic submission fixture", readonly: false, mode: session.mode,
      profile: session.profile, version: "reference", provider_reservations: 0, remaining: 1, blocked: false,
      latest: null, tools: ["refund_order", "apply_config"] };
    const occupied = { ...idle, remaining: 0, blocked: true, latest: other.data.session.session_id };
    const missing = { status: 404, body: encode({ error: "SESSION_NOT_FOUND" }) };
    const replies = new Map([[availability, encode(idle)], [refusedRequest, missing], [originalRequest, missing]]);
    const gate = Promise.withResolvers();
    const posts = [];
    const fixture = await serveFixture(t, build, replies, async (request, response) => {
      const chunks = [];
      for await (const chunk of request) chunks.push(chunk);
      const body = JSON.parse(Buffer.concat(chunks));
      posts.push(body);
      if (body.request_id === refusalId) {
        const reply = encode({ error: "SESSION_NOT_ADMITTED" });
        replies.set(availability, encode(occupied));
        response.writeHead(409, { "Content-Type": "application/json", "Content-Length": reply.length });
        response.end(reply);
        return;
      }
      if (body.request_id !== requestId || posts.length > 2) {
        response.writeHead(400).end();
        return;
      }
      const reply = encode(session);
      response.writeHead(200, { "Content-Type": "application/json", "Content-Length": reply.length });
      response.write(reply.subarray(0, 8));
      await gate.promise;
      response.destroy();
    });
    const source = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
    const { browser, events } = source;
    const rootLink = fixture.origin + route;
    const freshLink = id => rootLink + "?" + new URLSearchParams({ request: id, owner: ownerId });
    const button = ".competition-agent button";
    const checkbox = ".competition-agent input[type=checkbox]";
    const experiment = "Run controlled Agent experiment";
    const checkLabel = "Confirm one local experiment";
    const refreshLabel = "Refresh read-only results";
    const startEnabled = JSON.stringify(checkbox + ":enabled");
    const marker = "runproof-competition-agent-pending:" + ownerId;
    const getMarker = tab => tab.evaluate("localStorage.getItem(" + JSON.stringify(marker) + ")");
    const look = (method, path) => ({ method, path });
    const callsSince = offset => fixture.requests.slice(offset);
    const handoffPanel = "#ca-request-recovery details";
    const pause = "Pause further submissions until the outcome is reconciled.";
    const noReply = "This page has no submission observation to share.";
    const noRecord = "No record was found for the original request in this check.";
    const readFailed = "This page could not complete the read-only check.";
    function addressFrom(summary, id) {
      const match = summary.match(/http:\/\/127\.0\.0\.1:\d+\/[^\s]+/);
      assert.ok(match, "the handoff includes an address");
      assert.equal(match[0], freshLink(id));
      assert.deepEqual(Object.fromEntries(new URL(match[0]).searchParams), { request: id, owner: ownerId });
      assert.ok(summary.includes("Original request ID " + id) && summary.includes("Original data directory ID " + ownerId));
      const terminal = `& $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_investigate --owner $owner --request='${id}' --expected-owner-id '${ownerId}'`;
      const lines = summary.split("\n");
      assert.ok(lines.includes(terminal + " --output $report --summary en-US"));
      assert.ok(lines.includes(terminal + " --original-witness --output $witness"));
      assert.ok(lines.includes(terminal.replace("competition_agent_investigate", "competition_agent_source_match") +
        " --summary en-US @candidates"));
      assert.ok(lines.includes(terminal + " --source-commit $commit --output $report --summary en-US"));
      return match[0];
    }

    async function openStart(tab) {
      replies.set(availability, encode(idle));
      await tab.visit(rootLink);
      await until("idle directory enables confirmation", () => tab.evaluate("!!document.querySelector(" + startEnabled + ")"));
      await tab.click(".competition-agent label", checkLabel);
    }

    const preflight = [];
    const controls = [
      ["changed", encode({ ...idle, instance: otherOwner }), "The data directory changed before submission."],
      ["occupied", encode(occupied), "This directory no longer allows a new experiment."],
      ["unavailable", { status: 503, body: encode({ error: "GATEWAY_UNAVAILABLE" }) },
        "Could not finish the checks before submission."],
    ];
    for (const [stage, reply, explanation] of controls) {
      await openStart(source);
      const held = Promise.withResolvers();
      replies.set(availability, held.promise);
      const offset = fixture.requests.length;
      await source.click(button, experiment);
      await until("the final directory check is waiting", () => fixture.requests.length > offset);
      const checking = await source.hasText("Checking the data directory before submission.");
      const confirmationLocked = !await source.evaluate("!!document.querySelector(" + startEnabled + ")");
      held.resolve(reply);
      await until("preflight completes without issuing a request", () =>
        source.evaluate("document.querySelector(" + JSON.stringify(checkbox) + ")?.matches(':disabled:not(:checked)')"));
      const noRequest = await source.hasText("The request was never sent.");
      const explained = await source.hasText(explanation);
      if (stage === "changed") {
        assert.ok(await source.hasText(ownerId));
        assert.ok(await source.hasText(otherOwner));
      }
      assert.deepEqual(callsSince(offset), [look("GET", availability)]);
      assert.equal(await source.evaluate("location.href"), rootLink);
      assert.equal(await getMarker(source), null);
      assert.equal(await source.hasText("Download investigation"), false);
      assert.equal(await source.hasText("Keep the original request"), false);
      preflight.push({ stage, checking, confirmationLocked, noRequest, explained });
    }

    await openStart(source);
    const canceledCheck = Promise.withResolvers();
    replies.set(availability, canceledCheck.promise);
    const canceledStart = fixture.requests.length;
    await source.click(button, experiment);
    await until("the final check is in flight before refresh", () => fixture.requests.length > canceledStart);
    const abandoned = fixture.requests[canceledStart];
    replies.set(availability, encode(idle));
    await source.click(button, refreshLabel);
    await until("refresh canceled the first directory check", () => fixture.aborted.includes(abandoned));
    await until("the refreshed directory allows a new confirmation", () =>
      source.evaluate("document.querySelector(" + startEnabled + ")?.matches(':not(:checked)')"));
    canceledCheck.resolve(encode(idle));
    assert.deepEqual(callsSince(canceledStart), [look("GET", availability), look("GET", availability)]);
    assert.equal(await getMarker(source), null);
    assert.equal(await source.evaluate("location.href"), rootLink);

    await openStart(source);
    await source.evaluate("Object.defineProperty(crypto,'randomUUID',{value:()=>" + JSON.stringify(refusalId) + "});true");
    const refusalStart = fixture.requests.length;
    await source.click(button, experiment);
    await until("the original refusal and the readback status are shown", async () =>
      await source.hasText("The gateway rejected this submission.") && await source.hasText("RECONCILE_REQUIRED"));
    assert.deepEqual(callsSince(refusalStart), [
      look("GET", availability), look("POST", postPath), look("GET", availability), look("GET", refusedRequest),
    ]);
    assert.equal(await source.evaluate("location.href"), freshLink(refusalId));
    assert.equal(await getMarker(source), refusalId);
    const refusedSummary = await copyRequestHandoff(source);
    addressFrom(refusedSummary, refusalId);
    assert.equal(await source.hasText("Download investigation"), false);
    assert.equal(await source.hasText("The request was never sent."), false);
    const refusalReadbackSeparate = await source.hasText("The original request still needs a read-only check.");
    const refusalRefresh = fixture.requests.length;
    await source.click(button, refreshLabel);
    await until("the refused request is checked again", () => fixture.requests.length >= refusalRefresh + 2);
    await until("refresh keeps the original refusal and identifies the readback separately", async () =>
      await source.hasText("The gateway rejected this submission.") && await source.hasText("RECONCILE_REQUIRED"));
    assert.deepEqual(callsSince(refusalRefresh), [look("GET", availability), look("GET", refusedRequest)]);
    assert.equal(await getMarker(source), refusalId);

    const { browserContextId } = await browser.send("Target.createBrowserContext");
    await browser.send("Browser.setDownloadBehavior", {
      browserContextId, behavior: "allowAndName", downloadPath: downloads, eventsEnabled: true,
    });
    async function noStoragePage() {
      const { page, targetId } = await browser.openPage(browserContextId);
      await page("Page.addScriptToEvaluateOnNewDocument", {
        source: "Object.defineProperty(navigator,'language',{value:'en-US'});"
          + "Object.defineProperty(window,'localStorage',{get(){throw new DOMException('Test denies storage','SecurityError')}})",
      });
      return { targetId, ...evidencePage(page, events, fixture, downloads) };
    }
    const interrupted = await noStoragePage();
    await openStart(interrupted);
    const storageDenied = await interrupted.evaluate("(()=>{try{localStorage;return false}catch{return true}})()");
    assert.equal(storageDenied, true);
    await interrupted.page("Network.enable");
    await interrupted.evaluate("Object.defineProperty(crypto,'randomUUID',{value:()=>" + JSON.stringify(requestId) + "});true");
    const interruptedStart = fixture.requests.length;
    await interrupted.click(button, experiment);
    await until("the interrupted reply reached its headers", () => events.find(event =>
      event.method === "Network.responseReceived" && event.params.response.url === fixture.origin + postPath
        && event.params.response.status === 200));
    const originalLink = freshLink(requestId);
    assert.equal(await interrupted.evaluate("location.href"), originalLink);
    const inFlightSummary = await copyRequestHandoff(interrupted);
    assert.equal(addressFrom(inFlightSummary, requestId), originalLink);
    gate.resolve();
    await until("incomplete reply is classified as unconfirmed", async () =>
      await interrupted.hasText("No verified submission reply was received.") && await interrupted.hasText("RECONCILE_REQUIRED"));
    assert.equal(await interrupted.hasText("The gateway rejected this submission."), false);
    assert.deepEqual(callsSince(interruptedStart), [
      look("GET", availability), look("POST", postPath), look("GET", availability), look("GET", originalRequest),
    ]);
    const interruptedSummary = await copyRequestHandoff(interrupted);
    const copiedLink = addressFrom(interruptedSummary, requestId);
    await browser.send("Target.closeTarget", { targetId: interrupted.targetId });
    const reopened = await noStoragePage();
    const reopenStart = fixture.requests.length;
    await reopened.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 850, deviceScaleFactor: 1, mobile: false });
    await reopened.visit(copiedLink);
    await until("saved link can still be retried without local storage", () => reopened.hasText("RECONCILE_REQUIRED"));
    assert.deepEqual(callsSince(reopenStart), [look("GET", availability), look("GET", originalRequest)]);
    assert.ok(await reopened.hasText("Keep the original request"));
    const receivedSummary = await copyRequestHandoff(reopened);
    addressFrom(receivedSummary, requestId);
    assert.equal(await reopened.hasText("No verified submission reply was received."), false);
    assert.equal(await reopened.hasText("The gateway rejected this submission."), false);
    assert.equal(await reopened.hasText("Download investigation"), false);
    const waiting = Promise.withResolvers();
    replies.set(originalRequest, waiting.promise);
    const waitingStart = fixture.requests.length;
    await reopened.click(button, refreshLabel);
    await until("the new lookup awaits the original request response", () => fixture.requests.length === waitingStart + 2);
    const waitingSummary = await copyRequestHandoff(reopened);
    waiting.resolve({ status: 503, body: encode({ error: "GATEWAY_UNAVAILABLE" }) });
    await until("the next check could not complete", () => reopened.hasText("GATEWAY_503"));
    assert.deepEqual(callsSince(waitingStart), [look("GET", availability), look("GET", originalRequest)]);
    const unavailableSummary = await copyRequestHandoff(reopened);
    await reopened.evaluate("navigator.clipboard.writeText=async()=>{throw new Error('test clipboard denial')};true");
    await reopened.click(handoffPanel + " button", "Copy handoff summary");
    await until("a manual copy prompt appears", () => reopened.hasText("Clipboard unavailable."));
    const manualText = await reopened.evaluate(`(() => {
      const contents = document.querySelector(${JSON.stringify(handoffPanel + " pre")});
      const range = document.createRange();
      range.selectNodeContents(contents);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      return selection.toString();
    })()`);
    assert.ok(await reopened.evaluate("document.documentElement.scrollWidth <= innerWidth"));
    assert.equal(await reopened.hasText("Download investigation"), false);
    const observed = "Submission reply observed by this browser\n";
    const parts = {
      refusal: refusedSummary.includes(observed + "The gateway rejected this submission.") && refusedSummary.includes(noRecord),
      interrupted: interruptedSummary.includes(observed + "No verified submission reply was received.")
        && interruptedSummary.includes(noRecord),
      freshMissing: receivedSummary.includes(observed + noReply) && receivedSummary.includes(noRecord),
      inFlight: inFlightSummary.includes(noReply) && !inFlightSummary.includes(noRecord),
      checking: waitingSummary.includes("Checking the original request read-only.") && !waitingSummary.includes(noRecord),
      unavailable: unavailableSummary.includes(noReply) && unavailableSummary.includes(readFailed) && !unavailableSummary.includes(noRecord),
      fallback: manualText === unavailableSummary && await reopened.hasText("Select and copy the summary manually."),
      guidance: [refusedSummary, interruptedSummary, receivedSummary, unavailableSummary].every(summary =>
        summary.includes(pause) && summary.includes("When you find the original session, save its investigation and full SHA-256.")
        && summary.includes("Save any original Witness separately.")),
    };
    const ready = { ...idle, readonly: true, remaining: 0, blocked: true, latest: sessionId };
    for (const [path, body] of evidenceReplies(ready, report, witness)) replies.set(path, body);
    replies.set(originalRequest, encode(session));
    const restored = fixture.requests.length;
    await reopened.click(button, refreshLabel);
    await until("the saved link reaches the original investigation", () => reopened.hasText(report.hash));
    assert.deepEqual(callsSince(restored), [
      look("GET", availability), look("GET", originalRequest), look("GET", api + "/investigation/" + sessionId),
    ]);
    assert.equal(await reopened.hasText("Keep the original request"), false);
    assert.equal(await reopened.hasText("Original request handoff"), false);
    const savedReport = await reopened.download("Download investigation", reportFilename(report), report.bytes);
    const savedWitness = await reopened.download("Download Agent Witness", sessionId + "-witness.json", witness.bytes, 1);
    assert.deepEqual(posts, [refusalId, requestId].map(request_id =>
      ({ request_id, owner_id: ownerId, mode: session.mode })));
    assert.equal(fixture.requests.filter(call => call.method === "POST").length, 2);
    assert.equal(fixture.aborted.filter(call => call.method === "POST").length, 1);
    assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
    await browser.close();
    await fixture.close();
    const checks = [savedReport, savedWitness].map((file, index) => run(python,
      ["-B", "-m", module, file, "--expected-sha256", [report.hash, witness.hash][index]]));
    for (const check of checks) {
      assert.equal(check.exit, 0, check.stderr);
      const result = JSON.parse(check.stdout);
      assert.equal(result.status, "VERIFIED_ANCHORED");
      assert.equal(result.session_id, sessionId);
    }
    const wrong = run(python, ["-B", "-m", module, savedReport, "--expected-sha256", witness.hash]);
    assert.equal(wrong.exit, 3);
    assert.equal(JSON.parse(wrong.stdout).reason, "WITNESS_DIGEST");
    for (const held of [report, witness, other]) {
      const again = await readEvidence(held.file);
      assert.equal(again.hash, held.hash);
      assert.equal(again.mtime, held.mtime);
    }
    await writeFile(join(scratch, "terminal-summary.json"),
      JSON.stringify({ summary: receivedSummary, session: sessionId, request: requestId, owner: ownerId,
        provider: 0, serviceStopped: true }, null, 2));
    const getRequests = fixture.requests.filter(call => call.method === "GET").length;
    t.diagnostic("RPF-231 " + JSON.stringify({ browser: browser.product, provider: 0, preflight, canceledCheck: true,
      postRequests: posts.length, getRequests, refusalReadbackSeparate, storageDenied, report: report.hash, witness: witness.hash }));
    t.diagnostic("RPF-233 " + JSON.stringify({ browser: browser.product, provider: 0, parts,
      postRequests: posts.length, getRequests, readOnlyRecovery: true, storageDenied,
      downloads: checks.map(check => check.exit), report: report.hash, witness: witness.hash, wrongDigestExit: wrong.exit }));
    t.diagnostic("RPF-234 " + JSON.stringify({ browser: browser.product, provider: 0, boundTerminalCommands: true,
      request: requestId, refused: refusalId, owner: ownerId }));
    t.diagnostic("RPF-235 " + JSON.stringify({ browser: browser.product, provider: 0, copiedOriginalWitnessCommand: true,
      request: requestId, refused: refusalId, owner: ownerId }));
    t.diagnostic("RPF-236 " + JSON.stringify({ browser: browser.product, provider: 0, copiedHistoricalInvestigation: true,
      request: requestId, refused: refusalId, owner: ownerId }));
    assert.ok(Object.values(parts).every(Boolean), "context was lost from the request handoff");
    assert.ok(preflight.every(row => row.noRequest && row.explained && row.checking && row.confirmationLocked));
    assert.equal(refusalReadbackSeparate, true);
  });

async function startAdmissionGateway(t, python, scratch) {
  const script = fileURLToPath(new URL("rpf209_evidence_fixture.py", import.meta.url));
  const child = spawn(python, ["-I", "-S", "-B", script, scratch, "race"],
    { cwd: root, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
  let stderr = "";
  child.stderr.setEncoding("utf8").on("data", chunk => { stderr += chunk; });
  const exited = new Promise(resolve => {
    child.once("error", error => { stderr += String(error); resolve(-1); });
    child.once("close", resolve);
  });
  const lines = createInterface({ input: child.stdout, crlfDelay: Infinity })[Symbol.asyncIterator]();
  async function readControl() {
    const record = await Promise.race([lines.next(), delay(8000, null, { ref: false })]);
    assert.ok(record?.value, "Gateway fixture did not respond: " + stderr);
    return JSON.parse(record.value);
  }
  let closed = false;
  async function close() {
    if (closed) return;
    closed = true;
    child.stdin.end();
    const exit = await Promise.race([exited, delay(6500, null, { ref: false })]);
    if (exit === null) {
      child.kill();
      await exited;
    }
    return exit;
  }
  t.after(close);
  const { owner, port } = await readControl();
  assert.match(owner, /^[a-f0-9]{32}$/);
  assert.ok(Number.isInteger(port) && port > 0 && port <= 65535);
  function call(path, body) {
    const headers = { Authorization: "Bearer " + "a".repeat(64) };
    if (body) Object.assign(headers, {
      "Content-Type": "application/json", "Content-Length": body.length, Origin: "http://127.0.0.1:4187",
    });
    return new Promise((resolve, reject) => {
      const request = httpRequest({ host: "127.0.0.1", port, path, headers, agent: false,
        method: body ? "POST" : "GET", signal: AbortSignal.timeout(7000) }, response => {
        const chunks = [];
        response.on("data", chunk => chunks.push(chunk));
        response.on("error", reject);
        response.on("end", () => resolve({
          status: response.statusCode, body: Buffer.concat(chunks), hash: response.headers["x-witness-sha256"],
        }));
      });
      request.on("error", reject);
      request.end(body);
    }).then(reply => {
      if (reply.hash) assert.equal(digest(reply.body), reply.hash);
      return reply;
    });
  }
  return { owner, call, readControl, snapshot: () => child.stdin.write("snapshot\n"),
    close: async () => assert.equal(await close(), 0, stderr) };
}

test("two admitted preflight checks keep a refused request separate from a saved session",
  { timeout: 90000 }, async t => {
    const { build, scratch, downloads } = await browserScratch("rpf-212");
    const python = executable("RPF209_PYTHON");
    const gateway = await startAdmissionGateway(t, python, scratch);
    const capPath = api + "/capability";
    const postPath = api + "/session";
    const requestPath = id => api + "/request/" + id;
    const requests = ["rpf232-first-request", "rpf232-second-request"];
    const posts = [];
    const preflights = [];
    const relayErrors = [];
    async function relay(path, body) {
      try {
        return await gateway.call(path, body);
      } catch (error) {
        relayErrors.push({ path, error: String(error) });
        return { status: 503, body: Buffer.from('{"error":"FIXTURE_RELAY_FAILED"}') };
      }
    }
    let barrier = null;
    let wrongDirectory = false;
    const fixture = await serveFixture(t, build, {
      async get(path) {
        assert.ok(path === capPath || /^\/(session|request|investigation|witness)\/[A-Za-z0-9_-]{8,80}$/.test(path.slice(api.length)));
        const reply = await relay(path);
        if (path === capPath && wrongDirectory) {
          const cap = JSON.parse(reply.body);
          return { body: Buffer.from(JSON.stringify({ ...cap, instance: "0".repeat(32) })) };
        }
        const waiting = barrier;
        if (path === capPath && waiting) {
          preflights.push(JSON.parse(reply.body));
          if (preflights.length === 2) {
            barrier = null;
            waiting.resolve();
          }
          await waiting.promise;
        }
        return reply;
      },
    }, async (request, response) => {
      const chunks = [];
      let length = 0;
      for await (const chunk of request) {
        length += chunk.length;
        assert.ok(length <= 4096);
        chunks.push(chunk);
      }
      const body = Buffer.concat(chunks);
      const input = JSON.parse(body);
      assert.deepEqual(input, { mode: "OFFLINE_REFERENCE_AGENT", request_id: input.request_id, owner_id: gateway.owner });
      assert.ok(requests.includes(input.request_id));
      assert.ok(!posts.some(item => item.request === input.request_id), "each explicit submit crosses the gateway once");
      const call = { request: input.request_id, status: 0 };
      posts.push(call);
      const reply = await relay(postPath, body);
      call.status = reply.status;
      response.writeHead(reply.status, { "Content-Type": "application/json", "Content-Length": reply.body.length });
      response.end(reply.body);
    });
    const one = await evidenceBrowser(t, executable("RPF209_BROWSER"), scratch, downloads, fixture);
    const { browser, events } = one;
    const { browserContextId } = await browser.send("Target.createBrowserContext");
    await browser.send("Browser.setDownloadBehavior", { browserContextId, behavior: "allowAndName",
      downloadPath: downloads, eventsEnabled: true });
    const peer = await browser.openPage(browserContextId);
    const two = evidencePage(peer.page, events, fixture, downloads);
    await two.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 850, deviceScaleFactor: 1, mobile: false });
    const tabs = new Map([[requests[0], one], [requests[1], two]]);
    const startAddress = fixture.origin + route;
    const bound = (key, id) => startAddress + "?" + new URLSearchParams({ [key]: id, owner: gateway.owner });
    const button = ".competition-agent button";
    const marker = "runproof-competition-agent-pending:" + gateway.owner;
    const markerOf = tab => tab.evaluate("localStorage.getItem(" + JSON.stringify(marker) + ")");
    const choice = "View this directory's latest session in a new tab";
    const linkFor = tab => tab.evaluate("Array.from(document.querySelectorAll('#ca-request-recovery a')).find(a=>a.textContent==="
      + JSON.stringify(choice) + ")?.href ?? null");
    const getCalls = offset => fixture.requests.slice(offset).map(call => [call.method, call.path]);
    for (const [request, tab] of tabs) {
      await tab.visit(startAddress);
      await until("both directories were idle", () =>
        tab.evaluate("!!document.querySelector('.competition-agent input[type=checkbox]:enabled')"));
      await tab.evaluate("Object.defineProperty(crypto,'randomUUID',{value:()=>" + JSON.stringify(request) + "});true");
      await tab.click(".competition-agent label", "Confirm one local experiment");
    }
    barrier = Promise.withResolvers();
    await Promise.all([one, two].map(tab => tab.click(button, "Run controlled Agent experiment")));
    await until("both gateway replies", () => posts.length === 2 && posts.every(item => item.status));
    assert.deepEqual(relayErrors, []);
    const [admitted, denied] = posts.toSorted((left, right) => left.status - right.status);
    assert.deepEqual([admitted.status, denied.status], [200, 409]);
    assert.deepEqual(preflights.map(cap => [cap.instance, cap.remaining, cap.latest]), [[gateway.owner, 1, null], [gateway.owner, 1, null]]);
    gateway.snapshot();
    const proof = await gateway.readControl();
    assert.deepEqual(proof, { session: proof.session, request: admitted.request, owner: gateway.owner, receipts: [1, 1], provider: 0 });
    const [report, witness] = await Promise.all(["report", "witness"].map(kind => readEvidence(join(scratch, "race-" + kind + ".json"))));
    const winner = tabs.get(admitted.request);
    const origin = tabs.get(denied.request);
    await until("accepted session appeared", () => winner.hasText(report.hash));
    await until("refused request stayed visible independently", async () =>
      await origin.hasText("The gateway rejected this submission.") && await origin.hasText("RECONCILE_REQUIRED"));
    assert.equal(await origin.evaluate("location.href"), bound("request", denied.request));
    assert.equal(await markerOf(origin), denied.request);
    assert.equal(await markerOf(winner), null);
    assert.equal(await origin.hasText("Download investigation"), false);
    const ownLink = await linkFor(origin);
    const ownRefresh = fixture.requests.length;
    await origin.click(button, "Refresh read-only results");
    await until("refused page refreshed the exact request", () => origin.hasText("RECONCILE_REQUIRED"));
    assert.deepEqual(getCalls(ownRefresh), [["GET", capPath], ["GET", requestPath(denied.request)]]);

    const rejectContext = origin === one ? undefined : browserContextId;
    const defaultTarget = await browser.openPage(rejectContext);
    const landing = evidencePage(defaultTarget.page, events, fixture, downloads);
    await landing.page("Emulation.setDeviceMetricsOverride", { width: 390, height: 850, deviceScaleFactor: 1, mobile: false });
    const defaultStart = fixture.requests.length;
    await landing.visit(startAddress);
    await until("default page chose the pending request", () => landing.hasText("RECONCILE_REQUIRED"));
    assert.deepEqual(getCalls(defaultStart), [["GET", capPath], ["GET", requestPath(denied.request)]]);
    assert.equal(await markerOf(landing), denied.request);
    assert.equal(await landing.hasText("Download investigation"), false);
    const latestLink = await linkFor(landing);
    const expected = bound("session", proof.session);
    const inspectStart = fixture.requests.length;
    let separate;
    if (latestLink) {
      assert.equal(latestLink, expected);
      assert.ok(await landing.evaluate("document.documentElement.scrollWidth <= innerWidth"));
      await landing.click("#ca-request-recovery a", choice);
      const target = await until("the directory-bound session opened in a fresh tab", async () => {
        const { targetInfos } = await browser.send("Target.getTargets");
        return targetInfos.find(info => info.type === "page" && info.url === expected);
      });
      const { sessionId } = await browser.send("Target.attachToTarget", { targetId: target.targetId, flatten: true });
      separate = evidencePage((method, params) => browser.send(method, params, sessionId), events, fixture, downloads);
    } else {
      const target = await browser.openPage(rejectContext);
      separate = evidencePage(target.page, events, fixture, downloads);
      await separate.visit(expected);
    }
    await until("the separate saved session had its verified report", () => separate.hasText(report.hash));
    assert.deepEqual(getCalls(inspectStart), [
      ["GET", capPath], ["GET", api + "/session/" + proof.session], ["GET", api + "/investigation/" + proof.session],
    ]);
    assert.equal(await separate.evaluate("location.href"), expected);
    assert.equal(await separate.hasText("The gateway rejected this submission."), false);
    assert.equal(await landing.evaluate("location.href"), startAddress);
    assert.equal(await landing.hasText("Keep the original request"), true);
    assert.equal(await markerOf(landing), denied.request);
    assert.equal(await markerOf(separate), denied.request);

    const saved = [];
    for (const [view, tab] of [["accepted", winner], ["selected", separate]]) {
      saved.push([await tab.download("Download investigation", reportFilename(report), report.bytes, 0, view + "-report.json"), report]);
      saved.push([await tab.download("Download Agent Witness", proof.session + "-witness.json", witness.bytes, 1,
        view + "-witness.json"), witness]);
    }
    const reopenStart = fixture.requests.length;
    await landing.visit(startAddress);
    await until("reopening still looked up the unconfirmed request", () => landing.hasText("RECONCILE_REQUIRED"));
    assert.deepEqual(getCalls(reopenStart), [["GET", capPath], ["GET", requestPath(denied.request)]]);
    assert.equal(await markerOf(landing), denied.request);

    wrongDirectory = true;
    const mismatch = await browser.openPage(rejectContext);
    const other = evidencePage(mismatch.page, events, fixture, downloads);
    for (const address of [expected, bound("request", denied.request)]) {
      const now = fixture.requests.length;
      await other.visit(address);
      await until("a different directory cannot supply these records", () => other.hasText("HANDOFF_OWNER_MISMATCH"));
      assert.deepEqual(getCalls(now), [["GET", capPath]]);
      assert.equal(await other.hasText("Download investigation"), false);
      assert.equal(await linkFor(other), null);
    }
    assert.deepEqual(events.filter(event => event.method === "ExternalRequest"), []);
    assert.deepEqual(relayErrors, []);
    assert.equal(fixture.requests.filter(call => call.method === "POST").length, 2);
    await browser.close();
    await fixture.close();
    await gateway.close();
    assert.deepEqual(await gateway.readControl(), { unchanged: true });
    const checks = saved.map(([file, evidence]) => run(python, ["-B", "-m", module, file, "--expected-sha256", evidence.hash]));
    for (const check of checks) {
      assert.equal(check.exit, 0, check.stderr);
      const result = JSON.parse(check.stdout);
      assert.equal(result.status, "VERIFIED_ANCHORED");
      assert.equal(result.session_id, proof.session);
    }
    const wrong = run(python, ["-B", "-m", module, saved[2][0], "--expected-sha256", witness.hash]);
    assert.equal(wrong.exit, 3);
    assert.equal(JSON.parse(wrong.stdout).reason, "WITNESS_DIGEST");
    for (const held of [report, witness]) {
      const again = await readEvidence(held.file);
      assert.equal(again.hash, held.hash);
      assert.equal(again.mtime, held.mtime);
    }
    t.diagnostic("RPF-232 " + JSON.stringify({ browser: browser.product, provider: proof.provider,
      statuses: [admitted.status, denied.status], receipts: proof.receipts,
      accepted: admitted.request, pending: denied.request, session: proof.session, owner: gateway.owner,
      postRequests: posts.length, getRequests: fixture.requests.filter(call => call.method === "GET").length,
      offeredInOrigin: ownLink === expected, offeredInDefault: latestLink === expected,
      pendingPreserved: true, wrongDirectoryGets: 2, downloads: checks.map(check => check.exit),
      report: report.hash, witness: witness.hash, wrongDigestExit: wrong.exit }));
    assert.equal(ownLink, expected);
    assert.equal(latestLink, expected);
  });
