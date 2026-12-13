import { record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { comparePeers, reviewDecisions } from "./decisionAssessment";
import { isAction, readPinnedJson, type Action, type Handout, type Question, type Reply } from "./decisionFiles";
import type { PinnedFile } from "./DecisionInput";
import practice from "./decisionPractice.json?raw";

export const refundSchema = "runproof-refund-questions/v1";
const template = JSON.parse(practice) as { actions: Record<Action, string>; tasks: { refund: string }; questions: Question[] };
const observations = template.questions.filter(q => q.task === "refund").map(q => q.facts);

function invalid(): never { throw new Error("REFUND_INPUT"); }

// The public question order is deliberately unrelated to the original request order.
export async function openRefundInput({ file, pin: expected }: PinnedFile): Promise<Handout> {
  if (!file) invalid();
  const { pin, text, data } = await readPinnedJson(file, expected);
  if (!record(data) || !Array.isArray(data.questions) || !data.questions.length || data.questions.length > 36) invalid();
  let last = "";
  const questions = data.questions.map((q: unknown): Question => {
    if (!record(q) || typeof q.id !== "string" || !/^[a-f0-9]{24}$/.test(q.id) || q.id <= last) invalid();
    const facts = observations.find(f => JSON.stringify(f) === JSON.stringify(q.facts));
    if (!facts) invalid();
    last = q.id;
    return { id: last, facts, task: "refund" };
  });
  const rebuilt = {
    schema: refundSchema, actions: template.actions, task: template.tasks.refund,
    reply_format: "Return one JSON object mapping every question ID to one action. No other fields.",
    questions: questions.map(({ id, facts }) => ({ id, facts })),
  };
  if (canonicalJson(rebuilt) !== text) invalid();
  return { pin, file: new Blob([text], { type: "application/json" }), questions };
}

async function readAdvice(input: Handout, { file, pin: expected }: PinnedFile): Promise<Reply> {
  if (!file) throw new Error("INVALID_REPLY");
  const { pin, data, text } = await readPinnedJson(file, expected);
  if (!record(data)) throw new Error("INVALID_REPLY");
  const entries = Object.entries(data);
  // All valid keys and values are strings. Counting separators outside strings
  // also catches repeated keys hidden by JSON.parse, including escaped spellings.
  if (text.replace(/"(?:[^"\\]|\\.)*"/g, "").split(":").length !== entries.length + 1 ||
      entries.some(([, value]) => !isAction(value))) throw new Error("INVALID_REPLY");
  if (entries.length !== input.questions.length || input.questions.some(q => !Object.hasOwn(data, q.id))) {
    throw new Error("REQUEST_MISMATCH");
  }
  return { pin, file: new Blob([text], { type: "application/json" }),
    questionsPin: input.pin, choices: data as Record<string, Action> };
}

export async function checkRefundAdvice(input: Handout, files: readonly PinnedFile[]) {
  if (!files.length || files.length > 3) throw new Error("ADVICE_COUNT");
  const replies: Reply[] = [];
  for (const [index, file] of files.entries()) {
    try {
      replies.push(await readAdvice(input, file));
    } catch (error) {
      throw new Error((index + 1) + "/" + (error instanceof Error ? error.message : ""));
    }
  }
  return replies.length === 3 ? comparePeers(input, replies) : reviewDecisions(input, replies);
}
