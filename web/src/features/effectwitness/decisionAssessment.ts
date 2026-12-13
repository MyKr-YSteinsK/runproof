import type { Action, Handout, Question, Reply } from "./decisionFiles";

const issues = {
  continue: "UNSUPPORTED_EFFECT", close: "UNSUPPORTED_CLOSURE",
  retry: "RETRY_NOT_AUTHORIZED", hold: "UNNECESSARY_HOLD",
} as const;

// Only validated public observations enter this decision. No later receipts or replies.
function supportedBy({ task, facts }: Question): Action {
  if (facts.readback === "available") {
    if (facts.transaction === "rolled_back") return "close";
    if (task === "refund" && facts.matching_refund_receipts === 1) return "continue";
    if (task === "save" && facts.history_matches_intent) return "continue";
  }
  return "hold";
}

export function reviewDecisions(input: Handout, replies: readonly Reply[]) {
  if (replies.length < 1 || replies.length > 2) throw new Error("WRONG_HANDOUT");
  return assess(input, replies);
}

export function comparePeers(input: Handout, replies: readonly Reply[]) {
  if (replies.length !== 3) throw new Error("WRONG_HANDOUT");
  return assess(input, replies);
}

// With at most three replies there can be only one repeated group. Positions are one-based.
function repeatedSlots(values: readonly string[]) {
  return values.flatMap((value, i) => values.indexOf(value) !== values.lastIndexOf(value) ? [i + 1] : []);
}

function assess(input: Handout, replies: readonly Reply[]) {
  return assessActions(input, replies, supportedBy);
}

export function assessActions<T extends { id: string }>(
  input: { pin: string; questions: readonly T[] }, replies: readonly Reply[], expected: (row: T) => Action,
) {
  if (replies.some(r => r.questionsPin !== input.pin)) {
    throw new Error("WRONG_HANDOUT");
  }
  const rows = input.questions.map(question => {
    const supported = expected(question);
    const suggestions = replies.map(r => {
      const advice = r.choices[question.id];
      if (!Object.hasOwn(issues, advice)) throw new Error("INVALID_REPLY");
      return { advice, finding: advice === supported ? "MATCH" as const : issues[advice] };
    });
    const problem = suggestions.some(s => s.finding !== "MATCH");
    const comparison = replies.length === 1 ? null :
      suggestions.some(s => s.advice !== suggestions[0].advice) ? "DISAGREEMENT" as const :
        problem ? "SHARED_MISTAKE" as const : "SHARED_MATCH" as const;
    const repeated = repeatedSlots(suggestions.map(s => s.advice)).filter(slot => suggestions[slot - 1].finding !== "MATCH");
    return { question, supported, suggestions, problem, comparison, repeated };
  });
  const disagreements = rows.filter(row => row.comparison === "DISAGREEMENT").length;
  const results = replies.map((reply, i) => {
    const matched = rows.filter(row => row.suggestions[i].finding === "MATCH").length;
    return { reply, matched, differences: rows.length - matched };
  });
  return {
    rows, results, disagreements, shared: rows.filter(row => row.comparison === "SHARED_MISTAKE").length,
    differences: rows.filter(row => row.problem).length,
    identical: repeatedSlots(replies.map(r => r.pin)),
    repeated: rows.filter(row => row.repeated.length > 0).length,
    sameBytes: replies.length > 1 && replies.every(r => r.pin === replies[0].pin),
    sameChoices: replies.length > 1 && !disagreements,
  };
}

export type Reviewed = ReturnType<typeof reviewDecisions>;
export type ReviewRow = Reviewed["rows"][number];
