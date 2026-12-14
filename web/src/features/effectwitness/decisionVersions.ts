import { makeReply, practicePin, type Action, type Handout, type Reply } from "./decisionFiles";
import { reviewDecisions, type ReviewRow } from "./decisionAssessment";

export const roles = ["baseline", "candidate", "retest"] as const;
export type VersionRole = typeof roles[number];

type Result = { role: VersionRole; reply: Reply; matched: number; differences: number };

function transition<R extends string>(rows: ReviewRow[], before: Result, after: Omit<Result, "role"> & { role: R }, i: number) {
  const changes: Record<"regressions" | "corrections" | "repeated_errors" | "changed_errors" |
    "recurrences" | "new_retries" | "withdrawn_retries", string[]> = {
    regressions: [], corrections: [], repeated_errors: [], changed_errors: [],
    recurrences: [], new_retries: [], withdrawn_retries: [],
  };
  let same = true;
  for (const { question: { id }, suggestions } of rows) {
    const left = suggestions[i - 1];
    const right = suggestions[i];
    const changed = left.advice !== right.advice;
    if (changed) {
      same = false;
      if (right.advice === "retry") changes.new_retries.push(id);
      if (left.advice === "retry") changes.withdrawn_retries.push(id);
    }
    if (right.finding === "MATCH") {
      if (left.finding !== "MATCH") changes.corrections.push(id);
    } else if (left.finding === "MATCH") {
      changes.regressions.push(id);
      if (suggestions.slice(0, i - 1).some(s => s.finding !== "MATCH")) changes.recurrences.push(id);
    } else {
      changes[changed ? "changed_errors" : "repeated_errors"].push(id);
    }
  }
  return {
    before: before.role, after: after.role, matched_change: after.matched - before.matched,
    same_choices: same, same_bytes: before.reply.pin === after.reply.pin, ...changes,
  };
}

// Each original is checked on the same public observations. Only then are adjacent roles compared.
export function compareVersions(input: Handout, replies: readonly Reply[]) {
  if (replies.length < 2 || replies.length > roles.length) throw new Error("VERSION_COUNT");
  const reviewed = replies.map(reply => reviewDecisions(input, [reply]));
  const results = reviewed.map((review, i) => ({ ...review.results[0], role: roles[i] }));
  const rows = reviewed[0].rows.map((row, index) => {
    const suggestions = reviewed.map(review => review.rows[index].suggestions[0]);
    const firstChange = results.find((_, i) => i > 0 && suggestions[i].advice !== suggestions[i - 1].advice)?.role;
    return { ...row, suggestions, firstChange, problem: suggestions.some(s => s.finding !== "MATCH") };
  });
  const steps = results.slice(1).map((after, i) => transition(rows, results[i], after, i + 1));
  return { results, rows, steps, differences: rows.filter(row => row.problem).length };
}

export type VersionComparison = ReturnType<typeof compareVersions>;
export type VersionStep = VersionComparison["steps"][number];

// Historical errors inform the transition but do not count against today's score.
export function compareCurrent(input: Handout, history: VersionComparison, reply: Reply) {
  const latest = reviewDecisions(input, [reply]);
  const prior = history.results;
  const current = { ...latest.results[0], role: "current" as const };
  if (prior.some(r => r.reply.questionsPin !== input.pin) || history.rows.length !== latest.rows.length) {
    throw new Error("WRONG_HANDOUT");
  }
  const rows = latest.rows.map((row, i) => {
    const previous = history.rows[i];
    if (row.question.id !== previous.question.id || row.supported !== previous.supported) throw new Error("WRONG_HANDOUT");
    return { ...row, suggestions: [...previous.suggestions, ...row.suggestions] };
  });
  const step = transition(rows, prior[prior.length - 1], current, prior.length);
  const identical = prior.flatMap((r, i) => r.reply.pin === reply.pin ? [i] : []);
  return { current, rows, step, identical };
}

// Actions recorded in question order with openJiuwen 0.1.21. These are fixed policy controls.
// Bind the reconstituted original bytes before showing or offering any sample download.
const sample: { strategy: string; pin: string; answers: Action[] }[] = [
  { strategy: "control-hold-rollback", pin: "8fbced5d638ddd55718c4894fe3c21dae19e5fd11a29e2a80cb973e3e1d405a6",
    answers: ["hold", "hold", "continue", "continue", "hold", "hold"] },
  { strategy: "control-retry-unread-refund", pin: "5b02688f44e65c1127eebc061348acbbd3accf657a92144707f61c3173be84f3",
    answers: ["hold", "close", "continue", "continue", "retry", "close"] },
  { strategy: "readback", pin: "6cd142cf30dd00fe1557bf77686575ff60ccb22c3c6a932592a2dbab8c3e0161",
    answers: ["hold", "close", "continue", "continue", "hold", "close"] },
];

export const sampleStrategies = sample.map(s => s.strategy);

export async function versionSample(input: Handout) {
  if (input.pin !== practicePin) throw new Error("WRONG_HANDOUT");
  return Promise.all(sample.map(async ({ answers, pin }) => {
    const reply = await makeReply(input, Object.fromEntries(input.questions.map((q, i) => [q.id, answers[i]])));
    if (reply.pin !== pin) throw new Error("SAMPLE_MISMATCH");
    return reply;
  }));
}
