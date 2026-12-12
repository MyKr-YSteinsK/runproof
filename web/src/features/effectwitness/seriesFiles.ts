import { origin, reading, type Reading } from "./batchComparisonModel";
import { isHash, openBatchHandoff, readPinnedJson, record, requestKey, type EvidenceFile, type Tool } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";

const maxBytes = 1536 * 1024;
type Receipt = { batch: number; sha256: string };
export type SeriesInput = {
  key: string; tool: Tool; request: string; batches: (Reading | null)[];
  records: Receipt[]; saved: Record<string, unknown>;
};
export type SeriesSource = ReturnType<typeof origin>;
export const invalidSeries = () => new Error("INVALID_BATCH_DOSSIER");

// Same ASCII JSON encoding as the Python producer. Field names are fixed ASCII names.
export function canonicalFile(value: unknown) {
  const text = JSON.stringify(value, (_, item: unknown) => record(item)
    ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);
  return new Blob([text.replace(/[\u007f-\uffff]/g, ch => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0")), "\n"]);
}

function receiptsFor(value: unknown, count: number): Receipt[] {
  if (!Array.isArray(value) || value.length > 32) throw invalidSeries();
  const pins = new Set<string>();
  let previous = "";
  return value.map((item: unknown) => {
    if (!record(item) || Object.keys(item).length !== 2 || typeof item.batch !== "number" ||
        !Number.isInteger(item.batch) || item.batch < 1 || item.batch > count || !isHash(item.sha256) ||
        pins.has(item.sha256) || previous >= item.batch + item.sha256) throw invalidSeries();
    previous = item.batch + item.sha256;
    pins.add(item.sha256);
    return { batch: item.batch, sha256: item.sha256 };
  });
}

function parseCases(value: unknown, size: number, receipts: Receipt[]): SeriesInput[] {
  if (!Array.isArray(value) || value.length < 1 || value.length > size * 8) throw invalidSeries();
  const seen = new Set<string>();
  return value.map((saved: unknown) => {
    const key = requestKey(saved);
    if (!key || seen.has(key) || !record(saved) || !Array.isArray(saved.batches) || saved.batches.length !== size) {
      throw invalidSeries();
    }
    seen.add(key);
    const tool = saved.tool as Tool;
    const request = saved.request_id as string;
    const batches = saved.batches.map((item: unknown) => reading(item, tool, request));
    const records = receiptsFor(saved.records, size);
    if (!batches.some(Boolean) || records.some(r => !batches[r.batch - 1]?.manual ||
        !receipts.some(s => r.batch === s.batch && r.sha256 === s.sha256))) throw invalidSeries();
    return { key, tool, request, batches, records, saved };
  });
}

async function checkSource(raw: string, source: SeriesSource, position: number, rows: SeriesInput[], receipts: Receipt[]) {
  const index = new Blob([raw]);
  const { value } = await readPinnedJson(index, source.indexSha256, "INDEX", 16 * 1024);
  if (!record(value) || value.report_sha256 !== source.reportSha256 || !Array.isArray(value.cases) ||
      value.cases.length < 1 || value.cases.length > 8) throw invalidSeries();
  // Each batch can have a different order. Restore it from its own pinned index.
  const members = rows.flatMap(row => {
    const sample = row.batches[position];
    return sample ? [{ id: { tool: row.tool, request_id: row.request }, records: row.records, sample }] : [];
  });
  const ordered = value.cases.map((files: unknown) => {
    const i = record(files) ? members.findIndex(item => item.sample.entrySha256 === files["entry.json"]) : -1;
    if (i < 0) throw invalidSeries();
    return members.splice(i, 1)[0];
  });
  if (members.length) throw invalidSeries();
  const pending = ordered.filter(item => item.sample.manual).map(item => item.id);
  const report = canonicalFile({
    schema: "runproof.saved-batch-review/v1",
    selection: ordered.map(item => ({ ...item.id, entry_sha256: item.sample.entrySha256 })),
    review: {
      cases: ordered.map(item => ({ ...item.id, evidence: item.sample.evidence })),
      manual_review: pending, checked: ordered.length, provider_requests: 0,
      status: pending.length ? "MANUAL_REVIEW_REQUIRED" : "SAVED_REVIEWS_CHECKED",
    },
  });
  await openBatchHandoff(index, report, source.indexSha256);
  for (const receipt of receipts.filter(r => r.batch === position + 1)) {
    const requests = ordered.filter(item => item.records.some(r => r.sha256 === receipt.sha256)).map(item => item.id);
    const file = canonicalFile({ schema: "runproof.batch-manual-review-receipt/v1", action: "MANUAL_REVIEW_NO_REPLAY",
      index_sha256: source.indexSha256, report_sha256: source.reportSha256, requests });
    if (!requests.length || await evidenceSha256(await file.arrayBuffer()) !== receipt.sha256) {
      throw new Error("DOSSIER_RECEIPT_MISMATCH");
    }
  }
}

export async function readSeriesFiles(file: EvidenceFile, expected: string) {
  const { value, pin } = await readPinnedJson(file, expected, "DOSSIER", maxBytes);
  if (!record(value) || value.schema !== "runproof.investigation-series/v1" || !record(value.series) ||
      await evidenceSha256(await canonicalFile(value).arrayBuffer()) !== pin) throw invalidSeries();
  const { series } = value;
  if (!Array.isArray(series.handoffs) || series.handoffs.length < 2 || series.handoffs.length > 8 ||
      (series.scope !== "ONE" && series.scope !== "ALL") || series.provider_requests !== 0) throw invalidSeries();
  const sources = series.handoffs.map(origin);
  if (new Set(sources.map(item => item.indexSha256)).size !== sources.length) throw invalidSeries();
  const receipts = receiptsFor(series.receipts, sources.length);
  const rows = parseCases(series.cases, sources.length, receipts);
  if (series.scope === "ONE" && rows.length !== 1) throw invalidSeries();
  for (const [i, handoff] of series.handoffs.entries()) {
    if (series.scope === "ONE") {
      if (Object.keys(handoff).length !== 3 || "index_json" in handoff) throw invalidSeries();
    } else {
      if (typeof handoff.index_json !== "string") throw invalidSeries();
      await checkSource(handoff.index_json, sources[i], i, rows, receipts);
    }
  }
  return { series, sources, receipts, rows, sha256: pin };
}
