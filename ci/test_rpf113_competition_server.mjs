import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import http from "node:http";
import { once } from "node:events";
import { createConnection } from "node:net";
import { test } from "node:test";
import serverModule from "../demo/competition-bundle/competition-server.cjs";
import { committedFiles } from "../demo/competition-bundle/committed-files.mjs";

const sampleCommit = "a".repeat(40);

function batchFixture(blobs) {
  const headers = blobs.map(data => {
    const id = createHash("sha1").update("blob " + data.length + "\0").update(data).digest("hex");
    return id + " blob " + data.length + "\n";
  });
  const batch = Buffer.concat(blobs.flatMap((data, i) => [Buffer.from(headers[i]), data, Buffer.from("\n")]));
  return { list: Buffer.from(headers.join("")), batch };
}

test("bundle source reads pin one commit and retain binary, empty and repeated inputs", () => {
  const blobs = [Buffer.from([0, 255, 13, 10, 42]), Buffer.alloc(0)];
  const { list, batch } = batchFixture(blobs);
  const names = ["web/src/example.png", "runtime/empty.py"];
  const calls = [];
  const files = committedFiles(sampleCommit, [...names, names[0]], (exe, args, options) => {
    assert.equal(exe, "git");
    calls.push(args);
    if (args[1] === "--batch-check") {
      assert.equal(options.input, names.map(p => sampleCommit + ":" + p + "\n").join(""));
      return list;
    }
    assert.equal(options.input, list.toString().trim().split("\n").map(row => row.slice(0, 40) + "\n").join(""));
    assert.equal(options.maxBuffer, batch.length);
    return batch;
  });
  assert.deepEqual(calls, [["cat-file", "--batch-check"], ["cat-file", "--batch"]]);
  assert.deepEqual([...files.keys()], names);
  assert.deepEqual([...files.values()], blobs);
  assert.equal(committedFiles(sampleCommit, [], () => assert.fail()).size, 0);
});

test("bundle source refuses unknown, oversized, truncated, reordered and changed objects", () => {
  const { list, batch } = batchFixture([Buffer.from("a"), Buffer.from("b")]);
  const check = (meta, data, reason) => assert.throws(() => committedFiles(sampleCommit, ["first", "second"],
    (_, args) => args[1] === "--batch-check" ? meta : data), reason);
  check(Buffer.from("first missing\nsecond missing\n"), null, /MISSING_SOURCE_BLOB/);
  check(Buffer.from(list.toString().replace("blob 1", "blob 4194305")), null, /SOURCE_FILE_TOO_LARGE/);
  check(list.subarray(1, -1), null, /INCOMPLETE_SOURCE_LIST/);
  check(list, batch.subarray(0, -1), /INCOMPLETE_SOURCE_BATCH/);
  check(list, Buffer.concat([batch.subarray(batch.length / 2), batch.subarray(0, batch.length / 2)]), /SOURCE_BATCH_ORDER/);
  const changed = Buffer.from(batch);
  changed[changed.length - 2] ^= 1;
  check(list, changed, /SOURCE_OBJECT_MISMATCH/);
  for (const path of ["../outside", "/absolute", "one\ntwo", "one:two", "a\\b"]) {
    assert.throws(() => committedFiles(sampleCommit, [path], () => assert.fail()), /INVALID_SOURCE_PATH/);
  }
});

test("bundle source splits large responses without changing either file", () => {
  const blobs = [Buffer.alloc(2 * 1024 * 1024, 1), Buffer.alloc(2 * 1024 * 1024, 2)];
  const groups = blobs.map(blob => batchFixture([blob]));
  let calls = 0;
  const files = committedFiles(sampleCommit, ["a", "b"], (_, args) =>
    args[1] === "--batch-check" ? Buffer.concat(groups.map(g => g.list)) : groups[calls++].batch);
  assert.equal(calls, 2);
  assert.deepEqual([...files.values()], blobs);
});

function send(server, path, { method = "GET", headers = {}, body } = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request({
      hostname: "127.0.0.1", port: server.address().port, path, method, agent: false,
      headers: { Host: "127.0.0.1:4187", ...headers }, signal: AbortSignal.timeout(3000),
    }, async res => {
      try {
        const chunks = [];
        for await (const chunk of res) chunks.push(chunk);
        resolve({ status: res.statusCode, text: Buffer.concat(chunks).toString(), headers: res.headers });
      } catch (error) {
        reject(error);
      }
    });
    req.on("error", reject);
    req.end(body);
  });
}

test("static routing and API admission reject unexpected inputs without a Gateway", async () => {
  const token = "a".repeat(64);
  const server = serverModule.createServer(new Map([
    ["index.html", Buffer.from("<html>public</html>")],
    ["assets/main-A1.js", Buffer.from("/* public */")],
  ]), token);
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const validOrigin = "http://127.0.0.1:4187";
  const request = (path, options) => send(server, path, options);
  try {
    for (const [path, status] of [
      ["/effectwitness/live-local?session=" + "a".repeat(32), 200], ["/assets/main-A1.js", 200],
      ["/executions", 404], ["/version-bisects", 404], ["/failure-intelligence/clusters", 404],
      ["/statistical-evaluations/" + "x".repeat(129), 404], ["/statistical-comparisons/one/nested", 404],
      ["/api", 404], ["/runtime/runproof_runtime/__init__.py", 404], ["/.local/ledger.sqlite", 404],
      ["/start.ps1", 404], ["/assets/../start.ps1", 400], ["/assets/%2e%2e/start.ps1", 400],
      ["/assets/%256d.js", 400], ["/effectwitness-product-api/not-routed", 404],
    ]) assert.equal((await request(path)).status, status, path);
    for (const path of [
      "/statistical-evaluations/statistical-evaluation-rpf18-evidence-poor",
      "/statistical-comparisons/statistical-comparison-rpf18-baseline-vs-stable",
      "/failure-intelligence/clusters/failure-cluster-123", "/version-bisects/version-bisect-123",
    ]) {
      const response = await request(path);
      assert.equal(response.status, 200, path);
      assert.equal(response.text, "<html>public</html>");
      assert.equal((await request(path, { method: "POST" })).status, 405);
    }
    assert.equal((await request("/", { headers: { Host: "localhost:4187" } })).status, 403);
    assert.equal((await request("/", { method: "POST" })).status, 405);
    assert.equal((await request("/", { method: "PUT" })).status, 405);
    const options = { method: "POST", body: "{}", headers: { "Content-Type": "application/json", "Content-Length": 2 } };
    const route = "/effectwitness-product-api/session";
    assert.equal((await request(route, options)).status, 403);
    assert.equal((await request(route, { ...options, headers: { ...options.headers, Origin: "http://example.invalid" } })).status, 403);
    assert.equal((await request(route, { ...options, headers: { ...options.headers, Origin: validOrigin,
      "Content-Type": "text/plain" } })).status, 400);
    const staticPage = await request("/");
    assert(!staticPage.text.includes(token));
    assert(!JSON.stringify(staticPage.headers).includes(token));
  } finally {
    server.closeAllConnections();
    await new Promise((resolve, reject) => server.close(err => err ? reject(err) : resolve()));
  }
});

async function gatewayProxy(t) {
  const accepted = [];
  const upstream = http.createServer(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    accepted.push({ method: request.method, route: request.url, body: Buffer.concat(chunks) });
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end('{"status":"ok"}');
  });
  const proxy = serverModule.createServer(new Map(), "a".repeat(64));
  t.after(() => Promise.all([proxy, upstream].map(server => {
    server.closeAllConnections();
    return new Promise(resolve => server.close(resolve));
  })));
  upstream.listen(0, "127.0.0.1");
  proxy.listen(0, "127.0.0.1");
  await Promise.all([once(upstream, "listening"), once(proxy, "listening")]);

  const dial = http.request;
  const forwarded = [];
  t.mock.method(http, "request", (options, ...args) => {
    if (options.port !== 8780) return dial(options, ...args);
    assert.equal(options.hostname, "127.0.0.1");
    forwarded.push({ method: options.method, route: options.path });
    return dial({ ...options, port: upstream.address().port }, ...args);
  });
  return { proxy, forwarded, accepted };
}

const sessionRoute = "/effectwitness-product-api/session";
const submission = Buffer.from(JSON.stringify({ mode: "OFFLINE_REFERENCE_AGENT", request_id: "upload-test" }));
const uploadHeaders = {
  Origin: "http://127.0.0.1:4187", "Content-Type": "application/json", "Content-Length": submission.length,
};

test("inquiry verification is isolated, local and bounded", async t => {
  const calls = [];
  const server = serverModule.createServer(new Map(), "c".repeat(64), () => assert.fail("wrong verifier"),
    undefined, async body => {
      calls.push(body);
      return Buffer.from('{"status":"RECOMPUTED"}');
    });
  t.after(() => new Promise(resolve => server.close(resolve)));
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const route = "/effectwitness-product-api/inquiry/verify";
  const post = (body, headers) => send(server, route, { method: "POST", body,
    headers: { ...uploadHeaders, "Content-Length": body.length, ...headers } });
  assert.equal((await post(submission, { Origin: "https://example.invalid" })).status, 403);
  // The handler rejects the declared size before reading a large body. Keep HTTP open for
  // that reply so closing an in-flight upload on Windows cannot race the 413 at the client.
  const denied = await post(Buffer.alloc(540001), { Connection: "keep-alive" });
  assert.equal(denied.status, 413);
  assert.deepEqual(JSON.parse(denied.text), { error: "BODY_LIMIT" });
  assert.equal((await send(server, route)).status, 405);
  assert.deepEqual(calls, []);
  const valid = Buffer.from(JSON.stringify({ op: "recorded", case: "missing", group: "primary" }));
  const atLimit = Buffer.alloc(540000, " ");
  valid.copy(atLimit);
  assert.equal((await post(atLimit)).status, 200);
  assert.equal((await post(valid)).status, 200);
  assert.deepEqual(calls, [atLimit, valid]);
});

test("the proxy uses the configured loopback gateway port", async t => {
  const token = "b".repeat(64);
  for (const bad of ["0", "65536", "localhost", "8780.0"]) {
    assert.throws(() => serverModule.createServer(new Map(), token, undefined, bad), /GATEWAY_PORT_INVALID/);
  }
  let observed;
  const upstream = http.createServer((request, response) => {
    observed = request.headers;
    response.end('{"status":"ready"}');
  });
  t.after(() => new Promise(resolve => upstream.close(resolve)));
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  const proxy = serverModule.createServer(new Map(), token, undefined, String(upstream.address().port));
  t.after(() => new Promise(resolve => proxy.close(resolve)));
  proxy.listen(0, "127.0.0.1");
  await once(proxy, "listening");
  const reply = await send(proxy, "/effectwitness-product-api/capability");
  assert.deepEqual([reply.status, JSON.parse(reply.text)], [200, { status: "ready" }]);
  assert.equal(observed.host, "127.0.0.1:" + upstream.address().port);
  assert.equal(observed.origin, "http://127.0.0.1:4187");
  assert.equal(observed.authorization, "Bearer " + token);
});

test("the ConfigCenter proof route uses its own bounded local verifier", async t => {
  const calls = [];
  const settings = [];
  const server = serverModule.createServer(new Map(), "a".repeat(64), async (body, signal, explain) => {
    settings.push(explain);
    calls.push(body);
    return Buffer.from('{"status":"NEEDS_REVIEW"}');
  });
  t.after(() => {
    server.closeAllConnections();
    return new Promise(resolve => server.close(resolve));
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const route = "/effectwitness-product-api/config-save/verify";
  const bytes = Buffer.alloc(90000, " ");
  const post = (body, headers) => send(server, route, {
    method: "POST", body, headers: { ...uploadHeaders, "Content-Length": body.length, ...headers },
  });
  assert.equal((await post(submission, { Origin: "https://example.invalid" })).status, 403);
  assert.equal((await send(server, route)).status, 405);
  assert.equal((await post(Buffer.concat([bytes, Buffer.from(" ")]))).status, 413);
  assert.deepEqual(calls, []);
  const accepted = await post(bytes);
  assert.equal(accepted.status, 200);
  assert.equal(accepted.headers["cache-control"], "no-store");
  assert.deepEqual(calls, [bytes]);
  assert.equal((await post(bytes, { "X-RunProof-Settings": "v1" })).status, 200);
  assert.equal((await post(bytes, { "X-RunProof-Settings": "unsupported" })).status, 200);
  assert.deepEqual(settings, [false, true, false]);
  assert.deepEqual(calls, [bytes, bytes, bytes]);
});

test("the proxy rejects an oversized body and forwards a complete body at the limit", async t => {
  const { proxy, forwarded, accepted } = await gatewayProxy(t);
  const valid = Buffer.alloc(4096, " ");
  submission.copy(valid);
  const oversized = Buffer.concat([valid, Buffer.from(" ")]);
  const denied = await send(proxy, sessionRoute, {
    method: "POST", headers: { ...uploadHeaders, "Content-Length": oversized.length }, body: oversized,
  });
  assert.equal(denied.status, 413);
  assert.deepEqual(JSON.parse(denied.text), { error: "BODY_LIMIT" });
  assert.deepEqual(forwarded, []);
  assert.deepEqual(accepted, []);

  const next = await send(proxy, sessionRoute, {
    method: "POST", headers: { ...uploadHeaders, "Content-Length": valid.length }, body: valid,
  });
  assert.equal(next.status, 200);
  assert.deepEqual(forwarded, [{ method: "POST", route: sessionRoute }]);
  assert.deepEqual(accepted, [{ method: "POST", route: sessionRoute, body: valid }]);
});

test("a cancelled upload never reaches the Gateway and the next complete request does", { timeout: 8000 }, async t => {
  const { proxy, forwarded, accepted } = await gatewayProxy(t);
  const arrived = once(proxy, "request");
  const upload = http.request({
    hostname: "127.0.0.1", port: proxy.address().port, path: sessionRoute, method: "POST", agent: false,
    headers: { ...uploadHeaders, Host: "127.0.0.1:4187" }, signal: AbortSignal.timeout(3000),
  });
  upload.on("error", () => {});
  const clientClosed = new Promise(resolve => upload.once("close", resolve));
  upload.write(submission.subarray(0, Math.floor(submission.length / 2)));
  const [incoming] = await arrived;
  const serverSocketClosed = new Promise(resolve => incoming.socket.once("close", resolve));
  upload.destroy();
  await Promise.all([clientClosed, serverSocketClosed]);
  assert.deepEqual(forwarded, []);
  assert.deepEqual(accepted, []);

  const next = await send(proxy, sessionRoute, { method: "POST", headers: uploadHeaders, body: submission });
  assert.equal(next.status, 200);
  assert.equal(next.text, '{"status":"ok"}');
  assert.deepEqual(forwarded, [{ method: "POST", route: sessionRoute }]);
  assert.deepEqual(accepted, [{ method: "POST", route: sessionRoute, body: submission }]);
});

test("a stalled upload expires locally and the next complete request reaches the Gateway", { timeout: 18000 }, async t => {
  const { proxy, forwarded, accepted } = await gatewayProxy(t);
  const signal = AbortSignal.timeout(14000);
  const serverClosed = once(proxy, "request", { signal }).then(([incoming]) =>
    new Promise(resolve => incoming.socket.once("close", resolve)));
  const upload = http.request({
    hostname: "127.0.0.1", port: proxy.address().port, path: sessionRoute, method: "POST", agent: false,
    headers: { ...uploadHeaders, Host: "127.0.0.1:4187" }, signal,
  });
  const response = once(upload, "response", { signal }).then(async ([reply]) => {
    const end = once(reply, "end", { signal });
    reply.resume();
    await end;
    return reply;
  });
  const clientClosed = new Promise(resolve => upload.once("close", resolve));
  upload.write(submission.subarray(0, Math.floor(submission.length / 2)));
  const [reply] = await Promise.all([response, serverClosed, clientClosed]);
  assert.equal(reply.statusCode, 408);
  assert.deepEqual(forwarded, []);
  assert.deepEqual(accepted, []);

  const next = await send(proxy, sessionRoute, { method: "POST", headers: uploadHeaders, body: submission });
  assert.equal(next.status, 200);
  assert.equal(next.text, '{"status":"ok"}');
  assert.deepEqual(forwarded, [{ method: "POST", route: sessionRoute }]);
  assert.deepEqual(accepted, [{ method: "POST", route: sessionRoute, body: submission }]);
});

test("the proxy rejects invalid or unadmitted uploads before forwarding a valid request", { timeout: 12000 }, async t => {
  const { proxy, forwarded, accepted } = await gatewayProxy(t);

  // A normal HTTP client adds framing for empty POSTs. Send one request with the exact headers.
  async function upload(headers, { origin = uploadHeaders.Origin, body = "", halfClose = false } = {}) {
    const socket = createConnection({
      host: "127.0.0.1", port: proxy.address().port, signal: AbortSignal.timeout(3000),
    });
    try {
      await once(socket, "connect");
      const request = [
        `POST ${sessionRoute} HTTP/1.1`, "Host: 127.0.0.1:4187", "Connection: close",
        `Origin: ${origin}`, "Content-Type: application/json", ...headers, "", body,
      ].join("\r\n");
      if (halfClose) socket.end(request);
      else socket.write(request);
      const chunks = [];
      for await (const bytes of socket) chunks.push(bytes);
      const [head, text] = Buffer.concat(chunks).toString().split("\r\n\r\n", 2);
      return { status: Number(/^HTTP\/1\.1 (\d{3})\b/.exec(head)?.[1]), text };
    } finally {
      socket.destroy();
    }
  }

  const framing = [
    ["missing length", [], "INVALID_BODY"],
    ["negative length", ["Content-Length: -1"], null],
    ["empty body", ["Content-Length: 0"], "INVALID_BODY"],
    ["oversized declaration", ["Content-Length: 99999999999999999999"], null],
    ["repeated length", ["Content-Length: 1", "Content-Length: 1"], null],
    ["unsupported transfer framing", ["Transfer-Encoding: chunked"], "INVALID_BODY"],
  ];
  for (const [label, headers, reason] of framing) {
    const reply = await upload(headers);
    assert.equal(reply.status, 400, label);
    if (reason) assert.deepEqual(JSON.parse(reply.text), { error: reason }, label);
  }

  const length = [`Content-Length: ${submission.length}`];
  for (const halfClose of [false, true]) {
    const reply = await upload(length, { origin: "http://127.0.0.1:4185", body: "{", halfClose });
    assert.equal(reply.status, 403);
    assert.deepEqual(JSON.parse(reply.text), { error: "ORIGIN_REJECTED" });
  }
  assert.equal((await upload(length, { body: "{", halfClose: true })).status, 400);
  assert.deepEqual(forwarded, []);
  assert.deepEqual(accepted, []);

  const next = await send(proxy, sessionRoute, { method: "POST", headers: uploadHeaders, body: submission });
  assert.equal(next.status, 200);
  assert.deepEqual(forwarded, [{ method: "POST", route: sessionRoute }]);
  assert.deepEqual(accepted, [{ method: "POST", route: sessionRoute, body: submission }]);
});
