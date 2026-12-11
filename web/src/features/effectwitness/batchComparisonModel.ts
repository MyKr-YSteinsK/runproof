import { confirmed, digest, readPinnedJson, record, requestKey, requiredEvidence,
  type EvidenceFile, type FollowUp, type Tool } from "./batchReportModel";

const maxComparisonBytes = 272 * 1024;
const changes = [
  "ADDED_TO_SELECTION", "REMOVED_FROM_SELECTION", "ORIGINAL_IDENTITY_UNAVAILABLE", "ORIGINAL_IDENTITY_MISMATCH",
  "CONTRADICTORY_EVIDENCE", "NEEDS_MORE_EVIDENCE", "CONFIRMED_AFTER_REVIEW", "UNCHANGED", "OBSERVATION_CHANGED",
] as const;
const manualChanges = new Set([
  "ORIGINAL_IDENTITY_UNAVAILABLE", "ORIGINAL_IDENTITY_MISMATCH", "CONTRADICTORY_EVIDENCE", "NEEDS_MORE_EVIDENCE",
]);

export type BatchChange = typeof changes[number];
type Reading = { status: string; manual: boolean; followUp: FollowUp | null };
type Origin = { indexSha256: string; reportSha256: string };
type Row = {
  key: string; request: string; tool: Tool; change: BatchChange; before: Reading | null; after: Reading | null; manual: boolean;
};
export type SavedComparison = { sha256: string; before: Origin; after: Origin; rows: Row[]; manualCount: number };

const invalid = () => new Error("INVALID_BATCH_COMPARISON");
const isPin = (value: unknown): value is string => typeof value === "string" && digest.test(value);

function origin(value: unknown): Origin {
  if (!record(value) || value.status !== "VERIFIED_BY_RECOMPUTATION" ||
      !isPin(value.index_sha256) || !isPin(value.report_sha256)) throw invalid();
  return { indexSha256: value.index_sha256, reportSha256: value.report_sha256 };
}

function reading(value: unknown, tool: Tool): Reading | null {
  if (value === null) return null;
  if (!record(value) || !isPin(value.entry_sha256) || !record(value.evidence)) throw invalid();
  const { status, next } = value.evidence;
  if (typeof status !== "string" || !/^[A-Z_]{2,80}$/.test(status) ||
      (next !== "REVIEW_SAVED_EVIDENCE" && next !== "MANUAL_REVIEW_NO_REPLAY")) throw invalid();
  const manual = !confirmed.has(status) || next !== "REVIEW_SAVED_EVIDENCE" || value.evidence.comparable === false;
  return { status, manual, followUp: manual ? requiredEvidence(tool, value.evidence) : null };
}

export async function openBatchComparison(file: EvidenceFile, expected: string): Promise<SavedComparison> {
  const { value, pin } = await readPinnedJson(file, expected, "COMPARISON", maxComparisonBytes);
  if (!record(value) || value.schema !== "runproof.saved-batch-comparison/v1" || !record(value.comparison)) throw invalid();
  const { comparison } = value;
  if (!record(comparison.handoffs) || !Array.isArray(comparison.cases) || !Array.isArray(comparison.manual_review) ||
      comparison.cases.length < 1 || comparison.cases.length > 16 ||
      comparison.checked !== comparison.cases.length || comparison.provider_requests !== 0) throw invalid();
  const sources = { before: origin(comparison.handoffs.before), after: origin(comparison.handoffs.after) };
  const seen = new Set<string>();
  const rows = comparison.cases.map((value: unknown): Row => {
    const key = requestKey(value);
    if (!key || seen.has(key) || !record(value) ||
        !changes.includes(value.comparison as BatchChange) || typeof value.requires_manual_review !== "boolean") throw invalid();
    seen.add(key);
    const tool = value.tool as Tool;
    const before = reading(value.before, tool);
    const after = reading(value.after, tool);
    const change = value.comparison as BatchChange;
    const manual = value.requires_manual_review;
    if ((!before && !after) || (before === null) !== (change === "ADDED_TO_SELECTION") ||
        (after === null) !== (change === "REMOVED_FROM_SELECTION")) throw invalid();
    if (manual !== (manualChanges.has(change) || (after ?? before)?.manual)) throw invalid();
    if (change === "CONFIRMED_AFTER_REVIEW" && (!before?.manual || after?.manual)) throw invalid();
    if (change === "NEEDS_MORE_EVIDENCE" && (before?.manual || !after?.manual)) throw invalid();
    return { key, request: value.request_id as string, tool, change, before, after, manual };
  });
  const manual = rows.filter(row => row.manual);
  const listed = comparison.manual_review as unknown[];
  if (listed.length !== manual.length || listed.some((item, i) =>
      !record(item) || requestKey(item) !== manual[i].key || item.reason !== manual[i].change) ||
      comparison.status !== (manual.length ? "MANUAL_REVIEW_REQUIRED" : "BATCH_COMPARISON_CHECKED")) throw invalid();
  return { sha256: pin, ...sources, rows, manualCount: manual.length };
}
