import { describe, expect, it, vi } from "vitest";
import { evidenceSha256 } from "./productLocalApi";
import { canonicalFile } from "./seriesFiles";
import { loadExercise } from "./seriesPractice";
import { openAgentComparison, selectedFacts, comparisonSchema } from "./seriesAgentReports";
import { traceOmission } from "./seriesOmission";
import { omissionCommand } from "./seriesCommand";
import { reviewReplies } from "./seriesReplyReview";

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
  it.each([1, 2, 3])("matches a shared gap in separate files, keeping their order for batch %i", async batch => {
    const { kit, row, record } = await example(batch);
    const inputs = await Promise.all([
      { ...record.facts, engine: { name: "openjiuwen", sdk_version: "0.1.21", tool_calls: 1 } },
      record.facts,
    ].map(async facts => {
      const file = canonicalFile(facts);
      const pin = await hash(file);
      const read = vi.spyOn(file, "arrayBuffer");
      return { file, pin, read };
    }));
    const result = await reviewReplies(kit, row, inputs);
    expect(result).toMatchObject({ failed: 2, matched: 0, gap: {
      batch, replies: 2, missed: batch === 1 ? 2 : 1, added: 0, pending: batch === 1 ? 2 : 3,
      inputs: [{ source: "openjiuwen", sha256: inputs[0].pin }, { source: "direct", sha256: inputs[1].pin }],
    } });
    expect(result.comparison).toBeUndefined();
    expect(result.checks.map(c => c.position)).toEqual([1, 2]);
    expect(result.checks.every(c => c.differences.includes("ORIGINALS"))).toBe(true);
    for (const { read } of inputs) expect(read).toHaveBeenCalledTimes(1);
    const files = result.gap!.inputs;
    const command = omissionCommand(kit, row, "en-US", files);
    expect(command.match(/--compare-brief/g)).toHaveLength(2);
    expect(command.indexOf(inputs[0].pin)).toBeGreaterThan(0);
    expect(command.indexOf(inputs[1].pin)).toBeGreaterThan(command.indexOf(inputs[0].pin));
    expect(command).not.toMatch(/--check-comparison|--recover|--save-|--engine/);
    expect(() => omissionCommand(kit, row, "en-US", [])).toThrow();
    expect(() => omissionCommand(kit, row, "en-US", [files[0], files[0]])).toThrow();
    expect(() => omissionCommand(kit, row, "en-US", [{ ...files[0], sha256: "bad" }])).toThrow();
  });

  it("does not infer shared scope from mixed, forged or duplicated separate replies", async () => {
    const { kit, row, record: { facts } } = await example(1);
    const other = (await example(2)).record.facts;
    const full = await selectedFacts(kit, row);
    const pinned = async (value: unknown) => {
      const file = canonicalFile(value);
      return { file, pin: await hash(file) };
    };
    const direct = await pinned(facts);
    const engine = { name: "openjiuwen", tool_calls: 1, sdk_version: "0.1.21" };
    for (const input of [direct, { ...direct, pin: "4".repeat(64) }, await pinned({ ...full, engine }),
      await pinned({ ...other, engine }), await pinned({ ...facts, engine, write_authorized: true }),
      await pinned({ ...facts, engine, kit: full.kit }), await pinned({ ...facts, engine, extra: "private-text" }),
      await pinned({ ...facts, engine, pending: 0 }), await pinned({ ...facts, engine: { ...engine, tool_calls: 2 } })]) {
      const result = await reviewReplies(kit, row, [direct, input]);
      expect(result.gap).toBeUndefined();
      expect(result.comparison).toBeUndefined();
      expect(result.checks[0].differences).toContain("ORIGINALS");
      expect(JSON.stringify(result)).not.toContain("private-text");
    }
  });

  it("separates complete and mixed replies by position without counting the same holds twice", async () => {
    const { kit, row, record } = await example(1);
    const full = await selectedFacts(kit, row);
    const second = (await example(2)).record.facts;
    const third = (await example(3)).record.facts;
    const engine = (name: string) => ({ name, sdk_version: "1.0.0", tool_calls: 1 });
    const saved = async (value: unknown) => {
      const file = canonicalFile(value);
      const pin = await hash(file);
      return { file, pin, read: vi.spyOn(file, "arrayBuffer") };
    };
    const inputs = await Promise.all([
      { ...third, tool: "inspect_handoff_request", mcp_version: "1.30.0", verified_connections: 1 },
      { ...record.facts, engine: engine("openjiuwen") }, full,
      { ...record.facts, engine: { name: "langgraph", sdk_version: "1.3.2", verified_briefs: 1,
        manual_interrupt: true, handoff_acknowledged: false } },
      { ...second, engine: engine("pydantic-ai") },
    ].map(saved));
    const read = vi.spyOn(kit.file, "arrayBuffer");
    const result = await reviewReplies(kit, row, inputs);
    expect(read).toHaveBeenCalledTimes(1);
    for (const f of inputs) expect(f.read).toHaveBeenCalledTimes(1);
    expect(result.gap).toBeUndefined();
    expect(result.comparison).toBeUndefined();
    expect(result).toMatchObject({ matched: 1, failed: 4, mixed: {
      complete: [3], omissions: [
        { positions: [1], batch: 3, pending: 3, missed: 1, added: 0, simulated: "REOPENED" },
        { positions: [2, 4], batch: 1, pending: 2, missed: 2, added: 0, simulated: "CONFIRMED_AFTER_REVIEW" },
        { positions: [5], batch: 2, pending: 3, missed: 1, added: 0, simulated: "CONTRADICTORY_EVIDENCE" },
      ],
    } });
    expect(result.checks.map(c => c.sha256)).toEqual(inputs.map(v => v.pin));
    expect(result.checks.filter(c => c.differences.includes("ORIGINALS")).map(c => c.position)).toEqual([1, 2, 4, 5]);
    const command = omissionCommand(kit, row, "zh-CN", result.mixed!.inputs);
    expect(command.match(/--compare-brief/g)).toHaveLength(5);
    expect(command).not.toMatch(/--save-|--recover|--engine|--check-comparison/);
    expect(result.mixed!.inputs.map(i => i.sha256)).toEqual(inputs.map(i => i.pin));
    const pair = await reviewReplies(kit, row, [inputs[4], inputs[1]]);
    expect(pair.mixed?.complete).toEqual([]);
    expect(pair.mixed?.omissions.map(g => g.batch)).toEqual([2, 1]);
    const thirdInput = { ...second, engine: engine("pydantic-ai") };
    for (const extra of [inputs[1], { ...inputs[0], pin: "e".repeat(64) }, await saved(record.facts),
      await saved({ ...thirdInput, pending: 4 }), await saved({ ...thirdInput, write_authorized: true }),
      await saved({ ...thirdInput, extra: "private-text" }), await saved({ ...thirdInput, kit: full.kit }),
      await saved({ ...full, engine: engine("openjiuwen") }), await saved({ ...thirdInput, engine: {} })]) {
      const rejected = await reviewReplies(kit, row, [inputs[2], inputs[1], extra]);
      expect(rejected.mixed).toBeUndefined();
      expect(rejected.gap).toBeUndefined();
      expect(rejected.comparison).toBeUndefined();
      expect(JSON.stringify(rejected)).not.toContain("private-text");
    }
  });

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
