import { describe, expect, it, vi } from "vitest";
import { openBatchFolder, openBatchHandoff, openBatchReport } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";

const reference = { tool: "inspect_saved_request", request_id: "reference-original" };
const config = { tool: "inspect_config_save", request_id: "config-original" };

function report() {
  return {
    schema: "runproof.saved-batch-review/v1",
    selection: [{ ...reference, entry_sha256: "a".repeat(64) }, { ...config, entry_sha256: "b".repeat(64) }],
    review: {
      status: "MANUAL_REVIEW_REQUIRED",
      checked: 2,
      provider_requests: 0,
      cases: [
        { ...reference, evidence: { status: "SAVED_EFFECTS_CONFIRMED", next: "REVIEW_SAVED_EVIDENCE",
          request_id: reference.request_id, session_id: "1".repeat(32), source_sha256: "4".repeat(64),
          recorded_status: "COMPLETED", task_completion: "VERIFIED_BY_ORIGINAL_WITNESS",
          pair: "WITNESS_MATCHED", investigation: { status: "VERIFIED_ANCHORED", sha256: "5".repeat(64) },
          witness: { status: "VERIFIED_ANCHORED", sha256: "6".repeat(64) },
          saved_readback: ["order", "ops"].map(domain => ({ domain, effect: "COMMITTED", gaps: [],
            operation: "1".repeat(32) + "-" + domain })) } },
        { ...config, evidence: { status: "NEEDS_REVIEW", reason: "READBACK_UNAVAILABLE", next: "MANUAL_REVIEW_NO_REPLAY" } },
      ],
      manual_review: [{ ...config }],
    },
  };
}

async function input(value: unknown) {
  const file = new Blob([JSON.stringify(value)]);
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

describe("saved batch reports", () => {
  it("opens a handoff with an external index pin and refuses mixed registration pins", async () => {
    const { file, pin } = await input(report());
    const index = { schema: "runproof.batch-evidence-handoff/v1", report_sha256: pin,
      cases: [{ "entry.json": "a".repeat(64), "investigation.json": "5".repeat(64),
        "witness.json": "6".repeat(64) }, { "entry.json": "b".repeat(64) }] };
    const original = await input(index);
    const checked = await openBatchHandoff(original.file, file, original.pin.toUpperCase());
    expect(checked).toMatchObject({ sha256: pin, indexSha256: original.pin, manualCount: 1 });
    const changed = await input({ ...index, cases: [...index.cases].reverse() });
    await expect(openBatchHandoff(changed.file, file, original.pin)).rejects.toThrow("BATCH_INDEX_DIGEST_MISMATCH");
    await expect(openBatchHandoff(changed.file, file, changed.pin)).rejects.toThrow("BATCH_INDEX_REPORT_MISMATCH");
    const other = await input({});
    await expect(openBatchHandoff(original.file, other.file, original.pin)).rejects.toThrow("BATCH_REPORT_DIGEST_MISMATCH");
  });

  it("inventories only files listed in the selected folder and checks every digest", async () => {
    const entry = await input({});
    const selected = { ...config, entry_sha256: entry.pin };
    const record = await input({ schema: report().schema, selection: [selected],
      review: { ...report().review, cases: [report().review.cases[1]], checked: 1 } });
    const index = await input({ schema: "runproof.batch-evidence-handoff/v1", report_sha256: record.pin,
      cases: [{ "entry.json": entry.pin }] });
    const file = (path: string, blob: Blob) => Object.assign(blob, { webkitRelativePath: "received/" + path });
    const base = [file("index.json", index.file), file("review.json", record.file)];
    const files = [...base, file("case-01/entry.json", entry.file)];
    expect((await openBatchFolder(files, index.pin)).fileCount).toBe(3);
    await expect(openBatchFolder(base, index.pin)).rejects.toThrow("MISSING case-01/entry.json");
    await expect(openBatchFolder([...base, file("case-01/entry.json", new Blob(["x"]))], index.pin)).rejects.toThrow("MISMATCH");
    await expect(openBatchFolder([...files, file("more", new Blob())], index.pin)).rejects.toThrow("UNLISTED");
  });

  it("opens a pinned batch and keeps the original request requiring review", async () => {
    const { file, pin } = await input(report());
    const batch = await openBatchReport(file, pin.toUpperCase());
    expect(batch.sha256).toBe(pin);
    expect(batch.manualCount).toBe(1);
    expect(batch.rows.map(row => [row.request, row.manual])).toEqual([
      ["reference-original", false], ["config-original", true],
    ]);
    expect(batch.rows[0].followUp).toBeNull();
    expect(batch.rows[1]).toMatchObject({
      registrationSha256: "b".repeat(64), reason: "READBACK_UNAVAILABLE", followUp: "readback",
    });
  });

  it("refuses a rehashed false confirmation or wrong original request", async () => {
    for (const edit of [{ status: "CONFIRMED_COMMITTED" }, { request_id: "some-other-request" },
      { saved_readback: [] }, { pair: "NOT_CHECKED" }, { recorded_status: "ERROR" },
      { task_completion: "REQUIRES_SUCCESS_WITNESS" }, {comparable: true, pair: "WITNESS_MISMATCH"}]) {
      const value = report();
      Object.assign(value.review.cases[0].evidence, edit);
      const { file, pin } = await input(value);
      await expect(openBatchReport(file, pin)).rejects.toThrow("INVALID_BATCH_REPORT");
    }
    const value = report();
    Object.assign(value.review.cases[1].evidence, { status: "CONFIRMED_COMMITTED", next: "REVIEW_SAVED_EVIDENCE" });
    value.review.manual_review = [];
    value.review.status = "SAVED_REVIEWS_CHECKED";
    const { file, pin } = await input(value);
    await expect(openBatchReport(file, pin)).rejects.toThrow("INVALID_BATCH_REPORT");
  });

  it("checks the supplied fingerprint before trying to use the file", async () => {
    const read = vi.fn(async () => new TextEncoder().encode("}").buffer);
    const file = { size: 1, arrayBuffer: read };
    await expect(openBatchReport(file, "missing")).rejects.toThrow("INVALID_BATCH_REPORT_SHA256");
    expect(read).not.toHaveBeenCalled();
    await expect(openBatchReport(file, "0".repeat(64))).rejects.toThrow("BATCH_REPORT_DIGEST_MISMATCH");
  });

  it("rejects a changed manual queue with a matching file fingerprint", async () => {
    const modified = report();
    modified.review.manual_review = [];
    const { file, pin } = await input(modified);
    await expect(openBatchReport(file, pin)).rejects.toThrow("INVALID_BATCH_REPORT");
  });

  it("rejects a mismatched registration and oversized reports", async () => {
    const modified = report();
    modified.selection.reverse();
    const { file, pin } = await input(modified);
    await expect(openBatchReport(file, pin)).rejects.toThrow("INVALID_BATCH_REPORT");
    const read = vi.fn();
    await expect(openBatchReport({ size: 131073, arrayBuffer: read }, pin)).rejects.toThrow("BATCH_REPORT_SIZE");
    expect(read).not.toHaveBeenCalled();
  });

  it("asks for the original Witness after a matched investigation without its pair", async () => {
    const fixture = report();
    const unpaired = { status: "NEEDS_REVIEW", next: "MANUAL_REVIEW_NO_REPLAY", pair: "NOT_CHECKED",
      investigation: { status: "VERIFIED_ANCHORED" }, witness: { status: "NOT_CHECKED", reason: "ARTIFACT_ANCHOR_REQUIRED" } };
    const { file, pin } = await input({ ...fixture, review: { ...fixture.review,
      cases: [{ ...reference, evidence: unpaired }, fixture.review.cases[1]], manual_review: [reference, config],
    } });
    const result = await openBatchReport(file, pin);
    expect(result.rows.map(row => row.followUp)).toEqual(["witness", "readback"]);
  });

  it("keeps a wrong investigation source and conflicting ConfigCenter evidence in manual handoff", async () => {
    const fixture = report();
    const sourceMismatch = { status: "NEEDS_REVIEW", next: "MANUAL_REVIEW_NO_REPLAY",
      investigation: { status: "REJECTED", reason: "INVESTIGATION_SOURCE_MISMATCH" } };
    const conflict = { status: "NEEDS_REVIEW", next: "MANUAL_REVIEW_NO_REPLAY", reason: "CONTRADICTORY_EVIDENCE" };
    const { file, pin } = await input({ ...fixture, review: { ...fixture.review,
      cases: [{ ...reference, evidence: sourceMismatch }, { ...config, evidence: conflict }], manual_review: [reference, config],
    } });
    const result = await openBatchReport(file, pin);
    expect(result.rows.map(row => row.followUp)).toEqual(["source", "conflict"]);
    expect(result.manualCount).toBe(2);
  });
});
