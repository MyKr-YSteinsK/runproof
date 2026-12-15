import { describe, expect, it } from "vitest";
import { configSaveHandoffText, type ConfigSaveHandoff } from "./configSaveHandoff";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { folderCommand, readExtension, readReceipt } from "./configReceipt";
import { comparisonCommand, readDifference } from "./reviewDifference";

const recordPin = "a".repeat(64);
const handoffPin = "b".repeat(64);
const intentPin = "c".repeat(64);
const snapshotPin = "d".repeat(64);
const note: ConfigSaveHandoff = {
  requestNumber: "fixture", intentSha256: intentPin, snapshotSha256: null, beforeVersion: "1",
  status: "NEEDS_REVIEW", reason: "READBACK_UNAVAILABLE", originalVersion: null, currentVersion: null,
};
const saved = {
  schema: "rpf-config-save-followup-v1", intentSha256: intentPin, beforeVersion: "1", requestNumber: "fixture",
  status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", issues: [],
  rows: [
    { slot: 0, status: note.status, reason: note.reason, currentVersion: null, originalVersion: null, snapshotSha256: null },
    { slot: 1, status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH",
      snapshotSha256: snapshotPin, originalVersion: "2", currentVersion: "9007199254740993" },
  ],
};
const matched = [
  { role: "record", position: 3, sha256: recordPin }, { role: "handoff", position: 1, sha256: handoffPin },
  { role: "intent", position: 4, sha256: intentPin }, { role: "followUp", position: 2, sha256: snapshotPin, slot: 1 },
];
const response = { ...saved, recordSha256: recordPin, handoffSha256: handoffPin,
  recordAction: "MATCHED", matched, missing: [], unexpected: [] };
const file = (sha256: string, text = "") => ({ sha256, bytes: new TextEncoder().encode(text).buffer });
const files = [file(handoffPin, configSaveHandoffText(note)), file(snapshotPin),
  file(recordPin, JSON.stringify(saved, null, 2)), file(intentPin)];

describe("receiving a ConfigCenter review", () => {
  it("retains the selected bytes and exact version after an out-of-order match", () => {
    const { review } = readReceipt(response, files, recordPin, handoffPin);
    expect(review?.record.rows[1].currentVersion).toBe("9007199254740993");
    expect(review?.file?.bytes).toBe(files[2].bytes);
  });

  it("discards results from another selection and changed or truncated replies", () => {
    for (const value of [{ ...response, status: "NEEDS_REVIEW" }, { ...response, recordSha256: snapshotPin },
      { ...response, matched: matched.slice(1) }, { ...response, rows: saved.rows.slice(1) },
      { ...response, matched: matched.map(m => ({ ...m, position: 0 })) }]) {
      expect(() => readReceipt(value, files, recordPin, handoffPin)).toThrow();
    }
    expect(() => readReceipt(response, [...files].reverse(), recordPin, handoffPin)).toThrow();
  });

  it("never surfaces a stored verdict with a missing attachment", () => {
    const value = { ...response, recordAction: "INCOMPLETE", status: "NEEDS_REVIEW",
      matched: matched.slice(0, 3), missing: [matched[3]] };
    expect(readReceipt(value, files, recordPin, handoffPin).review).toBeUndefined();
  });

  const extraPin = "e".repeat(64);
  const next = { ...saved, rows: [...saved.rows, { ...saved.rows[1], slot: 2, snapshotSha256: extraPin }] };
  const extend = async (record: unknown, previous: unknown = response) => ({
    recordAction: "EXTENDED", status: next.status, reason: next.reason, previous, record,
    recordSha256: await evidenceSha256(file("", canonicalJson(record) + "\n").bytes),
  });

  it("checks the exact bytes of the updated review against the independently computed digest", async () => {
    const reply = await extend(next);
    const receipt = await readExtension(reply, files, recordPin, handoffPin, extraPin);
    expect(receipt.review?.file?.bytes).toBe(files[2].bytes);
    expect(new TextDecoder().decode(receipt.extension?.file?.bytes)).toBe(canonicalJson(next) + "\n");
    await expect(readExtension({ ...reply, recordSha256: recordPin }, files, recordPin, handoffPin, extraPin)).rejects.toThrow();
    await expect(readExtension(reply, files, recordPin, handoffPin, snapshotPin)).rejects.toThrow();
  });

  it("prevents a new digest from concealing a rewritten row or a dropped dispute", async () => {
    const changed = { ...next, rows: next.rows.map(r => r.slot === 1 ? { ...r, currentVersion: "4" } : r) };
    await expect(readExtension(await extend(changed), files, recordPin, handoffPin, extraPin)).rejects.toThrow();
    const held = { ...saved, issues: [{ slot: 1, reason: "LOWER_VERSION", against: 0 }],
      status: "NEEDS_REVIEW", reason: "LOWER_VERSION" };
    const originals = files.map(f => f.sha256 === recordPin ? file(recordPin, JSON.stringify(held)) : f);
    const reply = await extend(next, { ...response, ...held });
    expect(readReceipt(reply.previous, originals, recordPin, handoffPin).review).toBeDefined();
    await expect(readExtension(reply, originals, recordPin, handoffPin, extraPin)).rejects.toThrow();
  });

  const diff = {
    schema: "rpf-config-review-diff-v1", handoffSha256: handoffPin, requestNumber: note.requestNumber,
    intentSha256: intentPin, relation: "APPENDED", status: "CONSISTENT", firstDifference: 2, differentSlots: [2],
    before: { recordSha256: recordPin, status: saved.status, reason: saved.reason, rows: saved.rows, issues: [] },
    after: { recordSha256: "f".repeat(64), status: next.status, reason: next.reason, rows: next.rows, issues: [] },
  };
  const otherFiles = [file(diff.after.recordSha256, JSON.stringify(next)), files[0], files[1], files[3], file(extraPin)];
  const verifyDiff = async (report: { status: string }, other = otherFiles, hash?: string) => readDifference({
    report, status: report.status, reportSha256: hash ?? await evidenceSha256(file("", canonicalJson(report) + "\n").bytes),
  }, handoffPin, recordPin, diff.after.recordSha256, files, other);

  it("pins both independently selected records and the canonical difference report", async () => {
    const result = await verifyDiff(diff);
    expect(new TextDecoder().decode(result.file.bytes)).toBe(canonicalJson(diff) + "\n");
    const command = comparisonCommand(result, true);
    for (const pin of [recordPin, handoffPin, diff.after.recordSha256, result.file.sha256]) expect(command).toContain(pin);
    expect(command).toContain("--check-report $rpReport");
    expect(() => comparisonCommand({ ...result, file: file("bad'") }, false)).toThrow();
  });

  it("discards stale, incomplete or rehashed differences before offering a download", async () => {
    await expect(verifyDiff(diff, otherFiles.slice(0, -1))).rejects.toThrow();
    await expect(verifyDiff(diff, files)).rejects.toThrow();
    await expect(verifyDiff(diff, otherFiles, recordPin)).rejects.toThrow();
    for (const change of [{ differentSlots: [] }, { firstDifference: 1 }, { relation: "SAME" },
      { before: diff.after }, { after: { ...diff.after, reason: "CHANGED" } }, { requestNumber: "foreign" }]) {
      await expect(verifyDiff({ ...diff, ...change })).rejects.toThrow();
    }
  });

  it("embeds only valid, distinct hex fingerprints into a folder check", () => {
    expect(folderCommand(recordPin, handoffPin, true)).toContain("--folder $rpFolder --summary zh-CN");
    expect(folderCommand(recordPin, handoffPin, false)).toContain("--summary en-US");
    for (const invalid of [recordPin, " ", handoffPin + "'", handoffPin + "\n"]) {
      expect(folderCommand(recordPin, invalid, true)).toBeNull();
    }
  });
});
