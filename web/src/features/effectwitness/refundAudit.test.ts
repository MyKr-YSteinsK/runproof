import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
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
    expect(examCommand(exam, true, true)).toContain("session_readback audit");
    expect(examCommand({ ...exam, replies: [] }, true, true)).toBeUndefined();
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
