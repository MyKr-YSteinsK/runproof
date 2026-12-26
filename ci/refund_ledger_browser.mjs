import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { registerRefunds } from "../community/openjiuwen/examples/register_refunds.mjs";

async function checkOriginalBytes(t, { root, scratch, runPython }, folder) {
  // Re-register an actual pair. A parse/serialize round trip would erase this whitespace.
  const file = name => readFile(join(folder, name + ".json"));
  const terms = JSON.parse(await file("register"));
  const previous = { revision: terms.previous.revision, bytes: Buffer.concat([Buffer.from(" "), await file("previous")]) };
  const current = { revision: terms.current.revision, bytes: Buffer.concat([await file("current"), Buffer.from("\r\n")]) };
  const originals = [previous, current].map(item => Buffer.from(item.bytes));
  const source = join(scratch, "原始字节");
  const pending = registerRefunds(source, terms, previous, current);
  previous.bytes.fill(0);
  current.bytes.fill(0);
  const { register_sha256 } = await pending;
  const cli = join(root, "community/openjiuwen/review_refunds.py");
  const receipt = runPython(0, cli, "inspect", "--source", source, "--expect-register-sha256", register_sha256,
    "--out", join(scratch, "copied"));
  assert.equal(receipt.calls.length, 4);
  for (const [i, name] of ["previous", "current"].entries()) {
    assert.deepEqual(await readFile(join(receipt.folder, name + ".json")), originals[i]);
  }
  [previous.bytes, current.bytes] = originals;
  await assert.rejects(registerRefunds(source, terms, previous, current), { code: "EEXIST" });
  const rejected = join(scratch, "rejected");
  await assert.rejects(registerRefunds(rejected, terms, current, previous), /increasing revision/);
  await assert.rejects(registerRefunds(rejected, terms, previous, { ...current, bytes: previous.bytes }), /distinct/);
  await assert.rejects(registerRefunds(rejected, terms, previous, { ...current, bytes: Buffer.alloc(262145) }), /256 KiB/);
  await assert.rejects(registerRefunds(rejected, { ...terms, schema: "unknown" }, previous, current), /version/);
  await assert.rejects(readFile(join(rejected, "register.json")), { code: "ENOENT" });
  t.diagnostic("Registered finance exports preserve both original buffers");
}

export async function checkRefundLedger(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, events, visit, click } = tab;
  const cli = join(root, "community/openjiuwen/review_refunds.py");
  const run = (mode, ...args) => runPython(2, cli, mode, ...args);
  const producer = join(root, "community/openjiuwen/examples/register_refunds.mjs");
  const pins = [];
  for (const [mode, exit, holds] of [["aligned", 0, []], ["swapped", 2, ["match", "revisions"]]]) {
    const input = JSON.parse(execFileSync(process.execPath, [producer, mode, join(scratch, mode)],
      { cwd: scratch, timeout: 10000, encoding: "utf8", windowsHide: true }));
    const result = runPython(exit, cli, "inspect", "--source", input.source,
      "--expect-register-sha256", input.register_sha256, "--out", join(scratch, mode + "-output"));
    assert.deepEqual(result.unresolved, holds);
    const { assessment } = JSON.parse(await readFile(join(result.folder, "report.json"), "utf8"));
    assert.deepEqual(assessment.totals.map(a => a.observed_minor), [3700, 3700]);
    assert.equal(assessment.repeat_notifications, 1);
    assert.deepEqual(assessment.history.changed.map(c => c.fields), exit ? [["request"], ["request"]] : []);
    pins.push(input.register_sha256);
    if (exit) {
      const wrong = runPython(3, cli, "inspect", "--source", input.source,
        "--expect-register-sha256", pins[0], "--out", join(scratch, "mixed"));
      assert.equal(wrong.reason, "WRONG_REGISTER");
      await visit(pathToFileURL(result.html).href);
      await until("swapped requests", () => evaluate("document.body?.innerText.includes('Q7 · 订单不符')"));
      assert.match(await evaluate("document.body.innerText"), /Q8 · 订单不符/);
      await evaluate("document.getElementById('english').focus()");
      for (const type of ["keyDown", "keyUp"]) {
        await page("Input.dispatchKeyEvent", { type, key: " ", code: "Space", windowsVirtualKeyCode: 32 });
      }
      await until("keyboard language switch", () => evaluate("document.body.innerText.includes('Q7 · Order mismatch')"));
    }
  }
  assert.notEqual(pins[0], pins[1]);
  const first = run("example", "--scenario", "missing", "--cap-minor", "4999", "--out", join(scratch, "初查"));
  const source = ["--folder", first.folder, "--expect-report-sha256", first.report_sha256];
  const second = run("supplement", ...source, "--original", first.example_original, "--out", join(scratch, "second"));
  assert.deepEqual(run("verify", ...source).missing, ["previous"]);
  assert.deepEqual(run("verify", "--folder", second.folder, "--expect-report-sha256", second.report_sha256).unresolved,
    ["limits", "revisions"]);
  const widths = [1280, 390, 320];
  for (const [turn, expected] of [[first, "待补原件"], [second, "本期有异常，前后账本也有差异"]]) {
    await visit(pathToFileURL(turn.html).href);
    await until(expected, () => evaluate("document.querySelector('h1')?.innerText.includes(" + JSON.stringify(expected) + ")"));
    assert.equal(await evaluate("document.querySelectorAll('li').length"), turn.calls.length);
    const text = await evaluate("document.body.innerText");
    assert.match(text, /¥0\.01/);
    if (turn === second) {
      assert.match(text, /上次第 2 行\s+¥25\.01/);
      assert.match(text, /本期第 3 行\s+¥25\.00/);
      assert.match(text, /本期减少 ¥0\.01/);
      assert.match(text, /R1 第 1, 2 行只计一次/);
    } else {
      assert.match(text, /previous\.json · SHA-256/);
    }
    await click("aside summary", "原件与插件指纹");
    assert.ok((await evaluate("document.body.innerText")).includes(turn.register_sha256));
    for (const width of widths) {
      await page("Emulation.setDeviceMetricsOverride", { width, height: 820, deviceScaleFactor: 1, mobile: false });
      for (const label of ["English", "简体中文"]) {
        await click("header label", label);
        const english = label === "English";
        assert.equal(await evaluate("document.getElementById('english').checked"), english);
        assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
        assert.ok(await evaluate("document.body.innerText.includes(" + JSON.stringify(english ? "Manual review" : "转人工核对") + ")"));
      }
    }
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("Refund ledger " + JSON.stringify({ widths, missing: first.calls.length, compared: second.calls.length,
    externalExports: pins.length, network: 0 }));
}

export async function checkRefundOrigin(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, events, visit, click } = tab;
  const entry = runPython(0, "-m", "ci.test_refund_origin", "--browser", join(scratch, "回执归属"));
  const link = JSON.parse(await readFile(join(entry.folder, "link.json"), "utf8"));
  await checkOriginalBytes(t, { root, scratch, runPython }, join(entry.folder, "ledger-2"));
  const url = pathToFileURL(entry.html).href;
  const open = async () => {
    await visit(url);
    await until("source check", () => evaluate("document.querySelector('h1')?.innerText.includes('第 2 笔的对照表')"));
  };
  await open();
  const widths = [1280, 390, 320];
  const original = link.after_close.receipt[0];
  const other = link.statements[1].issues[0].observed[0];
  assert.notEqual(original, other);
  const body = () => evaluate("document.body.innerText");
  const zh = await body();
  assert.equal(zh.match(/单独核对通过/g)?.length, 2);
  for (const word of ["回执与原件相符", "与原会话核对有疑点", "上次导出 · 第 1 行", "本期导出 · 第 1, 2 行",
                      "当时查不到，停手转人工", "退款重试次数 · 0", "不要重复退款", original, other]) {
    assert.ok(zh.includes(word), word);
  }
  await click("aside summary", "原件指纹");
  for (const hash of [link.decision.manifest_sha256, ...entry.statements.map(s => s.report_sha256)]) {
    assert.ok((await body()).includes(hash));
  }
  for (const width of widths) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 860, deviceScaleFactor: 1, mobile: false });
    for (const caption of ["Manual review", "转人工核对"]) {
      await evaluate("document.getElementById('english').focus()");
      for (const type of ["keyDown", "keyUp"]) {
        await page("Input.dispatchKeyEvent", { type, key: " ", code: "Space", windowsVirtualKeyCode: 32 });
      }
      await until(caption, async () => (await body()).includes(caption));
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
    }
  }
  for (const [number, receipt] of [[1, original], [2, other]]) {
    if (number === 2) await open();
    await click("article section:nth-child(" + number + ") a", "查看原行和插件结果");
    await until("linked ledger " + number, () => evaluate("location.pathname.endsWith('/ledger-" + number
      + "/index.html') && document.querySelector('h1')?.innerText.includes('两次导出未见差异')"));
    await evaluate("document.querySelectorAll('details').forEach(item => item.open = true)");
    assert.ok((await body()).includes(receipt));
    assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("Refund origin " + JSON.stringify({ widths, exports: 4, conflictingRows: 3, network: 0 }));
}

export async function checkRefundBatch(t, { scratch, tab, until, runPython }) {
  const { page, evaluate, events, visit, click } = tab;
  const entry = runPython(0, "-m", "ci.test_refund_batch", "--browser", join(scratch, "批量接手"));
  const widths = [1280, 390, 320];
  const body = () => evaluate("document.body.innerText");
  const visible = () => evaluate("[...document.querySelectorAll('.entry')].filter(r=>r.getClientRects().length)"
    + ".map(r=>r.classList[1])");
  await visit(pathToFileURL(entry.html).href);
  await until("batch loaded", () => evaluate("document.querySelector('h1')?.innerText.includes('3 笔退款')"));
  const all = ["clear", "review", "missing"];
  assert.deepEqual(await visible(), all);
  assert.equal(await evaluate("document.querySelectorAll('.entry.missing a').length"), 0);
  for (const word of ["已收 2 笔", "当时查不到，停手转人工", "表中引用了第 1 笔的回执", "本笔未调用对账工具"]) {
    assert.ok((await body()).includes(word), word);
  }
  await click(".filters label", "需复查 1");
  assert.deepEqual(await visible(), ["review"]);
  await page("Emulation.setEmulatedMedia", { media: "print" });
  assert.deepEqual(await visible(), all);
  await page("Emulation.setEmulatedMedia", { media: "screen" });
  await evaluate("document.getElementById('review').focus()");
  for (const type of ["keyDown", "keyUp"]) {
    await page("Input.dispatchKeyEvent", { type, key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39 });
  }
  assert.deepEqual(await visible(), ["missing"]);
  await click(".filters label", "未见差异 1");
  assert.deepEqual(await visible(), ["clear"]);
  await click(".filters label", "全部 3");
  await click("aside summary", "核对指纹");
  for (const width of widths) {
    await page("Emulation.setDeviceMetricsOverride", { width, height: 860, deviceScaleFactor: 1, mobile: false });
    for (const caption of ["English", "简体中文"]) {
      await click("header label", caption);
      const text = await body();
      assert.ok(text.includes(caption === "English" ? "Records received for 2 of 3 refunds" : "3 笔退款"));
      assert.ok(text.includes(caption === "English" ? "Receipt from another turn (1)." : "表中引用了第 1 笔的回执"));
      assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
      assert.deepEqual(await visible(), all);
    }
  }
  await click(".filters label", "需复查 1");
  await click(".entry.review a", "查看第 2 笔的回执归属 →");
  await until("second refund", () => evaluate("location.pathname.endsWith('/turn-02/index.html') && "
    + "document.querySelector('h1')?.innerText.includes('财务记录仍需核对')"));
  for (const word of ["上次导出 · 第 1 行", "本期导出 · 第 1, 2 行"]) assert.ok((await body()).includes(word));
  await click("article section a", "查看原行和插件结果");
  await until("original export", () => evaluate("location.pathname.endsWith('/turn-02/ledger-1/index.html') && "
    + "document.querySelector('h1')?.innerText.includes('两次导出未见差异')"));
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  const { received, review, missing, clear } = entry.counts;
  t.diagnostic("Refund batch " + JSON.stringify({ widths, received, review, missing, clear, network: 0 }));
}
