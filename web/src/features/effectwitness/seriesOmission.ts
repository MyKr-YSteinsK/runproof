import { canonicalFile, invalidSeries } from "./seriesFiles";
import { isHash } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";
import { kitMembers, openSeriesFile, savedRow, selectedDossier, type OpenSeries } from "./seriesKit";
import { rebuildSeriesRow, type SavedSeries, type SeriesRow } from "./seriesModel";

type Handoff = { index_json: string; index_sha256: string; report_sha256: string };
type Projection = Omit<SavedSeries, "sha256">;

function without<T>(list: T[], index: number) {
  return [...list.slice(0, index), ...list.slice(index + 1)];
}

function project(series: SavedSeries, handoffs: Handoff[], index: number): Projection {
  const rebase = (items: SavedSeries["receipts"]) => items.flatMap(r =>
    r.batch === index + 1 ? [] : [{ ...r, batch: r.batch > index + 1 ? r.batch - 1 : r.batch }]);
  const receipts = rebase(series.receipts);
  // Recreate first appearance order from each retained index. Dropping the first
  // batch can change the order even when every request is still present.
  const ordered = new Set<SeriesRow>();
  handoffs.forEach((source, i) => {
    if (i === index) return;
    const entries = JSON.parse(source.index_json).cases;
    for (const entry of entries) {
      const match = series.rows.find(row => row.batches[i]?.entrySha256 === entry["entry.json"]);
      if (!match) throw invalidSeries();
      ordered.add(match);
    }
  });
  const rows = [...ordered].map(({ key, tool, request, records, batches }) => rebuildSeriesRow({
    key, tool, request, records: rebase(records), batches: without(batches, index),
  }, receipts));
  const totals = { RECORDED: 0, UNLISTED: 0, UNCHECKED: 0, SERIES_REVIEW: 0 };
  for (const row of rows) if (row.receipt !== "NOT_PENDING") totals[row.receipt]++;
  return { rows, receipts, sources: without(series.sources, index), checked: rows.length,
    pending: rows.filter(row => row.manual).length, totals, one: false };
}

async function reopen(projected: Projection, handoffs: Handoff[], files: Record<string, string>) {
  const { checked, pending, receipts, totals } = projected;
  const series = { scope: "ALL", status: pending ? "MANUAL_REVIEW_REQUIRED" : "SERIES_CHECKED",
    checked, pending, provider_requests: 0, handoffs, receipts, queue: totals, cases: projected.rows.map(savedRow) };
  const { used } = kitMembers(series, projected);
  const file = canonicalFile({ schema: "runproof.investigation-kit/v1",
    dossier: { schema: "runproof.investigation-series/v1", series },
    files: Object.fromEntries([...used.keys()].map(pin => [pin, files[pin]])) });
  return openSeriesFile(file, await evidenceSha256(await file.arrayBuffer()));
}

// A dossier hash can narrow the search. The caller must still verify the entire
// candidate against every saved reply. Never offer a projected kit for download.
export async function* traceOmissions(original: OpenSeries, selected: SeriesRow, wanted: ReadonlySet<string>) {
  const { series } = original;
  if (!original.inventory || series.sources.length < 3 || !series.rows.includes(selected) || !wanted.size) return;
  const bytes = await original.file.arrayBuffer();
  if (await evidenceSha256(bytes) !== original.sha256) return;
  const data = JSON.parse(new TextDecoder().decode(bytes));
  const handoffs: Handoff[] = data.dossier.series.handoffs;
  const missing = new Set(wanted);
  for (let i = 0; i < handoffs.length && missing.size; i++) {
    const projected = project(series, handoffs, i);
    if (!projected.rows.some(row => row.key === selected.key)) continue;
    const dossier = (await selectedDossier(projected, selected.key)).sha256;
    if (!missing.delete(dossier)) continue;
    const opened = await reopen(projected, without(handoffs, i), data.files);
    const row = opened.series.rows.find(r => r.key === selected.key)!;
    const holds = (s: SavedSeries) => new Set(s.rows.filter(r => r.manual).map(r => r.key));
    const before = holds(series), after = holds(opened.series);
    yield { dossier, opened, row, gap: {
      batch: i + 1, pending: opened.series.pending, simulated: row.verdict,
      missed: [...before].filter(k => !after.has(k)).length, added: [...after].filter(k => !before.has(k)).length,
    } };
  }
}

export async function traceOmission(original: OpenSeries, selected: SeriesRow, dossier: unknown) {
  if (!isHash(dossier)) return;
  for await (const match of traceOmissions(original, selected, new Set([dossier]))) return match;
}
