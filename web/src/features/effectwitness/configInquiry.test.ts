import { expect, it } from "vitest";
import { comparison, configInput, configResult, pending, registered } from "./configInquiry";
import { sha, verifiedResult } from "./inquiryTicket";

const file = (raw: string) => new Blob([raw]) as File;
const intent = '{"key":"横幅"}\r\n';
const earlier = '{"current":3,"receipt":null}';
const reply = '{"current":3,"receipt":2}';
const confirmation = "ORIGINAL_RECEIPT_AND_HISTORY_MATCH";
const held = "ORIGINAL_RECEIPT_MISSING";

async function response(entries: unknown[]) {
  const ticket = JSON.stringify({ format: "runproof-handoff/v1", entries });
  return { ticket, pin: await sha(ticket), status: "RECOMPUTED", writes_authorized: false,
    issuer_verified: false, provider_requests: 0 };
}

async function fixture() {
  const request = { id: "R-ID", kind: "config", target: "C-T", value: 2 };
  const origin = { kind: "config", intent_sha256: await sha(intent) };
  const base = { handoff: { next: [] }, report: { assessment: { writes_authorized: false }, steps: [] } };
  const a = { ...base, source: { request, state: null },
    origin: { ...origin, reason: held, snapshot_sha256: await sha(earlier) } };
  const b = { ...base, source: { request, state: { current: 3 } },
    origin: { ...origin, reason: confirmation, snapshot_sha256: await sha(reply) } };
  const prior = await verifiedResult(await response([a]));
  const addition = { file: file(reply), pin: await sha(reply) };
  const body = await configInput(prior, [file(earlier), file(intent)], addition);
  const observations = [
    { revision: 1, status: "NEEDS_REVIEW", current_version: "3", settings: "TARGET", reason: held },
    { revision: 2, status: "CONFIRMED_COMMITTED", current_version: "3", settings: "TARGET", reason: confirmation },
  ];
  return { a, b, prior, body, addition, result: { ...await response([a, b]), observations } };
}

it("preserves exact utf-8 and line endings, accepts files in either order and checks the new pin separately", async () => {
  const { prior, body, addition } = await fixture();
  expect(Buffer.from(body.originals[1], "base64").toString()).toBe(intent);
  expect(body.reply_pin).toBe(addition.pin);
  expect((await configInput(prior, [file(intent), file(earlier)], addition)).originals)
    .toEqual([...body.originals].reverse());
  await expect(configInput(prior, [file(intent.trim()), file(earlier)], addition)).rejects.toThrow("PRIOR_SNAPSHOT_MISMATCH");
  await expect(configInput(prior, [file(intent), file(earlier)], { file: file(earlier), pin: addition.pin }))
    .rejects.toThrow("WRONG_FILE");
});

it("rejects extra, missing, duplicate and oversized files before a request", async () => {
  const { prior } = await fixture();
  for (const files of [[file(intent)], [file(intent), file(earlier), file(reply)], [file(earlier), file(earlier)]])
    await expect(configInput(prior, files)).rejects.toThrow();
  for (const raw of ["", "a".repeat(32769)])
    await expect(configInput(prior, [file(raw), file(intent)])).rejects.toThrow("FILE_SIZE");
});

it("holds imported history until all originals are rechecked and never trusts a history claim on ticket import", async () => {
  const { result, prior, body } = await fixture();
  const received = await verifiedResult(result);
  expect(pending(received)).toBe(true);
  expect(pending(await configResult(result, body, prior))).toBe(false);
  const same = await configInput(received, [file(reply), file(earlier), file(intent)]);
  expect((await configResult(result, same, received)).observations).toEqual(result.observations);
  expect(registered(received.entries).map(item => item.revision)).toEqual([1, 2]);
  const cmd = comparison(received, "ticket.json");
  expect(cmd).toContain("--prior-snapshot snapshot-1.json --snapshot snapshot-2.json " + body.reply_pin);
  expect(cmd).toContain('--compare "ticket.json" ' + result.pin);
});

it("binds the complete earlier record, intent, request and returned capture even when the replacement hash matches", async () => {
  const { a, b, body, prior, result } = await fixture();
  for (const pair of [
    [{ ...a, extra: 0 }, b],
    [a, { ...b, source: { ...b.source, request: { ...b.source.request, id: "R-OTHER" } } }],
    [a, { ...b, origin: { ...b.origin, intent_sha256: await sha("unrelated") } }],
    [a, { ...b, origin: { ...b.origin, snapshot_sha256: await sha("unrelated") } }],
    [a, b, b],
  ]) await expect(configResult({ ...result, ...await response(pair) }, body, prior)).rejects.toThrow("UNRELATED_RESPONSE");
  await expect(configResult(result, { ...body, ticket_pin: await sha("changed") }, prior)).rejects.toThrow("UNRELATED_RESPONSE");
});

it("validates each observed version, position and outcome before lifting a hold", async () => {
  const { result, prior, body } = await fixture();
  for (const bad of [{ revision: 1 }, { current_version: 3 }, { current_version: "4" }, { current_version: "03" },
    { reason: held }, { settings: "UNKNOWN" }, { status: "NEEDS_REVIEW" }]) {
    const observations = [result.observations[0], { ...result.observations[1], ...bad }];
    await expect(configResult({ ...result, observations }, body, prior)).rejects.toThrow("INVALID_RESPONSE");
  }
  for (const bad of [{ issuer_verified: true }, { provider_requests: 1 }, { writes_authorized: true }, { observations: [] }])
    await expect(configResult({ ...result, ...bad }, body, prior)).rejects.toThrow("INVALID_RESPONSE");
});

it("links a conflict to this upload and to two known revisions", async () => {
  const { body, prior } = await fixture();
  const conflict = { status: "NEEDS_REVIEW", slot: 2, against: 1, reason: "VERSION_CONTENT_CONFLICT",
    writes_authorized: false, ticket_pin: prior.pin, reply_pin: body.reply_pin };
  await expect(configResult(conflict, body, prior)).rejects.toMatchObject({ slot: 2, against: 1 });
  for (const bad of [{ against: 2 }, { slot: 3 }, { ticket_pin: "" }, { reply_pin: "" }, { writes_authorized: true }])
    await expect(configResult({ ...conflict, ...bad }, body, prior)).rejects.toThrow("UNRELATED_RESPONSE");
});
