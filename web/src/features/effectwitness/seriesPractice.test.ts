import { describe, expect, it } from "vitest";
import { loadExercise } from "./seriesPractice";
import { openSeriesFile, selectedDossier } from "./seriesKit";

describe("offline handoff exercise", () => {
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
