import { describe, expect, it } from "vitest";
import { loadExercise } from "./seriesPractice";
import { seriesCommand } from "./seriesCommand";
import { openSeriesFile, selectedDossier } from "./seriesKit";

describe("recomputing an incident from the browser", () => {
  it("separates a whole kit check from a specific request with both pins", async () => {
    const data = await loadExercise();
    const row = data.series.rows[0];
    const source = seriesCommand(data, row, "zh-CN", "direct");
    expect(source).toContain("--kit $rpKit '" + data.sha256 + "'");
    expect(source).not.toContain("--investigate-key");
    expect(source.match(/Read-Host/g)).toHaveLength(1);
    const one = await selectedDossier(data.series, row.key);
    const focused = seriesCommand(data, row, "en-US", "openjiuwen", one.sha256);
    expect(focused).toContain("--verify-dossier $rpFile --dossier-sha256 '" + one.sha256 + "'");
    expect(focused).toContain("--investigate-key '" + row.key + "'");
    expect(focused).toContain("--audit-dir $rpAudit");
    expect(focused).toContain("& $sdkPy -E -s");
    expect(focused.match(/Read-Host/g)).toHaveLength(2);
    expect(focused).not.toContain(data.series.rows[1].request);
    expect(focused).not.toContain("--handoff");
    expect(seriesCommand(data, row, "zh-CN", "pydantic-ai")).not.toContain("--audit-dir");
  });

  it("retains exact directory order and every receipt when opened without a kit", async () => {
    const { series } = await loadExercise();
    const one = await selectedDossier(series, series.rows[2].key);
    const data = await openSeriesFile(one.file, one.sha256);
    const command = seriesCommand(data, data.series.rows[0], "zh-CN", "direct");
    const pins = [...series.sources.map(s => s.indexSha256), ...series.receipts.map(r => r.sha256), one.sha256];
    expect(command.match(/[a-f0-9]{64}/g)).toEqual(pins);
    expect(command).not.toContain("--kit");
    expect(command).toContain("--investigate-key 'inspect_config_save:INVOICE-73'");
    expect(command.match(/Read-Host/g)).toHaveLength(7);
  });

  it("never interpolates an unknown request, engine, or digest", async () => {
    const data = await loadExercise();
    const row = data.series.rows[0];
    expect(() => seriesCommand(data, row, "zh-CN", "direct", "bad'")).toThrow();
    expect(() => seriesCommand(data, row, "zh-CN", "unknown" as "direct")).toThrow();
    expect(() => seriesCommand(data, data.series.rows[1], "en-US", "direct", "")).toThrow();
    expect(() => seriesCommand(data, { ...row, key: "'bad" }, "en-US", "direct")).toThrow();
  });
});
