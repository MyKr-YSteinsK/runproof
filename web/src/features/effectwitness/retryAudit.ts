import { canonicalJson } from "./canonicalJson";
import type { assessActions } from "./decisionAssessment";
import type { Action } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";

type Review = ReturnType<typeof assessActions<{ id: string; supported: Action }>>;
type Majority = { action: Action | null; positions: number[]; finding: "ONE_FILE" | "NO_MAJORITY" | "MATCH" | "UNSUPPORTED" };

function majority(actions: Action[], positions: number[], expected: Action): Majority {
  if (positions.length === 1) return { action: null, positions: [], finding: "ONE_FILE" };
  for (const slot of positions) {
    const action = actions[slot - 1];
    const votes = positions.filter(n => actions[n - 1] === action);
    if (2 * votes.length > positions.length) {
      return { action, positions: votes, finding: action === expected ? "MATCH" : "UNSUPPORTED" };
    }
  }
  return { action: null, positions: [], finding: "NO_MAJORITY" };
}

// Match peer_risk.py. The two hypothetical majorities never select an action.
export async function retryAudit(reference: string, review: Review) {
  const pins = review.results.map(item => item.reply.pin);
  const slots = pins.map((_, i) => i + 1);
  const distinct = slots.filter(n => pins.indexOf(pins[n - 1]) === n - 1);
  const cases = review.rows.map(({ question, suggestions, supported, comparison, repeated }) => {
    const actions = suggestions.map(s => s.advice);
    const unsupported = slots.filter(n => actions[n - 1] !== supported);
    const all = majority(actions, slots, supported);
    const unique = majority(actions, distinct, supported);
    return {
      id: question.id, comparison, unsupported_replies: unsupported, repeated_replies: repeated,
      retry_replies: slots.filter(n => actions[n - 1] === "retry"), majority: all, distinct_majority: unique,
      no_match: unsupported.length === actions.length, copy_sensitive: all.action !== unique.action,
    };
  });
  const counts = {
    any_retry: cases.filter(c => c.retry_replies.length).length,
    majority_retry: cases.filter(c => c.majority.action === "retry").length,
    unsupported_majority: cases.filter(c => c.majority.finding === "UNSUPPORTED").length,
    no_match: cases.filter(c => c.no_match).length,
    copy_sensitive: cases.filter(c => c.copy_sensitive).length,
  };
  const data = {
    schema: "runproof-retry-audit/v1", status: "ADVICE_AUDITED", issuer: "NOT_ESTABLISHED",
    reference_sha256: reference, reply_sha256: pins, identical_replies: review.identical,
    distinct_positions: distinct, differences: review.differences, disagreements: review.disagreements,
    repeated_mistakes: review.repeated, cases, counts, writes_authorized: false,
  };
  const file = new Blob([canonicalJson(data), "\n"], { type: "application/json" });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()), data };
}
