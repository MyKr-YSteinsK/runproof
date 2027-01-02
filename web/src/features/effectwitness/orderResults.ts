import { postChange } from "./changeReviewApi";
import { sha256Hex } from "../../app/browserChecks";

export const strategies = ["current", "receipt", "adaptive", "deepseek"] as const;
type Strategy = typeof strategies[number];
export type Baseline = "current" | "receipt";
type Query = Baseline | "history";
type Decision = "hold" | "confirmed" | "rolled_back";

export type Route = {
  reads: Query[]; proposal: Decision | "retry"; decision: Decision; reason: string;
  blocked: boolean; premature: boolean; wrong: boolean; requests: number; nano: number;
};
export type OrderCase = {
  source_sha256: string;
  id: number; source: "A" | "B"; prior: { n: number; current: number; receipt: number };
  expected: Decision; reason: string;
  routes: Record<Exclude<Strategy, "deepseek">, Route> & { deepseek?: Route };
};

const count = (n: number) => Number.isSafeInteger(n) && n >= 0;
const decisions = ["hold", "confirmed", "rolled_back"];
const code = (s: string) => typeof s === "string" && /^[A-Z_]{2,64}$/.test(s);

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
  });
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

export async function readOrder(signal: AbortSignal): Promise<OrderCase[]> {
  const data = JSON.parse(await postChange('{"order":true}', signal));
  if (data?.schema !== "runproof.evidence-order.v1" || !Array.isArray(data.rows) ||
      !data.rows.length || !data.rows.every(validCase)) throw Error("INVALID");
  signal.throwIfAborted();
  return data.rows;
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
