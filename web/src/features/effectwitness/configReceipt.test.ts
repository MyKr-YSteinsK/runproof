import { describe, expect, it } from "vitest";
import { configSaveHandoffText, type ConfigSaveHandoff } from "./configSaveHandoff";
import { folderCommand, readReceipt } from "./configReceipt";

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

  it("embeds only valid, distinct hex fingerprints into a folder check", () => {
    expect(folderCommand(recordPin, handoffPin, true)).toContain("--folder $rpFolder --summary zh-CN");
    expect(folderCommand(recordPin, handoffPin, false)).toContain("--summary en-US");
    for (const invalid of [recordPin, " ", handoffPin + "'", handoffPin + "\n"]) {
      expect(folderCommand(recordPin, invalid, true)).toBeNull();
    }
  });
});
