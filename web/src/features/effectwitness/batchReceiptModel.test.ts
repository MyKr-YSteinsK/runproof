import { describe, expect, it } from "vitest";
import { earlierQueue, openBatchManualReceipt, requestQueue } from "./batchReceiptModel";
import type { SavedBatch, Tool } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";

const tool: Tool = "inspect_config_save";
const batch: SavedBatch = {
  indexSha256: "a".repeat(64),
  sha256: "b".repeat(64),
  manualCount: 2,
  rows: ["first-save", "second-save", "done-save"].map((request, index) => ({
    key: tool + ":" + request, request, tool, registrationSha256: "c".repeat(64), reason: null,
    status: index < 2 ? "NEEDS_REVIEW" : "CONFIRMED_COMMITTED", manual: index < 2, followUp: null,
  })),
};
const request = (id: string) => ({ tool, request_id: id });
const receipt = {
  schema: "runproof.batch-manual-review-receipt/v1", action: "MANUAL_REVIEW_NO_REPLAY",
  index_sha256: batch.indexSha256, report_sha256: batch.sha256, requests: [request("first-save")],
};

async function fileWithPin(value: unknown) {
  const file = new Blob([JSON.stringify(value)]);
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

describe("saved manual review receipt", () => {
  it("partitions the current queue without crediting another tool or clearing a recorded hold", async () => {
    const { file, pin } = await fileWithPin(receipt);
    const saved = await openBatchManualReceipt(file, pin, batch);
    const held = { key: batch.rows[0].key, manual: true, before: { manual: true }, change: "UNCHANGED" } as const;
    const rows = [held, { ...held, key: "inspect_saved_request:first-save" },
      { ...held, key: "new", before: null }, { ...held, key: "cleared", manual: false, change: "CONFIRMED_AFTER_REVIEW" as const }];
    expect(requestQueue(rows, null).counts.unchecked).toBe(2);
    const { counts, items } = requestQueue(rows, saved);
    expect(counts).toEqual({ all: 4, confirmed: 1, recorded: 1, unlisted: 1, new: 1, unchecked: 0 });
    expect(items.map(item => item.group)).toEqual(["recorded", "unlisted", "new", "confirmed"]);
  });
  it("uses the earlier pending set even after confirmation or removal", async () => {
    const origin = { indexSha256: batch.indexSha256!, reportSha256: batch.sha256 };
    const source = earlierQueue({ sha256: "e".repeat(64), before: origin, after: { ...origin, indexSha256: "f".repeat(64) },
      manualCount: 1, rows: batch.rows.slice(0, 2).map((row, i) => ({
        ...row, change: i ? "REMOVED_FROM_SELECTION" : "CONFIRMED_AFTER_REVIEW", manual: !!i,
        before: { ...row, identity: "a", evidence: {}, files: {}, entrySha256: row.registrationSha256 },
        after: i ? null : { ...row, manual: false, identity: "a", evidence: {}, files: {}, entrySha256: row.registrationSha256 },
      })) });
    expect(source.manualCount).toBe(2);
    const { file, pin } = await fileWithPin(receipt);
    expect((await openBatchManualReceipt(file, pin, source)).selected[0].request).toBe("first-save");
  });
  it("binds a receipt to a selected pending request and leaves the whole queue intact", async () => {
    const { file, pin } = await fileWithPin(receipt);
    const opened = await openBatchManualReceipt(file, pin.toUpperCase(), batch);
    expect(opened).toEqual({ sha256: pin, selected: [batch.rows[0]] });
    expect(batch.rows.filter(row => row.manual).map(row => row.request)).toEqual(["first-save", "second-save"]);
  });

  it("rejects a wrong hash, an unanchored report and a receipt for either other file", async () => {
    const { file, pin } = await fileWithPin(receipt);
    await expect(openBatchManualReceipt(file, "0".repeat(64), batch)).rejects.toThrow("BATCH_RECEIPT_DIGEST_MISMATCH");
    for (const other of [
      { ...batch, indexSha256: undefined }, { ...batch, indexSha256: "d".repeat(64) }, { ...batch, sha256: "d".repeat(64) },
    ]) {
      await expect(openBatchManualReceipt(file, pin, other)).rejects.toThrow("BATCH_RECEIPT_SOURCE_MISMATCH");
    }
  });

  it("rejects acknowledgements of completed requests and duplicate or reordered selections", async () => {
    for (const requests of [
      [request("done-save")], [request("first-save"), request("first-save")], [request("second-save"), request("first-save")],
    ]) {
      const { file, pin } = await fileWithPin({ ...receipt, requests });
      await expect(openBatchManualReceipt(file, pin, batch)).rejects.toThrow("INVALID_BATCH_RECEIPT");
    }
  });
});
