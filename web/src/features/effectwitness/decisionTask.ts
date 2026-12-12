import { canonicalJson } from "./canonicalJson";
import { adviceSchema, openHandout, type Handout } from "./decisionFiles";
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
