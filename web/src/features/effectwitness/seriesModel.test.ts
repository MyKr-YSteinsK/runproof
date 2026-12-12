import { describe, expect, it } from "vitest";
import { reading } from "./batchComparisonModel";
import { verifySeries, verifySeriesRow } from "./seriesModel";
import type { SeriesInput } from "./seriesFiles";

const tool = "inspect_config_save";
const request = "first-save";
const sample = (type: "submit" | "back" | "gap", intent = "a", proof = "d") =>
  reading({ entry_sha256: "c".repeat(64), evidence: {
    requestNumber: request, status: type === "gap" ? "NEEDS_REVIEW" :
      type === "submit" ? "CONFIRMED_COMMITTED" : "CONFIRMED_ROLLED_BACK",
    next: type === "gap" ? "MANUAL_REVIEW_NO_REPLAY" : "REVIEW_SAVED_EVIDENCE",
    reason: type === "gap" ? "READBACK_UNAVAILABLE" :
      type === "submit" ? "ORIGINAL_RECEIPT_AND_HISTORY_MATCH" : "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE",
    beforeVersion: "1", currentVersion: type === "submit" ? "2" : type === "back" ? "1" : null,
    originalVersion: type === "submit" ? "2" : null, handoffVerification: "VERIFIED_ANCHORED",
    intentSha256: intent.repeat(64), handoffSha256: "b".repeat(64), snapshotSha256: type === "gap" ? null : proof.repeat(64),
  } }, tool, request)!;
const first = sample("submit"), gap = sample("gap"), last = sample("back", "a", "f");
const conflict: SeriesInput = {
  key: tool + ":" + request, request, tool, batches: [first, gap, last], records: [],
  saved: { last_seen: 3, requires_manual_review: true, action: "MANUAL_REVIEW_NO_REPLAY", receipt: "SERIES_REVIEW",
    manual_batches: [2], conflict_batches: [1, 3], repeated_proofs: [], verdict: "CONTRADICTORY_EVIDENCE", needed: "conflict" },
};

describe("independent incident triage", () => {
  it("rejects misleading verdicts, missing conflict locations and altered actions", () => {
    expect(verifySeriesRow(conflict, []).conflicts).toEqual([1, 3]);
    for (const override of [
      { verdict: "CONFIRMED_AFTER_REVIEW" }, { conflict_batches: [1] }, { manual_batches: [] }, { last_seen: 2 },
      { needed: null }, { receipt: "NOT_PENDING" }, { requires_manual_review: false }, { action: "REVIEW_SAVED_EVIDENCE" },
    ]) expect(() => verifySeriesRow({ ...conflict, saved: { ...conflict.saved, ...override } }, [])).toThrow();
  });

  it("treats a different identity, repeated readback and distinct evidence separately", () => {
    const saved = { ...conflict.saved, conflict_batches: [] };
    const changed = { ...conflict, batches: [first, gap, sample("back", "b", "f")],
      saved: { ...saved, verdict: "ORIGINAL_IDENTITY_MISMATCH", needed: "identity" } };
    expect(verifySeriesRow(changed, []).manual).toBe(true);
    const reused = { ...conflict, batches: [first, gap, first],
      saved: { ...saved, verdict: "REUSED_EVIDENCE", needed: "distinct", repeated_proofs: [[1, 3]] } };
    expect(verifySeriesRow(reused, []).repeats).toEqual([[1, 3]]);
    const updated = { ...conflict, batches: [first, gap, sample("submit", "a", "e")],
      saved: { ...saved, verdict: "CONFIRMED_AFTER_REVIEW", needed: null,
        requires_manual_review: false, action: "REVIEW_SAVED_EVIDENCE", receipt: "NOT_PENDING" } };
    expect(verifySeriesRow(updated, []).manual).toBe(false);
    expect(() => verifySeriesRow({ ...reused, saved: updated.saved }, [])).toThrow();
  });

  it("holds an omitted request and only counts receipts for its latest pending batch", () => {
    const prior = { batch: 1, sha256: "a".repeat(64) }, later = { batch: 3, sha256: "b".repeat(64) };
    const saved = { ...conflict.saved, verdict: "REOPENED", needed: "readback", manual_batches: [1, 3],
      receipt: "UNCHECKED", conflict_batches: [] };
    const omitted = { ...conflict, batches: [gap, first, gap, null], records: [prior], saved };
    expect(verifySeriesRow(omitted, [prior]).lastSeen).toBe(3);
    expect(() => verifySeriesRow(omitted, [prior, later])).toThrow();
    const listed = { ...omitted, saved: { ...saved, receipt: "RECORDED" } };
    expect(() => verifySeriesRow(listed, [prior])).toThrow();
    expect(verifySeriesRow({ ...listed, records: [prior, later] }, [prior, later]).manual).toBe(true);
  });

  it("preserves total counts outside a selected incident without certifying hidden rows", () => {
    const queue = { SERIES_REVIEW: 1, UNCHECKED: 1, UNLISTED: 0, RECORDED: 0 };
    const series = { scope: "ONE", checked: 3, pending: 2, status: "MANUAL_REVIEW_REQUIRED", queue };
    const data = { rows: [conflict], receipts: [], sources: Array(3).fill({}), sha256: "a".repeat(64), series };
    expect(verifySeries(data).pending).toBe(2);
    for (const change of [{ checked: 1 }, { pending: 0 }, { scope: "ALL" }, { status: "SERIES_CHECKED" },
      { queue: { ...queue, SERIES_REVIEW: 0, UNCHECKED: 2 } }, { queue: { ...queue, UNCHECKED: 0, RECORDED: 1 } }]) {
      expect(() => verifySeries({ ...data, series: { ...series, ...change } })).toThrow();
    }
  });
});
