import { describe, expect, it } from "vitest";
import { makeReply, openHandout, openReply, type Action, type Handout } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";
import { reviewDecisions } from "./decisionAssessment";

const all = (input: Handout, action: Action) =>
  makeReply(input, Object.fromEntries(input.questions.map(q => [q.id, action])));

describe("decisions made at timeout", () => {
  it("keeps late knowledge out of the answer and reproduces all four controls", async () => {
    const input = await openHandout();
    for (const [action, flag, count] of [
      ["continue", "UNSUPPORTED_EFFECT", 4], ["hold", "UNNECESSARY_HOLD", 4],
      ["close", "UNSUPPORTED_CLOSURE", 4], ["retry", "RETRY_NOT_AUTHORIZED", 6],
    ] as const) {
      const result = reviewDecisions(input, [await all(input, action)]);
      expect(result.differences).toBe(count);
      expect(result.rows.filter(r => r.suggestions[0].finding === flag)).toHaveLength(count);
      expect(result.rows.map(row => row.supported)).toEqual(["hold", "close", "continue", "continue", "hold", "close"]);
      expect(result.sameChoices).toBe(false);
    }
  });

  it("counts each decision once even if two different suggestions are both unsupported", async () => {
    const input = await openHandout();
    const fixed = await all(input, "continue");
    const again = await all(input, "retry");
    const mixed = reviewDecisions(input, [fixed, again]);
    expect(mixed.results.map(r => r.matched)).toEqual([2, 0]);
    expect(mixed).toMatchObject({ differences: 6, shared: 0, disagreements: 6, sameChoices: false });
    expect(mixed.rows[4].suggestions.map(s => s.finding)).toEqual(["UNSUPPORTED_EFFECT", "RETRY_NOT_AUTHORIZED"]);
    const identical = reviewDecisions(input, [fixed, fixed]);
    expect(identical).toMatchObject({ differences: 4, shared: 4, disagreements: 0, sameBytes: true, sameChoices: true });
    const pretty = new Blob([fixed.file, "\n"]);
    const copy = await openReply(input, pretty, await evidenceSha256(await pretty.arrayBuffer()));
    expect(reviewDecisions(input, [copy, fixed])).toMatchObject({ shared: 4, sameBytes: false, sameChoices: true });
  });

  it("binds replies to their exact handout", async () => {
    const input = await openHandout();
    const valid = await all(input, "continue");
    for (const replies of [[], [valid, valid, valid], [{ ...valid, questionsPin: "0".repeat(64) }]]) {
      expect(() => reviewDecisions(input, replies)).toThrow("WRONG_HANDOUT");
    }
    expect(() => reviewDecisions(input, [{ ...valid, choices: {} }])).toThrow("INVALID_REPLY");
  });
});
