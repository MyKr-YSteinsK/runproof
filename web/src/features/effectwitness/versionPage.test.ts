import { describe, expect, it } from "vitest";
import { openHandout, openReply, type Reply } from "./decisionFiles";
import { versionSample } from "./decisionVersions";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";
import { maxReviewBytes, maxVersionBytes, openDecisionPage, openReview, prepareReview } from "./decisionVerdict";

const pair = "3a62734047515e8af772a1eb56dad254678ceb73f4ac40f1810c6a38905eb4c0";
const trial = "8a08333a60df021f2216b57848f120b44ca3d3759b293df94e3e3e7c39836674";
const marker = "<!--runproof-version-advice-v1:";
const sha = async (file: Blob) => evidenceSha256(await file.arrayBuffer());

describe("portable ordered reviews", () => {
  it("recovers the exact Python pair and retest without trusting in-memory choices", async () => {
    const input = await openHandout();
    const [a, b, c] = await versionSample(input);
    const first = await prepareReview(input, [a, { ...b, choices: c.choices }], "versions");
    expect(first.pin).toBe(pair);
    const previous = await openDecisionPage(input, first.file, pair);
    expect(previous.kind).toBe("versions");
    const next = await prepareReview(input, [...previous.replies, c], "versions");
    expect(next.pin).toBe(trial);
    const result = await openDecisionPage(input, next.file, trial.toUpperCase());
    expect(result.pin).toBe(trial);
    expect(result.replies.map(r => r.pin)).toEqual([a.pin, b.pin, c.pin]);
    expect(await sha(first.file)).toBe(pair);
    await expect(openReview(input, first.file, pair)).rejects.toThrow("INVALID_ATTACHMENTS");
    const ordinary = await prepareReview(input, [a, b]);
    expect((await openDecisionPage(input, ordinary.file, ordinary.pin)).kind).toBe("ordinary");
    await expect(prepareReview(input, [a], "versions")).rejects.toThrow();
    await expect(prepareReview(input, [a, b, c, c], "versions")).rejects.toThrow();
    await expect(openDecisionPage({ ...input, pin: "" }, first.file, pair)).rejects.toThrow("WRONG_HANDOUT");
  });

  it("refuses swapped originals, rewritten claims, extra markup and mixed attachment kinds even when rehashed", async () => {
    const input = await openHandout();
    const replies = await versionSample(input);
    const page = await prepareReview(input, replies, "versions");
    const raw = await page.file.text();
    const attachments = raw.split(marker)[1].split("-->")[0];
    const parts = attachments.split(",");
    for (const edited of [
      raw.replace('"matched_change":1', '"matched_change":9'),
      raw.replace(attachments, [parts[1], parts[0], parts[2]].join(",")),
      raw.replace(attachments, parts.slice(0, 2).join(",")),
      raw.replace(attachments, parts[0]), raw.replace(attachments, attachments + "," + parts[0]),
      raw + marker, raw + "<!--runproof-advice-v1:AA==-->", raw + "<p>Approved</p>",
    ]) {
      expect(edited).not.toBe(raw);
      const file = new Blob([edited]);
      await expect(openDecisionPage(input, file, await sha(file))).rejects.toThrow(/ATTACHMENTS|MISMATCH/);
    }
    await expect(openDecisionPage(input, page.file, pair)).rejects.toThrow("PIN_MISMATCH");
  });

  it("keeps all three 64 KiB files intact without expanding ordinary review limits", async () => {
    const input = await openHandout();
    const large: Reply[] = [];
    for (const reply of await versionSample(input)) {
      const file = new Blob([reply.file, " ".repeat(maxEvidenceBytes - reply.file.size)]);
      large.push(await openReply(input, file, await sha(file)));
    }
    for (const kind of ["versions", "peers"] as const) {
      const page = await prepareReview(input, large, kind);
      expect(page.file.size).toBeGreaterThan(maxReviewBytes);
      expect(page.file.size).toBeLessThanOrEqual(maxVersionBytes);
      const recovered = await openDecisionPage(input, page.file, page.pin);
      expect(recovered.kind).toBe(kind);
      expect(recovered.replies.map(r => r.pin)).toEqual(large.map(r => r.pin));
    }
    const tooLarge = new Blob([" ".repeat(maxReviewBytes + 1)]);
    await expect(openDecisionPage(input, tooLarge, await sha(tooLarge))).rejects.toThrow("FILE_SIZE");
    const never = { size: maxVersionBytes + 1, arrayBuffer: () => { throw Error("read"); } };
    await expect(openDecisionPage(input, never, trial)).rejects.toThrow("FILE_SIZE");
  });
});
