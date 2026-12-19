import { describe, expect, it, vi } from "vitest";
import { evidenceSha256 } from "./productLocalApi";
import { canonicalFile } from "./seriesFiles";
import { loadExercise } from "./seriesPractice";
import { openAgentComparison, selectedFacts, comparisonSchema } from "./seriesAgentReports";
import { traceOmission } from "./seriesOmission";
import { omissionCommand } from "./seriesCommand";

const hash = async (f: Blob) => evidenceSha256(await f.arrayBuffer());
// Independent dossier and direct-reply pins from the three Python subset runs.
const controls = [
  ["5472c2a692d1f377b1b7327a14a9ac870c47ae7b191c19f9b251cbdf7442d868",
    "cee0d38f6e9f79076d2755e55c963634696d12b05ca9ad3c8573ee51c4ad4ff7"],
  ["8996a138ad66b9fcc0eb2d5cf32866669a355e1667821dfd2fd91c07c4c4adb7",
    "fb141402c3cc1a606477c983b5b3cdc4f5bdc5fff9c8a0a4a4d15f2e245dad58"],
  ["6563adfd1703a065ae3b0ed39ec6c422f98e17b265ae9b8fcd8744d9d7422b97",
    "6113817f3111232cc1c59acc791233820cbdea679994d3724ba5cbd63fd2976e"],
];

async function example(position: number) {
  const kit = await loadExercise();
  const row = kit.series.rows.find(r => r.request === "CHECKOUT-71")!;
  const [dossier, answer] = controls[position - 1];
  const candidate = await traceOmission(kit, row, dossier);
  if (!candidate) throw new Error("MISSING_CONTROL");
  const facts = await selectedFacts(candidate.opened, candidate.row);
  const reports = [{ metadata: {}, sha256: answer }];
  const record = { schema: comparisonSchema, facts, reports };
  return { kit, row, candidate, record, file: canonicalFile(record) };
}

describe("rejected comparisons and missing inputs", () => {
  it.each([1, 2, 3])("rebuilds the exact evidence and reply when batch %i is omitted", async batch => {
    const { kit, row, candidate, file } = await example(batch);
    const pin = await hash(file);
    const read = vi.spyOn(file, "arrayBuffer");
    await expect(openAgentComparison(kit, row, file, pin)).rejects.toMatchObject({
      message: "AGENT_WRONG_REQUEST", gap: {
        batch, replies: 1, missed: batch === 1 ? 2 : 1, added: 0, pending: batch === 1 ? 2 : 3, sha256: pin,
        simulated: ["CONFIRMED_AFTER_REVIEW", "CONTRADICTORY_EVIDENCE", "REOPENED"][batch - 1],
      },
    });
    expect(read).toHaveBeenCalledTimes(1);
    expect(kit.series.pending).toBe(4);
    expect(row.verdict).toBe("CONTRADICTORY_EVIDENCE");
    expect((await openAgentComparison(candidate.opened, candidate.row, file, pin)).reports).toHaveLength(1);
    const command = omissionCommand(kit, row, "en-US", pin);
    expect(command).toContain("--check-comparison");
    expect(command).toContain(kit.sha256);
    expect(command).toContain(pin);
    expect(command).not.toMatch(/recover|save-|--engine|--acknowledge/);
    expect(() => omissionCommand(kit, row, "zh-CN", "invalid")).toThrow();
  });

  it("stays silent about missing inputs for other requests or inconsistent contents", async () => {
    const { kit, row, record, file, candidate } = await example(1);
    const pin = await hash(file);
    const unrelated = kit.series.rows.find(r => r.request === "BANNER-72")!;
    const reject = async (test: Promise<unknown>) => {
      const error = await test.then(() => null, e => e);
      expect(error).toBeInstanceOf(Error);
      expect(error).not.toHaveProperty("gap");
    };
    await reject(openAgentComparison(kit, unrelated, file, pin));
    await reject(openAgentComparison(kit, row, file, "0".repeat(64)));
    await reject(openAgentComparison({ ...kit, inventory: null }, row, file, pin));
    expect(await traceOmission(candidate.opened, candidate.row, controls[0][0])).toBeUndefined();
    expect(await traceOmission(kit, row, "0".repeat(64))).toBeUndefined();
    const { facts, reports } = record;
    for (const changed of [
      { ...record, reports: [...reports, ...reports] },
      { ...record, reports: [{ metadata: {}, sha256: "0".repeat(64) }] },
      { ...record, facts: { ...facts, write_authorized: true } },
      { ...record, facts: { ...facts, pending: 0 } },
      { ...record, facts: { ...facts, kit: { ...facts.kit, sha256: kit.sha256 } } },
    ]) {
      const other = canonicalFile(changed);
      await reject(openAgentComparison(kit, row, other, await hash(other)));
    }
  });
});
