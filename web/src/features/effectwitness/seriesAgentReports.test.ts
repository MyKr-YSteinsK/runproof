import { describe, expect, it } from "vitest";
import { evidenceSha256 } from "./productLocalApi";
import { agentSamples, partialExample, recordedComparison } from "./seriesAgentPractice";
import { assessLoss } from "./seriesModel";
import { exerciseInputs, reviewReplies } from "./seriesReplyReview";
import { openAgentComparison } from "./seriesAgentReports";
import { canonicalFile } from "./seriesFiles";
import { loadExercise } from "./seriesPractice";

const digest = async (file: Blob) => evidenceSha256(await file.arrayBuffer());
const banner = "inspect_config_save:BANNER-72";

describe("checked Agent replays", () => {
  it.each(Object.keys(agentSamples))("checks the unedited two-batch records before testing them on the full %s kit", async key => {
    const opened = await loadExercise();
    const row = opened.series.rows.find(r => r.key === key)!;
    const sample = await partialExample(opened, row);
    expect(sample.facts).toMatchObject({ pending: 2, checked: 5, write_authorized: false, provider_requests: 0,
      kit: { sha256: "c5f9cd5570626c9e629bb8e50254fdbd074d1307c75578d76cb059c8987edd7d" } });
    const limited = sample.facts.cases[0];
    expect(limited.requires_manual_review).toBe(false);
    expect(limited.batches).toHaveLength(2);
    expect(sample.reports.map(r => r.source)).toEqual(["direct", "openjiuwen", "pydantic-ai", "langgraph", "mcp"]);
    const original = await recordedComparison(opened, row);
    const inputs = await exerciseInputs(sample, "recorded");
    for (const { file, pin } of inputs) {
      expect(await evidenceSha256(await file.arrayBuffer())).toBe(pin);
      expect(original.reports.some(r => r.sha256 === pin)).toBe(false);
    }
    const checked = await reviewReplies(opened, row, inputs);
    expect(checked).toMatchObject({ matched: 0, failed: 5, facts: { pending: 4, write_authorized: false },
      gap: { batch: 1, replies: 5, pending: 2, missed: 2, added: 0, simulated: limited.verdict } });
    expect(checked.checks.every(c => c.differences.includes("ORIGINALS"))).toBe(true);
    expect(checked.comparison).toBeUndefined();
    const missed = assessLoss(opened.series).find(o => o.batch === checked.gap!.batch)!.missedRows;
    expect(missed.map(r => r.request)).toEqual(["CHECKOUT-71", "INVOICE-73"]);
    expect(missed.map(r => r.verdict)).toEqual(["CONTRADICTORY_EVIDENCE", "REUSED_EVIDENCE"]);
    expect(missed.includes(row)).toBe(key !== banner);
    expect((await recordedComparison(opened, row)).sha256).toBe(original.sha256);
  });

  it("requires the complete practice originals, selected request and pinned two-batch records", async () => {
    const kit = await loadExercise();
    const row = kit.series.rows.find(r => r.key === banner)!;
    await expect(partialExample({ ...kit, inventory: null }, row)).rejects.toThrow();
    await expect(partialExample({ ...kit, sha256: "a".repeat(64) }, row)).rejects.toThrow();
    await expect(partialExample(kit, { ...row })).rejects.toThrow();
    await expect(partialExample(kit, kit.series.rows.find(r => r.request === "ALERTS-74")!)).rejects.toThrow();
    const { bytes, pin } = agentSamples[banner].partial;
    await expect(openAgentComparison(kit, row, new Blob([bytes]), pin))
      .rejects.toMatchObject({ gap: { batch: 1, replies: 5 } });
    await expect(openAgentComparison(kit, row, new Blob([bytes + " "]), pin)).rejects.toThrow("DIGEST_MISMATCH");
  });

  it("recovers the exact SDK and local replies for both dispositions while four requests stay open", async () => {
    const kit = await loadExercise();
    for (const key of Object.keys(agentSamples)) {
      const row = kit.series.rows.find(r => r.key === key)!;
      const opened = await recordedComparison(kit, row);
      expect(opened.facts.pending).toBe(4);
      expect(opened.facts.cases[0].requires_manual_review).toBe(key !== banner);
      expect(opened.reports.map(r => r.source).sort()).toEqual(["direct", "langgraph", "mcp", "openjiuwen", "pydantic-ai"]);
      expect(opened.reports.find(r => r.source === "langgraph")?.paused).toBe(true);
      expect(await digest(opened.file)).toBe(opened.sha256);
      for (const r of opened.reports) {
        expect(await digest(r.file)).toBe(r.sha256);
        expect(JSON.parse(await r.file.text())).toEqual({ ...opened.facts, ...r.metadata });
      }
    }
  });

  it("checks the pin, complete kit and selected request independently, and consumes bytes once", async () => {
    const kit = await loadExercise();
    const row = kit.series.rows.find(r => r.key === banner)!;
    const { file, sha256 } = await recordedComparison(kit, row);
    let reads = 0;
    await openAgentComparison(kit, row, { size: file.size, arrayBuffer() { reads++; return file.arrayBuffer(); } }, sha256);
    expect(reads).toBe(1);
    await expect(openAgentComparison(kit, row, file, "a".repeat(64))).rejects.toThrow("DIGEST_MISMATCH");
    await expect(openAgentComparison(kit, kit.series.rows.find(r => r !== row)!, file, sha256)).rejects.toThrow("AGENT_WRONG_REQUEST");
    await expect(openAgentComparison({ ...kit, inventory: null }, row, file, sha256)).rejects.toThrow("AGENT_KIT_REQUIRED");
    await expect(openAgentComparison({ ...kit, sha256: "a".repeat(64) }, row, file, sha256)).rejects.toThrow("AGENT_WRONG_REQUEST");
    await expect(openAgentComparison(kit, { ...row }, file, sha256)).rejects.toThrow("AGENT_KIT_REQUIRED");
  });

  it("rejects changed or duplicated reports and forged authority even when rehashed", async () => {
    const kit = await loadExercise();
    const row = kit.series.rows.find(r => r.key === banner)!;
    const { file } = await recordedComparison(kit, row);
    const raw = await file.text();
    async function check(value: Blob, error: string) {
      await expect(openAgentComparison(kit, row, value, await digest(value))).rejects.toThrow(error);
    }
    const { facts, reports, schema } = JSON.parse(raw);
    const invalid = "INVALID_AGENT_RECORD";
    const bad = (changes: Record<string, unknown>, error = invalid) =>
      check(canonicalFile({ schema, facts, reports, ...changes }), error);
    await bad({ facts: { ...facts, pending: 0 } }, "AGENT_GROUP_CHANGED");
    await bad({ facts: { ...facts, issuer: "SIGNED" } }, "AGENT_AUTHORITY_CHANGED");
    await bad({ facts: { ...facts, write_authorized: true } }, "AGENT_AUTHORITY_CHANGED");
    await bad({ facts: { ...facts, cases: [{ ...facts.cases[0], recorded_batches: [] }] } }, "AGENT_FINDING_CHANGED");
    await bad({ reports: [reports[0], reports[0]] }, "AGENT_DUPLICATE_SOURCE");
    await bad({ reports: [{ ...reports[0], sha256: "f".repeat(64) }] }, "AGENT_REPLY_CHANGED");
    await bad({ reports: [] });
    await bad({ reports: [...reports, reports[0]] });
    await bad({ reports: [{ ...reports[0], metadata: { write_authorized: true } }] });
    await bad({ extra: 1 });
    await check(new Blob([raw.replace('"facts":', '"facts":null,"facts":')]), invalid);
    await check(new Blob([raw.replace('"manual_interrupt":true', '"manual_interrupt":false')]), invalid);
    await check(new Blob([raw.replace('"verified_connections":1', '"verified_connections":2')]), invalid);
    await check(new Blob([raw.replace('"tool_calls":1', '"tool_calls":true')]), invalid);
  });
});
