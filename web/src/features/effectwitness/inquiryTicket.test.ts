import { expect, it } from "vitest";
import { inputFor, sha, verifiedResult, words } from "./inquiryTicket";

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
