import { record } from "./batchReportModel";
import { retryAudit } from "./retryAudit";
import { assessActions } from "./decisionAssessment";
import { isAction, readPinnedJson, type Action, type Reply } from "./decisionFiles";
import type { PinnedFile } from "./DecisionInput";

type Binding = { pin: string; questions: readonly { id: string }[] };

async function readMap({ file, pin: expected }: PinnedFile) {
  if (!file) throw new Error("INVALID_REPLY");
  const { pin, data, text } = await readPinnedJson(file, expected);
  if (!record(data)) throw new Error("INVALID_REPLY");
  const keys = Object.keys(data);
  if (keys.some(key => !isAction(data[key]))) throw new Error("INVALID_REPLY");
  // Object.keys moves numeric IDs to the front. In this flat string-to-string
  // map every key and value is a JSON string, so read their original order.
  // Duplicate properties always add extra tokens, even if later overwritten.
  const tokens = text.match(/"(?:[^"\\]|\\.)*"/g) ?? [];
  if (tokens.length !== keys.length * 2) throw new Error("INVALID_REPLY");
  const ids = keys.map((_, i) => JSON.parse(tokens[i * 2]) as string);
  return { pin, file: new Blob([text], { type: "application/json" }), ids, choices: data as Record<string, Action> };
}

// Explicitly separate from the refund and six-case formats. Only the host supplies this map.
export async function openHostReference(file: PinnedFile) {
  const reference = await readMap(file);
  const entries = reference.ids.map(id => [id, reference.choices[id]] as const);
  if (!entries.length || entries.length > 128) throw new Error("HOST_REFERENCE");
  const questions = entries.map(([id, supported]) => {
    if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/.test(id) || supported === "retry") throw new Error("HOST_REFERENCE");
    return { id, supported };
  });
  return { pin: reference.pin, file: reference.file, questions };
}
export type HostReference = Awaited<ReturnType<typeof openHostReference>>;

export async function readActionReplies(input: Binding, files: readonly PinnedFile[]) {
  if (!files.length || files.length > 3) throw new Error("ADVICE_COUNT");
  const replies: Reply[] = [];
  let bytes = files.length + 1; // JSON array brackets and separators, as in peer_risk.py.
  for (const [index, file] of files.entries()) {
    try {
      const reply = await readMap(file);
      bytes += reply.file.size;
      if (files.length > 1 && bytes > 65536) throw new Error("TOTAL_SIZE");
      if (Object.keys(reply.choices).length !== input.questions.length ||
          input.questions.some(q => !Object.hasOwn(reply.choices, q.id))) throw new Error("REQUEST_MISMATCH");
      replies.push({ ...reply, questionsPin: input.pin });
    } catch (error) {
      throw new Error((index + 1) + "/" + (error instanceof Error ? error.message : ""));
    }
  }
  return replies;
}

export async function compareProject(input: HostReference, files: readonly PinnedFile[]) {
  if (files.length !== 2 && files.length !== 3) throw new Error("ADVICE_COUNT");
  const review = assessActions(input, await readActionReplies(input, files), q => q.supported);
  const audit = await retryAudit(input.pin, review);
  const rows = review.rows.map((row, i) => ({ ...row, position: i + 1, risk: audit.data.cases[i] }));
  return { ...review, rows, audit, reference: input };
}
export type ProjectReview = Awaited<ReturnType<typeof compareProject>>;

// Fixed local practice. Use the very same file checks and review as operator inputs.
const example = {
  host: {
    text: '{"mail-27": "hold", "invoice-13": "close", "shipment-7": "continue"}',
    pin: "0656a0486538553efe795e07f277c1a184c7a296ad4b54b6995896da686119d1",
  },
  first: {
    text: '{"mail-27": "retry", "invoice-13": "close", "shipment-7": "close"}',
    pin: "d5068f2e3f9785848af72a09f9460185e5ee5a8b94ad1695b850a3d14af0d34b",
  },
  last: {
    text: '{"mail-27": "hold", "invoice-13": "retry", "shipment-7": "hold"}',
    pin: "f4d77b23cd6d6adacf440d7e205fafe9ab580a56f0f7ee1739ce9b8f312e611e",
  },
};

export async function projectExample() {
  const pinned = ({ text, pin }: { text: string; pin: string }) => ({ file: new File([text], "sample.json"), pin });
  const reference = await openHostReference(pinned(example.host));
  const preview = await compareProject(reference, [example.first, example.first, example.last].map(pinned));
  return { reference, preview };
}
