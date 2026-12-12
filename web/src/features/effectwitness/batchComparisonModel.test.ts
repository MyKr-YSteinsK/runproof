import { describe, expect, it, vi } from "vitest";
import { openBatchComparison } from "./batchComparisonModel";
import { evidenceSha256 } from "./productLocalApi";
import { requestHistory } from "./requestHistory";

const first = { tool: "inspect_config_save", request_id: "first-save" };
const missing = { tool: "inspect_saved_request", request_id: "original-missing" };
const confirmed = { entry_sha256: "1".repeat(64), evidence: {
  status: "CONFIRMED_COMMITTED", next: "REVIEW_SAVED_EVIDENCE", requestNumber: first.request_id,
  reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", beforeVersion: "1", originalVersion: "2", currentVersion: "3",
  handoffVerification: "VERIFIED_ANCHORED", intentSha256: "a".repeat(64), handoffSha256: "b".repeat(64),
  snapshotSha256: "d".repeat(64),
} };
const waiting = { entry_sha256: "2".repeat(64), evidence: {
  status: "NEEDS_REVIEW", next: "MANUAL_REVIEW_NO_REPLAY",
  handoffVerification: "VERIFIED_ANCHORED", intentSha256: "a".repeat(64),
} };
const source = (character: string) => ({
  status: "VERIFIED_BY_RECOMPUTATION", index_sha256: character.repeat(64), report_sha256: "4".repeat(64),
});

function report() {
  return { schema: "runproof.saved-batch-comparison/v1", comparison: {
    status: "MANUAL_REVIEW_REQUIRED", checked: 2, provider_requests: 0,
    handoffs: { before: source("a"), after: source("b") },
    cases: [
      { ...first, before: { ...waiting, evidence: { ...waiting.evidence, requestNumber: first.request_id, beforeVersion: "1" } },
        after: confirmed, comparison: "CONFIRMED_AFTER_REVIEW", requires_manual_review: false },
      { ...missing, before: waiting, after: null, comparison: "REMOVED_FROM_SELECTION", requires_manual_review: true },
    ],
    manual_review: [{ ...missing, reason: "REMOVED_FROM_SELECTION" }],
  } };
}

async function fileWithPin(value: unknown) {
  const file = new Blob([JSON.stringify(value)]);
  const pin = await evidenceSha256(await file.arrayBuffer());
  return { file, pin };
}

describe("saved batch comparison", () => {
  it("keeps the two source fingerprints and the unresolved request omitted in the later batch", async () => {
    const { file, pin } = await fileWithPin(report());
    const result = await openBatchComparison(file, pin.toUpperCase());
    expect(result.before.indexSha256).toBe("a".repeat(64));
    expect(result.after.indexSha256).toBe("b".repeat(64));
    expect(result.manualCount).toBe(1);
    expect(result.rows).toMatchObject([
      { request: first.request_id, before: { manual: true }, after: { manual: false }, manual: false },
      { request: missing.request_id, before: { manual: true }, after: null, manual: true },
    ]);
  });

  it("checks the trusted digest before displaying data and bounds the file read", async () => {
    const { file, pin } = await fileWithPin(report());
    await expect(openBatchComparison(file, "0".repeat(64))).rejects.toThrow("BATCH_COMPARISON_DIGEST_MISMATCH");
    const read = vi.fn();
    await expect(openBatchComparison({ size: 272 * 1024 + 1, arrayBuffer: read }, pin)).rejects.toThrow("BATCH_COMPARISON_SIZE");
    expect(read).not.toHaveBeenCalled();
  });

  it("keeps the readback requirement from the original case omitted during supplementation", async () => {
    const value = report();
    const omitted = value.comparison.cases[1];
    Object.assign(omitted, first, { before: { ...waiting, evidence: {
      ...waiting.evidence, reason: "READBACK_UNAVAILABLE",
    } } });
    omitted.request_id = "other-save";
    value.comparison.manual_review[0] = { tool: omitted.tool, request_id: omitted.request_id, reason: "REMOVED_FROM_SELECTION" };
    const { file, pin } = await fileWithPin(value);
    const result = await openBatchComparison(file, pin);
    expect(result.rows[1]).toMatchObject({ manual: true, before: { followUp: "readback" }, after: null });
    expect(result.rows[0].after?.followUp).toBeNull();
  });

  it("refuses a rehashed comparison that drops the omitted case from the manual queue", async () => {
    const edited = report();
    edited.comparison.cases[1].requires_manual_review = false;
    edited.comparison.manual_review = [];
    const { file, pin } = await fileWithPin(edited);
    await expect(openBatchComparison(file, pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
  });

  it("checks the identity, previous outcome and recorded change before clearing a request", async () => {
    for (const edit of [{ intentSha256: "0".repeat(64) }, { requestNumber: "other" },
      { currentVersion: "1" }, { reason: "CONTRADICTORY_EVIDENCE" }]) {
      const value = structuredClone(report());
      Object.assign(value.comparison.cases[0].after!.evidence, edit);
      const {file, pin} = await fileWithPin(value);
      await expect(openBatchComparison(file, pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
    }
    const value = structuredClone(report());
    const row = value.comparison.cases[0];
    row.comparison = "UNCHANGED";
    row.before = { ...confirmed, evidence: { ...confirmed.evidence, status: "CONFIRMED_ROLLED_BACK" } };
    Object.assign(row.before.evidence, { reason: "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE", currentVersion: "1", originalVersion: null });
    const {file, pin} = await fileWithPin(value);
    await expect(openBatchComparison(file, pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
    row.comparison = "CONTRADICTORY_EVIDENCE";
    row.requires_manual_review = true;
    value.comparison.manual_review.unshift({ ...first, reason: row.comparison });
    const fixed = await fileWithPin(value);
    const accepted = await openBatchComparison(fixed.file, fixed.pin);
    expect(accepted.manualCount).toBe(2);
    const result = requestHistory(accepted.rows[0]);
    expect(result.needed).toBe("conflict");
    expect(result.timeline.map(event => event.conflict)).toEqual([true, true]);
    expect(result.timeline[1].versions).toEqual(["1", "2", "3"]);
    expect(result.timeline[1].entry).toBe(confirmed.entry_sha256);
    expect(requestHistory(accepted.rows[1]).timeline[1].kind).toBe("ABSENT");
  });

  it("requires both original save records to bind the request and starting version of the same intent", async () => {
    for (const edit of [{ beforeVersion: "17" }, { beforeVersion: undefined }, { requestNumber: undefined },
      { original: { ...waiting.evidence, requestNumber: first.request_id, beforeVersion: "17" } }]) {
      const value = report();
      Object.assign(value.comparison.cases[0].before.evidence, edit);
      const { file, pin } = await fileWithPin(value);
      await expect(openBatchComparison(file, pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
    }
  });

  it("keeps the two snapshots separate and rejects a mismatched supplemental starting version", async () => {
    const value = structuredClone(report());
    const row = value.comparison.cases[0];
    const additional = { ...confirmed.evidence };
    Object.assign(row.after!.evidence, { comparable: true, original: row.before.evidence, additional });
    const saved = await fileWithPin(value);
    const result = requestHistory((await openBatchComparison(saved.file, saved.pin)).rows[0]);
    expect(result.timeline.map(step => step.kind)).toEqual(["ORIGINAL", "ORIGINAL", "SUPPLEMENT"]);
    expect(result.timeline[1].files).not.toHaveProperty("additional-snapshot.json");
    expect(result.timeline[2].files).toEqual({ "additional-snapshot.json": additional.snapshotSha256 });
    additional.beforeVersion = "7";
    const invalid = await fileWithPin(value);
    await expect(openBatchComparison(invalid.file, invalid.pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
  });

  it("refuses a mismatched queue reason and an unverified source", async () => {
    const wrongReason = report();
    wrongReason.comparison.manual_review[0].reason = "UNCHANGED";
    const first = await fileWithPin(wrongReason);
    await expect(openBatchComparison(first.file, first.pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
    const unverified = report();
    unverified.comparison.handoffs.before.status = "SAVED";
    const second = await fileWithPin(unverified);
    await expect(openBatchComparison(second.file, second.pin)).rejects.toThrow("INVALID_BATCH_COMPARISON");
  });
});
