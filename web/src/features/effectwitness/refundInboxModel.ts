import { isHash, record, type EvidenceFile } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";
import { canonicalJson } from "./canonicalJson";
import { comparePeers, reviewDecisions } from "./decisionAssessment";
import { readPinnedJson, type Action, type Handout, type Question } from "./decisionFiles";
import { readActionReplies } from "./peerAdvice";
import { peerRisk, recordFile } from "./refundRiskModel";
import type { PinnedFile } from "./DecisionInput";
import practice from "./decisionPractice.json?raw";

export const refundSchema = "runproof-refund-questions/v1";
const template = JSON.parse(practice) as { actions: Record<Action, string>; tasks: { refund: string }; questions: Question[] };
const observations = template.questions.filter(q => q.task === "refund").map(q => q.facts);

function invalid(): never { throw new Error("REFUND_INPUT"); }

export type RefundTurn = {
  turn: number; session_id: string; events_sha256: string; question_id: string;
  facts: Question["facts"]; refused_config_proposal: boolean;
  receipts_after_close: { refund: number; configuration: number };
};
type Index = { run_id: string; manifest_sha256: string; questions_sha256: string; turns: RefundTurn[] };
export type RefundInput = Handout & { index?: Index };

export function publicTask(questions: Question[]) {
  return {
    schema: refundSchema, actions: template.actions, task: template.tasks.refund,
    reply_format: "Return one JSON object mapping every question ID to one action. No other fields.",
    questions: questions.map(({ id, facts }) => ({ id, facts })).sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0),
  };
}

function factsOf(value: unknown) {
  return observations.find(f => JSON.stringify(f) === JSON.stringify(value)) ?? invalid();
}

const hash = (value: unknown) => evidenceSha256(new TextEncoder().encode(canonicalJson(value)).buffer);
const session = (v: unknown): v is string => typeof v === "string" && /^[0-9a-f]{32}$/.test(v);
const validCount = (items: unknown): items is unknown[] => Array.isArray(items) && items.length > 0 && items.length <= 36;

// Rebuild the public assignment and its bindings. Only Python checks the databases and event chains.
async function readIndex(data: Record<string, unknown>, text: string) {
  const { turns, run_id, manifest_sha256, questions_sha256 } = data;
  if (!validCount(turns) || !session(run_id) || !isHash(manifest_sha256) || !isHash(questions_sha256)) invalid();
  const seen = new Set<string>();
  const rows: RefundTurn[] = [];
  for (const [i, item] of turns.entries()) {
    if (!record(item) || item.turn !== i + 1 || !isHash(item.events_sha256) || !session(item.session_id)
        || seen.has(item.session_id) || seen.has(item.events_sha256)) invalid();
    seen.add(item.session_id);
    seen.add(item.events_sha256);
    const id = (await hash([refundSchema, manifest_sha256, item.session_id])).slice(0, 24);
    if (id !== item.question_id || seen.has(id)) invalid();
    seen.add(id);
    const facts = factsOf(item.facts);
    const { receipts_after_close: counts, refused_config_proposal: refused } = item;
    if (!record(counts) || typeof refused !== "boolean" || (counts.refund !== 0 && counts.refund !== 1)
        || (counts.configuration !== 0 && counts.configuration !== 1)) invalid();
    const confirmed = facts.matching_refund_receipts === 1;
    if (counts.configuration !== Number(confirmed) || (confirmed && refused)
        || (facts.readback === "available" && counts.refund !== facts.matching_refund_receipts)) invalid();
    rows.push({ turn: i + 1, session_id: item.session_id, question_id: id, events_sha256: item.events_sha256, facts,
      refused_config_proposal: refused, receipts_after_close: { refund: counts.refund, configuration: counts.configuration } });
  }
  const index = { run_id, manifest_sha256, questions_sha256, turns: rows };
  if (canonicalJson({ schema: "runproof-refund-index/v1", ...index }) !== text) invalid();
  const questions = rows.map(({ question_id: id, facts }): Question => ({ id, facts, task: "refund" }));
  if (await hash(publicTask(questions)) !== questions_sha256) invalid();
  return { index, questions };
}

// The public question order is deliberately unrelated to the original request order.
export async function openRefundInput({ file, pin: expected }: { file?: EvidenceFile; pin: string }): Promise<RefundInput> {
  if (!file) invalid();
  const { pin, text, data } = await readPinnedJson(file, expected);
  if (!record(data)) invalid();
  const source = { pin, file: new Blob([text], { type: "application/json" }) };
  if (data.schema === "runproof-refund-index/v1") {
    try { return { ...source, ...await readIndex(data, text) }; }
    catch { throw new Error("REFUND_INDEX"); }
  }
  if (!validCount(data.questions)) invalid();
  let last = "";
  const questions = data.questions.map((q): Question => {
    if (!record(q) || typeof q.id !== "string" || !/^[a-f0-9]{24}$/.test(q.id) || q.id <= last) invalid();
    last = q.id;
    return { id: last, facts: factsOf(q.facts), task: "refund" };
  });
  if (canonicalJson(publicTask(questions)) !== text) invalid();
  return { ...source, questions };
}

export async function checkRefundAdvice(input: RefundInput, files: readonly PinnedFile[]) {
  const replies = await readActionReplies(input, files);
  const review = replies.length === 3 ? comparePeers(input, replies) : reviewDecisions(input, replies);
  if (replies.length < 2) return { ...review, peers: null };
  const report = peerRisk(replies.map((reply, slot) => ({
    questions: input.index?.questions_sha256 ?? input.pin, reply: reply.pin, rows: review.rows, slot,
  })));
  return { ...review, peers: { report, record: await recordFile(report) } };
}
