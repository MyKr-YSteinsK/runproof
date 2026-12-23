import { isHash, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { type ReceiptTrace, validTraces } from "./receiptTrace";
import { actionReasons, groupReasons } from "./sessionRegressionModel";
import type { Exam } from "./sessionSuiteModel";

type Outcome = "MISSED_HOLD" | "DIFFERENCES" | "MATCH";
type Decision = { manual: boolean; reasons: string[] };
type Group = Decision & { name: string; holds: number };
type Source = {
  selections: ("before" | "review")[];
  sha256: string;
  effect: string;
  gaps: string[];
  changes: string[];
};
type Observation = Source & {
  execution: string;
  order: string;
  receipts: string[];
  receipt_trace?: ReceiptTrace;
};
export type ConfigVersion = { release: string | null; revision: string | null };
export type ConfigTrace = {
  executed: ConfigVersion | null;
  saved: ConfigVersion | null;
  receipts: ConfigVersion[] | null;
  same_report_as: number | null;
};
type ConfigObservation = Source & { config: ConfigTrace };
export type Position<T extends Source = Observation | ConfigObservation> = {
  id: string;
  case: string;
  operation: string;
  record_sha256: string;
  outcomes: Outcome[];
  decision?: Decision;
  observations: T[];
  witnesses?: Partial<Record<"before" | "review", string | null>>;
};
export type Refund = Position<Observation>;
type Config = Position<ConfigObservation>;
type Version = { version: string; reply_sha256: string; status: "MATCH" | "DIFFERENCES"; missed: number; other: number;
  config_missed?: number; config_other?: number };
export type RefundAudit = { refunds: Refund[]; configs?: Config[]; versions: Version[]; groups?: Group[] };

function decision(v: unknown, allowed: string[]): v is Decision {
  return record(v) && typeof v.manual === "boolean" && Array.isArray(v.reasons)
    && v.manual === Boolean(v.reasons.length) && new Set(v.reasons).size === v.reasons.length
    && v.reasons.every(reason => allowed.includes(reason));
}

// The CLI rebuilds business truth. Check that the displayed work matches the private grading and slots.
function reviewGroups(rows: Position[], grading: Record<string, unknown>, versions: Version[], count: number) {
  const groups: Group[] = [];
  const cases = grading.cases, scores = grading.versions;
  if (!Array.isArray(cases) || cases.length !== count || !Array.isArray(scores) || scores.length !== versions.length
    || grading.status !== (versions.some(v => v.status === "DIFFERENCES") ? "DIFFERENCES" : "MATCH")) throw Error("AUDIT");
  const differences = versions.map(() => false);
  for (const item of cases) {
    const group = item.expected_group;
    const slots = rows.filter(r => r.case === item.id);
    const holds = slots.filter(r => r.decision?.manual).length;
    if (!slots.length || groups.some(g => g.name === item.id) || !decision(group, groupReasons)
      || item.expected_holds !== holds || group.reasons.includes("OPERATION_HOLDS") !== Boolean(holds)
      || !Array.isArray(item.results) || item.results.length !== versions.length) throw Error("AUDIT");
    for (const [i, cell] of item.results.entries()) {
      if (!record(cell) || !Array.isArray(cell.findings) || !cell.findings.every(record)
        || cell.status !== (cell.findings.length ? "DIFFERENCES" : "MATCH")) throw Error("AUDIT");
      differences[i] ||= cell.status === "DIFFERENCES";
      let answered = holds;
      for (const row of slots) {
        const issues = cell.findings.filter(f => f.operation === row.operation && f.record_sha256 === row.record_sha256);
        const missed = issues.some(f => f.code === "MISSED_HOLD");
        const extra = issues.some(f => f.code === "EXTRA_HOLD");
        if ((missed && !row.decision?.manual) || (extra && row.decision?.manual)
          || row.outcomes[i] !== (missed ? "MISSED_HOLD" : issues.length ? "DIFFERENCES" : "MATCH")) throw Error("AUDIT");
        answered += Number(extra) - Number(missed);
      }
      const changed = cell.findings.some(f => f.operation === "GROUP" && f.code === (group.manual ? "MISSED_HOLD" : "EXTRA_HOLD"));
      if (cell.manual_count !== answered || cell.group_manual !== (group.manual !== changed)) throw Error("AUDIT");
    }
    groups.push({ ...group, name: item.id, holds });
  }
  for (const [i, v] of versions.entries()) {
    const score = scores[i];
    if (!record(score) || score.version !== v.version || score.reply_sha256 !== v.reply_sha256
      || score.status !== v.status || differences[i] !== (v.status === "DIFFERENCES")) throw Error("AUDIT");
  }
  return groups;
}

const code = (v: unknown) => typeof v === "string" && /^[A-Z_0-9]{1,100}$/.test(v);
const money = (v: unknown) => typeof v === "string" && /^(\?|-?\d+\.\d{2} CNY|-?\d+ [A-Z]{3} minor units)$/.test(v);

function version(v: unknown): v is ConfigVersion {
  return record(v) && (v.release === null || (typeof v.release === "string" && /^release-v[0-9]{1,64}$/.test(v.release)))
    && (v.revision === null || (typeof v.revision === "string" && /^(0|[1-9][0-9]*)$/.test(v.revision)));
}

function configObservation(v: Source): v is ConfigObservation {
  if (!("config" in v) || !record(v.config) || "order" in v || "receipt_trace" in v) return false;
  const { executed, saved, receipts } = v.config;
  return (executed === null || version(executed))
    && (saved === null ? receipts === null : version(saved) && Array.isArray(receipts) && receipts.every(version));
}

function configuration(v: unknown, count: number): v is Config {
  if (!position(v, count, "ops") || !v.observations.every(configObservation)) return false;
  const items = v.observations;
  return items.every(({ config, effect, gaps, changes }, i) => {
    const index = config.same_report_as;
    if (index === null) return true;
    if (!Number.isInteger(index) || index < 1 || index > i) return false;
    const previous = items[index - 1];
    return previous.effect === effect && canonicalJson(previous.gaps) === canonicalJson(gaps)
      && canonicalJson(previous.changes) === canonicalJson(changes)
      && canonicalJson(previous.config) === canonicalJson({ ...config, same_report_as: null });
  });
}

function observation(v: unknown): v is Observation {
  return record(v) && !("config" in v) && money(v.execution) && money(v.order)
    && Array.isArray(v.receipts) && v.receipts.every(money);
}

function source(v: unknown): v is Source {
  return record(v) && isHash(v.sha256) && code(v.effect)
    && Array.isArray(v.gaps) && v.gaps.every(code) && Array.isArray(v.changes) && v.changes.every(code)
    && Array.isArray(v.selections) && v.selections.every(x => x === "before" || x === "review")
    && ["before", "review", "before,review"].includes(v.selections.join(","));
}

function position(v: unknown, count: number, domain: "order" | "ops"): v is Position<Source> {
  return record(v) && typeof v.id === "string" && /^q[0-9a-f]{24}-[1-9][0-9]*$/.test(v.id)
    && typeof v.case === "string" && /^[a-z0-9][a-z0-9_-]{0,31}$/.test(v.case)
    && typeof v.operation === "string" && /^[a-f0-9]{32}-(order|ops)$/.test(v.operation) && v.operation.endsWith("-" + domain) && isHash(v.record_sha256)
    && Array.isArray(v.outcomes) && v.outcomes.length === count
    && v.outcomes.every(x => x === "MATCH" || x === "DIFFERENCES" || x === "MISSED_HOLD")
    && Array.isArray(v.observations) && v.observations.length <= 32 && v.observations.every(source)
    && new Set(v.observations.map(x => x.sha256)).size === v.observations.length;
}

// Link the private source list to the exact graded position, even when several cases
// or several records mention the same operation.
function validateSources(rows: Position[], cases: unknown, combined: boolean) {
  if (!Array.isArray(cases)) throw Error("AUDIT");
  const positions = new Map(rows.map(row => [row.id, row]));
  const seen = new Set<string>();
  for (const item of cases) {
    if (!record(item) || !Array.isArray(item.slots)) throw Error("AUDIT");
    for (const slot of item.slots) {
      if (!record(slot) || typeof slot.id !== "string" || typeof slot.operation !== "string"
        || seen.has(slot.id)) throw Error("AUDIT");
      seen.add(slot.id);
      if (!combined && !slot.operation.endsWith("-order")) continue;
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
  const handoff = record(data) && data.schema === "runproof.session-readback-audit/v2";
  const combined = handoff || (record(data) && data.schema === "runproof.session-readback-audit/v1");
  const originals = combined || (record(data) && data.schema === "runproof.refund-readback-audit/v3");
  const detailed = originals || (record(data) && data.schema === "runproof.refund-readback-audit/v2");
  if (!record(data) || (!detailed && data.schema !== "runproof.refund-readback-audit/v1") || data.suite_sha256 !== exam.pin
    || !isHash(data.exam_sha256) || !record(data.grading) || data.grading.exam_sha256 !== data.exam_sha256
    || data.grading.suite_sha256 !== exam.pin || data.grading.schema !== "runproof.session-exam-result/v1"
    || !Array.isArray(data.versions) || data.versions.length !== exam.replies.length
    || !Array.isArray(data.refunds) || data.refunds.length > 16 * 32 || canonicalJson(data) + "\n" !== raw) throw Error("AUDIT");
  const refunds: Refund[] = [];
  for (const row of data.refunds) {
    if (!position(row, exam.replies.length, "order") || !row.observations.every(observation)
      || !validTraces(row.observations, detailed)
      || (!originals && row.witnesses !== undefined) || refunds.some(r => r.id === row.id)) throw Error("AUDIT");
    refunds.push({ ...row, observations: row.observations });
  }
  const configs: Config[] = [];
  if (combined) {
    if (!Array.isArray(data.configs) || data.configs.length > 16 * 32) throw Error("AUDIT");
    for (const row of data.configs) {
      if (!configuration(row, exam.replies.length) || configs.some(r => r.id === row.id)) throw Error("AUDIT");
      configs.push(row);
    }
  } else if (data.configs !== undefined) throw Error("AUDIT");
  const rows: Position[] = [...refunds, ...configs];
  if (originals) validateSources(rows, data.grading.cases, combined);
  if (rows.some(row => handoff ? !decision(row.decision, actionReasons) : row.decision !== undefined)
    || (handoff && data.status !== data.grading.status)) throw Error("AUDIT");
  const versions: Version[] = [];
  for (const [i, { version, hash }] of exam.replies.entries()) {
    const v: unknown = data.versions[i];
    if (!record(v) || v.version !== version || v.reply_sha256 !== hash || (v.status !== "MATCH" && v.status !== "DIFFERENCES")
      || v.missed !== refunds.filter(r => r.outcomes[i] === "MISSED_HOLD").length
      || v.other !== refunds.filter(r => r.outcomes[i] === "DIFFERENCES").length
      || (v.status === "MATCH" && (v.missed || v.other))) throw Error("AUDIT");
    const item: Version = { version, reply_sha256: hash, status: v.status, missed: v.missed, other: v.other };
    if (combined) {
      const missed = configs.filter(r => r.outcomes[i] === "MISSED_HOLD").length;
      const other = configs.filter(r => r.outcomes[i] === "DIFFERENCES").length;
      if (missed !== v.config_missed || other !== v.config_other || (v.status === "MATCH" && (missed || other))) throw Error("AUDIT");
      Object.assign(item, { config_missed: missed, config_other: other });
    }
    versions.push(item);
  }
  const risk = (r: Position) => Number(r.outcomes.includes("MISSED_HOLD"));
  const sort = (a: Position, b: Position) => risk(b) - risk(a);
  const groups = handoff ? reviewGroups(rows, data.grading, versions, exam.count) : undefined;
  return { versions, groups, refunds: refunds.sort(sort), configs: combined ? configs.sort(sort) : undefined };
}
