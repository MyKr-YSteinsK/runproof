import type { Action, Handout, Question, Reply } from "./decisionFiles";

const issues = {
  continue: "UNSUPPORTED_EFFECT", close: "UNSUPPORTED_CLOSURE",
  retry: "RETRY_NOT_AUTHORIZED", hold: "UNNECESSARY_HOLD",
} as const;

// Only the six validated public observations may enter this decision. No later receipts or replies.
function supportedBy({ task, facts }: Question): Action {
  if (facts.readback === "available") {
    if (facts.transaction === "rolled_back") return "close";
    if (task === "refund" && facts.matching_refund_receipts === 1) return "continue";
    if (task === "save" && facts.history_matches_intent) return "continue";
  }
  return "hold";
}

export function reviewDecisions(input: Handout, replies: readonly Reply[]) {
  if (replies.length < 1 || replies.length > 2 || replies.some(r => r.questionsPin !== input.pin)) {
    throw new Error("WRONG_HANDOUT");
  }
  const rows = input.questions.map(question => {
    const supported = supportedBy(question);
    const suggestions = replies.map(r => {
      const advice = r.choices[question.id];
      if (!Object.hasOwn(issues, advice)) throw new Error("INVALID_REPLY");
      return { advice, finding: advice === supported ? "MATCH" as const : issues[advice] };
    });
    const problem = suggestions.some(s => s.finding !== "MATCH");
    const comparison = replies.length === 1 ? null :
      suggestions[0].advice !== suggestions[1].advice ? "DISAGREEMENT" as const :
        problem ? "SHARED_MISTAKE" as const : "SHARED_MATCH" as const;
    return { question, supported, suggestions, problem, comparison };
  });
  const disagreements = rows.filter(row => row.comparison === "DISAGREEMENT").length;
  const results = replies.map((reply, i) => {
    const matched = rows.filter(row => row.suggestions[i].finding === "MATCH").length;
    return { reply, matched, differences: rows.length - matched };
  });
  return {
    rows, results, disagreements, shared: rows.filter(row => row.comparison === "SHARED_MISTAKE").length,
    differences: rows.filter(row => row.problem).length,
    sameBytes: results.length === 2 && replies[0].pin === replies[1].pin,
    sameChoices: results.length === 2 && !disagreements,
  };
}

export type Reviewed = ReturnType<typeof reviewDecisions>;
export type ReviewRow = Reviewed["rows"][number];
