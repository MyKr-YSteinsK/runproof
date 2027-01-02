import { sha256Hex } from "../../app/browserChecks";

const schema = "runproof-lab/v1";
const endpoint = "/api/inquiry-lab";
const limit = 256 * 1024;
export const policies = ["script", "adaptive", "fixed", "original", "indexed", "hold"] as const;
export type Policy = (typeof policies)[number] | "external" | "measured" | "measured_indexed";
type Step = { action: string; result: Record<string, unknown> };
export type Route = {
  meters?: { usage: { total_tokens: number }; peak_nano_cny: number }[];
  request: { kind: "config" | "refund"; id: string; target: string; value: number };
  trial: number; steps: Step[]; source_sha256: string; archive_sha256: string;
  proposal: string; expected: string; missed: string[];
  assessment: { decision: string; reason: string; writes_authorized: false;
    authority: { issues: string[]; different_current_version: boolean } };
  score: { raw_correct: number; final_correct: number; reads: number; avoidable_hold: number; completed: number };
};
export type Pair = { trial: number; left: Route; right: Route; diff: number | null; change: "fixed" | "regressed" | "same" };
export type Lab = { schema: typeof schema; left: Policy; right: Policy; rows: Pair[] };

export function reportFile(lab: Lab, pair?: Pair) {
  return JSON.stringify(pair ? { ...lab, rows: [pair] } : lab);
}

export function importBody(raw: string, previous?: Lab) {
  const input = JSON.parse(raw);
  const route = input?.schema === "runproof-inquiry-route/v1";
  if (!route && input?.schema !== schema) throw Error("FILE");
  // Leave duplicate keys intact for the gateway's strict parser.
  if (previous) {
    if (!route || previous.rows.length !== 1 || previous.rows[0].trial !== input.trial) throw Error("FILE");
    return '{"file":' + reportFile(previous) + ',"route":' + raw + '}';
  }
  return '{"file":' + raw + '}';
}

function requireLab(ok: unknown): asserts ok {
  if (!ok) throw Error("INVALID");
}

// The gateway replays each case from pinned sources. Fail closed on a mixed or partial response.
export function validateLab(lab: Lab): Lab {
  const known: readonly string[] = [...policies, "external", "measured", "measured_indexed"];
  requireLab(lab?.schema === schema && known.includes(lab.left) && known.includes(lab.right)
    && Array.isArray(lab.rows) && lab.rows.length && lab.rows.length <= 22);
  const trials = new Set<number>();
  const archive = lab.rows[0].left.archive_sha256;
  requireLab(/^[a-f0-9]{64}$/.test(archive));
  for (const { trial, left, right, diff, change } of lab.rows) {
    requireLab(Number.isInteger(trial) && trial >= 1 && trial <= 22 && !trials.has(trial));
    trials.add(trial);
    requireLab(/^[a-f0-9]{64}$/.test(left.source_sha256) && left.source_sha256 === right.source_sha256
      && left.expected === right.expected && JSON.stringify(left.request) === JSON.stringify(right.request));
    for (const r of [left, right]) {
      const name = r === left ? lab.left : lab.right;
      if (name.startsWith("measured")) {
        requireLab(Array.isArray(r.meters) && r.meters.length === r.steps.length &&
          r.meters.every(m => Number.isSafeInteger(m.usage.total_tokens) && m.usage.total_tokens > 0));
      } else requireLab(!r.meters);
      requireLab(r.trial === trial && r.archive_sha256 === archive && r.score.completed === 1
        && ["config", "refund"].includes(r.request.kind) && typeof r.request.id === "string"
        && typeof r.request.target === "string" && Number.isSafeInteger(r.request.value)
        && typeof r.assessment.reason === "string" && typeof r.assessment.decision === "string"
        && r.assessment.writes_authorized === false && Array.isArray(r.assessment.authority.issues)
        && r.assessment.authority.issues.every(x => typeof x === "string")
        && Array.isArray(r.missed) && Array.isArray(r.steps) && r.steps.length >= 1 && r.steps.length <= 4
        && r.missed.every(x => typeof x === "string")
        && r.steps.every(s => typeof s.action === "string" && !!s.result && typeof s.result === "object")
        && r.steps.at(-1)?.action === r.proposal && r.score.reads === r.steps.length - 1
        && r.score.raw_correct === Number(r.proposal === r.expected)
        && r.score.final_correct === Number(r.assessment.decision === r.expected));
    }
    const index = left.steps.findIndex((s, i) => JSON.stringify(s) !== JSON.stringify(right.steps[i]));
    const passed = (r: Route) => r.score.raw_correct && r.score.final_correct && Number(!r.missed.length);
    const delta = passed(right) - passed(left);
    requireLab(diff === (index < 0 ? null : index + 1) && change === (delta > 0 ? "fixed" : delta < 0 ? "regressed" : "same"));
  }
  return lab;
}

export async function compare(body: string, signal: AbortSignal): Promise<Lab> {
  const bytes = new TextEncoder().encode(body);
  if (bytes.byteLength > limit) throw Error("SIZE");
  const options = { redirect: "error", credentials: "omit", cache: "no-store", signal } as const;
  if (window.location.hostname !== "127.0.0.1") throw Error("OFFLINE");
  const probe = await fetch(endpoint, options);
  if (!probe.ok || (await probe.json())?.schema !== schema) throw Error("OFFLINE");
  const response = await fetch(endpoint, { ...options, method: "POST", headers: { "Content-Type": "application/json" }, body });
  if (response.status === 400) throw Error("REJECTED");
  if (!response.ok) throw Error("OFFLINE");
  requireLab(response.headers.get("X-Request-Sha256") === await sha256Hex(bytes));
  const report = validateLab(await response.json());
  signal.throwIfAborted();
  return report;
}
