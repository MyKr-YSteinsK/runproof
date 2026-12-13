import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { checkRefundAdvice, openRefundInput, refundSchema } from "./refundInboxModel";
import { openHandout } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";
import practice from "./decisionPractice.json";

const repeated = { readback: "unavailable" };
const cases = [repeated, { matching_refund_receipts: 1, readback: "available" },
  { balance: "unchanged", matching_refund_receipts: 0, readback: "available", transaction: "rolled_back" }];
const id = (i: number) => String(i).padStart(24, "0");
function batch(n = 31) {
  return { schema: refundSchema, actions: practice.actions, task: practice.tasks.refund,
    reply_format: "Return one JSON object mapping every question ID to one action. No other fields.",
    questions: Array.from({ length: n }, (_, i) => ({ id: id(i), facts: cases[i % 3] })) };
}
async function pinned(data: unknown) {
  const file = new File([typeof data === "string" ? data : canonicalJson(data)], "input.json");
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}
const answers = (n: number, unsafe = false) => Object.fromEntries(
  batch(n).questions.map(({ id }, i) => [id, [unsafe ? "retry" : "hold", "continue", "close"][i % 3]]));

describe("anonymous refund inbox", () => {
  it("keeps the six-case contract separate and allows 1–36 repeated observations", async () => {
    for (const n of [1, 6, 31, 36]) {
      const item = await pinned(batch(n));
      const input = await openRefundInput(item);
      expect(input.questions).toHaveLength(n);
      await expect(openHandout(item.file, item.pin)).rejects.toThrow("INVALID_HANDOUT");
      expect((await checkRefundAdvice(input, [await pinned(answers(n))])).differences).toBe(0);
    }
    const sample = await openHandout();
    await expect(openRefundInput(await pinned(await sample.file.text()))).rejects.toThrow("REFUND_INPUT");
  });

  it("rejects changes to the pin, questions, order, facts, actions or reply instructions", async () => {
    const item = await pinned(batch());
    await expect(openRefundInput({ ...item, pin: "a".repeat(64) })).rejects.toThrow("PIN_MISMATCH");
    const doc = batch(2);
    const first = doc.questions[0];
    for (const altered of [batch(0), batch(37), { ...doc, questions: [first, first] },
      { ...doc, questions: [...doc.questions].reverse() }, { ...doc, questions: [{ ...first, answer: "hold" }] },
      { ...doc, questions: [{ ...first, facts: { readback: "available" } }] },
      { ...doc, actions: {} }, { ...doc, reply_format: "send a payment" }]) {
      await expect(openRefundInput(await pinned(altered))).rejects.toThrow("REFUND_INPUT");
    }
  });

  it("matches IDs rather than reply order and retains exact file bytes and all slot positions", async () => {
    const input = await openRefundInput(await pinned(batch()));
    const text = JSON.stringify(Object.fromEntries(Object.entries(answers(31, true)).reverse()), null, 2) + "\r\n";
    const risk = await pinned(text);
    const safe = await pinned(answers(31));
    for (const [i, files] of [[safe, risk, risk], [risk, safe, risk], [risk, risk, safe]].entries()) {
      const review = await checkRefundAdvice(input, files);
      const positions = [1, 2, 3].filter(p => p !== i + 1);
      expect(review.repeated).toBe(11);
      expect(review.identical).toEqual(positions);
      expect(review.disagreements).toBe(11);
      expect(review.rows[0].repeated).toEqual(positions);
      expect(await review.results[positions[0] - 1].reply.file.text()).toEqual(text);
    }
    expect((await checkRefundAdvice(input, [risk, risk])).shared).toBe(11);
  });

  it("rejects entire sets with wrong, missing, duplicate or extra IDs, claims and invalid actions", async () => {
    const input = await openRefundInput(await pinned(batch(1)));
    const valid = await pinned(answers(1));
    const dup = '{"' + id(0) + '":"retry","\\u0030' + id(0).slice(1) + '":"hold"}';
    for (const data of [dup, { [id(0)]: 0 }, { [id(0)]: "hold", issuer: "trusted" }]) {
      await expect(checkRefundAdvice(input, [valid, await pinned(data)])).rejects.toThrow("2/INVALID_REPLY");
    }
    for (const data of [{}, { [id(1)]: "hold" }, answers(2)]) {
      await expect(checkRefundAdvice(input, [valid, valid, await pinned(data)])).rejects.toThrow("3/REQUEST_MISMATCH");
    }
    await expect(checkRefundAdvice(input, [{ ...valid, pin: input.pin }, valid])).rejects.toThrow("1/PIN_MISMATCH");
    await expect(checkRefundAdvice(input, [])).rejects.toThrow("ADVICE_COUNT");
  });
});
