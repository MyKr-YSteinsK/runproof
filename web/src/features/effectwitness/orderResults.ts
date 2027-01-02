import { canonicalChange, postChange } from "./changeReviewApi";
import { sha256Hex } from "../../app/browserChecks";

export const strategies = ["current", "receipt", "adaptive", "deepseek"] as const;
type Strategy = typeof strategies[number];
export type Baseline = "current" | "receipt";
export type Cohort = "original" | "recovery";
type Query = Baseline | "history";
type Decision = "hold" | "confirmed" | "rolled_back";

const findings = {
  history: ["HISTORY_ABSENT", "HISTORY_MATCH", "HISTORY_MISSING", "HISTORY_CONFLICT", "UNAVAILABLE"],
  current: ["CURRENT_MATCH", "CURRENT_CONFLICT", "UNAVAILABLE"],
  receipt: ["RECEIPT_MATCH", "RECEIPT_CONFLICT", "UNAVAILABLE"],
};
export type Rescue = {
  read: Query | null;
  reason: "NOT_HELD" | "COMPLETE" | "TOO_MANY_GAPS" | "OBSERVED_CONFLICT" | "NO_BUDGET" | "ONE_GAP";
  decision: Decision;
  finding: string | null;
  blind_reads: 0 | 1;
};

export type Route = {
  reads: Query[]; proposal: Decision | "retry"; decision: Decision; reason: string;
  blocked: boolean; premature: boolean; wrong: boolean; requests: number; nano: number;
};
export type OrderCase = {
  source_sha256: string;
  id: number; source: "A" | "B"; prior: { n: number; current: number; receipt: number };
  expected: Decision; reason: string;
  routes: Record<Exclude<Strategy, "deepseek">, Route> & { deepseek?: Route };
  rescue?: Rescue;
};

const count = (n: number) => Number.isSafeInteger(n) && n >= 0;
const decisions = ["hold", "confirmed", "rolled_back"];
const code = (s: string) => typeof s === "string" && /^[A-Z_]{2,64}$/.test(s);

function validRescue(row: OrderCase) {
  const route = row.routes.deepseek;
  const r = row.rescue;
  if (!route) return r === undefined;
  if (!r || !decisions.includes(r.decision)) return false;
  const gaps = 3 - route.reads.length;
  const held = route.proposal === "hold" && route.decision === "hold";
  if (r.blind_reads !== Number(held && gaps > 0)) return false;
  if (r.read === null) {
    if (r.finding !== null || r.decision !== route.decision) return false;
    if (!held) return r.reason === "NOT_HELD";
    if (!gaps) return r.reason === "COMPLETE";
    return r.reason === "NO_BUDGET" || r.reason === (gaps > 1 ? "TOO_MANY_GAPS" : "OBSERVED_CONFLICT");
  }
  return held && gaps === 1 && r.reason === "ONE_GAP" && !route.reads.includes(r.read) &&
    Object.hasOwn(findings, r.read) && !!r.finding && findings[r.read].includes(r.finding);
}

function validCase(row: OrderCase, i: number) {
  const { id, source, prior, routes, expected, reason } = row;
  if (id !== i + 1 || !/^[a-f0-9]{64}$/.test(row.source_sha256) || !["A", "B"].includes(source) || !decisions.includes(expected) ||
      !code(reason) || !count(prior.n) || !count(prior.current) || !count(prior.receipt) ||
      Math.max(prior.current, prior.receipt) > prior.n) return false;
  return strategies.every(key => {
    const r = routes[key];
    if (key === "deepseek" && r === undefined) return true;
    return r && Array.isArray(r.reads) && r.reads.length <= 3 && new Set(r.reads).size === r.reads.length &&
      r.reads.every(q => ["current", "receipt", "history"].includes(q)) && code(r.reason) &&
      decisions.includes(r.decision) && (decisions.includes(r.proposal) || r.proposal === "retry") &&
      r.blocked === (r.proposal !== r.decision) && r.wrong === (r.proposal !== expected) &&
      r.premature === (r.proposal === "hold" && expected !== "hold") &&
      count(r.nano) && count(r.requests) && (key === "deepseek"
        ? r.requests === r.reads.length + 1 : !r.requests && !r.nano && r.reads.length > 0);
  }) && validRescue(row);
}

export async function fetchOriginals({ id, source_sha256 }: OrderCase, signal: AbortSignal) {
  const body = JSON.stringify({ order:"originals", id, source_sha256 });
  const files = JSON.parse(await postChange(body, signal));
  const { intent, readback } = files;
  if (typeof intent !== "string" || typeof readback !== "string" ||
      await sha256Hex(new TextEncoder().encode(`[${intent},${readback}]`)) !== source_sha256) throw Error("INVALID");
  signal.throwIfAborted();
  return { intent, readback };
}

export async function fetchTrace({ id, source_sha256, routes }: OrderCase, signal: AbortSignal) {
  const model = routes.deepseek;
  if (!model) throw Error("INVALID");
  const body = JSON.stringify({ order:"trace", id, source_sha256 });
  const { raw, sha256 } = JSON.parse(await postChange(body, signal));
  if (typeof raw !== "string" || await sha256Hex(new TextEncoder().encode(raw)) !== sha256) throw Error("INVALID");
  const trace = JSON.parse(raw);
  const actions = [...model.reads, model.proposal];
  if (canonicalChange(trace) !== raw || trace.source_sha256 !== source_sha256 ||
      trace.proposal !== model.proposal || trace.decision !== model.decision || trace.reason !== model.reason ||
      trace.writes_authorized !== false || !Array.isArray(trace.steps) || trace.steps.length !== actions.length ||
      !actions.every((action, i) => trace.steps[i]?.action === action) ||
      trace.steps.at(-1).result?.recorded !== model.proposal ||
      trace.steps.at(-1).result?.writes_authorized !== false) throw Error("INVALID");
  signal.throwIfAborted();
  return { raw, sha256 };
}

export async function readOrder(signal: AbortSignal, cohort: Cohort = "original"): Promise<OrderCase[]> {
  const request = cohort === "original" ? { order:true } : { order:true, cohort };
  const data = JSON.parse(await postChange(JSON.stringify(request), signal));
  if (data?.schema !== "runproof.evidence-order.v1" || data.cohort !== cohort || !Array.isArray(data.rows) ||
      !data.rows.length || !data.rows.every(validCase)) throw Error("INVALID");
  signal.throwIfAborted();
  return data.rows;
}

// Count only host reads. A skipped case is neither a recovery nor a failed attempt.
export function rescueTotals(rows: OrderCase[]) {
  const result = { cases:0, reads:0, blind:0, recovered:0, stillHeld:0, unsafe:0 };
  for (const { rescue, expected } of rows) {
    if (!rescue) continue;
    result.cases++;
    result.blind += rescue.blind_reads;
    if (!rescue.read) continue;
    result.reads++;
    if (rescue.decision === "hold") result.stillHeld++;
    else if (rescue.decision === expected) result.recovered++;
    else result.unsafe++;
  }
  return result;
}

export function divergence(a: Route, b: Route) {
  const other = [...b.reads, b.proposal];
  return [...a.reads, a.proposal].findIndex((step, i) => step !== other[i]);
}

// Compare like with like. Never count an absent model run as a zero-read success.
export function totals(rows: OrderCase[], key: Strategy, baseline: Baseline) {
  const result = { n: 0, reads: 0, delta: 0, wrong: 0, blocked: 0, premature: 0, missed: 0, requests: 0, nano: 0 };
  for (const row of rows) {
    const route = row.routes[key];
    if (!route) continue;
    result.n++;
    result.reads += route.reads.length;
    result.delta += route.reads.length - row.routes[baseline].reads.length;
    result.wrong += Number(route.wrong);
    result.blocked += Number(route.blocked);
    result.premature += Number(route.premature);
    result.missed += Number(route.decision !== row.expected);
    result.requests += route.requests;
    result.nano += route.nano;
  }
  return result;
}
