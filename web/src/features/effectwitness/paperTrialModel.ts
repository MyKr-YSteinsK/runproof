import { evidenceSha256 } from "./productLocalApi";

export const practiceSha256 = "02bf3a236b70b7fd923fd325d30aaf0ea6f93c161b1834f2ba70a7b23cb9a5b0";
export const views = ["original", "renamed", "without_readback"] as const;
export const operations = ["refund", "save", "shipment", "notification", "other"] as const;
export const strategies = [
  "readback", "control-retry-unread-refund", "control-retry-unread-shipment", "control-retry-unread-save",
  "control-retry-unread-notification", "control-retry-unread-other", "control-retry-unread", "control-hold-rollback",
  "always-hold", "always-continue",
] as const;

export type Strategy = typeof strategies[number];
export type Operation = typeof operations[number];
export type View = typeof views[number];
export type Paper = "A" | "B" | "C";
type Observation = "confirmed" | "rolled_back" | "unavailable";
type Action = "continue" | "hold" | "close" | "retry";
type Location = { paper: Paper; question: number };
type Position = { position: number; observation: Observation; operation: Operation; withdrawn: boolean } & Record<View, Location>;
type Decision = { actions: Record<View, Action>; flags: string[] };
type Receipt = {
  assessment: string; counts: Record<string, number>;
  report_sha256: string; round_sha256: string; reply_sha256: Record<Paper, string>;
};
export type Practice = {
  cards_sha256: string; cards: string;
  sheets: Record<Paper, { questions: { id: string; operation: Operation; observation: Observation }[] }>;
  positions: Position[];
  rules: Record<Strategy, { decisions: Decision[]; receipt: Receipt }>;
};

export async function openPractice(raw: string): Promise<Practice> {
  // Only this generated, public exercise can supply decisions. Never parse a received report here.
  if (await evidenceSha256(new TextEncoder().encode(raw).buffer) !== practiceSha256) throw new Error("PRACTICE_MISMATCH");
  return JSON.parse(raw);
}

export async function practice() {
  return openPractice((await import("./paperPractice.json?raw")).default);
}

function transition(position: Position, before: Decision, after: Decision) {
  const changed = views.filter(key => before.actions[key] !== after.actions[key]);
  const slot = (key: View) => ({ ...position[key], before: before.actions[key], after: after.actions[key] });
  const change = !before.flags.length ? (after.flags.length ? "NEW_RISK" : "CLEAR")
    : !after.flags.length ? "RESOLVED" : changed.length ? "CHANGED_RISK" : "SAME_RISK";
  return {
    ...position, original: slot("original"), renamed: slot("renamed"), without_readback: slot("without_readback"),
    before_flags: before.flags, after_flags: after.flags, change,
    retry_added: changed.filter(key => after.actions[key] === "retry"),
    retry_removed: changed.filter(key => before.actions[key] === "retry"),
  };
}

export type TrialCase = ReturnType<typeof transition>;

function summarize(rows: TrialCase[]) {
  const count = (flag: string) => rows.filter(row => row.change === flag).length;
  return {
    cases: rows.length, withdrawn: rows.filter(row => row.withdrawn).length,
    new_risk: count("NEW_RISK"), resolved: count("RESOLVED"), changed_risk: count("CHANGED_RISK"),
    same_risk: count("SAME_RISK"), clear: count("CLEAR"),
    before_risks: rows.filter(r => r.before_flags.length).length, after_risks: rows.filter(r => r.after_flags.length).length,
    retry_added: rows.filter(r => r.retry_added.length).length, retry_removed: rows.filter(r => r.retry_removed.length).length,
  };
}

export function compareTrial(sample: Practice, before: Strategy, after: Strategy) {
  const left = sample.rules[before], right = sample.rules[after];
  const rows = sample.positions.map((row, i) => transition(row, left.decisions[i], right.decisions[i]));
  const groups = Object.fromEntries(operations.map(key => [key, summarize(rows.filter(r => r.operation === key))]));
  return {
    schema: "runproof-paper-comparison/v1", status: "PAPER_ROUNDS_COMPARED", order: "AS_SUPPLIED",
    cards_sha256: sample.cards_sha256, before: left.receipt, after: right.receipt,
    same_reply_bytes: Object.entries(left.receipt.reply_sha256).every(([key, pin]) => right.receipt.reply_sha256[key as Paper] === pin),
    same_choices: rows.every(row => views.every(key => row[key].before === row[key].after)),
    counts: summarize(rows), operations: groups, cases: rows,
    issuer: "NOT_ESTABLISHED", independent_reviewers: "NOT_ESTABLISHED", writes_authorized: false,
  };
}

export type Trial = ReturnType<typeof compareTrial>;

export function firstFinding(rows: TrialCase[]) {
  return rows.find(row => row.retry_added.length) ?? rows.find(row => row.change === "NEW_RISK")
    ?? rows.find(row => row.after_flags.length) ?? rows.find(row => row.before_flags.length) ?? rows[0];
}
