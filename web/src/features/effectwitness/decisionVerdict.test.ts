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
      [[read], "2404746e2c4d0cb26a0fdb19172687995b28bbdb7e36060a56517f666ae0c578"],
      [[read, fixed], "93644d3100ef3502cce869489e42d66051ed2b4a53645a4a2fd9bae84e4cbf14"],
      [[fixed, fixed], "154d96fa408b95dde30db3146a01ddf08ccbc242c17d351e2054080ba5a13735"],
      [[changed, fixed], "79ced0d14db2bc5ee582e27738a2cf278b4ca56f1988d3fa9a64a05d711912f6"],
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
    expect(page.pin).toBe("2421ce82b0be43d4a9e2283a5a211c9723f63c1d9a1226deabed6da48eafc892");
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
