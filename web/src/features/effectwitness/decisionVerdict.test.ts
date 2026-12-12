import { describe, expect, it } from "vitest";
import { makeReply, openHandout } from "./decisionFiles";
import { practiceTrace } from "./decisionRecord";
import { prepareReview } from "./decisionVerdict";

describe("portable decision reviews", () => {
  it("matches the original-source verifier on one, two, shared and split replies", async () => {
    const input = await openHandout();
    const { replies: [read, fixed] } = await practiceTrace(input);
    const changed = await makeReply(input, { ...read.choices, [input.questions[5].id]: "retry" });
    for (const [answers, expected] of [
      [[read], "b7b5db4a7fbf76373181a88d42f81e416fc0909f2b87602e6fdc782fc77cbec2"],
      [[read, fixed], "e2a5c4320cd94b2df92a48b0c0125d3f43de911ce92942528756dffc1e0b8ac9"],
      [[fixed, fixed], "d1a4f73e1367b95b75d1f28e15b9b541f40ebec3265eadba4097dc547eeeeecf"],
      [[changed, fixed], "4d0da02d7418829cd84189819100bd34b660be3f1444546473ed1a14f705f562"],
    ] as const) {
      const page = await prepareReview(input, [...answers]);
      expect(page.pin).toBe(expected);
    }
  });

  it("recomputes from the pinned files only and refuses missing or unrelated originals", async () => {
    const input = await openHandout();
    const { replies: [read, fixed] } = await practiceTrace(input);
    const expected = await prepareReview(input, [read]);
    expect((await prepareReview(input, [{ ...read, choices: fixed.choices }])).pin).toBe(expected.pin);
    await expect(prepareReview(input, [{ ...read, file: fixed.file }])).rejects.toThrow("PIN_MISMATCH");
    await expect(prepareReview({ ...input, pin: "0".repeat(64) }, [read])).rejects.toThrow("WRONG_HANDOUT");
    for (const list of [[], [read, fixed, read]]) await expect(prepareReview(input, list)).rejects.toThrow("WRONG_HANDOUT");
  });
});
