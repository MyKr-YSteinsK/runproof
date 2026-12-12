import { readPinnedJson, record, requestKey, type EvidenceFile, type SavedBatch } from "./batchReportModel";

import type { SavedComparison } from "./batchComparisonModel";

export type ReceiptSource = Pick<SavedBatch, "sha256" | "indexSha256" | "manualCount"> & {
  rows: Pick<SavedBatch["rows"][number], "tool" | "key" | "request" | "manual">[];
};

export function earlierQueue(comparison: SavedComparison): ReceiptSource {
  const rows = comparison.rows.filter(row => row.before?.manual).map(({ key, request, tool }) =>
    ({ key, request, tool, manual: true }));
  return { rows, manualCount: rows.length, sha256: comparison.before.reportSha256, indexSha256: comparison.before.indexSha256 };
}

export async function openBatchManualReceipt(file: EvidenceFile, expected: string, batch: ReceiptSource) {
  const { value, pin } = await readPinnedJson(file, expected, "RECEIPT", 16 * 1024);
  if (!record(value) || Object.keys(value).length !== 5 || value.schema !== "runproof.batch-manual-review-receipt/v1" ||
      value.action !== "MANUAL_REVIEW_NO_REPLAY" || !Array.isArray(value.requests) ||
      value.requests.length < 1 || value.requests.length > 8) throw new Error("INVALID_BATCH_RECEIPT");
  if (!batch.indexSha256 || value.index_sha256 !== batch.indexSha256 || value.report_sha256 !== batch.sha256) {
    throw new Error("BATCH_RECEIPT_SOURCE_MISMATCH");
  }
  const keys = value.requests.map((request: unknown) =>
    record(request) && Object.keys(request).length === 2 ? requestKey(request) : null);
  const wanted = new Set(keys);
  const selected = batch.rows.filter(row => row.manual && wanted.has(row.key));
  if (selected.length !== keys.length || selected.some((row, index) => row.key !== keys[index])) {
    throw new Error("INVALID_BATCH_RECEIPT");
  }
  return { sha256: pin, selected };
}

export type SavedManualReceipt = Awaited<ReturnType<typeof openBatchManualReceipt>>;
