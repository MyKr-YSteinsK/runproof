import { describe, expect, it } from "vitest";
import { loadExercise } from "./seriesPractice";
import { assessLoss } from "./seriesModel";
import { openSeriesFile, selectedDossier } from "./seriesKit";

describe("offline handoff exercise", () => {
  it("shows how much each omitted batch would hide without altering real findings", async () => {
    const { series } = await loadExercise();
    const original = JSON.stringify(series);
    const impact = assessLoss(series);
    expect(impact.map(d => d.missed)).toEqual([2, 1, 1]);
    expect(impact[0].changes.map(c => c.row.request)).toEqual(["CHECKOUT-71", "INVOICE-73"]);
    expect(impact[2].changes.map(c => c.impact)).toEqual(["CONFLICT_HIDDEN", "HOLD_MISSED"]);
    expect(JSON.stringify(series)).toEqual(original);
    const one = await selectedDossier(series, series.rows[0].key);
    const visible = (await openSeriesFile(one.file, one.sha256)).series;
    expect(assessLoss(visible).map(item => item.missed)).toEqual([1, 0, 0]);
    expect(assessLoss({ ...visible, sources: visible.sources.slice(0, 2) })).toEqual([]);
  });
  it("rebuilds three reports, five decisions and three original receipts", async () => {
    const { series, inventory } = await loadExercise();
    expect(inventory?.distinct).toBe(37);
    expect([series.sources.length, series.receipts.length, series.checked, series.pending]).toEqual([3, 3, 5, 4]);
    expect(series.rows.map(row => [row.request, row.verdict, row.lastSeen, row.receipt])).toEqual([
      ["CHECKOUT-71", "CONTRADICTORY_EVIDENCE", 3, "SERIES_REVIEW"],
      ["BANNER-72", "CONFIRMED_AFTER_REVIEW", 3, "NOT_PENDING"],
      ["INVOICE-73", "REUSED_EVIDENCE", 3, "SERIES_REVIEW"],
      ["ALERTS-74", "PENDING", 2, "RECORDED"],
      ["CATALOG-75", "REOPENED", 3, "UNCHECKED"],
    ]);
    for (const row of series.rows) {
      const out = await selectedDossier(series, row.key);
      const checked = await openSeriesFile(out.file, out.sha256);
      expect(checked.series.rows).toEqual([row]);
      expect(checked.series.pending).toBe(4);
      for (const other of series.rows.filter(item => item.key !== row.key)) {
        expect(await out.file.text()).not.toContain(other.request);
      }
    }
  });
});
