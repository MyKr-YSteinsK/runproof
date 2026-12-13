import { describe, expect, it } from "vitest";
import { makeReply, openHandout, openReply, type Action, type Handout } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";
import { comparePeers, reviewDecisions } from "./decisionAssessment";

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

  it("detects repeated unsupported advice at any two positions without voting", async () => {
    const input = await openHandout();
    const fixed = await all(input, "hold");
    const risk = await makeReply(input, { ...fixed.choices, [input.questions[4].id]: "retry" });
    for (const i of [0, 1, 2]) {
      const group = [risk, risk, risk];
      group[i] = fixed;
      const result = comparePeers(input, group);
      const slots = [1, 2, 3].filter(n => n !== i + 1);
      expect(result).toMatchObject({ disagreements: 1, shared: 4, identical: slots, repeated: 5 });
      expect(result.rows[4]).toMatchObject({ supported: "hold", repeated: slots, comparison: "DISAGREEMENT" });
      expect(result.results.map(r => r.matched)).toEqual(group.map(g => g === fixed ? 2 : 1));
      expect(result.rows[0].repeated).toEqual([]);
    }
  });

  it("separates unanimous mistakes from identical bytes and three different actions", async () => {
    const input = await openHandout();
    const retry = await all(input, "retry");
    const raw = new Blob([retry.file, "\n"]);
    const copy = await openReply(input, raw, await evidenceSha256(await raw.arrayBuffer()));
    const unanimous = comparePeers(input, [retry, copy, retry]);
    expect(unanimous).toMatchObject({ shared: 6, repeated: 6, disagreements: 0, identical: [1, 3],
      sameChoices: true, sameBytes: false });
    expect(unanimous.rows[4].repeated).toEqual([1, 2, 3]);
    expect(comparePeers(input, [retry, retry, retry])).toMatchObject({ identical: [1, 2, 3], sameBytes: true });
    const split = comparePeers(input, [retry, await all(input, "close"), await all(input, "continue")]);
    expect(split).toMatchObject({ disagreements: 6, repeated: 0, shared: 0, identical: [] });
    expect(split.rows[4].suggestions.every(s => s.finding !== "MATCH")).toBe(true);
  });

  it("requires exactly three valid replies for a peer comparison", async () => {
    const input = await openHandout();
    const valid = await all(input, "continue");
    for (const group of [[valid, valid], [valid, valid, valid, valid], [valid, valid, { ...valid, questionsPin: "" }]]) {
      expect(() => comparePeers(input, group)).toThrow("WRONG_HANDOUT");
    }
    expect(() => comparePeers(input, [valid, valid, { ...valid, choices: {} }])).toThrow("INVALID_REPLY");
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
