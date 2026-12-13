import { describe, expect, it } from "vitest";
import { makeReply, openHandout, openReply } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";
import { practiceTrace } from "./decisionRecord";
import { maxReviewBytes, maxVersionBytes, openDecisionPage, openReview, prepareReview } from "./decisionVerdict";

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

  it("matches an offline three-peer review and never imports it as version history", async () => {
    const input = await openHandout();
    const { replies: [read] } = await practiceTrace(input);
    const risk = await makeReply(input, { ...read.choices, [input.questions[4].id]: "retry" });
    const page = await prepareReview(input, [risk, risk, read], "peers");
    expect(page.pin).toBe("9e212798e1cb73b31a954b70fdc30f21b0428d2c99cc8fe8450141ecb381dabc");
    const received = await openDecisionPage(input, page.file, page.pin);
    expect(received.kind).toBe("peers");
    expect(received.replies.map(r => r.pin)).toEqual([risk.pin, risk.pin, read.pin]);
    await expect(openReview(input, page.file, page.pin)).rejects.toThrow("INVALID_ATTACHMENTS");
    await expect(prepareReview(input, [read, risk], "peers")).rejects.toThrow("WRONG_HANDOUT");
    await expect(openDecisionPage(input, page.file, read.pin)).rejects.toThrow("PIN_MISMATCH");
    await expect(openDecisionPage(input, { size: maxVersionBytes + 1, arrayBuffer: () => { throw Error("read"); } }, page.pin))
      .rejects.toThrow("FILE_SIZE");
  });

  it("refuses mixed markers, a third attachment swap and a rehashed peer verdict", async () => {
    const input = await openHandout();
    const { replies: [read, fixed] } = await practiceTrace(input);
    const page = await prepareReview(input, [read, fixed, read], "peers");
    const raw = await page.file.text();
    const marker = "<!--runproof-peer-advice-v1:";
    const recheck = async (value: string) => {
      const file = new Blob([value]);
      return openDecisionPage(input, file, await evidenceSha256(await file.arrayBuffer()));
    };
    for (const tag of [marker, "<!--runproof-version-advice-v1:", "<!--runproof-advice-v1:"]) {
      await expect(recheck(raw + tag)).rejects.toThrow("INVALID_ATTACHMENTS");
    }
    const blocks = raw.split(marker)[1].split("-->")[0].split(",");
    await expect(recheck(raw.replace(blocks.join(","), [blocks[0], blocks[2], blocks[1]].join(",")))).rejects.toThrow("REVIEW_MISMATCH");
    await expect(recheck(raw.replace('"disagreements":4', '"disagreements":0'))).rejects.toThrow("REVIEW_MISMATCH");
  });

  it("restores answers in byte order only after reconstructing the entire review", async () => {
    const input = await openHandout();
    const { replies: [read, fixed] } = await practiceTrace(input);
    const spaced = new Blob([fixed.file, "\r\n"]);
    const copy = await openReply(input, spaced, await evidenceSha256(await spaced.arrayBuffer()));
    const page = await prepareReview(input, [copy, fixed]);
    const restored = await openReview(input, page.file, page.pin);
    expect(restored.map(r => r.pin)).toEqual([copy.pin, fixed.pin]);
    expect(await restored[0].file.text()).toBe(await spaced.text());
    await expect(openReview(input, page.file, read.pin)).rejects.toThrow("PIN_MISMATCH");
    await expect(openReview(input, { size: maxReviewBytes + 1, arrayBuffer: () => { throw Error("read"); } }, page.pin))
      .rejects.toThrow("FILE_SIZE");
    await expect(openReview({ ...input, pin: "9".repeat(64) }, page.file, page.pin)).rejects.toThrow("WRONG_HANDOUT");
  });

  it("rejects a rehashed edit, extra markup, missing or extra attachments and bad base64", async () => {
    const input = await openHandout();
    const { replies } = await practiceTrace(input);
    const page = await prepareReview(input, replies);
    const raw = await page.file.text();
    const marker = "<!--runproof-advice-v1:";
    const recheck = async (text: string) => {
      const file = new Blob([text]);
      return openReview(input, file, await evidenceSha256(await file.arrayBuffer()));
    };
    for (const value of [raw.replace('"disagreements":4', '"disagreements":0'), raw + "<p>OK</p>", "\ufeff" + raw]) {
      await expect(recheck(value)).rejects.toThrow("REVIEW_MISMATCH");
    }
    for (const value of [raw + marker, raw.replace(marker, ""), raw.replace(marker, marker + "Zg==,"),
      raw.replace(marker, marker + " "), raw.replace(marker, marker + "*"), marker + "-->"]) {
      await expect(recheck(value)).rejects.toThrow("INVALID_ATTACHMENTS");
    }
  });
});
