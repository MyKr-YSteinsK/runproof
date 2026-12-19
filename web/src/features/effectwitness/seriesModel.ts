import { isHash, observations, record, type EvidenceFile, type FollowUp } from "./batchReportModel";
import type { Reading } from "./batchComparisonModel";
import { invalidSeries, readSeriesFiles, type SeriesInput } from "./seriesFiles";

type Need = FollowUp | "identity" | "distinct" | null;
type Verdict = "CONTRADICTORY_EVIDENCE" | "ORIGINAL_IDENTITY_MISMATCH" | "ORIGINAL_IDENTITY_UNAVAILABLE"
  | "PENDING" | "REOPENED" | "REUSED_EVIDENCE" | "CONFIRMED_AFTER_REVIEW"
  | "CONFIRMED_COMMITTED" | "CONFIRMED_ROLLED_BACK" | "SAVED_EFFECTS_CONFIRMED";
type Held = "RECORDED" | "UNLISTED" | "UNCHECKED" | "SERIES_REVIEW";
export type SeriesRow = Omit<SeriesInput, "saved"> & {
  lastSeen: number; verdict: Verdict; conflicts: number[]; manualBatches: number[]; repeats: number[][];
  needed: Need; manual: boolean; receipt: Held | "NOT_PENDING";
};
type Files = Awaited<ReturnType<typeof readSeriesFiles>>;
type Stage = { sample: Reading; number: number };
const byNumber = (a: number, b: number) => a - b;

function observationsByWrite(stages: Stage[]) {
  const conflicts = new Set<number>();
  const proofs = new Map<string, Set<number>>();
  const identities = new Set<string>();
  const outcomes = new Map<string, { committed: Set<number>; rolled: Set<number>; before: unknown }>();
  function proof(digest: string, number: number) {
    if (!proofs.has(digest)) proofs.set(digest, new Set());
    proofs.get(digest)!.add(number);
  }
  for (const { sample, number } of stages) {
    const item = sample.evidence;
    if (sample.identity) identities.add(sample.identity);
    const key = sample.identity ?? "unmatched-" + number;
    const before = (record(item.original) ? item.original : item).beforeVersion;
    if (!outcomes.has(key)) outcomes.set(key, { committed: new Set(), rolled: new Set(), before });
    const group = outcomes.get(key)!;
    if (group.before !== before) throw invalidSeries();
    for (const reading of observations(item)) {
      if (reading.reason === "CONTRADICTORY_EVIDENCE") conflicts.add(number);
      if (reading.status === "CONFIRMED_COMMITTED") group.committed.add(number);
      else if (reading.status === "CONFIRMED_ROLLED_BACK") group.rolled.add(number);
      else continue;
      if (isHash(reading.snapshotSha256)) proof(reading.snapshotSha256, number);
    }
    if (!sample.manual && item.status === "SAVED_EFFECTS_CONFIRMED") {
      proof(sample.files["investigation.json"] + ":" + sample.files["witness.json"], number);
    }
  }
  for (const { committed, rolled } of outcomes.values()) {
    if (committed.size && rolled.size) for (const batch of [...committed, ...rolled]) conflicts.add(batch);
  }
  return { identities, conflicts: Array.from(conflicts).sort(byNumber), proofs: [...proofs.values()].map(v => [...v]) };
}

function classify(stages: Stage[], latest: Stage, manual: number[]) {
  const { identities, conflicts, proofs } = observationsByWrite(stages);
  const repeats = proofs.filter(group => group.length > 1);
  const boundary = manual.at(-1) ?? 0;
  const later = proofs.filter(group => group.some(n => n > boundary));
  let verdict: Verdict;
  let needed: Need;
  if (identities.size > 1 || stages.some(entry => !entry.sample.identity)) {
    verdict = identities.size > 1 ? "ORIGINAL_IDENTITY_MISMATCH" : "ORIGINAL_IDENTITY_UNAVAILABLE";
    needed = "identity";
  } else if (conflicts.length) {
    verdict = "CONTRADICTORY_EVIDENCE";
    needed = "conflict";
  } else if (latest.sample.manual) {
    verdict = stages.length > manual.length ? "REOPENED" : "PENDING";
    needed = latest.sample.followUp ?? "review";
  } else if (boundary && later.length && later.every(group => group[0] <= boundary)) {
    verdict = "REUSED_EVIDENCE";
    needed = "distinct";
  } else {
    verdict = manual.length ? "CONFIRMED_AFTER_REVIEW" : latest.sample.status as Verdict;
    needed = null;
  }
  return { verdict, needed, conflicts, repeats };
}

export function rebuildSeriesRow(input: Omit<SeriesInput, "saved">, receipts: Files["receipts"]): SeriesRow {
  const stages = input.batches.flatMap((sample, i) => sample ? [{ sample, number: i + 1 }] : []);
  const latest = stages.at(-1);
  if (!latest) throw invalidSeries();
  const manualBatches = stages.filter(stage => stage.sample.manual).map(stage => stage.number);
  const result = classify(stages, latest, manualBatches);
  const manual = result.needed !== null;
  const lastSeen = latest.number;
  const receipt = !manual ? "NOT_PENDING" : !["PENDING", "REOPENED"].includes(result.verdict)
    ? "SERIES_REVIEW" : input.records.some(r => r.batch === lastSeen) ? "RECORDED"
      : receipts.some(r => r.batch === lastSeen) ? "UNLISTED" : "UNCHECKED";
  return { ...input, ...result, manual, lastSeen, manualBatches, receipt };
}

export function verifySeriesRow(input: SeriesInput, receipts: Files["receipts"]): SeriesRow {
  const { saved, ...base } = input;
  const row = rebuildSeriesRow(base, receipts);
  const { manual, lastSeen, verdict, needed, receipt, conflicts, manualBatches, repeats } = row;
  if (saved.requires_manual_review !== manual || saved.last_seen !== lastSeen ||
      saved.verdict !== verdict || saved.needed !== needed || saved.receipt !== receipt ||
      saved.action !== (manual ? "MANUAL_REVIEW_NO_REPLAY" : "REVIEW_SAVED_EVIDENCE") ||
      JSON.stringify(saved.conflict_batches) !== JSON.stringify(conflicts) ||
      JSON.stringify(saved.manual_batches) !== JSON.stringify(manualBatches) ||
      JSON.stringify(saved.repeated_proofs) !== JSON.stringify(repeats)) throw invalidSeries();
  return row;
}

const count = (n: unknown, limit: number): n is number =>
  typeof n === "number" && Number.isInteger(n) && n >= 0 && n <= limit;

export function verifySeries(files: Files) {
  const { series, receipts, sources, sha256 } = files;
  const { checked, pending, queue } = series;
  const rows = files.rows.map(row => verifySeriesRow(row, receipts));
  const one = series.scope === "ONE";
  const visible = rows.filter(row => row.manual).length;
  if (!count(checked, sources.length * 8) || !count(pending, checked) || checked < rows.length ||
      (!one && checked !== rows.length) || pending < visible || pending - visible > checked - rows.length ||
      series.status !== (pending ? "MANUAL_REVIEW_REQUIRED" : "SERIES_CHECKED") ||
      !record(queue) || Object.keys(queue).length !== 4) throw invalidSeries();
  const totals: Record<Held, number> = { RECORDED: 0, UNLISTED: 0, UNCHECKED: 0, SERIES_REVIEW: 0 };
  for (const key of Object.keys(totals) as Held[]) {
    const value = queue[key];
    if (!count(value, pending) || rows.filter(row => row.receipt === key).length > value) throw invalidSeries();
    totals[key] = value;
  }
  if (Object.values(totals).reduce((a, b) => a + b, 0) !== pending ||
      (!receipts.length && (totals.RECORDED || totals.UNLISTED))) throw invalidSeries();
  return { rows, receipts, sources, sha256, checked, pending, totals, one };
}

export async function openSeries(file: EvidenceFile, expected: string) {
  return verifySeries(await readSeriesFiles(file, expected));
}
export type SavedSeries = Awaited<ReturnType<typeof openSeries>>;

type Impact = "REQUEST_MISSING" | "HOLD_MISSED" | "CONFIRMATION_LOST" | "CONFLICT_HIDDEN";

function impactOf(row: SeriesRow, index: number): Impact | null {
  if (!row.batches[index]) return null;
  const stages = row.batches.flatMap((sample, i) => sample && i !== index ? [{ sample, number: i + 1 }] : []);
  const latest = stages.at(-1);
  if (!latest) return "REQUEST_MISSING";
  const earlier = classify(stages, latest, stages.filter(item => item.sample.manual).map(item => item.number));
  if (row.manual && !earlier.needed) return "HOLD_MISSED";
  if (!row.manual && earlier.needed) return "CONFIRMATION_LOST";
  if (row.conflicts.length && !earlier.conflicts.length) return "CONFLICT_HIDDEN";
  return null;
}

export function assessLoss(series: SavedSeries) {
  if (series.sources.length < 3) return [];
  return series.sources.map((_, index) => {
    const changes = series.rows.flatMap(row => {
      const impact = impactOf(row, index);
      return impact ? [{ row, impact }] : [];
    });
    const missedRows = changes.filter(change => change.impact === "HOLD_MISSED" ||
      (change.impact === "REQUEST_MISSING" && change.row.manual)).map(change => change.row);
    return { batch: index + 1, changes, missed: missedRows.length, missedRows };
  });
}
