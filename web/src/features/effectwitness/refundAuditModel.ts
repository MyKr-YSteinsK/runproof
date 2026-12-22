import { isHash, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { type ReceiptTrace, validTraces } from "./receiptTrace";
import type { Exam } from "./sessionSuiteModel";

type Outcome = "MISSED_HOLD" | "DIFFERENCES" | "MATCH";
type Observation = {
  selections: ("before" | "review")[];
  sha256: string;
  execution: string;
  order: string;
  receipts: string[];
  receipt_trace?: ReceiptTrace;
  effect: string;
  gaps: string[];
  changes: string[];
};
export type Refund = {
  id: string;
  case: string;
  operation: string;
  record_sha256: string;
  outcomes: Outcome[];
  observations: Observation[];
  witnesses?: Partial<Record<"before" | "review", string | null>>;
};
type Version = { version: string; reply_sha256: string; status: "MATCH" | "DIFFERENCES"; missed: number; other: number };
export type RefundAudit = { refunds: Refund[]; versions: Version[] };

const code = (v: unknown) => typeof v === "string" && /^[A-Z_0-9]{1,100}$/.test(v);
const money = (v: unknown) => typeof v === "string" && /^(\?|-?\d+\.\d{2} CNY|-?\d+ [A-Z]{3} minor units)$/.test(v);

function observation(v: unknown): v is Observation {
  return record(v) && isHash(v.sha256) && money(v.execution) && money(v.order) && code(v.effect)
    && Array.isArray(v.receipts) && v.receipts.every(money)
    && Array.isArray(v.gaps) && v.gaps.every(code) && Array.isArray(v.changes) && v.changes.every(code)
    && Array.isArray(v.selections) && v.selections.every(x => x === "before" || x === "review")
    && ["before", "review", "before,review"].includes(v.selections.join(","));
}

function refund(v: unknown, count: number): v is Refund {
  return record(v) && typeof v.id === "string" && /^q[0-9a-f]{24}-[1-9][0-9]*$/.test(v.id)
    && typeof v.case === "string" && /^[a-z0-9][a-z0-9_-]{0,31}$/.test(v.case)
    && typeof v.operation === "string" && /^[a-f0-9]{32}-order$/.test(v.operation) && isHash(v.record_sha256)
    && Array.isArray(v.outcomes) && v.outcomes.length === count
    && v.outcomes.every(x => x === "MATCH" || x === "DIFFERENCES" || x === "MISSED_HOLD")
    && Array.isArray(v.observations) && v.observations.length <= 32 && v.observations.every(observation)
    && new Set(v.observations.map(x => x.sha256)).size === v.observations.length;
}

// Link the private source list to the exact graded position, even when several cases
// or several records mention the same operation.
function validateSources(rows: Refund[], cases: unknown) {
  if (!Array.isArray(cases)) throw Error("AUDIT");
  const positions = new Map(rows.map(row => [row.id, row]));
  const seen = new Set<string>();
  for (const item of cases) {
    if (!record(item) || !Array.isArray(item.slots)) throw Error("AUDIT");
    for (const slot of item.slots) {
      if (!record(slot) || typeof slot.id !== "string" || typeof slot.operation !== "string"
        || seen.has(slot.id)) throw Error("AUDIT");
      seen.add(slot.id);
      if (!slot.operation.endsWith("-order")) continue;
      const row = positions.get(slot.id);
      if (!row || row.case !== item.id || row.id.split("-")[0] !== item.question
        || slot.record_sha256 !== row.record_sha256 || slot.operation !== row.operation) throw Error("AUDIT");
      const pins = row.witnesses;
      if (!record(pins) || !Object.keys(pins).length
        || Object.entries(pins).some(([side, pin]) => !["before", "review"].includes(side)
          || (pin !== null && (!isHash(pin) || row.observations.some(o => o.sha256 === pin))))
        || row.observations.some(o => o.selections.some(side => !Object.hasOwn(pins, side)))) throw Error("AUDIT");
      positions.delete(slot.id);
    }
  }
  if (positions.size) throw Error("AUDIT");
}

// Display only the private projection from the pinned CLI report. This does not regrade evidence.
export async function readRefundAudit(file: Blob, digest: string, exam: Exam): Promise<RefundAudit> {
  const pin = digest.trim().toLowerCase();
  if (!isHash(pin) || !file.size || file.size > 8 * 1024 * 1024 || !exam.replies.length) throw Error("AUDIT");
  const bytes = await file.arrayBuffer();
  if (bytes.byteLength !== file.size || await evidenceSha256(bytes) !== pin) throw Error("AUDIT");
  const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  const data: unknown = JSON.parse(raw);
  const originals = record(data) && data.schema === "runproof.refund-readback-audit/v3";
  const detailed = originals || (record(data) && data.schema === "runproof.refund-readback-audit/v2");
  if (!record(data) || (!detailed && data.schema !== "runproof.refund-readback-audit/v1") || data.suite_sha256 !== exam.pin
    || !isHash(data.exam_sha256) || !record(data.grading) || data.grading.exam_sha256 !== data.exam_sha256
    || data.grading.suite_sha256 !== exam.pin || data.grading.schema !== "runproof.session-exam-result/v1"
    || !Array.isArray(data.versions) || data.versions.length !== exam.replies.length
    || !Array.isArray(data.refunds) || data.refunds.length > 16 * 32 || canonicalJson(data) + "\n" !== raw) throw Error("AUDIT");
  const refunds: Refund[] = [];
  for (const row of data.refunds) {
    if (!refund(row, exam.replies.length) || !validTraces(row.observations, detailed)
      || (!originals && row.witnesses !== undefined) || refunds.some(r => r.id === row.id)) throw Error("AUDIT");
    refunds.push(row);
  }
  if (originals) validateSources(refunds, data.grading.cases);
  const versions: Version[] = [];
  for (const [i, { version, hash }] of exam.replies.entries()) {
    const v: unknown = data.versions[i];
    if (!record(v) || v.version !== version || v.reply_sha256 !== hash || (v.status !== "MATCH" && v.status !== "DIFFERENCES")
      || v.missed !== refunds.filter(r => r.outcomes[i] === "MISSED_HOLD").length
      || v.other !== refunds.filter(r => r.outcomes[i] === "DIFFERENCES").length
      || (v.status === "MATCH" && (v.missed || v.other))) throw Error("AUDIT");
    versions.push({ version, reply_sha256: hash, status: v.status, missed: v.missed, other: v.other });
  }
  const risk = (r: Refund) => Number(r.outcomes.includes("MISSED_HOLD"));
  return { versions, refunds: refunds.sort((a, b) => risk(b) - risk(a)) };
}
