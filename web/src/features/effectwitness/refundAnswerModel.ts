import { canonicalJson } from "./canonicalJson";
import { isAction, type Choices } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";
import { openRefundInput, type RefundInput } from "./refundInboxModel";

export async function makeRefundReply(input: RefundInput, choices: Choices) {
  if (input.index) throw new Error("PUBLIC_ONLY");
  const checked = await openRefundInput({ file: input.file, pin: input.pin });
  if (checked.index) throw new Error("PUBLIC_ONLY");
  const pairs = checked.questions.map(({ id }) => [id, choices[id]] as const);
  if (Object.keys(choices).length !== pairs.length || !pairs.every(([, action]) => isAction(action))) {
    throw new Error("INCOMPLETE");
  }
  const file = new Blob([canonicalJson(Object.fromEntries(pairs))], { type: "application/json" });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}
