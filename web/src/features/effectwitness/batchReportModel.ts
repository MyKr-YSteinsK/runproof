import { evidenceSha256 } from "./productLocalApi";

const maxReportBytes = 128 * 1024;
const maxIndexBytes = 16 * 1024;
export const digest = /^[0-9a-f]{64}$/;
export const confirmed = new Set(["SAVED_EFFECTS_CONFIRMED", "CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"]);
const roles = new Set(["entry.json", "investigation.json", "witness.json", "handoff.txt", "intent.json", "snapshot.json",
  "additional-snapshot.json"]);

export type Tool = "inspect_saved_request" | "inspect_config_save";
export type FollowUp = "readback" | "witness" | "investigation" | "source" | "conflict" | "review";
export type Trail = { versions?: string[]; effects?: string[]; files: Record<string, string> };
type Row = {
  trail?: Trail;
  key: string;
  tool: Tool;
  request: string;
  registrationSha256: string;
  status: string;
  reason: string | null;
  manual: boolean;
  followUp: FollowUp | null;
};

export type SavedBatch = { sha256: string; rows: Row[]; manualCount: number; indexSha256?: string; fileCount?: number };
export type EvidenceFile = Pick<Blob, "size" | "arrayBuffer">;

export function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function requestKey(row: unknown) {
  if (!record(row) || typeof row.request_id !== "string") return null;
  if (row.tool === "inspect_saved_request" && /^[A-Za-z0-9_-]{8,80}$/.test(row.request_id)) {
    return row.tool + ":" + row.request_id;
  }
  if (row.tool === "inspect_config_save" && /^[A-Za-z0-9._-]{1,128}$/.test(row.request_id)) {
    return row.tool + ":" + row.request_id;
  }
  return null;
}

export function requiredEvidence(tool: Tool, evidence: Record<string, unknown>): FollowUp {
  if (tool === "inspect_config_save") {
    if (evidence.reason === "READBACK_UNAVAILABLE") return "readback";
    if (evidence.reason === "CONTRADICTORY_EVIDENCE") return "conflict";
    return "review";
  }
  const investigation = record(evidence.investigation) ? evidence.investigation : null;
  const witness = record(evidence.witness) ? evidence.witness : null;
  if (investigation?.reason === "INVESTIGATION_SOURCE_MISMATCH" || witness?.reason === "WITNESS_SOURCE_MISMATCH") {
    return "source";
  }
  if (investigation?.status !== "VERIFIED_ANCHORED") return "investigation";
  if (evidence.pair !== "WITNESS_MATCHED") return "witness";
  if (Array.isArray(evidence.saved_readback) && evidence.saved_readback.some(domain =>
      record(domain) && Array.isArray(domain.gaps) && domain.gaps.length > 0)) return "readback";
  return "review";
}

export function observations(evidence: Record<string, unknown>) {
  return [evidence, evidence.original, ...(evidence.comparable === true ? [evidence.additional] : [])].filter(record);
}

export function conflicting(items: Record<string, unknown>[]) {
  const states = new Set(items.map(x => x.status));
  return items.some(x => x.reason === "CONTRADICTORY_EVIDENCE") ||
    (states.has("CONFIRMED_COMMITTED") && states.has("CONFIRMED_ROLLED_BACK"));
}

export const isHash = (value: unknown): value is string => typeof value === "string" && digest.test(value);
const version = (value: unknown): value is string => typeof value === "string" &&
  /^[1-9][0-9]{0,18}$/.test(value) && BigInt(value) <= 9223372036854775807n;

function coherentSave(item: Record<string, unknown>) {
  if (!isHash(item.snapshotSha256) || !version(item.beforeVersion) || !version(item.currentVersion)) return false;
  if (item.status === "CONFIRMED_ROLLED_BACK") return item.reason === "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE" &&
    item.originalVersion === null && item.currentVersion === item.beforeVersion;
  return item.status === "CONFIRMED_COMMITTED" && item.reason === "ORIGINAL_RECEIPT_AND_HISTORY_MATCH" &&
    version(item.originalVersion) && BigInt(item.originalVersion) === BigInt(item.beforeVersion) + 1n &&
    BigInt(item.currentVersion) >= BigInt(item.originalVersion);
}

// Check relationships inside a pinned projection. Only the independent verifier reads business evidence.
export function evidenceTrail(tool: Tool, request: string, item: Record<string, unknown>): Trail | null {
  const approved = typeof item.status === "string" && confirmed.has(item.status);
  if (approved !== (item.next === "REVIEW_SAVED_EVIDENCE") || (approved && item.comparable === false)) return null;
  const files: Record<string, string> = {};
  if (tool === "inspect_config_save") {
    const original = record(item.original) ? item.original : item;
    const extra = record(item.additional) ? item.additional : null;
    const observed = observations(item);
    if (observed.some(row => (row.requestNumber !== undefined && row.requestNumber !== request) ||
        (row.intentSha256 !== undefined && row.intentSha256 !== original.intentSha256) ||
        (typeof row.status === "string" && confirmed.has(row.status) && !coherentSave(row)))) return null;
    if (approved && (item.requestNumber !== request || item.handoffVerification !== "VERIFIED_ANCHORED" ||
        !isHash(item.handoffSha256) || !isHash(original.intentSha256) || conflicting(observed))) return null;
    if (approved && ("original" in item || "additional" in item || "comparable" in item) &&
        (!extra || item.comparable !== true || original === item || original.requestNumber !== request ||
        original.beforeVersion !== item.beforeVersion ||
        ["status", "requestNumber", "intentSha256", "snapshotSha256", "reason", "beforeVersion", "currentVersion", "originalVersion"]
          .some(key => item[key] !== extra[key]))) return null;
    if (isHash(item.handoffSha256)) files["handoff.txt"] = item.handoffSha256;
    if (isHash(original.intentSha256)) files["intent.json"] = original.intentSha256;
    if (isHash(original.snapshotSha256)) files["snapshot.json"] = original.snapshotSha256;
    if (isHash(extra?.snapshotSha256)) files["additional-snapshot.json"] = extra.snapshotSha256;
    const versions = [original.beforeVersion, item.originalVersion, item.currentVersion].map(n => version(n) ? n : "—");
    return { files, versions };
  }
  if (item.request_id !== undefined && item.request_id !== request) return null;
  for (const role of ["investigation", "witness"]) {
    const file = item[role];
    if (record(file) && file.status === "VERIFIED_ANCHORED" && isHash(file.sha256)) files[role + ".json"] = file.sha256;
  }
  const rows = Array.isArray(item.saved_readback) ? item.saved_readback.filter(record) : [];
  const effects = rows.map(row => String(row.domain) + " · " + String(row.effect));
  if (approved && (item.status !== "SAVED_EFFECTS_CONFIRMED" || item.request_id !== request ||
      typeof item.session_id !== "string" || !/^[a-f0-9]{32}$/.test(item.session_id) || !isHash(item.source_sha256) ||
      item.recorded_status !== "COMPLETED" || item.task_completion !== "VERIFIED_BY_ORIGINAL_WITNESS" ||
      item.pair !== "WITNESS_MATCHED" || new Set(Object.values(files)).size !== 2 ||
      !Array.isArray(item.saved_readback) || item.saved_readback.length !== 2 || rows.length !== 2 ||
      !["order", "ops"].every(domain => rows.some(row => row.domain === domain && row.effect === "COMMITTED" &&
        row.operation === item.session_id + "-" + domain && Array.isArray(row.gaps) && !row.gaps.length)))) return null;
  return { files, effects };
}

function parseReview(value: unknown, sha256: string): SavedBatch {
  const invalid = () => new Error("INVALID_BATCH_REPORT");
  if (!record(value) || value.schema !== "runproof.saved-batch-review/v1" || !record(value.review) ||
      !Array.isArray(value.selection) || !Array.isArray(value.review.cases) || !Array.isArray(value.review.manual_review)) {
    throw invalid();
  }
  const { review, selection } = value;
  const cases = review.cases as unknown[];
  if (cases.length < 1 || cases.length > 8 || selection.length !== cases.length ||
      review.checked !== cases.length || review.provider_requests !== 0) throw invalid();
  const used = new Set<string>();
  const rows = cases.map((item, index): Row => {
    const selected: unknown = selection[index];
    const key = requestKey(item);
    if (!key || used.has(key) || key !== requestKey(selected) || !record(selected) ||
        typeof selected.entry_sha256 !== "string" || !digest.test(selected.entry_sha256) ||
        !record(item) || !record(item.evidence)) throw invalid();
    const { evidence } = item;
    if (typeof evidence.status !== "string" || !/^[A-Z_]{2,80}$/.test(evidence.status) ||
        (evidence.next !== "REVIEW_SAVED_EVIDENCE" && evidence.next !== "MANUAL_REVIEW_NO_REPLAY") ||
        (evidence.reason !== undefined && (typeof evidence.reason !== "string" || evidence.reason.length > 160))) {
      throw invalid();
    }
    used.add(key);
    const tool = item.tool as Tool;
    const manual = !confirmed.has(evidence.status) || evidence.next !== "REVIEW_SAVED_EVIDENCE" || evidence.comparable === false;
    const problem = typeof evidence.reason === "string" ? evidence.reason : null;
    const trail = evidenceTrail(tool, item.request_id as string, evidence);
    if (!trail) throw invalid();
    return { key, tool, manual, trail, request: item.request_id as string, registrationSha256: selected.entry_sha256,
      status: evidence.status, reason: problem, followUp: manual ? requiredEvidence(tool, evidence) : null };
  });
  const manual = rows.filter(row => row.manual);
  const listed = review.manual_review as unknown[];
  if (listed.length !== manual.length || listed.some((item, index) => requestKey(item) !== manual[index].key) ||
      review.status !== (manual.length ? "MANUAL_REVIEW_REQUIRED" : "SAVED_REVIEWS_CHECKED")) {
    throw invalid();
  }
  return { sha256, rows, manualCount: manual.length };
}

export async function readPinnedJson(file: EvidenceFile, expected: string,
  kind: "REPORT" | "INDEX" | "COMPARISON" | "RECEIPT" | "DOSSIER", maximum: number) {
  const pin = expected.trim().toLowerCase();
  if (!digest.test(pin)) throw new Error("INVALID_BATCH_" + kind + "_SHA256");
  if (file.size === 0 || file.size > maximum) throw new Error("BATCH_" + kind + "_SIZE");
  const raw = await file.arrayBuffer();
  if (raw.byteLength !== file.size) throw new Error("BATCH_" + kind + "_SIZE");
  if (await evidenceSha256(raw) !== pin) throw new Error("BATCH_" + kind + "_DIGEST_MISMATCH");
  try {
    const value: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw));
    return { value, pin };
  } catch {
    throw new Error("INVALID_BATCH_" + kind);
  }
}

export async function openBatchReport(file: EvidenceFile, expected: string) {
  const { value, pin } = await readPinnedJson(file, expected, "REPORT", maxReportBytes);
  return parseReview(value, pin);
}

async function matchIndex(index: EvidenceFile, file: EvidenceFile, expected: string) {
  const { value, pin } = await readPinnedJson(index, expected, "INDEX", maxIndexBytes);
  if (!record(value) || Object.keys(value).length !== 3 || value.schema !== "runproof.batch-evidence-handoff/v1" ||
      typeof value.report_sha256 !== "string" || !digest.test(value.report_sha256) ||
      !Array.isArray(value.cases) || value.cases.length < 1 || value.cases.length > 8) {
    throw new Error("INVALID_BATCH_INDEX");
  }
  const manifests = value.cases.map((entry: unknown) => {
    if (!record(entry) || typeof entry["entry.json"] !== "string" ||
        !Object.entries(entry).every(([name, hash]) => roles.has(name) && typeof hash === "string" && digest.test(hash))) {
      throw new Error("INVALID_BATCH_INDEX");
    }
    return entry as Record<string, string>;
  });
  const report = await openBatchReport(file, value.report_sha256);
  if (report.rows.length !== manifests.length || report.rows.some((row, i) => {
    const roles = row.tool === "inspect_saved_request" ? ["entry.json", "investigation.json", "witness.json"]
      : ["entry.json", "handoff.txt", "intent.json", "snapshot.json", "additional-snapshot.json"];
    const expected = { "entry.json": row.registrationSha256, ...row.trail?.files };
    return Object.entries(expected).some(([name, hash]) => manifests[i][name] !== hash) ||
      Object.keys(manifests[i]).some(name => !roles.includes(name) || (!row.manual && !(name in expected)));
  })) {
    throw new Error("BATCH_INDEX_REPORT_MISMATCH");
  }
  return { ...report, indexSha256: pin, manifests };
}

export async function openBatchHandoff(index: EvidenceFile, file: EvidenceFile, expected: string): Promise<SavedBatch> {
  return matchIndex(index, file, expected);
}

type Member = EvidenceFile & { webkitRelativePath: string };
export async function openBatchFolder(files: ArrayLike<Member>, pin: string): Promise<SavedBatch> {
  if (files.length < 2 || files.length > 42) throw new Error("INVALID_BATCH_FOLDER");
  const entries = new Map<string, Member>();
  const root = files[0].webkitRelativePath.split("/")[0];
  for (const file of Array.from(files)) {
    const [folder, ...parts] = file.webkitRelativePath.split("/");
    const name = parts.join("/");
    if (!root || folder !== root || entries.has(name)) throw new Error("INVALID_BATCH_FOLDER");
    entries.set(name, file);
  }
  const index = entries.get("index.json"), report = entries.get("review.json");
  if (!index || !report) throw new Error("INVALID_BATCH_FOLDER");
  const { manifests, ...batch } = await matchIndex(index, report, pin);
  let count = 2;
  for (const [offset, roles] of manifests.entries()) {
    for (const [role, hash] of Object.entries(roles)) {
      const name = "case-" + String(offset + 1).padStart(2, "0") + "/" + role;
      const file = entries.get(name);
      const limit = role === "entry.json" ? 16 : role === "handoff.txt" ? 2 : role.endsWith("snapshot.json") ||
        role === "intent.json" ? 32 : 64;
      if (!file) throw new Error("MISSING " + name);
      if (file.size > limit * 1024) throw new Error("MISMATCH " + name);
      const raw = await file.arrayBuffer();
      if (raw.byteLength !== file.size || await evidenceSha256(raw) !== hash) throw new Error("MISMATCH " + name);
      count++;
    }
  }
  if (entries.size !== count) throw new Error("UNLISTED_BATCH_FILE");
  return { ...batch, fileCount: count };
}
