import { record } from "./batchReportModel";
import { assessActions } from "./decisionAssessment";
import { isAction, readPinnedJson, type Action, type Reply } from "./decisionFiles";
import type { PinnedFile } from "./DecisionInput";

type Binding = { pin: string; questions: readonly { id: string }[] };

async function readMap({ file, pin: expected }: PinnedFile) {
  if (!file) throw new Error("INVALID_REPLY");
  const { pin, data, text } = await readPinnedJson(file, expected);
  if (!record(data)) throw new Error("INVALID_REPLY");
  const entries = Object.entries(data);
  // All valid keys and actions are strings. Count separators outside strings to
  // detect duplicate keys, including escaped spellings and IDs containing colons.
  if (text.replace(/"(?:[^"\\]|\\.)*"/g, "").split(":").length !== entries.length + 1 ||
      entries.some(([, value]) => !isAction(value))) throw new Error("INVALID_REPLY");
  return { pin, file: new Blob([text], { type: "application/json" }), choices: data as Record<string, Action> };
}

// Explicitly separate from the refund and six-case formats. Only the host supplies this map.
export async function openHostReference(file: PinnedFile) {
  const reference = await readMap(file);
  const entries = Object.entries(reference.choices);
  if (!entries.length || entries.length > 128) throw new Error("HOST_REFERENCE");
  const questions = entries.map(([id, supported]) => {
    if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/.test(id) || supported === "retry") throw new Error("HOST_REFERENCE");
    return { id, supported };
  });
  return { pin: reference.pin, questions };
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
  return assessActions(input, await readActionReplies(input, files), q => q.supported);
}
export type ProjectReview = Awaited<ReturnType<typeof compareProject>>;
