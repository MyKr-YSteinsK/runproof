import { describe, expect, it } from "vitest";
import { evidenceSha256 } from "./productLocalApi";
import { canonicalFile } from "./seriesFiles";
import { checkedContent, openSeriesFile, selectedDossier } from "./seriesKit";

async function request() {
  const id = { tool: "inspect_config_save", request_id: "incident-one" };
  const entry = { entry_sha256: "a".repeat(64), evidence: {
    status: "NEEDS_REVIEW", next: "MANUAL_REVIEW_NO_REPLAY", requestNumber: id.request_id,
    reason: "READBACK_UNAVAILABLE", intentSha256: "9".repeat(64), handoffVerification: "VERIFIED_ANCHORED",
  } };
  const scope = {
    pending: 1, checked: 4, status: "MANUAL_REVIEW_REQUIRED", receipts: [], provider_requests: 0, scope: "ONE",
    queue: { UNCHECKED: 1, RECORDED: 0, UNLISTED: 0, SERIES_REVIEW: 0 },
    handoffs: ["a", "b"].map(x => ({ index_sha256: x.repeat(64), report_sha256: "e".repeat(64),
      status: "VERIFIED_BY_RECOMPUTATION" })),
    cases: [{ ...id, requires_manual_review: true, action: "MANUAL_REVIEW_NO_REPLAY", records: [], receipt: "UNCHECKED",
      batches: [entry, null], verdict: "PENDING", manual_batches: [1], conflict_batches: [], repeated_proofs: [],
      needed: "readback", last_seen: 1 }],
  };
  const file = canonicalFile({ schema: "runproof.investigation-series/v1", series: scope });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

describe("received investigation originals", () => {
  it("uses a single read and reproduces the exact selected bytes with no hidden metadata", async () => {
    const { file, pin } = await request();
    let reads = 0;
    const opened = await openSeriesFile({ size: file.size, arrayBuffer() { reads++; return file.arrayBuffer(); } }, pin);
    expect(reads).toBe(1);
    expect(opened.inventory).toBeNull();
    const saved = await selectedDossier(opened.series, opened.series.rows[0].key);
    expect(await saved.file.text()).toBe(await file.text());
    expect(saved.sha256).toBe(pin);
    await expect(selectedDossier(opened.series, "inspect_saved_request:incident-one")).rejects.toThrow();
    opened.series.rows[0].batches[0]!.evidence.files = { another: "unrelated" };
    await expect(selectedDossier(opened.series, opened.series.rows[0].key)).rejects.toThrow();
  });

  it("refuses to present a selected summary as a complete kit", async () => {
    const { file } = await request();
    const kit = canonicalFile({ schema: "runproof.investigation-kit/v1", dossier: JSON.parse(await file.text()), files: {} });
    await expect(openSeriesFile(kit, await evidenceSha256(await kit.arrayBuffer()))).rejects.toThrow();
  });

  it("checks bytes and role limits even if two files share a digest", async () => {
    const pin = await evidenceSha256(new TextEncoder().encode("test").buffer);
    await checkedContent("dGVzdA==", pin, 4);
    for (const value of ["ZGF0YQ==", "dGVzdA", "dGVzdA==\n", null]) {
      await expect(checkedContent(value, pin, 4)).rejects.toThrow();
    }
    await expect(checkedContent("dGVzdA==", pin, 3)).rejects.toThrow();
  });
});
