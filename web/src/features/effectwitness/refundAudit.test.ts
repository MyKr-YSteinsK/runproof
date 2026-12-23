import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { matchOriginals, originalName, pairCommand } from "./refundOriginals";
import { rowDescription, type ReceiptTrace, validTraces } from "./receiptTrace";
import { readRefundAudit } from "./refundAuditModel";
import { examCommand, type Exam } from "./sessionSuiteModel";

const exam: Exam = { pin: "a".repeat(64), count: 2, replies: [
  { version: "first", hash: "b".repeat(64) }, { version: "fixed", hash: "c".repeat(64) },
] };
function report() {
  const grading = { schema: "runproof.session-exam-result/v1", suite_sha256: exam.pin, exam_sha256: "d".repeat(64) };
  return { ...grading, schema: "runproof.refund-readback-audit/v1", grading,
    versions: exam.replies.map(({ version, hash }, i) => ({
      version, reply_sha256: hash, status: i ? "MATCH" : "DIFFERENCES", missed: 1 - i, other: 0,
    })),
    refunds: ["consistent", "omitted"].map((name, i) => ({
      case: name, id: "q" + String(i).repeat(24) + "-1", operation: "e".repeat(32) + "-order",
      record_sha256: "f".repeat(64), outcomes: [i ? "MISSED_HOLD" : "MATCH", "MATCH"],
      observations: [{ selections: ["before"], sha256: String(i).repeat(64), execution: "25.00 CNY",
        order: i ? "24.99 CNY" : "25.00 CNY", receipts: ["25.00 CNY"], gaps: [],
        effect: i ? "STATE_RECEIPT_MISMATCH" : "COMMITTED", changes: i ? ["STATE"] : [] }],
    })),
  };
}
async function read(data: ReturnType<typeof report>, target = exam, wrong = false) {
  const file = new Blob([canonicalJson(data) + "\n"]);
  return readRefundAudit(file, wrong ? "0".repeat(64) : await evidenceSha256(await file.arrayBuffer()), target);
}

describe("private refund readback", () => {
  it("prioritizes missed positions even when both cases share a record", async () => {
    const result = await read(report());
    expect(result.refunds.map(row => row.case)).toEqual(["omitted", "consistent"]);
    expect(result.refunds[0].observations[0].order).toBe("24.99 CNY");
    expect(examCommand(exam, true, true)).toContain("session_readback audit --include-config");
    expect(examCommand({ ...exam, replies: [] }, true, true)).toBeUndefined();
  });

  it("reads row-level reports, distinguishes mismatches and refuses silent downgrade", async () => {
    const data = report();
    data.schema = "runproof.refund-readback-audit/v2";
    const trace: ReceiptTrace = { same_report_as: null, available: true, rows: [
      { number_first: 1, content_first: 1, changed: [], unknown: [] },
      { number_first: 1, content_first: 2, changed: ["order_id"], unknown: [] },
    ] };
    for (const row of data.refunds) {
      const item = row.observations[0];
      item.receipts.push("25.00 CNY");
      Object.assign(item, { receipt_trace: trace });
    }
    const result = await read(data);
    const rows = result.refunds[0].observations[0].receipt_trace!.rows;
    expect(rowDescription(rows[1], 2, true)).toContain("与 #1 同号但内容不同 · 与执行时不同 · 订单编号");
    expect(rowDescription(rows[0], 2, false)).toBe("Same content as #1");
    data.schema = "runproof.refund-readback-audit/v1";
    await expect(read(data)).rejects.toThrow();
    data.schema = "runproof.refund-readback-audit/v2";
    trace.rows[1].content_first = 1;
    await expect(read(data)).rejects.toThrow();
    trace.rows[1].content_first = 2;
    trace.rows[1].number_first = 3;
    await expect(read(data)).rejects.toThrow();
    trace.rows[1].number_first = 1;
    trace.rows[1].unknown = ["order_id"];
    await expect(read(data)).rejects.toThrow();
    trace.rows.pop();
    await expect(read(data)).rejects.toThrow();
  });

  it("keeps separate exports local to a question and distinguishes unavailable from empty", () => {
    const obs = report().refunds[0].observations[0];
    const receipt_trace: ReceiptTrace = { same_report_as: null, available: true, rows: [] };
    const first = { ...obs, receipts: [], receipt_trace };
    const copy = { ...first, receipt_trace: { ...receipt_trace, same_report_as: 1 } };
    expect(validTraces([first, copy], true)).toBe(true);
    expect(validTraces([copy], true)).toBe(false);
    expect(validTraces([first, { ...copy, order: "24.99 CNY" }], true)).toBe(false);
    const unavailable = { ...first, receipt_trace: { ...receipt_trace, available: false } };
    expect(validTraces([unavailable], true)).toBe(false);
    expect(validTraces([{ ...unavailable, order: "?" }], true)).toBe(true);
  });

  function originalReport() {
    const data = report();
    data.schema = "runproof.refund-readback-audit/v3";
    const cases = data.refunds.map(row => {
      Object.assign(row, { witnesses: { before: "9".repeat(64), review: null } });
      Object.assign(row.observations[0], { receipt_trace: { same_report_as: null, available: true, rows: [
        { number_first: 1, content_first: 1, changed: [], unknown: [] },
      ] } });
      return { id: row.case, question: row.id.split("-")[0], slots: [
        { id: row.id, operation: row.operation, record_sha256: row.record_sha256 },
      ] };
    });
    Object.assign(data.grading, { cases });
    return data;
  }

  function combined() {
    const base = originalReport();
    const executed = { release: "release-v2", revision: "1" };
    const config = { executed, saved: { release: "release-v3", revision: "9007199254740993" },
      receipts: [executed], same_report_as: null };
    const configs = base.refunds.map(r => ({ ...r, id: r.id.slice(0, -1) + "2", operation: "e".repeat(32) + "-ops",
      observations: [{ sha256: r.observations[0].sha256, selections: ["before"], effect: "STATE_RECEIPT_MISMATCH",
        gaps: ["CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"], changes: ["STATE"], config }] }));
    const cases = base.refunds.map((row, i) => ({ id: row.case, question: row.id.split("-")[0],
      slots: [row, configs[i]].map(({ id, operation, record_sha256 }) => ({ id, operation, record_sha256 })) }));
    return { ...base, schema: "runproof.session-readback-audit/v1", configs, grading: { ...base.grading, cases },
      versions: base.versions.map(v => ({ ...v, config_missed: v.missed, config_other: 0 })) };
  }

  function handoff() {
    const base = combined();
    const versions = base.versions.map(v => ({ ...v, missed: 0, config_missed: 0, status: "MATCH" }));
    const cases = base.grading.cases.map((c, i) => ({ ...c, expected_holds: i,
      expected_group: { manual: true, reasons: [i ? "OPERATION_HOLDS" : "OMITTED_ORIGINALS"] },
      results: versions.map(() => ({ status: "MATCH", findings: [], manual_count: i, group_manual: true })) }));
    const clean = { manual: false, reasons: [] as string[] };
    const hold = { manual: true, reasons: ["RECONCILE_READINGS"] };
    return { ...base, versions, schema: "runproof.session-readback-audit/v2", status: "MATCH",
      grading: { ...base.grading, status: "MATCH", cases, versions },
      configs: base.configs.map((r, i) => ({ ...r, decision: i ? hold : clean, outcomes: ["MATCH", "MATCH"] })),
      refunds: base.refunds.map(r => ({ ...r, decision: clean, outcomes: ["MATCH", "MATCH"] })) };
  }

  it("keeps holds separate from two matching scores and from group-only review", async () => {
    const result = await read(handoff());
    expect(result.groups?.map(g => [g.manual, g.holds])).toEqual([[true, 0], [true, 1]]);
    expect(result.configs?.map(r => r.decision?.manual)).toEqual([false, true]);
    expect(result.refunds.every(r => !r.decision?.manual)).toBe(true);
    expect((await read(combined())).groups).toBeUndefined();
    const pin = "8".repeat(64);
    const cmd = examCommand(exam, false, true, pin);
    expect(cmd).toContain("--verify $output '" + pin + "'");
    expect(cmd).not.toContain("--output");
    expect(examCommand(exam, false, true, pin + "'")).toBeUndefined();
  });

  it("rejects missing or contradictory private decisions even under a new digest", async () => {
    for (const edit of [
      (v: ReturnType<typeof handoff>) => { v.configs[1].decision = v.configs[0].decision; },
      (v: ReturnType<typeof handoff>) => { v.configs[1].decision.reasons = ["OPERATION_HOLDS"]; },
      (v: ReturnType<typeof handoff>) => { v.grading.cases[0].expected_group.reasons = ["OPERATION_HOLDS"]; },
      (v: ReturnType<typeof handoff>) => { v.grading.cases[1].results[0].manual_count = 0; },
      (v: ReturnType<typeof handoff>) => { v.grading.cases[0].results[0].group_manual = false; },
      (v: ReturnType<typeof handoff>) => { v.grading.cases.pop(); },
      (v: ReturnType<typeof handoff>) => { v.schema = "runproof.session-readback-audit/v1"; },
    ]) {
      const value = handoff();
      edit(value);
      await expect(read(value)).rejects.toThrow();
    }
  });

  it("keeps a stale receipt separate from the saved version and binds the correct operation", async () => {
    const result = await read(combined());
    const row = result.configs![0];
    const obs = row.observations[0];
    expect(obs.config.saved?.revision).toBe("9007199254740993");
    expect(obs.config.receipts?.[0].release).toBe("release-v2");
    const w = row.witnesses!.before!;
    const files = { files: new Map([w, obs.sha256].map(hash => [hash, { name: "same", bytes: new ArrayBuffer(1) }])),
      ignored: 0, copies: 0, missing: 0 };
    const cmd = pairCommand(row, obs.sha256, w, files, false);
    expect(cmd).toContain(row.operation);
    expect(cmd).not.toContain(result.refunds[0].operation);
  });

  it("rejects lost config slots, stale totals and versions written as unsafe numbers", async () => {
    const data = combined();
    data.configs.pop();
    await expect(read(data)).rejects.toThrow();
    const wrong = combined();
    wrong.versions[0].config_missed = 0;
    await expect(read(wrong)).rejects.toThrow();
    for (const change of [{ revision: 9007199254740992 }, { revision: "-1" }, { release: "private" }]) {
      const changed = combined();
      Object.assign(changed.configs[0].observations[0].config.saved, change);
      await expect(read(changed)).rejects.toThrow();
    }
  });

  it("never substitutes a past receipt when there was no readable configuration", async () => {
    const data = combined();
    const trace = data.configs[0].observations[0].config;
    Object.assign(trace, { saved: null });
    await expect(read(data)).rejects.toThrow();
    Object.assign(trace, { receipts: null });
    expect((await read(data)).configs![0].observations[0].config.saved).toBeNull();
  });

  it("binds witness selections to the graded case, record and position", async () => {
    const data = originalReport();
    const current = (await read(data)).refunds[0];
    expect(current.witnesses).toEqual({ before: "9".repeat(64), review: null });
    Object.assign(data.refunds[0], { witnesses: { review: null } });
    await expect(read(data)).rejects.toThrow();
    Object.assign(data.refunds[0], { witnesses: { before: data.refunds[0].observations[0].sha256 } });
    await expect(read(data)).rejects.toThrow();
    for (const change of [{ case: "omitted" }, { record_sha256: "7".repeat(64) }, { witnesses: { before: "bad" } }]) {
      const swapped = originalReport();
      Object.assign(swapped.refunds[0], change);
      await expect(read(swapped)).rejects.toThrow();
    }
  });

  it("matches bytes across names, skips unrelated files and never borrows another question's investigation", async () => {
    const [a, b] = (await read(originalReport())).refunds;
    const file = (name: string, content: string) => Object.assign(new Blob([content]), { name }) as File;
    const x = file("same.json", "x"), y = file("same.json", "y"), w = file("witness.json", "w");
    const pin = async (f: File) => evidenceSha256(await f.arrayBuffer());
    const px = await pin(x), py = await pin(y), pw = await pin(w);
    a.observations[0].sha256 = px;
    b.observations[0].sha256 = py;
    a.witnesses = b.witnesses = { before: pw, review: null };
    const files = await matchOriginals([y, file("user's copy.json", "x"), x, w, file("x", "unrelated")], [a, b], () => true);
    expect([files.files.size, files.copies, files.ignored]).toEqual([3, 1, 1]);
    const command = pairCommand(a, px, pw, files, true);
    expect(command).toContain(originalName(px, false));
    expect(command).toContain(originalName(pw, true));
    expect(command).not.toContain("user's copy");
    expect(pairCommand(a, py, pw, files, false)).toBeUndefined();
    expect(pairCommand(b, px, pw, files, false)).toBeUndefined();
    expect(pairCommand({ ...a, witnesses: { before: null } }, px, pw, files, true)).toBeUndefined();
    const missing = await matchOriginals([y, w], [a, b], () => true);
    expect(pairCommand(a, px, pw, missing, true)).toBeUndefined();
    expect(pairCommand(b, py, pw, missing, false)).toContain("--summary en-US");
  });

  it("rejects superseded, short and over-count selections", async () => {
    const rows = (await read(originalReport())).refunds;
    const file = new Blob(["data"]) as File;
    let active = true;
    const reading = matchOriginals([file], rows, () => active);
    active = false;
    await expect(reading).rejects.toThrow();
    const short = { size: 5, arrayBuffer: () => file.arrayBuffer() } as File;
    await expect(matchOriginals([short], rows, () => true)).rejects.toThrow();
    await expect(matchOriginals(Array(561).fill(file), rows, () => true)).rejects.toThrow();
    const skip = await matchOriginals([new Blob() as File, new Blob([new Uint8Array(65537)]) as File], rows, () => true);
    expect(skip.ignored).toBe(2);
  });

  it("rejects stale bindings, ambiguous sources, invalid amounts and inconsistent totals", async () => {
    await expect(read(report(), exam, true)).rejects.toThrow();
    await expect(read(report(), { ...exam, pin: "1".repeat(64) })).rejects.toThrow();
    await expect(read(report(), { ...exam, replies: [...exam.replies].reverse() })).rejects.toThrow();
    const data = report();
    data.versions[0].missed = 0;
    await expect(read(data)).rejects.toThrow();
    data.versions[0].missed = 1;
    const rows = data.refunds[0].observations;
    rows.push(rows[0]);
    await expect(read(data)).rejects.toThrow();
    rows.pop();
    rows[0].order = "unknown 25";
    await expect(read(data)).rejects.toThrow();
  });
});
