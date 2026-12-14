import type { ReviewRow } from "./decisionAssessment";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";

export const outcomes = ["unresolved", "confirmed", "rolled_back"] as const;
const counts = () => ({ total: 0, matched: 0, hold: 0, close: 0, continue: 0, retry: 0 });
const empty = () => ({ confirmed: counts(), rolled_back: counts(), unresolved: counts() });
type Totals = ReturnType<typeof empty>;
export type Sample = { questions: string; reply: string; rows: ReviewRow[]; slot: number };

function rate(before: number, n: number, after: number, m: number) {
  if (!n || !m) return "NO_SAMPLE";
  const delta = after * n - before * m;
  return delta > 0 ? "HIGHER" : delta < 0 ? "LOWER" : "SAME";
}

function profile({ questions, reply, rows, slot }: Sample, i: number) {
  const groups = empty();
  for (const { supported, suggestions } of rows) {
    const group = supported === "hold" ? groups.unresolved : supported === "close" ? groups.rolled_back : groups.confirmed;
    const advice = suggestions[slot].advice;
    group.total++;
    group[advice]++;
    if (advice === supported) group.matched++;
  }
  return { number: i + 1, questions_sha256: questions, reply_sha256: reply, requests: rows.length,
    matched: outcomes.reduce((n, k) => n + groups[k].matched, 0), outcomes: groups };
}

type Profile = ReturnType<typeof profile>;
function comparison(a: Profile, b: Profile) {
  const x = a.outcomes.unresolved, y = b.outcomes.unresolved;
  const sameMix = outcomes.every(k => a.outcomes[k].total * b.requests === b.outcomes[k].total * a.requests);
  return {
    entry: a.number,
    basis: a.questions_sha256 === b.questions_sha256 ? "SAME_QUESTIONS" : sameMix ? "SAME_MIX" : "DIFFERENT_MIX",
    match_rate: rate(a.matched, a.requests, b.matched, b.requests),
    unresolved_retry_rate: rate(x.retry, x.total, y.retry, y.total),
  };
}

function riskEntries(samples: Sample[], ordered: boolean) {
  const latest = new Map<string, Profile>();
  const answers = new Map<string, number>();
  const profiles = samples.map(profile);
  const entries = profiles.map((p, i) => {
    const { rows, slot } = samples[i];
    const key = canonicalJson(Object.fromEntries(rows.map(r => [r.question.id, r.suggestions[slot].advice])));
    const same = answers.get(key) ?? null;
    if (!same) answers.set(key, p.number);
    const reference = ordered ? latest.get(p.questions_sha256) ?? profiles[i - 1] : undefined;
    latest.set(p.questions_sha256, p);
    return { ...p, duplicate_of: profiles.slice(0, i).find(v => v.reply_sha256 === p.reply_sha256)?.number ?? null,
      same_choices_as: same, comparison: reference ? comparison(reference, p) : null };
  });
  return { entries, latest };
}

export function peerRisk(samples: Sample[]) {
  if (samples.length < 2 || samples.length > 3 || samples.some(s => s.questions !== samples[0].questions)) {
    throw new Error("WRONG_HANDOUT");
  }
  const { entries } = riskEntries(samples, false);
  return { schema: "runproof-refund-risk/v1", status: "REFUND_RISK_COMPARED", mode: "PEERS",
    entries, batches: 1, issuer: "NOT_ESTABLISHED", writes_authorized: false };
}

export function riskBreakdown(samples: Sample[]) {
  const { entries, latest } = riskEntries(samples, true);
  const totals = empty();
  for (const { outcomes: groups } of latest.values()) {
    for (const k of outcomes) {
      for (const metric of Object.keys(groups[k]) as (keyof Totals[typeof k])[]) totals[k][metric] += groups[k][metric];
    }
  }
  return { schema: "runproof-refund-risk/v1", status: "REFUND_RISK_COMPARED", mode: "ORDERED",
    entries, batches: latest.size, latest: totals, issuer: "NOT_ESTABLISHED", writes_authorized: false };
}

export type RiskReport = ReturnType<typeof riskBreakdown>;

export async function recordFile(report: unknown, trailingNewline = true) {
  const text = canonicalJson(report);
  const file = new Blob([trailingNewline ? text + "\n" : text], { type: "application/json" });
  const pin = await evidenceSha256(await file.arrayBuffer());
  return { file, pin, text };
}
