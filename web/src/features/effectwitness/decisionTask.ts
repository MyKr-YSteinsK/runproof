import { canonicalJson } from "./canonicalJson";
import { adviceSchema, readPinnedJson, openHandout, type Handout } from "./decisionFiles";
import { record, type EvidenceFile } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";
import instructions from "../../../../integrations/openjiuwen/decision_instructions.txt?raw";

export async function prepareTask(input: Handout) {
  const checked = await openHandout(input.file, input.pin);
  const task = {
    schema: "runproof-decision-task/v1",
    instructions: instructions.replace(/\r\n?/g, "\n").trim(),
    handout: JSON.parse(await checked.file.text()),
    reply_template: {
      schema: adviceSchema, questions_sha256: checked.pin,
      answers: checked.questions.map(({ id }) => ({ id, action: null })),
    },
  };
  const file = new Blob([canonicalJson(task)], { type: "application/json" });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

export async function openAssignment(file: EvidenceFile, expected: string): Promise<Handout> {
  const { data, pin, text } = await readPinnedJson(file, expected);
  if (!record(data) || data.schema !== "runproof-decision-task/v1") {
    return openHandout(new Blob([text]), pin);
  }
  if (!record(data.handout)) throw new Error("INVALID_HANDOUT");
  // Derive only the handout, then re-create all other fields from trusted local code.
  const raw = new Blob([JSON.stringify(data.handout)]);
  const input = await openHandout(raw, await evidenceSha256(await raw.arrayBuffer()));
  const rebuilt = await prepareTask(input);
  if (await rebuilt.file.text() !== text) throw new Error("INVALID_HANDOUT");
  return input;
}
