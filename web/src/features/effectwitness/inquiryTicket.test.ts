import { expect, it } from "vitest";
import { inputFor, matchRequest, sha, verifiedResult, words, type Verified } from "./inquiryTicket";

const entry = { source: { request: { id: "R-T" } }, handoff: { next: ["review_proposal"] },
  report: { steps: [], assessment: { writes_authorized: false } } };
const packet = JSON.stringify({ format: "runproof-handoff/v1", entries: [entry] });
const base = { status: "RECOMPUTED", writes_authorized: false, issuer_verified: false,
  provider_requests: 0, ticket: packet };

it("rejects changed bytes, missing pins, and an unrelated ticket", async () => {
  const pin = await sha(packet);
  const asFile = (payload: string) => new Blob([payload]) as File;
  expect((await inputFor(asFile(packet), pin, "check", null)).raw).toBe(packet);
  await expect(inputFor(asFile(packet + " "), pin, "check", null)).rejects.toThrow("WRONG_FILE");
  await expect(inputFor(asFile("\uFEFF" + packet), pin, "check", null)).rejects.toThrow("WRONG_FILE");
  await expect(inputFor(asFile(packet), "", "check", null)).rejects.toThrow("WRONG_FILE");
  await expect(inputFor(asFile(packet), pin, "restore", null)).rejects.toThrow("NO_TICKET");
  await expect(verifiedResult({ ...base, pin }, "f".repeat(64))).rejects.toThrow("INVALID_RESPONSE");
});

it("never accepts authority or a new provider request from a replay response", async () => {
  const pin = await sha(packet);
  const row = await verifiedResult({ ...base, pin }, pin);
  expect(row.entries).toEqual([entry]);
  for (const change of [{ writes_authorized: true }, { issuer_verified: true }, { provider_requests: 1 },
    { ticket: packet + " " }, { status: "UNKNOWN" }]) {
    await expect(verifiedResult({ ...base, pin, ...change }, pin)).rejects.toThrow("INVALID_RESPONSE");
  }
  expect(words("record_booking_not_arrival", zh => zh)).toContain("支付方");
});

it("requires the selected study, the exact prior history and the new source", () => {
  const first = { ...entry, report: { ...entry.report, source_sha256: "1".repeat(64) } };
  const second = { ...entry, report: { ...entry.report, source_sha256: "2".repeat(64) } };
  const prior = { entries: [first], pin: "a".repeat(64), study: null } as unknown as Verified;
  const returned = { ...prior, entries: [first, second] } as unknown as Verified;
  const request = { op: "supplement", ticket_pin: prior.pin, pin: second.report.source_sha256 };
  matchRequest(returned, request, prior);
  expect(() => matchRequest(returned, { ...request, pin: "3".repeat(64) }, prior)).toThrow();
  expect(() => matchRequest(returned, request, { ...prior, entries: returned.entries.slice(1) })).toThrow();
  const sample = { ...prior, study: { group: "primary", case: "wrong", trial: 1, paired: false, archive_sha256: prior.pin,
    source_sha256: first.report.source_sha256 } } as Verified;
  matchRequest(sample, { op: "recorded", group: "primary", case: "wrong" }, null);
  for (const changed of [{ paired: true }, { trial: -1 }, { trial: "11" }]) {
    const mixed = { ...sample, study: { ...sample.study, ...changed } } as Verified;
    expect(() => matchRequest(mixed, { op: "recorded", group: "primary", case: "wrong" }, null)).toThrow();
  }
  expect(() => matchRequest(sample, { op: "recorded", group: "holdout", case: "wrong" }, null)).toThrow();
  expect(() => matchRequest(sample, { op: "check", pin: prior.pin }, null)).toThrow();
});
