import { describe, expect, it } from "vitest";
import { actions, makeReply, openHandout, openReply, type Action } from "./decisionFiles";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareVersions, versionSample, type VersionComparison } from "./decisionVersions";
import { reviewDecisions } from "./decisionAssessment";

function projection({ results, rows, steps, differences }: VersionComparison) {
  return { steps, differences, replies: results.map(({ role, reply, matched, differences }) =>
    ({ role, advice_sha256: reply.pin, matched, differences })),
    rows: rows.map(row => [row.question.id, row.supported, row.suggestions]) };
}

const digest = (data: unknown) => evidenceSha256(new TextEncoder().encode(canonicalJson(data)).buffer);

describe("ordered suggestions", () => {
  it("matches an independently checked openJiuwen run and shows the new refund risk despite a higher score", async () => {
    const input = await openHandout();
    const replies = await versionSample(input);
    const result = compareVersions(input, replies);
    expect(await digest(projection(result))).toBe("cfb481928d799d215f14a74b6ee6e9d5c3f80b4fff976bf232779f63c4d2cb2d");
    expect(result.results.map(r => r.matched)).toEqual([4, 5, 6]);
    expect(result.differences).toBe(3);
    const risk = ["aa113e044ffbcb44ef8ecae3"];
    expect(result.steps[0]).toMatchObject({ matched_change: 1, new_retries: risk, regressions: risk });
    expect(result.steps[1]).toMatchObject({ corrections: risk, withdrawn_retries: risk });
    const reverse = compareVersions(input, [replies[1], replies[0]]);
    expect(reverse.steps[0]).toMatchObject({ matched_change: -1, corrections: risk, withdrawn_retries: risk });
    const relapse = compareVersions(input, [replies[1], replies[2], replies[1]]);
    expect(relapse.steps[1].recurrences).toEqual(risk);
  });

  it("reproduces the separate verifier across 64 action triples for every case and both transitions", async () => {
    const input = await openHandout();
    const all = (a: Action) => makeReply(input, Object.fromEntries(input.questions.map(q => [q.id, a])));
    const choices = await Promise.all(actions.map(all));
    const controls = [];
    for (const a of choices) for (const b of choices) for (const c of choices) {
      controls.push(projection(compareVersions(input, [a, b, c])));
    }
    expect(await digest(controls)).toBe("647e92585aa3ba1befb9e4ab070bbcc135a912d76cc6963f3370df401f580154");
  });

  it("distinguishes a changed mistake from agreement and identical choices from identical inputs", async () => {
    const input = await openHandout();
    const [, risk] = await versionSample(input);
    const key = input.questions[4].id;
    const other = await makeReply(input, { ...risk.choices, [key]: "continue" });
    const copy = new Blob([risk.file, " "]);
    const spaced = await openReply(input, copy, await evidenceSha256(await copy.arrayBuffer()));
    const [a, b] = compareVersions(input, [other, risk, spaced]).steps;
    expect(a).toMatchObject({ matched_change: 0, regressions: [], new_retries: [key], changed_errors: [key] });
    expect(b).toMatchObject({ repeated_errors: [key], same_choices: true, same_bytes: false, new_retries: [] });
    expect(compareVersions(input, [risk, risk]).steps[0].same_bytes).toBe(true);
  });

  it("tracks the first different action per case even when the error moves at the same score", async () => {
    const input = await openHandout();
    const [, risk, correct] = await versionSample(input);
    const refund = input.questions[4].id;
    const save = input.questions[1].id;
    const shifted = await makeReply(input, { ...correct.choices, [save]: "hold" });
    const result = compareVersions(input, [risk, shifted, risk]);
    expect(result.results.map(r => r.matched)).toEqual([5, 5, 5]);
    expect(result.steps[0]).toMatchObject({ corrections: [refund], regressions: [save], matched_change: 0 });
    expect(result.rows.map(r => r.firstChange)).toEqual([undefined, "candidate", undefined, undefined, "candidate", undefined]);
    expect(result.steps[1].recurrences).toEqual([refund]);
    const late = compareVersions(input, [correct, correct, risk]);
    expect(late.rows[4].firstChange).toBe("retest");
    expect(compareVersions(input, [correct, correct]).rows.every(r => !r.firstChange)).toBe(true);
  });

  it("refuses missing or unrelated replies, without widening ordinary review", async () => {
    const input = await openHandout();
    const replies = await versionSample(input);
    const [a, b, c] = replies;
    for (const bad of [[], [a], [...replies, b]]) expect(() => compareVersions(input, bad)).toThrow("VERSION_COUNT");
    expect(() => compareVersions(input, [a, b, { ...c, choices: {} }])).toThrow("INVALID_REPLY");
    expect(() => compareVersions(input, [a, b, { ...c, questionsPin: "" }])).toThrow("WRONG_HANDOUT");
    expect(() => reviewDecisions(input, replies)).toThrow("WRONG_HANDOUT");
    await expect(versionSample({ ...input, pin: "" })).rejects.toThrow("WRONG_HANDOUT");
    await expect(versionSample({ ...input, questions: [...input.questions].reverse() })).rejects.toThrow("SAMPLE_MISMATCH");
  });
});
