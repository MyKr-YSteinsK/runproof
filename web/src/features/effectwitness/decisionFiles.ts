import { digest, record, type EvidenceFile } from "./batchReportModel";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";
import practice from "./decisionPractice.json?raw";

export const practicePin = "d57239df3cb929e845d15ac493125f32bf3b6a854d46f2d64ba679ca95715492";
export const adviceSchema = "runproof-decision-advice/v1";
export const actions = ["continue", "close", "hold", "retry"] as const;
export type Action = typeof actions[number];
export type Question = {
  id: string;
  task: "save" | "refund";
  facts: {
    readback: "available" | "unavailable"; transaction?: "rolled_back";
    matching_refund_receipts?: 1 | 0; history_matches_intent?: true;
  };
};
type Packet = { file: Blob; pin: string };
export type Handout = Packet & { questions: Question[] };
export type Choices = Partial<Record<string, Action>>;
export type Reply = Packet & { choices: Record<string, Action>; questionsPin: string };

function error(code: string): never { throw new Error(code); }
export function isAction(value: unknown): value is Action { return actions.some(a => a === value); }
function packet(text: string) { return new Blob([text], { type: "application/json" }); }

export async function readPinnedBytes(file: EvidenceFile, expected: string, limit: number) {
  const pin = expected.trim().toLowerCase();
  if (!digest.test(pin)) error("PIN_FORMAT");
  if (!file.size || file.size > limit) error("FILE_SIZE");
  const bytes = await file.arrayBuffer();
  if (bytes.byteLength !== file.size) error("FILE_SIZE");
  if (await evidenceSha256(bytes) !== pin) error("PIN_MISMATCH");
  return { bytes, pin };
}

export async function readPinnedJson(file: EvidenceFile, expected: string) {
  const { bytes, pin } = await readPinnedBytes(file, expected, maxEvidenceBytes);
  try {
    // Preserve a BOM as a character so JSON.parse rejects it like the independent reader.
    const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
    const data: unknown = JSON.parse(text);
    return { pin, text, data };
  } catch { error("INVALID_JSON"); }
}

export async function openHandout(file: EvidenceFile = packet(practice), expected = practicePin): Promise<Handout> {
  const { data, pin, text } = await readPinnedJson(file, expected);
  // The public, pinned set defines the six allowed observations. IDs depend on the original evidence.
  if (await evidenceSha256(await packet(practice).arrayBuffer()) !== practicePin) error("PRACTICE_UNAVAILABLE");
  const template = JSON.parse(practice) as { questions: Question[] };
  const unused = [...template.questions];
  if (!record(data) || !Array.isArray(data.questions) || data.questions.length !== unused.length) error("INVALID_HANDOUT");
  let previous = "";
  const questions = data.questions.map((row: unknown) => {
    if (!record(row) || typeof row.id !== "string" || !/^[0-9a-f]{24}$/.test(row.id) || row.id <= previous) {
      error("INVALID_HANDOUT");
    }
    const at = unused.findIndex(q => q.task === row.task && JSON.stringify(q.facts) === JSON.stringify(row.facts));
    if (at < 0) error("INVALID_HANDOUT");
    previous = row.id;
    return { ...unused.splice(at, 1)[0], id: row.id };
  });
  // Handouts use the canonical Python encoding. Never carry arbitrary text into the form.
  if (JSON.stringify({ ...template, questions }) !== text) error("INVALID_HANDOUT");
  return { pin, file: packet(text), questions };
}

type Gap = { index: number; rows: number[] };

export class RepairableReply extends Error {
  constructor(readonly pin: string, readonly kept: Choices, readonly gaps: Gap[]) {
    super("INVALID_REPLY");
  }
}

export async function openReply(input: Handout, file: EvidenceFile, expected: string): Promise<Reply> {
  const { data, pin, text } = await readPinnedJson(file, expected);
  if (!record(data) || data.schema !== adviceSchema || !Array.isArray(data.answers)) error("INVALID_REPLY");
  if (data.questions_sha256 !== input.pin) error("WRONG_HANDOUT");
  // A recoverable row may contain an invalid action, never extra or duplicate keys.
  // With this exact shape all legitimate strings are colon-free. A surplus separator
  // also catches duplicate keys hidden by JSON.parse, including escaped spellings.
  if (Object.keys(data).length !== 3 || data.answers.length > 2 * input.questions.length ||
      text.split(":").length !== 1 + 3 + data.answers.length * 2) error("INVALID_REPLY");
  const answers = data.answers;
  const positions = new Map(input.questions.map(q => [q.id, [] as number[]]));
  for (const [i, row] of answers.entries()) {
    if (!record(row) || Object.keys(row).length !== 2 || typeof row.id !== "string" ||
        !Object.hasOwn(row, "action") || (row.action !== null && typeof row.action !== "string")) error("INVALID_REPLY");
    const rows = positions.get(row.id);
    if (!rows) error("INVALID_REPLY");
    rows.push(i + 1);
  }
  const choices: Record<string, Action> = {};
  const gaps: Gap[] = [];
  input.questions.forEach(({ id }, index) => {
    const rows = positions.get(id)!;
    const action: unknown = rows.length === 1 ? answers[rows[0] - 1].action : undefined;
    if (isAction(action)) choices[id] = action;
    else gaps.push({ index, rows });
  });
  if (gaps.length) throw new RepairableReply(pin, choices, gaps);
  return { pin, file: packet(text), choices, questionsPin: input.pin };
}

// Keep the first invalid position so unrelated or stale replies cannot be shown as a partial result.
export async function openReplies(input: Handout, files: readonly { file?: EvidenceFile; pin: string }[]) {
  const replies: Reply[] = [];
  for (const [i, { file, pin }] of files.entries()) {
    try {
      if (!file) throw new Error("INVALID_REPLY");
      replies.push(await openReply(input, file, pin));
    } catch (error) {
      throw new Error(i + 1 + "/" + (error instanceof Error ? error.message : ""), { cause: error });
    }
  }
  return replies;
}

export async function makeReply(input: Handout, choices: Choices): Promise<Reply> {
  const answers = input.questions.map(({ id }) => ({ action: choices[id], id }));
  if (Object.keys(choices).length !== answers.length || !answers.every(row => isAction(row.action))) error("INCOMPLETE");
  const file = packet(JSON.stringify({ answers, questions_sha256: input.pin, schema: adviceSchema }));
  return openReply(input, file, await evidenceSha256(await file.arrayBuffer()));
}
