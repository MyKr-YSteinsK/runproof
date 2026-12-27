import { expect, it } from "vitest";
import { sha } from "./inquiryTicket";
import { checkSaved, illustration, questionInput, readReply } from "./refundQuestionData";

const file = (text: string) => new Blob([text]) as File;
const note = "昨天 25 元，财务说 T-09A97A04";
const original = "R-48672950";
const boundary = { issuer_verified: false, provider_requests: 0, writes_authorized: false };
const source = { request: { id: original, kind: "refund", value: 2500 } };
const report = { engine: "short-circuit", assessment: { writes_authorized: false, decision: "hold" }, steps: [] };
const entry = { source, report, handoff: { next: ["recheck_state"] }, origin: null };
const packet = (row: unknown) => JSON.stringify({ format: "runproof-handoff/v1", entries: [row] });

async function matched() {
  const ticket = packet(entry);
  const check = { ...boundary, schema: "runproof-refund-question/v1", directory_sha256: illustration,
    input_sha256: await sha(JSON.stringify([illustration, await sha(note), [original], null])),
    batch_size: 3, manifest_sha256: null, cny_minor: 2500, amount_matches: 3, unclear_amount: false,
    request_mentions: 0, receipt_mentions: 1, original_count: 1, repeated_claim_only: false, status: "LOCATED", review: true,
    selected: { turn: 2, request: original, minor: 2500, currency: "CNY", decision: "hold", after_close: true,
      discrepancies: ["OTHER_RECEIPT"], ticket_sha256: await sha(ticket) } };
  return { check, ticket, agent: null };
}

async function response(value: unknown) {
  const answer = JSON.stringify(value);
  return { ...boundary, answer, pin: await sha(answer), status: "RECOMPUTED" };
}

it("keeps the note separate and preserves original order without accepting a receipt as a key", async () => {
  const references = [original, "events:" + "2".repeat(64), "ticket:" + "3".repeat(64)];
  const input = await questionInput(note, references.join("\r\n"), null);
  expect(input).toEqual({ op: "refund_question", note, originals: references, suggestion: null, raw: null, pin: null });
  for (const value of ["T-09A97A04", "R-1", "events:bad", original + "\n" + original, references.join("\n") + "\nR-12345678"]) {
    await expect(questionInput(note, value, null)).rejects.toThrow("ORIGINAL_REFERENCE");
  }
  await expect(questionInput("  ", original, null)).rejects.toThrow("NOTE");
});

it("rejects a changed directory before submitting anything", async () => {
  const raw = '{"rows":[]}', pin = await sha(raw);
  const input = await questionInput(note, "", { file: file(raw), pin });
  expect(input.raw).toBe(raw);
  expect(input.originals).toEqual([]);
  for (const value of [raw + " ", "\uFEFF" + raw, raw + "\n"]) {
    await expect(questionInput(note, "", { file: file(value), pin })).rejects.toThrow("WRONG_FILE");
  }
  await expect(questionInput(note, "", { file: null, pin })).rejects.toThrow("DIRECTORY");
  await expect(questionInput(note, "", { file: file("x".repeat(131073)), pin })).rejects.toThrow("DIRECTORY");
});

it("checks the ticket file on this side and forwards only the independent digest with other references", async () => {
  const { ticket } = await matched();
  const pin = await sha(ticket);
  const input = await questionInput(note, original, null, { file: file(ticket), pin });
  expect(input.originals).toEqual([original, "ticket:" + pin]);
  expect(JSON.stringify(input)).not.toContain("runproof-handoff");
  await expect(questionInput(note, original, null, { file: file(ticket + " "), pin })).rejects.toThrow("WRONG_FILE");
  await expect(questionInput(note, "ticket:" + pin, null, { file: file(ticket), pin })).rejects.toThrow("ORIGINAL_REFERENCE");
});

it("checks both files and binds a late response to the original note and references", async () => {
  const body = await matched(), reply = await response(body), input = await questionInput(note, original, null);
  expect((await readReply(input, reply)).ticket).toBe(body.ticket);
  for (const change of [{ note: note + "!" }, { originals: [] }, { originals: ["R-EEEEEEEE"] }]) {
    await expect(readReply({ ...input, ...change }, reply)).rejects.toThrow("UNRELATED_RESPONSE");
  }
  await expect(readReply(input, { ...reply, pin: "0".repeat(64) })).rejects.toThrow();
  await expect(readReply(input, await response({ ...body, ticket: packet({ ...entry, origin: {} }) }))).rejects.toThrow();
});

it("rejects an unrelated ticket, modified authority and impossible outcome even after updating the answer digest", async () => {
  const body = await matched(), input = await questionInput(note, original, null);
  for (const changed of [{ status: "CONFLICT" }, { writes_authorized: true }, { review: false }, { provider_requests: 1 },
    { issuer_verified: true }, { directory_sha256: "0".repeat(64) }, { amount_matches: 4 }, { selected: null },
    { selected: { ...body.check.selected, decision: "confirmed" } }, { selected: { ...body.check.selected, turn: 4 } }]) {
    await expect(readReply(input, await response({ ...body, check: { ...body.check, ...changed } }))).rejects.toThrow();
  }
  const ticket = packet({ ...entry, source: { request: { ...source.request, id: "R-EEEEEEEE" } } });
  const changed = { ...body.check, selected: { ...body.check.selected, request: "R-EEEEEEEE", ticket_sha256: await sha(ticket) } };
  await expect(readReply(input, await response({ ...body, ticket, check: changed }))).rejects.toThrow();
});

it("checks a received result locally, matching the exact pinned bytes to a fresh recomputation", async () => {
  const body = await matched(), reply = await response(body), input = await questionInput(note, original, null);
  const saved = await checkSaved({ file: file(reply.answer), pin: reply.pin });
  expect(await readReply(input, reply, saved)).toMatchObject({ pin: reply.pin });
  await expect(checkSaved({ file: file(saved + " "), pin: reply.pin })).rejects.toThrow("WRONG_FILE");
  const modified = await response({ ...body, check: { ...body.check, review: false } });
  const rehashed = await checkSaved({ file: file(modified.answer), pin: modified.pin });
  await expect(readReply(input, reply, rehashed)).rejects.toThrow("CHANGED_CHECK");
  const sdk = await response({ ...body, agent: {} });
  await expect(checkSaved({ file: file(sdk.answer), pin: sdk.pin })).rejects.toThrow("SAVED_CHECK");
});
