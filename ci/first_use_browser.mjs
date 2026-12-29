import assert from "node:assert/strict";

async function press(page, key) {
  const code = key === "Enter" ? 13 : 27;
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: code,
      nativeVirtualKeyCode: code, text: key === "Enter" && type === "keyDown" ? "\r" : "" });
  }
}

// No live platform. Canonical queries see a 503 and all business POSTs are forbidden.
export async function checkEntry({ visit, page, evaluate, click, events }, origin, until) {
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 830, deviceScaleFactor: 1, mobile: false });
  await page("Page.addScriptToEvaluateOnNewDocument", { source: `
    window.entryRequests = [];
    window.fetch = async (path, init) => {
      entryRequests.push([init?.method || 'GET', String(path)]);
      return new Response("{}", {status:503,headers:{"Content-Type":"application/json"}});
    };
  ` });
  const wait = text => until(text, () => evaluate("!!document.body?.innerText.includes(" + JSON.stringify(text) + ")"));
  await visit(origin + "/?request=private#unused");
  await wait("HTTP 503");
  const before = await evaluate("entryRequests");
  assert.ok(before.length && before.every(([method]) => method === "GET"));
  assert.deepEqual(await evaluate("[...document.querySelectorAll('.entry-choices a')].map(a=>a.getAttribute('href'))"),
    ["/effectwitness/workbench?view=decisions", "/effectwitness/workbench?view=series&mode=compare"]);
  await evaluate(`Object.defineProperty(crypto.subtle, "digest", {
    configurable: true, value: async () => { throw new Error("hidden policy detail"); }
  }); document.querySelector(".entry-choices a").focus(); true`);
  await press(page, "Enter");
  await wait("WEBCRYPTO_UNAVAILABLE");
  assert.equal(await evaluate("location.search+location.hash"), "?view=decisions");
  assert.equal(await evaluate("document.querySelectorAll('input[type=file], .dq-desk').length"), 0);
  assert.ok(!await evaluate("document.body.innerText.includes('hidden policy detail')"));
  await click(".locale-switcher button", "中文");
  await wait("此浏览器暂时无法核对文件");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  await evaluate("delete crypto.subtle.digest");
  await click(".entry-help button", "重新检查浏览器");
  await wait("自己作答");
  assert.ok(await evaluate("!!document.querySelector('.dq-desk')"));
  assert.deepEqual(await evaluate("entryRequests"), before);
  assert.ok(!events.some(x => x.method === "ExternalRequest" || x.method === "Runtime.exceptionThrown"));
  console.log("RPF-656 · explicit synthetic route after a 503, browser check restored, no second platform read");
}

export async function checkRequestSetup({ visit, page, evaluate, click, events }, server, until) {
  const key = "runproof-rpf100-pending-request";
  const path = server.origin + "/effectwitness/live-local";
  const wait = text => until(text, () => evaluate("!!document.body?.innerText.includes(" + JSON.stringify(text) + ")"));
  await page("Page.addScriptToEvaluateOnNewDocument", { source: `
    Object.defineProperty(crypto, "randomUUID", {configurable:true, value:undefined});
  ` });
  await page("Emulation.setDeviceMetricsOverride", { width: 390, height: 830, deviceScaleFactor: 1, mobile: false });
  await visit(path);
  const open = () => evaluate("!!document.getElementById('review-navigation')?.offsetWidth");
  await until("narrow screen shows the task", () => evaluate("!!document.querySelector('.review-menu')?.offsetWidth && document.querySelector('h1')?.getBoundingClientRect().top < 300"));
  assert.equal(await open(), false);
  await evaluate("document.querySelector('.review-menu').focus();true");
  for (const key of ["Enter", "Escape"]) {
    await press(page, key);
    await until("menu " + key, async () => (await open()) === (key === "Enter"));
  }
  assert.ok(await evaluate("document.activeElement.matches('.review-menu')"));
  const confirm = async () => {
    await until("ready for one synthetic request", () => evaluate("!!document.querySelector('.pl-confirm input:enabled')"));
    await evaluate("document.querySelector('.pl-confirm input').click();true");
    await click(".product-actions button", "Start local session");
  };
  await confirm();
  await wait("No request was sent this time");
  await wait("randomUUID");
  assert.equal(await evaluate("localStorage.getItem('" + key + "')"), null);
  assert.ok(!await evaluate("document.body.innerText.includes('RECONCILE_REQUIRED')"));
  await evaluate(`delete crypto.randomUUID;
    window.rememberBefore = Storage.prototype.setItem;
    Object.defineProperty(Storage.prototype,'setItem',{configurable:true,value(){throw Error("storage unavailable")}});
    true`);
  await confirm();
  await wait("Recovery information could not be saved");
  assert.equal(await evaluate("localStorage.getItem('" + key + "')"), null);
  await evaluate(`Object.defineProperty(Storage.prototype,'setItem',{configurable:true,value:rememberBefore});
    Object.defineProperty(crypto, "randomUUID", {value:undefined});
    localStorage.setItem('${key}','pending-on-this-machine'); true`);
  await click(".product-actions button", "Refresh readback");
  await until("prior request lookup", () => server.requests.some(r => r.path.endsWith("/request/pending-on-this-machine")));
  await wait("READBACK_UNAVAILABLE");
  assert.ok(await evaluate("document.querySelector('.pl-confirm input').disabled"));
  assert.equal(await evaluate("localStorage.getItem('" + key + "')"), "pending-on-this-machine");
  assert.ok(server.requests.every(r => r.method === "GET"));
  assert.ok(!events.some(x => x.method === "ExternalRequest" || x.method === "Runtime.exceptionThrown"));
  console.log("RPF-656 · missing request ID or storage prevented submission, old request still read");
}

export async function checkDeskSupport({ page, evaluate, click, until, at, label, text, ready, save }) {
  await page("Emulation.setDeviceMetricsOverride", { width: 320, height: 830, deviceScaleFactor: 1, mobile: false });
  const selector = '[data-item="1"]';
  const readback = () => click("#readback", "只读核对进度");
  const blocked = expected => until(expected, async () =>
    (await text("lostTitle")).includes(expected) &&
    await evaluate("!document.getElementById('lost').hidden && !document.getElementById('readback').disabled && document.querySelector('main').hidden"));
  await evaluate(`(() => {
    const send = window.fetch;
    window.deskActions = [];
    window.denyDigest = () => Object.defineProperty(crypto.subtle, "digest", {
      configurable: true, value: async () => { throw Error("unavailable") }
    });
    window.fetch = async (url, options) => {
      const op = JSON.parse(options.body).op;
      deskActions.push(op);
      const response = await send(url, options);
      if (deskActions.length === 1) {
        const data = await response.json();
        return Response.json({...data, record:data.record+" "});
      }
      if (op === "deliver") {
        denyDigest();
        await new Promise(resolve => { window.releaseDesk = resolve; });
      }
      return response;
    };
    denyDigest();
    return true;
  })()`);
  await click(selector, await label(selector));
  await blocked("浏览器无法计算文件指纹");
  assert.match(await text("lostHint"), /此次操作未发出/);
  assert.deepEqual(await evaluate("deskActions"), []);
  await evaluate("delete crypto.subtle.digest");
  await readback();
  await blocked("收到的内容与指纹不符");
  assert.equal(await text("pin"), "");
  await readback();
  assert.equal(await at(null), ready.record_sha256);
  await click(selector, await label(selector));
  await until("desk clock and held response", () => evaluate(`!!window.releaseDesk && /[1-9]\\d* s/.test(document.getElementById("busy").innerText)`));
  assert.ok(await evaluate("document.querySelectorAll('button:enabled,select:enabled').length === 0"));
  await evaluate("window.releaseDesk(); true");
  await blocked("浏览器无法计算文件指纹");
  assert.match(await text("lostHint"), /可能已经保存/);
  assert.equal(await text("commands"), "");
  await readback();
  await blocked("浏览器无法计算文件指纹");
  assert.match(await text("lostHint"), /可能已经保存/);
  assert.deepEqual(await evaluate("deskActions"), ["sync", "sync", "deliver"]);
  await click("#lang", "English");
  assert.match(await text("lostHint"), /may already have been saved/);
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  await click("#lang", "中文");
  await evaluate("delete crypto.subtle.digest");
  await readback();
  const after = await at(ready.record_sha256);
  assert.deepEqual(await evaluate("deskActions"), ["sync", "sync", "deliver", "sync"]);
  const [, record] = await save(3, after, "round-001-1");
  assert.equal(record.deliveries.length, 1);
  assert.equal(record.excluded.length, 1);
  assert.equal(record.result, null);
  assert.equal(record.observed.reads.length, 0);
  await click("#stop", "结束");
  return after;
}
