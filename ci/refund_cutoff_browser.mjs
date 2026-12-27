import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { saveJournal } from "../community/openjiuwen/examples/finance_journal.mjs";
import { registerRefunds } from "../community/openjiuwen/examples/register_refunds.mjs";

export async function checkFinanceCutoff(t, { root, scratch, tab, until, runPython }) {
  const { page, evaluate, visit, click, events } = tab;
  const review = join(root, "community/openjiuwen/review_refunds.py");
  const tool = join(root, "community/openjiuwen/review_cutoff.py");
  // A partner uses different aliases, revisions, currency, original formatting and notification order.
  const scope = { ledger: "RETURNS", window: "FEB" };
  const terms = { ...scope, orders: [["O8", "EUR", 700]], requests: [["A", "O8", "EUR", 350], ["B", "O8", "EUR", 350]] };
  const exportFile = (revision, receipts) => ({ revision,
    bytes: Buffer.from(JSON.stringify({ ...scope, revision, receipts }, null, 1) + "\r\n") });
  const a = ["ACK99", "A", "O8", "EUR", 350];
  const b = ["ACK07", "B", "O8", "EUR", 350];
  const registered = await registerRefunds(join(scratch, "registered"), terms,
    exportFile(7, [a]), exportFile(12, [b, a, a]));
  const proof = runPython(2, review, "inspect", "--source", registered.source, "--expect-register-sha256",
    registered.register_sha256, "--out", join(scratch, "original"));
  assert.deepEqual(proof.unresolved, ["revisions"]);
  const first = ["--folder", proof.folder, "--expect-report-sha256", proof.report_sha256];
  const finance = through => ({
    ...scope, approval: { reference: "P1", orders: [["O8", "EUR", 700]],
      requests: [["B", "O8", "EUR", 350], ["A", "O8", "EUR", 350]] },
    checkpoints: { previous: { revision: 7, through }, current: { revision: 12, through: 3 } },
    entries: [[1, ...a], [2, ...b], [3, ...a]],
  });
  const rejected = join(scratch, "rejected.json");
  const gap = finance(2);
  gap.entries[1][0]++;
  await assert.rejects(saveJournal(rejected, gap), /sequence/);
  await assert.rejects(saveJournal(rejected, finance(4)), /cutoffs/);
  const bad = finance(2);
  bad.approval.orders[0][2] = 700.1;
  await assert.rejects(saveJournal(rejected, bad), /minor units/);
  await assert.rejects(readFile(rejected), { code: "ENOENT" });
  const widths = [1280, 390, 320];
  let last;
  for (const through of [1, 2]) {
    const file = join(scratch, "finance-" + through + ".json");
    const source = finance(through);
    const saving = saveJournal(file, source);
    source.entries[1][1] = "REPLACED";
    source.approval.orders[0][2] = 999;
    const captured = await saving;
    const bytes = await readFile(file);
    assert.equal(JSON.parse(bytes).entries[1][1], "ACK07");
    assert.equal(createHash("sha256").update(bytes).digest("hex"), captured.journal_sha256);
    await assert.rejects(saveJournal(file, finance(through)), { code: "EEXIST" });
    const pins = ["--expect-journal-sha256", captured.journal_sha256];
    if (last) {
      const rejected = runPython(3, tool, "check", ...first, ...pins, "--journal", last, "--out", join(scratch, "wrong"));
      assert.equal(rejected.reason, "WRONG_JOURNAL");
    } else {
      const pending = runPython(2, tool, "check", ...first, ...pins, "--out", join(scratch, "pending"));
      assert.equal(pending.findings, null);
      assert.ok(pending.reasons.includes("JOURNAL_REQUIRED"));
      await visit(pathToFileURL(pending.html).href);
      await until("ask finance for the exact file", () => evaluate("document.querySelector('article code')?.innerText")
        .then(text => text === captured.journal_sha256));
    }
    last = file;
    const audit = runPython(2, tool, "check", ...first, ...pins, "--journal", file, "--out", join(scratch, "view-" + through));
    assert.deepEqual(await readFile(join(audit.folder, "journal.json")), bytes);
    assert.equal(audit.report_sha256, proof.report_sha256);
    assert.deepEqual(audit.approval_differences, []);
    assert.equal(audit.journal_totals[0].observed_minor, 700);
    assert.deepEqual(audit.findings.previous[0].flags, [through === 1 ? "FIRST_RECORDED_LATER" : "MISSING_VISIBLE"]);
    const checked = runPython(2, tool, "verify", "--folder", audit.folder, "--expect-report-sha256",
      proof.report_sha256, ...pins, "--expect-audit-sha256", audit.audit_sha256);
    assert.deepEqual(checked, audit);
    await visit(pathToFileURL(audit.html).href);
    await until("refund cutoff " + through, () => evaluate("document.querySelector('h1')?.innerText.includes(" +
      JSON.stringify(through === 1 ? "流水还没记下" : "导出漏了") + ")"));
    assert.match(await evaluate("document.body.innerText"), /ACK07/);
    assert.equal(await evaluate("document.links.length"), 1);
    for (const width of widths) {
      await page("Emulation.setDeviceMetricsOverride", { width, height: 820, deviceScaleFactor: 1, mobile: false });
      for (const label of ["English", "简体中文"]) {
        await click("header label", label);
        const english = label === "English";
        assert.equal(await evaluate("document.querySelector('#english').checked"), english);
        assert.ok(await evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"));
        if (english) {
          assert.match(await evaluate("document.body.innerText"), through === 1 ?
            /First recorded after cutoff/ : /Recorded by cutoff but missing from export/);
        }
      }
    }
    await click("aside a", "查看原调查和原始行号");
    await until("original report", () => evaluate(
      "location.href.endsWith('/registered/index.html') && document.body?.innerText.includes('ACK07')"));
  }
  assert.deepEqual(events.filter(e => ["ExternalRequest", "Runtime.exceptionThrown"].includes(e.method)), []);
  t.diagnostic("RPF-617 one report, two cutoffs, cross-file refusal, 1280/390/320, network 0");
}
