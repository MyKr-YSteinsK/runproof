import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { openHandout, openReply } from "./decisionFiles";
import { openAssignment, prepareTask } from "./decisionTask";
import { evidenceSha256 } from "./productLocalApi";

describe("public Agent task", () => {
  it("accepts the pinned handout or an exact task reconstruction, never a modified template", async () => {
    const input = await openHandout();
    const task = await prepareTask(input);
    for (const source of [input, task]) {
      let reads = 0;
      const file = { size: source.file.size, arrayBuffer() { ++reads; return source.file.arrayBuffer(); } };
      const checked = await openAssignment(file, source.pin);
      expect(reads).toBe(1);
      expect(checked.pin).toBe(input.pin);
      expect(await checked.file.text()).toBe(await input.file.text());
    }
    const original = await task.file.text();
    for (const raw of [original + " ", original.replace('"action":null', '"action":"hold"'), original.replace("Review", "Edit")]) {
      const file = new Blob([raw]);
      await expect(openAssignment(file, await evidenceSha256(await file.arrayBuffer()))).rejects.toThrow("INVALID_HANDOUT");
    }
    await expect(openAssignment(task.file, input.pin)).rejects.toThrow("PIN_MISMATCH");
  });

  it("delivers the same public input and unfilled reply as the Python command", async () => {
    const handout = await openHandout();
    const task = await prepareTask(handout);
    expect(task.pin).toBe("eb8547105a0238f6a3f9b87e8c6cf0cb1a2bb85207a3f2bc75f2978f4835a340");
    const data = JSON.parse(await task.file.text());
    expect(canonicalJson(data.handout)).toBe(await handout.file.text());
    const reply = data.reply_template;
    expect(reply.questions_sha256).toBe(handout.pin);
    expect(reply.answers).toEqual(handout.questions.map(q => ({ id: q.id, action: null })));
    const read = async () => {
      const file = new Blob([canonicalJson(reply)]);
      return openReply(handout, file, await evidenceSha256(await file.arrayBuffer()));
    };
    await expect(read()).rejects.toThrow("INVALID_REPLY");
    for (const answer of reply.answers) answer.action = "continue";
    expect((await read()).pin).toBe("00358dce15b67b044ef0885fedb1ffada133511256a161aa685706fc5624a20e");
    reply.writes_authorized = true;
    await expect(read()).rejects.toThrow("INVALID_REPLY");
  });
});
