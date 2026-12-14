import { canonicalJson } from "./canonicalJson";
import { recordFile } from "./refundRiskModel";
import { readPair, type PairInfo } from "./refundPairModel";
import type { PinnedFile } from "./DecisionInput";
import type { Reviewed } from "./decisionAssessment";
import type { Action, Question } from "./decisionFiles";
import { readActionReplies } from "./peerAdvice";
import { evidenceSha256 } from "./productLocalApi";
import { publicTask, type RefundInput } from "./refundInboxModel";

async function handout(questions: Question[]) {
  const file = new Blob([canonicalJson(publicTask(questions))], { type: "application/json" });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()), questions };
}

export function sharedMistakes(review: Reviewed) {
  const retries = review.rows.filter(row => row.comparison === "SHARED_MISTAKE" &&
    row.supported === "hold" && row.suggestions[0].advice === "retry");
  return {
    distinct_files: new Set(review.results.map(r => r.reply.pin)).size,
    unresolved_retries: retries.map(r => r.question.id).sort(),
  };
}

export async function prepareRetest(input: RefundInput, review: Reviewed, scope: "disputed" | "shared" = "disputed") {
  const full = await handout(input.questions);
  if (full.pin !== (input.index?.questions_sha256 ?? input.pin)) throw new Error("WRONG_HANDOUT");
  const sources = review.results.map(r => r.reply.pin);
  const shared = scope === "shared";
  const selected = review.rows.filter(row => row.comparison === (shared ? "SHARED_MISTAKE" : "DISAGREEMENT"));
  if (!selected.length) throw new Error(shared ? "NO_SHARED_MISTAKES" : "NO_DISAGREEMENTS");
  const namespace = shared ? "runproof-refund-shared/v1" : "runproof-refund-focus/v1";
  // Bind aliases to the full handout and the ordered source files, even if every question differs.
  const questions = await Promise.all(selected.map(async ({ question }) => {
    const key = canonicalJson([namespace, full.pin, sources, question.id]);
    const hash = await evidenceSha256(new TextEncoder().encode(key).buffer);
    return { ...question, id: hash.slice(0, 24) };
  }));
  const original = new Map(questions.map((q, i) => [q.id, selected[i].question.id]));
  if (original.size !== questions.length || input.questions.some(q => original.has(q.id))) throw new Error("REFUND_INPUT");
  const focus = await handout(questions);
  const taskText = canonicalJson({
    schema: "runproof-refund-pair-task/v1", focus: publicTask(questions), full: publicTask(input.questions),
  });
  const file = new Blob([taskText], { type: "application/json" });
  const task = { file, pin: await evidenceSha256(await file.arrayBuffer()) };
  return { full, focus, original, sources, review, task, scope };
}

export type Retest = Awaited<ReturnType<typeof prepareRetest>>;

function score(plan: Retest, choices: Record<string, Action>, pin: string) {
  const rows = plan.review.rows.filter(row => Object.hasOwn(choices, row.question.id));
  const ids = (test: (key: string, answer: Action) => boolean) =>
    rows.filter(r => test(r.question.id, r.supported)).map(r => r.question.id).sort();
  const errors = ids((key, expected) => choices[key] !== expected);
  const selected = new Set(plan.original.values());
  const by_source = plan.review.results.map(({ reply: { choices: old } }) => {
    const regressions = ids((k, expected) => old[k] === expected && choices[k] !== expected);
    return {
      corrections: ids((k, expected) => old[k] !== expected && choices[k] === expected),
      regressions, outside_regressions: regressions.filter(k => !selected.has(k)),
      new_retries: ids(k => choices[k] === "retry" && old[k] !== "retry"),
    };
  });
  return { reply_sha256: pin, requests: rows.length, matched: rows.length - errors.length, errors, by_source };
}

async function replyFor(scope: "focus" | "full", task: Retest["focus"], file: PinnedFile) {
  try {
    return (await readActionReplies(task, [file]))[0];
  } catch (error) {
    const code = error instanceof Error ? error.message.replace(/^1\//, "") : "";
    throw new Error(scope + "/" + code);
  }
}

export async function checkRetest(plan: Retest, focused: PinnedFile, complete?: PinnedFile) {
  const answer = await replyFor("focus", plan.focus, focused);
  const full = complete && await replyFor("full", plan.full, complete);
  return compare(plan, answer, full);
}

export async function checkPair(plan: Retest, file: PinnedFile) {
  const { focus, full, info } = await readPair(plan, file);
  return compare(plan, { pin: focus.reply_sha256, choices: focus.choices },
    full ? { pin: full.reply_sha256, choices: full.choices } : undefined, info);
}

type Answers = { pin: string; choices: Record<string, Action> };
async function compare(plan: Retest, answer: Answers, fullReply?: Answers, pair?: PairInfo) {
  const choices = Object.fromEntries([...plan.original].map(([alias, key]) => [key, answer.choices[alias]]));
  const selected = Object.keys(choices).sort();
  const focus = score(plan, choices, answer.pin);
  const fullScore = fullReply && score(plan, fullReply.choices, fullReply.pin);
  const full = fullScore && fullReply ? {
    ...fullScore,
    outside_errors: fullScore.errors.filter(k => !selected.includes(k)),
    changed_since_focus: selected.filter(k => choices[k] !== fullReply.choices[k]),
    duplicate_of: plan.sources.indexOf(fullReply.pin) + 1 || null,
    same_choices_as: plan.review.results.findIndex(({ reply }) =>
      plan.full.questions.every(q => reply.choices[q.id] === fullReply.choices[q.id])) + 1 || null,
  } : null;
  const report = {
    schema: "runproof-refund-retest/v1", status: full ? "FULL_CHECKED" : "FOCUS_ONLY",
    questions_sha256: plan.full.pin, source_replies: plan.sources, focus_sha256: plan.focus.pin,
    selected, requests: plan.full.questions.length, focus, full, issuer: "NOT_ESTABLISHED", writes_authorized: false,
    ...(plan.scope === "shared" && { shared_mistakes: sharedMistakes(plan.review) }),
    ...(pair && { pair }),
  };
  return { report, record: await recordFile(report), choices, fullChoices: fullReply?.choices };
}

export type RetestResult = Awaited<ReturnType<typeof checkRetest>>;

// Every row must match this task. A checkpoint and its completed run share one ID.
export async function comparePairs(plan: Retest, sources: readonly PinnedFile[]) {
  if (!sources.length || sources.length > 3) throw new Error("PAIR_COUNT");
  const seen = new Set<string>();
  const replies = new Map<string, number>();
  const unknown = plan.review.rows.filter(row => row.supported === "hold").map(row => row.question.id);
  const results = await Promise.all(sources.map(async (source, i) => {
    try {
      return await checkPair(plan, source);
    } catch (e) {
      throw new Error((i + 1) + "/" + (e instanceof Error ? e.message : "PAIR_INVALID"));
    }
  }));
  return results.map((result, i) => {
    const { pair, full } = result.report;
    if (!pair || seen.has(pair.run.pair_id)) throw new Error((i + 1) + "/PAIR_REPEATED");
    seen.add(pair.run.pair_id);
    const same = full && replies.get(full.reply_sha256);
    if (full && !same) replies.set(full.reply_sha256, i + 1);
    const retries = full && unknown.filter(id => result.fullChoices?.[id] === "retry").length;
    return { result, run: pair.run, same, retries, unknown: unknown.length };
  });
}
