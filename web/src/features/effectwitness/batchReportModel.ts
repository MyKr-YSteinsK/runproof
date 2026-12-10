import { evidenceSha256 } from "./productLocalApi";

const maxReportBytes = 128 * 1024;
const digest = /^[0-9a-f]{64}$/;
const confirmed = new Set(["SAVED_EFFECTS_CONFIRMED", "CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"]);

type Tool = "inspect_saved_request" | "inspect_config_save";
type FollowUp = "readback" | "witness" | "investigation" | "source" | "conflict" | "review";
type Row = {
  key: string;
  tool: Tool;
  request: string;
  registrationSha256: string;
  status: string;
  reason: string | null;
  manual: boolean;
  followUp: FollowUp | null;
};

export type SavedBatch = { sha256: string; rows: Row[]; manualCount: number };

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requestKey(row: unknown) {
  if (!record(row) || typeof row.request_id !== "string") return null;
  if (row.tool === "inspect_saved_request" && /^[A-Za-z0-9_-]{8,80}$/.test(row.request_id)) {
    return row.tool + ":" + row.request_id;
  }
  if (row.tool === "inspect_config_save" && /^[A-Za-z0-9._-]{1,128}$/.test(row.request_id)) {
    return row.tool + ":" + row.request_id;
  }
  return null;
}

function requiredEvidence(tool: Tool, evidence: Record<string, unknown>): FollowUp {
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
    return { key, tool, manual, request: item.request_id as string, registrationSha256: selected.entry_sha256,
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

export async function openBatchReport(file: Pick<Blob, "size" | "arrayBuffer">, expected: string) {
  const pin = expected.trim().toLowerCase();
  if (!digest.test(pin)) throw new Error("INVALID_BATCH_REPORT_SHA256");
  if (file.size === 0 || file.size > maxReportBytes) throw new Error("BATCH_REPORT_SIZE");
  const raw = await file.arrayBuffer();
  if (raw.byteLength !== file.size) throw new Error("BATCH_REPORT_SIZE");
  if (await evidenceSha256(raw) !== pin) throw new Error("BATCH_REPORT_DIGEST_MISMATCH");
  let value: unknown;
  try {
    value = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw));
  } catch {
    throw new Error("INVALID_BATCH_REPORT");
  }
  return parseReview(value, pin);
}
