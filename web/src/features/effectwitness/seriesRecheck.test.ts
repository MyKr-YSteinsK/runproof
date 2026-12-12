import { describe, expect, it } from "vitest";
import { recordedComparison } from "./seriesAgentPractice";
import type { Source } from "./seriesAgentReports";
import { comparisonCommand } from "./seriesCommand";
import { loadExercise } from "./seriesPractice";

describe("offline Agent reply commands", () => {
  it("uses pinned inputs, prompts for every path and only recovers present sources", async () => {
    const kit = await loadExercise();
    const row = kit.series.rows.find(r => r.request === "BANNER-72")!;
    const result = await recordedComparison(kit, row);
    const command = comparisonCommand(kit, row, "zh-CN", result, "comparison");
    expect(command).toContain("& $py -E -S -B -X utf8");
    expect(command).toContain("--kit $rpKit '" + kit.sha256 + "' --investigate-key '" + row.key + "'");
    expect(command).toContain("--check-comparison $rpComparison '" + result.sha256 + "'");
    expect(command).not.toContain("--recover-brief");
    const all = comparisonCommand(kit, row, "en-US", result, "separate");
    expect(all.match(/--compare-brief/g)).toHaveLength(5);
    expect(all.match(/Read-Host/g)).toHaveLength(6);
    for (const r of result.reports) {
      expect(all).toContain(r.sha256);
      expect(comparisonCommand(kit, row, "en-US", result, r.source)).toContain("--recover-brief " + r.source + " $rpRestored");
    }
    const single = { ...result, reports: result.reports.slice(0, 1) };
    expect(() => comparisonCommand(kit, row, "en-US", single, "langgraph")).toThrow();
    expect(() => comparisonCommand(kit, kit.series.rows.find(x => x !== row)!, "en-US", result, "comparison")).toThrow();
    expect(() => comparisonCommand({ ...kit, inventory: null }, row, "en-US", result, "comparison")).toThrow();
    expect(() => comparisonCommand(kit, row, "en-US", { ...result, sha256: "bad'" }, "comparison")).toThrow();
    const spoof = { ...result, reports: [{ ...result.reports[0], source: "invalid'" as Source }] };
    expect(() => comparisonCommand(kit, row, "en-US", spoof, "separate")).toThrow();
  });
});
