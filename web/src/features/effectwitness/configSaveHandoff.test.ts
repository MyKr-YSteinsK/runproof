import { describe, expect, it } from "vitest";
import { configSaveHandoffText, parseConfigSaveHandoff, readConfigSaveVerdict, type ConfigSaveHandoff } from "./configSaveHandoff";

const intentOnly: ConfigSaveHandoff = {
  requestNumber: "Case.Other_17", intentSha256: "a".repeat(64), snapshotSha256: null,
  status: "NEEDS_REVIEW", reason: "READBACK_UNAVAILABLE", beforeVersion: "1", originalVersion: null, currentVersion: null,
};

describe("ConfigCenter handoff text", () => {
  it("binds the copied intent digest and distinguishes a missing snapshot and versions", () => {
    const text = configSaveHandoffText(intentOnly);
    expect(text).toContain("snapshotSha256=-");
    expect(text).toContain("currentVersion=-");
    expect(parseConfigSaveHandoff(text)).toEqual(intentOnly);
  });

  it("round-trips two distinct pins and the full database integer range through Windows paste", () => {
    const saved: ConfigSaveHandoff = { ...intentOnly, snapshotSha256: "b".repeat(64),
      status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH",
      beforeVersion: "9223372036854775805", originalVersion: "9223372036854775806", currentVersion: "9223372036854775807" };
    const [title, ...fields] = configSaveHandoffText(saved).split("\n");
    expect(parseConfigSaveHandoff("\r\n" + [title, ...fields.reverse()].join("\r\n") + "\r\n")).toEqual(saved);
  });

  it("rejects incomplete, ambiguous, oversized and unknown handoff formats", () => {
    const text = configSaveHandoffText(intentOnly);
    for (const bad of [
      text.replace("v1\n", "v2\n"),
      text.replace("beforeVersion=1", "requestNumber=other"),
      text.replace("beforeVersion=1\n", ""),
      text.replace("beforeVersion=1", "issuer=trusted"),
      text.replace("originalVersion=-", "originalVersion=3.1"),
      text.replace("snapshotSha256=-", "snapshotSha256=abcd"),
      text.replace("requestNumber=Case.Other_17", "requestNumber=Case Other 17"),
      text.replace("NEEDS_REVIEW", "REJECTED"),
      text + " ".repeat(2048),
    ]) expect(parseConfigSaveHandoff(bad)).toBeNull();
  });

  it("checks that a verifier reply belongs to the requested operation and supplies separate versions", () => {
    expect(readConfigSaveVerdict(intentOnly, "case.other_17")).toBeNull();
    expect(readConfigSaveVerdict({ ...intentOnly, currentVersion: 2 }, intentOnly.requestNumber)).toBeNull();
    expect(readConfigSaveVerdict({ ...intentOnly, originalVersion: undefined }, intentOnly.requestNumber)).toBeNull();
    const verified = readConfigSaveVerdict(intentOnly, intentOnly.requestNumber);
    expect(verified).toMatchObject({ beforeVersion: "1", originalVersion: null, currentVersion: null });
    expect(verified).not.toHaveProperty("intentSha256");
  });
});
