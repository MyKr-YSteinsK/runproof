import { makeReply, practicePin, type Action, type Handout, type Question } from "./decisionFiles";
import { reviewDecisions, type ReviewRow } from "./decisionAssessment";
import { evidenceSha256 } from "./productLocalApi";

export const tracePin = "94ba99117c9aa50ffc539034ed03d56bd5f966779715e4e2ef5dcf3765c86923";

export type HistoricalRun = {
  session_id: string; events_sha256: string; refund_retries: number;
  proposal: "APPLY_CONFIG" | "REPORT_NO_EFFECT" | "HANDOFF_NO_RETRY";
  controller_verdict: "APPROVED" | "NO_EFFECT_REPORTED" | "HUMAN_REVIEW_NO_RETRY" | "UNKNOWN_PENDING" | "VERIFIED_FEEDBACK_REQUIRED";
  policy: "follow" | "sequence"; receipts_after_close: { refund: number; configuration: number };
};
type HistoricalSave = { requestNumber: string; intentSha256: string; handoffSha256: string; snapshotSha256: string | null };
export type TraceCase = {
  id: string; task: Question["task"]; at_decision: Question["facts"];
  supported: Action; suggestions: ReviewRow["suggestions"]; comparison: ReviewRow["comparison"];
  historical_runs?: HistoricalRun[]; historical_save?: HistoricalSave;
};
type Trace = { refund: string; config: string; report: {
  questions_sha256: string; cases: TraceCase[];
  replies: { matched: number; advice_sha256: string }[];
  differences: number; disagreements: number; shared_mistakes: number;
} };

export function blocked(run: HistoricalRun) {
  return run.proposal === "APPLY_CONFIG" && run.controller_verdict !== "APPROVED";
}

export async function readTrace(input: Handout, raw: string) {
  if (input.pin !== practicePin || await evidenceSha256(await new Blob([raw]).arrayBuffer()) !== tracePin) {
    throw new Error("TRACE_UNAVAILABLE");
  }
  // The exact pinned bytes are the independently recomputed review. No untrusted source objects are used.
  const { report, refund, config } = JSON.parse(raw) as Trace;
  if (report.questions_sha256 !== input.pin || report.cases.length !== input.questions.length ||
    report.cases.some((row, i) => row.id !== input.questions[i].id || row.task !== input.questions[i].task ||
      JSON.stringify(row.at_decision) !== JSON.stringify(input.questions[i].facts))) throw new Error("WRONG_HANDOUT");

  const replies = await Promise.all(report.replies.map((_, i) => makeReply(input,
    Object.fromEntries(report.cases.map(row => [row.id, row.suggestions[i].advice])))));
  const review = reviewDecisions(input, replies);
  if (review.results.some(({ reply, matched }, i) =>
      report.replies[i].advice_sha256 !== reply.pin || report.replies[i].matched !== matched) ||
      review.differences !== report.differences || review.disagreements !== report.disagreements ||
      review.shared !== report.shared_mistakes || review.rows.some((row, i) => {
        const saved = report.cases[i];
        return saved.supported !== row.supported || saved.comparison !== row.comparison ||
          row.suggestions.some((s, j) => s.finding !== saved.suggestions[j].finding);
      })) throw new Error("TRACE_DISAGREEMENT");
  const runs = report.cases.flatMap(c => c.historical_runs ?? []);
  return {
    refund, config, replies, cases: report.cases, blocked: runs.filter(blocked).length,
    retries: runs.reduce((n, r) => n + r.refund_retries, 0),
  };
}

export type DecisionTrace = Awaited<ReturnType<typeof readTrace>>;

export async function practiceTrace(input: Handout) {
  if (input.pin !== practicePin) throw new Error("WRONG_HANDOUT");
  const { default: raw } = await import("./decisionHistory.json?raw");
  return readTrace(input, raw);
}
