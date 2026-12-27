import { expect, it } from "vitest";
import { evidenceSha256 } from "./productLocalApi";
import { receiveFiles } from "./RefundAttachments";

const raw = new TextEncoder();
const ticket = raw.encode('{"source":"发起记录"}');
const events = raw.encode('{"event":1}\r\n{"event":2}\r\n');
const expected = { ticket: await evidenceSha256(ticket.buffer), events: await evidenceSha256(events.buffer) };
function attachment(data: Uint8Array<ArrayBuffer>, name = "ticket.json") {
  return new File([data], name);
}

it("keeps the first matching bytes per role despite identical names and out-of-order supplements", async () => {
  const initial = await receiveFiles(expected, [], [attachment(events), attachment(events), attachment(raw.encode("wrong"))]);
  expect(initial.map(x => [x.role, x.copyOf])).toEqual([["events", undefined], ["events", 1], [undefined, undefined]]);
  expect(initial[0].bytes).toEqual(events.buffer);
  expect(initial.slice(1).every(item => item.bytes === undefined)).toBe(true);
  const final = await receiveFiles(expected, initial, [attachment(ticket, "events.jsonl"), attachment(ticket)]);
  expect(initial.length).toBe(3);
  expect(final[3].role).toBe("ticket");
  expect(final[3].bytes).toEqual(ticket.buffer);
  expect(final[4].copyOf).toBe(4);
  expect(final[4].bytes).toBeUndefined();
});

it("never normalizes line endings, a byte order mark or trailing bytes on a refund attachment", async () => {
  const decoded = new TextDecoder().decode(events);
  const files = [decoded.replaceAll("\r", ""), "\uFEFF" + decoded, decoded + "\n"];
  const rows = await receiveFiles(expected, [], files.map(item => attachment(raw.encode(item))));
  expect(rows.every(x => !x.bytes && !x.role)).toBe(true);
});

it("rejects the entire reply on overflow or a failed read without mutating earlier results", async () => {
  const first = await receiveFiles(expected, [], [attachment(ticket)]);
  const bad = { size: events.byteLength + 1, arrayBuffer: async () => events.buffer } as File;
  for (const extra of [attachment(new Uint8Array(0)), attachment(new Uint8Array(256 * 1024 + 1)), bad]) {
    await expect(receiveFiles(expected, first, [attachment(events), extra])).rejects.toThrow();
    expect(first).toHaveLength(1);
  }
  await expect(receiveFiles(expected, first, Array(12).fill(attachment(events)))).rejects.toThrow("FILE_LIMIT");
  await expect(receiveFiles(expected, first, [])).rejects.toThrow("FILE_LIMIT");
});

it("does not accept a shared or malformed expected digest as two independent originals", async () => {
  for (const pin of [expected.ticket, "", expected.events + " ", expected.events.slice(1)]) {
    await expect(receiveFiles({ ...expected, events: pin }, [], [attachment(events)])).rejects.toThrow("REFERENCE");
  }
});
