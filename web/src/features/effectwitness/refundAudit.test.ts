import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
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
    expect(examCommand(exam, true, true)).toContain("session_readback audit --receipt-rows");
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
