import { describe, expect, it } from "vitest";
import { canonicalFile, readSeriesFiles } from "./seriesFiles";
import { evidenceSha256 } from "./productLocalApi";

const pin = async (file: Blob) => evidenceSha256(await file.arrayBuffer());
const first = { tool: "inspect_config_save", request_id: "save-a" };
const second = { tool: "inspect_config_save", request_id: "save-b" };
const entry = (id: string, tag: string) => ({
  entry_sha256: tag.repeat(64), evidence: {
    requestNumber: id, status: "NEEDS_REVIEW", next: "MANUAL_REVIEW_NO_REPLAY", reason: "READBACK_UNAVAILABLE",
    beforeVersion: "1", currentVersion: null, originalVersion: null, snapshotSha256: null,
    intentSha256: "a".repeat(64), handoffSha256: "b".repeat(64), handoffVerification: "VERIFIED_ANCHORED",
  },
});

async function source(items: [typeof first, ReturnType<typeof entry>][]) {
  const report = canonicalFile({
    schema: "runproof.saved-batch-review/v1",
    selection: items.map(([id, row]) => ({ ...id, entry_sha256: row.entry_sha256 })),
    review: { cases: items.map(([id, row]) => ({ ...id, evidence: row.evidence })),
      checked: items.length, manual_review: items.map(([id]) => id), provider_requests: 0, status: "MANUAL_REVIEW_REQUIRED" },
  });
  const report_sha256 = await pin(report);
  const index = canonicalFile({
    schema: "runproof.batch-evidence-handoff/v1", report_sha256,
    cases: items.map(([, row]) => ({ "entry.json": row.entry_sha256,
      "intent.json": row.evidence.intentSha256, "handoff.txt": row.evidence.handoffSha256 })),
  });
  return { index_json: await index.text(), index_sha256: await pin(index), report_sha256, status: "VERIFIED_BY_RECOMPUTATION" };
}

async function fixture() {
  const a = entry(first.request_id, "1"), b = entry(second.request_id, "2");
  const handoffs = [await source([[first, a], [second, b]]), await source([[second, b], [first, a]]),
    await source([[first, a]])];
  const { index_sha256, report_sha256 } = handoffs[1];
  const receipt = { batch: 2, sha256: await pin(canonicalFile({ schema: "runproof.batch-manual-review-receipt/v1",
    action: "MANUAL_REVIEW_NO_REPLAY", index_sha256, report_sha256, requests: [second, first] })) };
  return { schema: "runproof.investigation-series/v1", series: { handoffs, receipts: [receipt], scope: "ALL",
    provider_requests: 0, cases: [
      { ...first, batches: [a, a, a], records: [receipt] },
      { ...second, batches: [b, b, null], records: [receipt] },
    ] } };
}

async function load(value: unknown) {
  const file = canonicalFile(value);
  return readSeriesFiles(file, await pin(file));
}

describe("ordered series records", () => {
  it("rebuilds pinned reports and receipt from three different member orders", async () => {
    const result = await load(await fixture());
    expect(result.sources).toHaveLength(3);
    expect(result.rows[1].batches[2]).toBeNull();
    expect(result.rows[0].records[0].batch).toBe(2);
  });

  it("rejects a changed index, report or receipt even if the outer pin was updated", async () => {
    for (const mutate of [
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.handoffs[1].index_json += " "; },
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.handoffs[2] = s.handoffs[1]; },
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.cases[1].batches[0]!.evidence.beforeVersion = "2"; },
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.cases[1].records = []; },
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.receipts[0].batch = 1; },
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.receipts.push(s.receipts[0]); },
      (s: Awaited<ReturnType<typeof fixture>>["series"]) => { s.cases[0].batches[2] = null; },
    ]) {
      const value = await fixture();
      mutate(value.series);
      await expect(load(value)).rejects.toThrow();
    }
  });

  it("requires exact outer bytes and a bounded file before rebuilding", async () => {
    const value = await fixture();
    const file = canonicalFile(value);
    await expect(readSeriesFiles(file, "f".repeat(64))).rejects.toThrow("DOSSIER_DIGEST_MISMATCH");
    const duplicate = new Blob(['{"schema":"other",', (await file.text()).slice(1)]);
    await expect(readSeriesFiles(duplicate, await pin(duplicate))).rejects.toThrow("INVALID_BATCH_DOSSIER");
    await expect(readSeriesFiles({ size: 1536 * 1024 + 1, arrayBuffer() { throw Error("read"); } },
      "a".repeat(64))).rejects.toThrow("DOSSIER_SIZE");
    expect(await canonicalFile({ unicode: "证🔎" }).text()).toBe('{"unicode":"\\u8bc1\\ud83d\\udd0e"}\n');
  });

  it("accepts one selected request only with manifests removed", async () => {
    const { series, schema } = await fixture();
    series.scope = "ONE";
    series.cases.pop();
    await expect(load({ schema, series })).rejects.toThrow();
    const handoffs = series.handoffs.map(({ index_json, ...item }) => item);
    const value = { schema, series: { ...series, handoffs } };
    expect((await load(value)).rows).toHaveLength(1);
    value.series.cases[0].records[0].batch = 4;
    await expect(load(value)).rejects.toThrow();
  });
});
