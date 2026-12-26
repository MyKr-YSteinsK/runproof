import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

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
