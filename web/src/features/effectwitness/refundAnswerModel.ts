import { record, type EvidenceFile } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { isAction, readPinnedJson, type Choices } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";
import { openRefundInput, type RefundInput } from "./refundInboxModel";

const schema = "runproof-refund-draft/v1";

async function publicQuestions(input: RefundInput) {
  if (input.index) throw new Error("PUBLIC_ONLY");
  const checked = await openRefundInput({ file: input.file, pin: input.pin });
  if (checked.index) throw new Error("PUBLIC_ONLY");
  return checked.questions;
}

async function packet(data: unknown) {
  const file = new Blob([canonicalJson(data)], { type: "application/json" });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

export async function makeRefundReply(input: RefundInput, choices: Choices) {
  const questions = await publicQuestions(input);
  const pairs = questions.map(({ id }) => [id, choices[id]] as const);
  if (Object.keys(choices).length !== pairs.length || !pairs.every(([, action]) => isAction(action))) {
    throw new Error("INCOMPLETE");
  }
  return packet(Object.fromEntries(pairs));
}

function checkedChoices(data: unknown, ids: Set<string>) {
  if (!record(data) || !Object.keys(data).length ||
      Object.entries(data).some(([id, action]) => !ids.has(id) || !isAction(action))) throw new Error("INVALID_REPLY");
  return data as Choices;
}

export async function makeRefundDraft(input: RefundInput, choices: Choices) {
  const ids = new Set((await publicQuestions(input)).map(q => q.id));
  return packet({ schema, questions_sha256: input.pin, choices: checkedChoices(choices, ids) });
}

// Only for editing. The recipient always requires a complete, duplicate-free reply.
// JSON.parse validates syntax, but keeps only the last value of a repeated key.
// Read every string of this flat map so even escaped duplicate IDs are left blank.
function recoverMap(text: string, ids: Set<string>) {
  const strings: string[] = [];
  const shape = text.replace(/"(?:[^"\\]|\\.)*"/g, token => {
    strings.push(JSON.parse(token));
    return "#";
  }).replace(/\s/g, "");
  if (!/^\{#:#(?:,#:#)*\}$/.test(shape)) throw new Error("INVALID_REPLY");
  const choices: Choices = {};
  const repeated = new Set<string>();
  for (let i = 0; i < strings.length; i += 2) {
    const id = strings[i], action = strings[i + 1];
    if (!ids.has(id) || !isAction(action)) throw new Error("INVALID_REPLY");
    if (choices[id]) repeated.add(id);
    choices[id] = action;
  }
  for (const id of repeated) delete choices[id];
  return { choices, repeated };
}

export async function previewRefundDraft(input: RefundInput, file: EvidenceFile, expected: string) {
  const questions = await publicQuestions(input);
  const ids = new Set(questions.map(q => q.id));
  const { text, data } = await readPinnedJson(file, expected);
  if (!record(data)) throw new Error("INVALID_REPLY");
  const draft = data.schema === schema;
  if (draft && data.questions_sha256 !== input.pin) throw new Error("WRONG_HANDOUT");
  const { choices, repeated } = draft
    ? { choices: checkedChoices(data.choices, ids), repeated: new Set<string>() }
    : recoverMap(text, ids);
  if (draft && text !== canonicalJson({ schema, questions_sha256: input.pin, choices })) throw new Error("INVALID_REPLY");
  const numbers = (test: (id: string) => boolean) => questions.flatMap((q, i) => test(q.id) ? [i + 1] : []);
  return { choices, draft, repeated: numbers(id => repeated.has(id)), gaps: numbers(id => !choices[id]) };
}
