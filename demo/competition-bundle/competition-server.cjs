"use strict";

const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const { execFile } = require("node:child_process");
const { createHash } = require("node:crypto");

const origin = "http://127.0.0.1:4187";
const prefix = "/effectwitness-product-api";
const configSavePath = "/config-save/verify";
const configSaveLimit = 90000;
const inquiryPath = "/inquiry/verify";
const inquiryLimit = 540000;
const pages = new Set(["/", "/effectwitness/workbench", "/effectwitness/recorded", "/effectwitness/live-local",
  "/effectwitness/agent", "/overview", "/agents", "/runs", "/evaluations", "/failures", "/regressions",
  "/release-decisions", "/failure-intelligence", "/statistical-evaluations", "/statistical-comparisons", "/comparisons"]);
const fixtureDetails = /^\/(?:agents|runs|evaluations|failures|regressions|release-decisions|comparisons|statistical-evaluations|statistical-comparisons|failure-intelligence\/clusters|version-bisects)\/[A-Za-z0-9_.-]{1,128}$/;
const asset = /^assets\/[A-Za-z0-9_-]+\.(?:js|css|svg|png|webp|jpg|woff2)$/;
const types = {
  html: "text/html; charset=utf-8", js: "text/javascript; charset=utf-8", css: "text/css; charset=utf-8",
  svg: "image/svg+xml", png: "image/png", webp: "image/webp", jpg: "image/jpeg", woff2: "font/woff2",
};

function plainFile(root, name) {
  let file = root;
  for (const part of name.split("/")) {
    file = path.join(file, part);
    if (fs.lstatSync(file).isSymbolicLink() || fs.realpathSync.native(file) !== file) throw Error("LINKED_BUNDLE_PATH");
  }
  if (!fs.statSync(file).isFile()) throw Error("BUNDLE_FILE_REQUIRED");
  return fs.readFileSync(file);
}

function loadSite(root) {
  root = path.resolve(root);
  if (fs.realpathSync.native(root) !== root) throw Error("LINKED_BUNDLE_ROOT");
  const manifest = JSON.parse(plainFile(root, "bundle-manifest.json"));
  const site = new Map();
  for (const entry of manifest.members) {
    if (!entry.path.startsWith("site/")) continue;
    const name = entry.path.slice(5);
    if ((name !== "index.html" && !asset.test(name)) || site.has(name)) throw Error("INVALID_SITE_MEMBER");
    const bytes = plainFile(root, entry.path);
    if (bytes.length !== entry.bytes || createHash("sha256").update(bytes).digest("hex") !== entry.sha256) {
      throw Error("SITE_HASH_MISMATCH");
    }
    site.set(name, bytes);
  }
  if (!site.has("index.html") || site.size < 2) throw Error("MISSING_SITE");
  return site;
}

function single(req, name) {
  const values = req.headersDistinct[name] || [];
  return values.length === 1 ? values[0] : undefined;
}

function reply(res, status, bytes, headers = {}) {
  res.writeHead(status, {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    ...headers,
    "Content-Length": bytes.length,
  });
  res.end(bytes);
}

function error(res, status, reason) {
  reply(res, status, Buffer.from(JSON.stringify({ error: reason })), { "Content-Type": "application/json" });
}

async function readBounded(stream, max) {
  const chunks = [];
  let length = 0;
  for await (const chunk of stream) {
    length += chunk.length;
    if (length > max) throw Error("BODY_LIMIT");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks, length);
}

function gateway(route, method, token, body, port) {
  return new Promise((resolve, reject) => {
    const headers = { Host: "127.0.0.1:" + port, Origin: origin, Authorization: "Bearer " + token };
    if (method === "POST") {
      headers["Content-Type"] = "application/json";
      headers["Content-Length"] = body.length;
    }
    const upstream = http.request({
      hostname: "127.0.0.1", port, path: route, method, headers, agent: false,
      signal: AbortSignal.timeout(8000),
    }, response => {
      readBounded(response, 262144).then(bytes => resolve({ response, bytes }), reject);
    });
    upstream.on("error", reject);
    upstream.end(body);
  });
}

function offlineVerifier(python, cwd, moduleName, maxBuffer, options = []) {
  if (!path.isAbsolute(python)) throw Error("ABSOLUTE_PYTHON_REQUIRED");
  return (body, signal) => new Promise((resolve, reject) => {
    const env = Object.fromEntries(["SystemRoot", "WINDIR", "TEMP", "TMP", "PATH", "LANG"].flatMap(key =>
      process.env[key] ? [[key, process.env[key]]] : []));
    const child = execFile(python, ["-E", "-S", "-B", "-X", "utf8", "-m", moduleName, ...options],
      { cwd, env, encoding: "buffer", maxBuffer, timeout: 7500, signal, windowsHide: true },
      (error, stdout) => error ? reject(error) : resolve(stdout));
    child.stdin.on("error", () => {}); // Process failure is reported by execFile.
    child.stdin.end(body);
  });
}

function configSaveVerifier(python, cwd) {
  const name = "integrations.config_center.web_verify";
  const verify = offlineVerifier(python, cwd, name, 16 * 1024);
  const explain = offlineVerifier(python, cwd, name, 16 * 1024, ["--settings"]);
  return (body, signal, settings) => (settings ? explain : verify)(body, signal);
}

function inquiryVerifier(python, cwd) {
  return offlineVerifier(python, cwd, "integrations.openjiuwen.inquiry.web_verify", 512 * 1024);
}

function createServer(site, token, verifyConfigSave, configuredPort = process.env.RPF100_GATEWAY_PORT ?? "8780",
  verifyInquiry) {
  if (!/^[a-f0-9]{64}$/.test(token || "")) throw Error("GATEWAY_TOKEN_REQUIRED");
  if (!/^[1-9][0-9]{0,4}$/.test(configuredPort) || Number(configuredPort) > 65535) {
    throw Error("GATEWAY_PORT_INVALID");
  }
  const gatewayPort = Number(configuredPort);
  let activeVerifications = 0;
  const server = http.createServer({
    maxHeaderSize: 8192, requestTimeout: 8000, headersTimeout: 5000, connectionsCheckingInterval: 1000,
  }, async (req, res) => {
    const host = single(req, "host");
    const requestOrigin = single(req, "origin");
    const hasOrigin = Object.hasOwn(req.headersDistinct, "origin");
    if (req.socket.remoteAddress !== "127.0.0.1" || host !== "127.0.0.1:4187"
      || (hasOrigin && requestOrigin !== origin)) return error(res, 403, "ORIGIN_REJECTED");

    const [route, query] = req.url.split("?", 2);
    if (!/^\/[A-Za-z0-9_./-]*$/.test(route) || route.includes("//")
      || route.split("/").some(part => part === "." || part === "..")) return error(res, 400, "INVALID_PATH");

    const post = req.method === "POST";
    const get = req.method === "GET";
    const length = single(req, "content-length");
    const transfer = Object.hasOwn(req.headersDistinct, "transfer-encoding");
    if (route.startsWith(prefix + "/") || route === prefix) {
      const suffix = route.slice(prefix.length);
      const read = /^(?:\/capability|\/(?:session|witness|investigation)\/[a-f0-9]{32}|\/request\/[A-Za-z0-9_-]{8,80})$/.test(suffix);
      const configSave = suffix === configSavePath;
      const inquiry = suffix === inquiryPath;
      const submit = suffix === "/session" || configSave || inquiry;
      if (query !== undefined || (!read && !submit)) return error(res, 404, "NOT_FOUND");
      if (!(get && read) && !(post && submit)) return error(res, 405, "METHOD_REJECTED");
      if (post && requestOrigin !== origin) return error(res, 403, "ORIGIN_REJECTED");
      const digits = inquiry ? /^[1-9][0-9]{0,5}$/ : configSave ? /^[1-9][0-9]{0,4}$/ : /^[1-9][0-9]{0,3}$/;
      const limit = inquiry ? inquiryLimit : configSave ? configSaveLimit : 4096;
      if (transfer || (post
        ? single(req, "content-type") !== "application/json" || !digits.test(length || "")
        : length !== undefined && length !== "0")) return error(res, 400, "INVALID_BODY");
      if (post && Number(length) > limit) return error(res, 413, "BODY_LIMIT");
      try {
        const body = post ? await readBounded(req, limit) : undefined;
        if (post && body.length !== Number(length)) return error(res, 400, "INVALID_BODY");
        if (configSave || inquiry) {
          const verify = inquiry ? verifyInquiry : verifyConfigSave;
          if (!verify || activeVerifications >= 2) return error(res, 503, "VERIFIER_UNAVAILABLE");
          if (res.destroyed) return;
          const controller = new AbortController();
          const abortVerification = () => controller.abort();
          res.once("close", abortVerification);
          activeVerifications++;
          try {
            const settings = configSave && single(req, "x-runproof-settings") === "v1";
            const bytes = await verify(body, controller.signal, settings);
            if (!res.destroyed) reply(res, 200, bytes, { "Content-Type": "application/json" });
          } finally {
            activeVerifications--;
            res.off("close", abortVerification);
          }
          return;
        }
        const { response, bytes } = await gateway(route, req.method, token, body, gatewayPort);
        const headers = { "Content-Type": "application/json" };
        const hash = single(response, "x-witness-sha256");
        if ((/^\/(?:witness|investigation)\//).test(suffix) && response.statusCode === 200 && /^[a-f0-9]{64}$/.test(hash || "")) {
          headers["X-Witness-SHA256"] = hash;
          headers["Content-Disposition"] = 'attachment; filename="rpf100-witness.json"';
        }
        return reply(res, response.statusCode, bytes, headers);
      } catch {
        if (!res.destroyed) return error(res, 503, configSave ? "VERIFIER_UNAVAILABLE" : "GATEWAY_UNAVAILABLE");
      }
    }

    if (!get || transfer || (length !== undefined && length !== "0")) return error(res, 405, "METHOD_REJECTED");
    const page = pages.has(route) || fixtureDetails.test(route);
    const name = page ? "index.html" : route.slice(1);
    if (!page && !asset.test(name)) return error(res, 404, "NOT_FOUND");
    const bytes = site.get(name);
    if (!bytes) return error(res, 404, "NOT_FOUND");
    return reply(res, 200, bytes, { "Content-Type": types[name.split(".").at(-1)] });
  });
  server.setTimeout(10000, socket => socket.destroy());
  return server;
}

if (require.main === module) {
  const python = process.argv[2];
  createServer(loadSite(__dirname), process.env.RPF100_GATEWAY_TOKEN,
    python ? configSaveVerifier(python, __dirname) : undefined)
    .listen({ host: "127.0.0.1", port: 4187, exclusive: true });
}

module.exports = { configSaveVerifier, inquiryVerifier, createServer, loadSite };
