import { confirmed, conflicting, digest, evidenceTrail, observations, readPinnedJson, record, requestKey, requiredEvidence,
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
export type Reading = { status: string; manual: boolean; followUp: FollowUp | null; versions?: string[];
  entrySha256: string; files: Record<string, string>; effects?: string[];
  identity: string | null; evidence: Record<string, unknown> };
type Origin = { indexSha256: string; reportSha256: string };
type Row = {
  key: string; request: string; tool: Tool; change: BatchChange; before: Reading | null; after: Reading | null; manual: boolean;
};
export type SavedComparison = { sha256: string; before: Origin; after: Origin; rows: Row[]; manualCount: number };

const invalid = () => new Error("INVALID_BATCH_COMPARISON");
const isPin = (value: unknown): value is string => typeof value === "string" && digest.test(value);

export function origin(value: unknown): Origin {
  if (!record(value) || value.status !== "VERIFIED_BY_RECOMPUTATION" ||
      !isPin(value.index_sha256) || !isPin(value.report_sha256)) throw invalid();
  return { indexSha256: value.index_sha256, reportSha256: value.report_sha256 };
}

function identity(item: Record<string, unknown>, tool: Tool) {
  if (tool === "inspect_config_save" && item.handoffVerification === "VERIFIED_ANCHORED") {
    const original = record(item.original) ? item.original : item;
    return isPin(original.intentSha256) ? original.intentSha256 : null;
  }
  if (tool === "inspect_saved_request" && record(item.investigation) && item.investigation.status === "VERIFIED_ANCHORED" &&
      typeof item.session_id === "string" && /^[a-f0-9]{32}$/.test(item.session_id) && isPin(item.source_sha256)) {
    return item.session_id + ":" + item.source_sha256;
  }
  return null;
}

function classify(before: Reading, after: Reading, tool: Tool, request: string): BatchChange {
  if (!before.identity || !after.identity) return "ORIGINAL_IDENTITY_UNAVAILABLE";
  if (before.identity !== after.identity) return "ORIGINAL_IDENTITY_MISMATCH";
  if (tool === "inspect_config_save") {
    // One pinned intent describes a single request and starting version, even when readback was missing.
    const [left, right] = [before.evidence, after.evidence].map(item => record(item.original) ? item.original : item);
    if (left.requestNumber !== request || right.requestNumber !== request ||
        typeof left.beforeVersion !== "string" || left.beforeVersion !== right.beforeVersion) throw invalid();
  }
  if (conflicting([...observations(before.evidence), ...observations(after.evidence)])) return "CONTRADICTORY_EVIDENCE";
  if (before.manual !== after.manual) return after.manual ? "NEEDS_MORE_EVIDENCE" : "CONFIRMED_AFTER_REVIEW";
  // Evidence objects are written in canonical key order by the comparison producer.
  return JSON.stringify(before.evidence) === JSON.stringify(after.evidence) ? "UNCHANGED" : "OBSERVATION_CHANGED";
}

export function reading(value: unknown, tool: Tool, request: string): Reading | null {
  if (value === null) return null;
  if (!record(value) || !isPin(value.entry_sha256) || !record(value.evidence)) throw invalid();
  const { status, next } = value.evidence;
  if (typeof status !== "string" || !/^[A-Z_]{2,80}$/.test(status) ||
      (next !== "REVIEW_SAVED_EVIDENCE" && next !== "MANUAL_REVIEW_NO_REPLAY")) throw invalid();
  const manual = !confirmed.has(status) || next !== "REVIEW_SAVED_EVIDENCE" || value.evidence.comparable === false;
  const trail = evidenceTrail(tool, request, value.evidence);
  if (!trail) throw invalid();
  const { original, additional, comparable } = value.evidence;
  if (original !== undefined || additional !== undefined || comparable !== undefined) {
    if (tool !== "inspect_config_save" || !record(original) || !record(additional) ||
        typeof comparable !== "boolean" || original.requestNumber !== request ||
        typeof original.status !== "string" || typeof additional.status !== "string") throw invalid();
    if (comparable && (additional.requestNumber !== request || additional.beforeVersion !== original.beforeVersion ||
        !isPin(original.intentSha256) || additional.intentSha256 !== original.intentSha256)) throw invalid();
    if (!comparable && confirmed.has(additional.status)) throw invalid();
  }
  return { status, manual, followUp: manual ? requiredEvidence(tool, value.evidence) : null,
    versions: trail.versions, effects: trail.effects, files: trail.files, entrySha256: value.entry_sha256,
    identity: identity(value.evidence, tool), evidence: value.evidence };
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
    const before = reading(value.before, tool, value.request_id as string);
    const after = reading(value.after, tool, value.request_id as string);
    const change = value.comparison as BatchChange;
    const manual = value.requires_manual_review;
    if ((!before && !after) || (before === null) !== (change === "ADDED_TO_SELECTION") ||
        (after === null) !== (change === "REMOVED_FROM_SELECTION")) throw invalid();
    if (manual !== (manualChanges.has(change) || (after ?? before)?.manual)) throw invalid();
    if (before && after && change !== classify(before, after, tool, value.request_id as string)) throw invalid();
    return { key, request: value.request_id as string, tool, change, before, after, manual };
  });
  const manual = rows.filter(row => row.manual);
  const listed = comparison.manual_review as unknown[];
  if (listed.length !== manual.length || listed.some((item, i) =>
      !record(item) || requestKey(item) !== manual[i].key || item.reason !== manual[i].change) ||
      comparison.status !== (manual.length ? "MANUAL_REVIEW_REQUIRED" : "BATCH_COMPARISON_CHECKED")) throw invalid();
  return { sha256: pin, ...sources, rows, manualCount: manual.length };
}
