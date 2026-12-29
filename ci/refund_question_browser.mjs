import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

export async function checkQuestionStudy(t, { tab, scratch, runPython, until }) {
  const { evaluate, page, visit, events, click } = tab;
  const answer = runPython(0, "-m", "ci.test_refund_question", "--browser", join(scratch, "选单对照"));
  await visit(pathToFileURL(answer.html).href);
  await until("offline comparison", () => evaluate("document.querySelector('h1')?.innerText.includes('20 道题')"));
  assert.equal(await evaluate("document.querySelectorAll('.trials details').length"), 20);
  assert.equal(await evaluate("document.querySelector('aside code').innerText"), answer.pin);
  assert.equal(await evaluate("document.scripts.length"), 0);
  await evaluate("document.querySelectorAll('.trials details').forEach((el,i)=>el.open=i<3);true");
  assert.equal(await evaluate("new Set([...document.querySelectorAll('details[open] blockquote')].map(el=>el.textContent)).size"), 1);
  const text = () => evaluate("document.body.innerText");
  for (const word of ["当时已记账", "当时查不到，仍须停手", "当时已回滚", "无依据选单"]) assert.ok((await text()).includes(word));
  assert.equal(await evaluate("document.querySelectorAll('tbody tr').length"), 4);
  const widths = [1280, 390, 320];
  for (const width of widths) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    for (const label of ["English", "简体中文"]) {
      await click("header label", label);
      assert.ok((await text()).includes(label === "English" ? "Booking confirmed" : "当时已记账"));
      assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth + 1"), false);
      assert.equal(await evaluate("document.querySelectorAll('details[open]').length"), 3);
    }
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("Refund question study 20 cases, three replies, two languages, 1280/390/320, network 0");
}

export async function checkRefundQuestion(t, env) {
  const { tab, until, web, run, python, scratch, route, digest, api } = env;
  const { page, events, visit, evaluate, click, download } = tab;
  const runPy = args => run(python, ["-E", "-S", "-B", "-X", "utf8", ...args]);
  const wait = s => until(s, () => evaluate("document.querySelector('#rq-desk')?.innerText.includes(" + JSON.stringify(s) + ")"));
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ")?.textContent");
  const choose = async (selector, ...files) => {
    const { root } = await page("DOM.getDocument");
    const { nodeId } = await page("DOM.querySelector", { nodeId: root.nodeId, selector });
    await page("DOM.setFileInputFiles", { nodeId, files });
  };
  const change = (selector, value) => evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set.call(el, ${JSON.stringify(value)});
    el.dispatchEvent(new Event("input", {bubbles: true}));
    return el.value;
  })()`);
  const requests = () => events.filter(e => e.method === "Network.requestWillBeSent"
    && e.params.request.url === web.origin + api + "/inquiry/verify");
  const checkLayout = async name => {
    assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth + 1"), false);
    assert.deepEqual(await evaluate(`[...document.querySelectorAll('#rq-desk button, #rq-desk textarea')]
      .filter(el=>el.offsetHeight && (el.offsetHeight < 40 || el.getBoundingClientRect().right > innerWidth + 1))
      .map(el=>el.tagName + el.innerText)`), []);
    const picture = await page("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    await writeFile(join(scratch, name + ".png"), Buffer.from(picture.data, "base64"), { flag: "wx" });
  };
  await page("Network.enable");
  await page("Network.setBlockedURLs", { urls: [web.origin + api + "/capability"] });
  await visit(web.origin + route);
  await until("refund lookup button", () => evaluate("!!document.querySelector('.rq-launch:enabled')"));
  await evaluate("document.querySelector('.rq-launch').click(); true");
  await wait("Which refund");
  const note = await evaluate("document.querySelector('.rq-note').value");
  await click(".rq-layout button", "What is missing?");
  await wait("3 of 3 requests match CNY 25.00");
  assert.equal(await text(".rq-ticket"), undefined);
  await click(".rq-practice button", "R-48672950");
  await wait("A quoted receipt belongs to another request.");
  await wait("No readback.");
  await wait("Its receipt was found.");
  await checkLayout("decision");
  const before = requests().length;
  const pin = await text(".rq-ticket ~ code");
  const ticket = await download("Download original ticket", "ticket.json", pin, 0, "original.json", ".rq-ticket");
  assert.equal(JSON.parse(await readFile(ticket, "utf8")).entries[0].source.request.id, "R-48672950");
  await click(".rq-proof summary", "Save this check for the next shift");
  const check = await text(".rq-proof code");
  const file = await download("Download check", "answer.json", check, 0, "proof.json", ".rq-proof button");
  assert.equal(requests().length, before);
  const review = runPy(["-m", "demo.refund_question", "verify", "--practice", "--note", note, "--original", "R-48672950",
    "--file", file, "--expect-sha256", check]);
  assert.equal(review.exit, 2, review.stderr || review.stdout);
  assert.equal(JSON.parse(review.stdout).selected.ticket_sha256, pin);
  await click(".rq-receive", "Recheck a saved web result");
  await choose(".rq-saved input", file);
  await change(".rq-saved textarea", check);
  await change(".rq-original", "R-E02ED826");
  await click(".rq-layout button", "Recompute and compare");
  await wait("The saved check differs.");
  assert.equal(await text(".rq-ticket"), undefined);
  await change(".rq-original", "R-48672950");
  await click(".rq-layout button", "Recompute and compare");
  await wait("Saved check matches byte for byte");
  assert.equal(await text(".rq-ticket ~ code"), pin);
  assert.ok(requests().every(req => !req.params.request.postData?.includes("runproof-refund-question/v1")));
  await click(".rq-receive", "Recheck a saved web result");
  assert.equal(await text(".rq-compared"), undefined);
  await click(".rq-layout button", "Check original references");
  await wait("No readback.");
  await click(".rq-practice button", "R-E02ED826");
  await wait("Booking confirmed. Arrival unverified.");
  await wait("The only reference repeats a claim.");
  assert.notEqual(await text(".rq-ticket ~ code"), pin);
  assert.equal(await evaluate("document.querySelector('.rq-hold') === null"), true);
  await change(".rq-original", "R-48672950\nR-E02ED826");
  assert.equal(await text(".rq-ticket"), undefined);
  await click(".rq-layout button", "Check original references");
  await wait("Conflicting originals");
  assert.equal(await text(".rq-ticket"), undefined);

  // Replace an in-flight result. Even a late response from the old task must not restore the previous ticket.
  await change(".rq-original", "R-E02ED826");
  await evaluate(`(() => {
    const originalFetch = window.fetch;
    window.fetch = async (url, init) => {
      window.fetch = originalFetch;
      const response = await originalFetch(url, {...init, signal: undefined});
      await new Promise(done => { window.releaseQuestion = done; });
      return response;
    };
    document.querySelector('.rq-layout form').requestSubmit();
    return true;
  })()`);
  await until("held response", () => evaluate("typeof window.releaseQuestion === 'function'"));
  await change(".rq-note", "a new note");
  assert.equal(await evaluate("document.querySelector('.rq-original').value"), "");
  await click(".rq-layout button", "What is missing?");
  await wait("Ask for the original reference");
  await evaluate("window.releaseQuestion(); true");
  await click(".locale-switcher button", "中文");
  await wait("还缺发起人的登记");
  assert.equal(await text(".rq-ticket"), undefined);

  const fixture = runPy(["-c", [
    "from pathlib import Path",
    "import sys",
    "from ci.test_timeout_experiment import CompetitionStartupTests",
    "from ci.test_refund_origin import seal",
    "from demo.refund_question import canonical, export",
    "fixture = CompetitionStartupTests()",
    "try:",
    "    folder, pin = seal(fixture)",
    "    for n in (1, 2):",
    "        dest = Path(sys.argv[1]) / ('reply-' + str(n))",
    "        dest.mkdir()",
    "        (dest / 'ticket.json').write_bytes((folder / 'turns' / f'{n:02}' / 'events.jsonl').read_bytes())",
    "    print(canonical(export(folder, pin)).decode('ascii'))",
    "finally: fixture.doCleanups()",
  ].join("\n"), scratch]);
  assert.equal(fixture.exit, 0, fixture.stderr || fixture.stdout);
  const raw = fixture.stdout.trim(), rows = JSON.parse(raw).rows;
  const directory = join(scratch, "directory.json");
  await writeFile(directory, raw, { flag: "wx" });
  await page("Emulation.setDeviceMetricsOverride", { width: 360, height: 810, deviceScaleFactor: 1, mobile: false });
  await click(".rq-switch button", "核对自己的合成会话");
  await choose("#rq-desk input[type=file]", directory);
  await change(".rq-pin", "a".repeat(64));
  await change(".rq-note", "昨天的 25 元退款，财务说是 " + rows[0].closed_receipt);
  const calls = requests().length;
  await click(".rq-layout button", "先看还缺什么");
  await wait("文件与登记指纹不一致");
  assert.equal(requests().length, calls);
  await change(".rq-pin", digest(raw));
  await change(".rq-original", "events:" + rows[1].origin.events_sha256);
  await click(".rq-layout button", "按发起记录查单");
  await wait("交班里提到的回执属于另一笔退款");
  await wait("读不到业务结果");
  await checkLayout("session-zh");
  const actual = await download("下载原工单", "ticket.json", await text(".rq-ticket ~ code"), 0, "session.json", ".rq-ticket");
  const first = JSON.parse(await readFile(actual, "utf8")).entries[0];
  assert.deepEqual(first.origin, rows[1].origin);
  assert.deepEqual(first.source, rows[1].source);
  const own = join(scratch, "reply-2", "ticket.json"), wrong = join(scratch, "reply-1", "ticket.json");
  const start = requests().length;
  await evaluate("document.querySelector('.rq-files summary').focus(); true");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, code: "Enter", key: "Enter", windowsVirtualKeyCode: 13,
      nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : "" });
  }
  await until("pair collection opened", () => evaluate("document.querySelector('.rq-files')?.open"));
  await choose(".rq-files input", wrong, actual);
  await wait("已收 1 / 2 份原件");
  await wait("另有 1 份不符");
  await wait("请运行保管人提供事件文件");
  assert.equal(await text(".rq-copy-events"), undefined);
  await choose(".rq-files input", own, actual);
  await wait("原件收齐，保留原调查结论");
  await wait("与第 2 份相同");
  await wait("读不到业务结果");
  await wait("另有 1 份不符");
  assert.equal(await evaluate("document.querySelectorAll('.rq-files ol li').length"), 4);
  await download("保存收到的事件文件", "events.jsonl", await readFile(own), 0, "received.jsonl", ".rq-copy-events");
  await download("保存收到的原工单", "ticket.json", await readFile(actual), 0, "received.json", ".rq-copy-ticket");
  for (const width of [1280, 390, 320]) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 880, deviceScaleFactor: 1, mobile: false });
    await checkLayout("collection-zh-" + width);
    await click(".locale-switcher button", "EN");
    await wait("Pair complete. Keep the original decision.");
    await wait("1 excluded");
    await checkLayout("collection-en-" + width);
    await click(".locale-switcher button", "中文");
  }
  assert.equal(requests().length, start);
  await click(".rq-clear", "清空这批附件");
  await wait("已收 0 / 2 份原件");
  assert.equal(await text(".rq-copy-ticket"), undefined);
  // Reading may finish after the operator has already changed the request.
  await evaluate(`(() => {
    const read = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = async function() {
      File.prototype.arrayBuffer = read;
      await new Promise(done => { window.releaseRead = done; });
      return read.call(this);
    };
    return true;
  })()`);
  await choose(".rq-files input", own);
  await until("held attachment", () => evaluate("typeof window.releaseRead === 'function'"));
  await change(".rq-original", rows[0].source.request.id);
  assert.equal(await text(".rq-files"), undefined);
  await click(".rq-layout button", "按发起记录查单");
  await wait("按发起记录定位 · 第 1 笔");
  await evaluate("window.releaseRead(); true");
  await click(".rq-files summary", "从混放的附件里找这笔原件");
  await wait("已收 0 / 2 份原件");
  assert.equal(await text(".rq-copy-events"), undefined);
  t.diagnostic("RPF-621 original pair, wrong and duplicate files, exact downloads, late read, 1280/390/320");
  await click(".rq-attach", "用发起人的原工单核对");
  await choose(".rq-attached input", actual);
  await change(".rq-attached textarea", digest(await readFile(actual)));
  await click(".rq-layout button", "按发起记录查单");
  await wait("原件指向不同退款");
  assert.equal(await text(".rq-ticket"), undefined);
  await change(".rq-original", "");
  await click(".rq-layout button", "按发起记录查单");
  await wait("读不到业务结果");
  assert.equal(await text(".rq-ticket ~ code"), digest(await readFile(actual)));
  assert.ok(requests().every(req => !req.params.request.postData?.includes("runproof-handoff/v1")));
  await change(".rq-pin", "");
  assert.equal(await text(".rq-ticket"), undefined);
  assert.equal(await text(".rq-attached"), undefined);
  assert.equal(await evaluate("document.querySelector('.rq-original').value"), "");
  await click("#rq-desk .iq-close", "关闭并返回入口");
  assert.equal(await evaluate("document.activeElement.matches('.rq-launch')"), true);
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-616 same note, conflicting originals, late reply, exact ticket, Python replay, 360px session lookup");
}
