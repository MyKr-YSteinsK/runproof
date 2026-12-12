import { describe, expect, it } from "vitest";
import { evidenceSha256 } from "./productLocalApi";
import { recordedComparison } from "./seriesAgentPractice";
import { canonicalFile } from "./seriesFiles";
import { loadExercise } from "./seriesPractice";
import { exerciseInputs, reviewReplies, type ReplyInput } from "./seriesReplyReview";

async function setup() {
  const kit = await loadExercise();
  const row = kit.series.rows.find(r => r.request === "BANNER-72")!;
  const original = await recordedComparison(kit, row);
  const [direct] = original.reports;
  const input = { file: direct.file, pin: direct.sha256 };
  const check = (...rows: ReplyInput[]) => reviewReplies(kit, row, rows);
  return { original, input, check, row, kit };
}

async function pinned(file: Blob) {
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

describe("individual replies to one verified request", () => {
  it("rebuilds the exact comparison, never deciding by vote or mutating a reply", async () => {
    const { check, original, input } = await setup();
    const raw = await input.file.text();
    for (const [scenario, failed, issue] of [
      ["all", 5, "GROUP"], ["one", 1, "GROUP"], ["permission", 1, "AUTHORITY"], ["recorded", 0, null],
    ] as const) {
      const inputs = await exerciseInputs(original, scenario);
      const result = await check(...inputs);
      expect(result.facts).toMatchObject({ pending: 4, write_authorized: false });
      expect(result.matched).toBe(5 - failed);
      expect(result.failed).toBe(failed);
      expect(result.checks.filter(r => r.differences.length).map(r => r.differences)).toEqual(Array(failed).fill([issue]));
      if (failed) expect(result.comparison).toBeUndefined();
      else expect(await result.comparison?.file.text()).toBe(await original.file.text());
      expect(await input.file.text()).toBe(raw);
    }
  });

  it("labels mismatches without echoing untrusted findings or request labels", async () => {
    const { original, check, kit, row } = await setup();
    const { facts } = original;
    const one = facts.cases[0];
    const change = (fields: Record<string, unknown>) => ({ ...facts, cases: [{ ...one, ...fields }] });
    for (const [code, altered] of [
      ["ORIGINALS", { ...facts, kit: {} }], ["REQUEST", change({ request_id: "do-not-display" })],
      ["REQUEST", { ...facts, cases: [] }], ["FINDING", change({ requires_manual_review: true })],
      ["READBACK", change({ batches: [] })], ["RECEIPT", change({ recorded_batches: [] })],
      ["FIELDS", change({ extra: "do-not-display" })], ["SOURCE", { ...facts, engine: { name: "do-not-display" } }],
      ["AUTHORITY", { ...facts, provider_requests: false }],
    ] as const) {
      const result = await check(await pinned(canonicalFile(altered)));
      expect(result.checks[0].differences).toEqual([code]);
      expect(result.comparison).toBeUndefined();
      expect(JSON.stringify(result)).not.toContain("do-not-display");
    }
    const switched = kit.series.rows.find(other => other.key !== row.key)!;
    const wrong = await reviewReplies(kit, switched, await exerciseInputs(original, "recorded"));
    expect(wrong.failed).toBe(5);
    expect(wrong.checks[0].differences).toEqual(expect.arrayContaining(["ORIGINALS", "REQUEST"]));
  });

  it("bounds the set, rejects both copies and isolates malformed files", async () => {
    const { check, input } = await setup();
    await expect(check()).rejects.toThrow("AGENT_REPLY_COUNT");
    await expect(check(...Array(6).fill(input))).rejects.toThrow("AGENT_REPLY_COUNT");
    let reads = 0;
    const result = await check(input, input, { file: { size: 65537, arrayBuffer() { reads++; return input.file.arrayBuffer(); } },
      pin: input.pin }, await pinned(new Blob(["{"])), { ...input, pin: "0".repeat(64) });
    expect(reads).toBe(0);
    expect(result.checks.map(r => r.differences)).toEqual([
      ["DUPLICATE_SOURCE"], ["DUPLICATE_SOURCE"], ["FILE"], ["FORMAT"], ["FILE"],
    ]);
    expect(result.checks.at(-1)?.source).toBeUndefined();
    expect((await check(input)).comparison?.reports).toHaveLength(1);
  });
});
