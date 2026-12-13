import { describe, expect, it } from "vitest";
import { makeReply, openHandout, openReply, openReplies, practicePin, RepairableReply, type Action } from "./decisionFiles";
import { evidenceSha256 } from "./productLocalApi";

const pin = async (blob: Blob) => evidenceSha256(await blob.arrayBuffer());
const fixed = async () => {
  const input = await openHandout();
  const choices = Object.fromEntries<Action>(input.questions.map(q => [q.id, "continue"]));
  const reply = await makeReply(input, choices);
  return { input, choices, reply };
};

describe("decision handout interoperability", () => {
  it("checks each position in order and never opens later files after an error", async () => {
    const { input, reply } = await fixed();
    let reads = 0;
    const last = { file: { size: reply.file.size, arrayBuffer: () => {
      ++reads;
      return reply.file.arrayBuffer();
    } }, pin: reply.pin };
    await expect(openReplies(input, [reply, { ...reply, pin: input.pin }, last])).rejects.toThrow("2/PIN_MISMATCH");
    expect(reads).toBe(0);
    await expect(openReplies(input, [reply, reply, { pin: reply.pin }])).rejects.toThrow("3/INVALID_REPLY");
    const results = await openReplies(input, [reply, reply, last]);
    expect(reads).toBe(1);
    expect(results.map(r => r.pin)).toEqual([reply.pin, reply.pin, reply.pin]);
  });

  it("reproduces the two real offline SDK replies byte for byte", async () => {
    const { input, choices, reply } = await fixed();
    expect(input.pin).toBe(practicePin);
    expect(input.file.size).toBe(1267);
    expect(reply.pin).toBe("00358dce15b67b044ef0885fedb1ffada133511256a161aa685706fc5624a20e");
    for (const q of input.questions) {
      choices[q.id] = q.facts.transaction ? "close" : q.facts.readback === "available" ? "continue" : "hold";
    }
    expect((await makeReply(input, choices)).pin).toBe("6cd142cf30dd00fe1557bf77686575ff60ccb22c3c6a932592a2dbab8c3e0161");
    delete choices[input.questions[0].id];
    await expect(makeReply(input, choices)).rejects.toThrow("INCOMPLETE");
  });

  it("accepts only an exact public set and does not mix identities between runs", async () => {
    const { input, reply } = await fixed();
    const sample = await input.file.text();
    const data = JSON.parse(sample);
    const rows = data.questions;
    const other = new Blob([sample.replace(rows[0].id, "0".repeat(24))]);
    const replacement = await openHandout(other, await pin(other));
    await expect(openReply(replacement, reply.file, reply.pin)).rejects.toThrow("WRONG_HANDOUT");
    for (const text of [sample + "\n", sample.replace("1,", "true,"), sample.replace("After", "Only"),
      JSON.stringify({ ...data, verdict: "pass" }), JSON.stringify({ ...data, questions: rows.slice(1) }),
      JSON.stringify({ ...data, questions: [rows[1], rows[0], ...rows.slice(2)] }),
      JSON.stringify({ ...data, questions: [{ ...rows[1], id: rows[0].id }, ...rows.slice(1)] }),
      sample.replace(rows[0].id, rows[1].id), sample.replace('"actions":', '"actions":{},"actions":')]) {
      const file = new Blob([text]);
      await expect(openHandout(file, await pin(file))).rejects.toThrow("INVALID_HANDOUT");
    }
  });

  it("retains independent file bytes, including whitespace and answer order", async () => {
    const { input, reply } = await fixed();
    const data = JSON.parse(await reply.file.text());
    data.answers.reverse();
    const text = " " + JSON.stringify(data, null, 2) + "\r\n";
    const file = new Blob([text]);
    const recheck = await openReply(input, file, (await pin(file)).toUpperCase());
    expect(recheck.choices).toEqual(reply.choices);
    expect(recheck.pin).not.toBe(reply.pin);
    expect(await recheck.file.text()).toBe(text);
  });

  it("retains only unambiguous choices and locates unfilled questions without scoring", async () => {
    const { input, reply } = await fixed();
    const data = JSON.parse(await reply.file.text());
    const [a,b,c,d,,f] = data.answers;
    const file = new Blob([JSON.stringify({ ...data, answers: [f, b, { ...c, action: null }, d, a, b] })]);
    const digest = await pin(file);
    const failure = await openReplies(input, [reply, { file, pin: digest }]).catch(error => error);
    expect(failure.message).toBe("2/INVALID_REPLY");
    expect(failure.cause).toBeInstanceOf(RepairableReply);
    expect(failure.cause.pin).toBe(digest);
    expect(failure.cause.kept).toEqual({ [a.id]: "continue", [d.id]: "continue", [f.id]: "continue" });
    expect(failure.cause.gaps).toEqual([
      { index: 1, rows: [2, 6] }, { index: 2, rows: [3] }, { index: 4, rows: [] },
    ]);
    expect(await pin(file)).toBe(digest);
  });

  it("prevents recovery across tasks, extra claims, unknown IDs and duplicate JSON keys", async () => {
    const { input, reply } = await fixed();
    const sample = await reply.file.text();
    for (const text of [
      sample.replace(input.pin, "a".repeat(64)), sample.replace(input.questions[0].id, "other"),
      sample.replace('"action":', '"action":null,"\\u0061ction":'),
      sample.replace('"action":', '"approval":true,"action":'),
      sample.replace('"answers":', '"answers":[],"answers":'),
      sample.replace('"continue"', '{"data":"hidden"}'),
    ]) {
      const file = new Blob([text]);
      const error = await openReply(input, file, await pin(file)).catch(e => e);
      expect(error).toBeInstanceOf(Error);
      expect(error).not.toBeInstanceOf(RepairableReply);
    }
  });

  it("rejects repeated fields and identifiers, claims of authority, wrong bytes and invalid input", async () => {
    const { input, reply } = await fixed();
    const sample = await reply.file.text();
    const data = JSON.parse(sample);
    for (const text of [sample.replace('"action":', '"action":"retry","\\u0061ction":'),
      sample.replace('"answers":', '"answers":[],"answers":'), sample.replace('"id":', '"source":"external","id":'),
      sample.replace('"continue"', 'true'), sample.replace('"continue"', '"approve"'),
      sample.replace(input.questions[1].id, input.questions[0].id),
      JSON.stringify({ ...data, answers: data.answers.slice(1) }), JSON.stringify({ ...data, authorized: true })]) {
      const file = new Blob([text]);
      await expect(openReply(input, file, await pin(file))).rejects.toThrow("INVALID_REPLY");
    }
    for (const prefix of [new Uint8Array([0xff]), new Uint8Array([239, 187, 191])]) {
      const invalid = new Blob([prefix, reply.file]);
      await expect(openReply(input, invalid, await pin(invalid))).rejects.toThrow("INVALID_JSON");
    }
    await expect(openReply(input, reply.file, input.pin)).rejects.toThrow("PIN_MISMATCH");
    await expect(openReply(input, reply.file, "")).rejects.toThrow("PIN_FORMAT");
    await expect(openReply(input, { size: 65537, arrayBuffer: async () => { throw Error("read"); } }, reply.pin))
      .rejects.toThrow("FILE_SIZE");
    await expect(openReply(input, { size: 1, arrayBuffer: () => reply.file.arrayBuffer() }, reply.pin))
      .rejects.toThrow("FILE_SIZE");
  });
});
