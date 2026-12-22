import { expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareSessions, locateOriginals, openSessionReview, sessionCheckCommand } from "./sessionReview";

const session = "a".repeat(32);
const pin = "1".repeat(64);
const witness = "2".repeat(64);
function sample() {
  return {
    schema: "runproof.session-review/v1", manual_count: 1, status: "MANUAL_REVIEW_REQUIRED",
    records: [{
      session_id: session, record_sha256: "b".repeat(64), witness_sha256: witness, blockers: [] as string[],
      operations: ["order", "ops"].map(domain => ({
        domain, operation: session + "-" + domain, manual: domain === "ops",
        readings: [{ sha256: pin, effect: domain === "order" ? "COMMITTED" : "UNCONFIRMED",
          gaps: domain === "order" ? [] : ["TARGET_UNREADABLE"], changes: [] as string[] }],
      })),
    }],
  };
}

async function read(text: string, expected?: string) {
  const file = new Blob([text]);
  return openSessionReview(file, expected ?? await evidenceSha256(await file.arrayBuffer()));
}

const encode = (value: unknown) => canonicalJson(value) + "\n";

it("only credits retained evidence when a missing Witness is supplied", async () => {
  const incomplete = sample();
  const group = incomplete.records[0];
  group.blockers = ["MISSING_WITNESS"];
  group.operations[0].manual = true;
  const before = await read(encode({ ...incomplete, manual_count: 2, records: [{ ...group, witness_sha256: null }] }));
  const after = await read(encode(sample()));
  const diff = compareSessions(before, after);
  expect([diff.pending, diff.filled, diff.added, diff.removed]).toEqual([1, 1, 1, 0]);
  expect(diff.rows.find(row => row.filled)?.row.domain).toBe("order");
  expect(compareSessions(after, before).pending).toBe(2);
  expect(compareSessions(after, after).removed).toBe(0);
});

it("keeps an omitted dispute and separates same-number records across lists", async () => {
  const before = await read(encode(sample()));
  const clean = sample();
  clean.manual_count = 0;
  clean.status = "SAVED_REVIEWS_CHECKED";
  for (const op of clean.records[0].operations) {
    op.manual = false;
    op.readings = [{ sha256: "3".repeat(64), effect: "COMMITTED", gaps: [], changes: [] }];
  }
  const after = await read(encode(clean));
  const diff = compareSessions(before, after);
  expect([diff.pending, diff.filled, diff.removed, diff.added]).toEqual([1, 0, 1, 1]);
  expect(diff.rows[0].removed).toEqual([pin]);
  clean.records[0].record_sha256 = "4".repeat(64);
  clean.records[0].witness_sha256 = "5".repeat(64);
  const conflict = compareSessions(before, await read(encode(clean)));
  expect(conflict.pending).toBe(4);
  expect(conflict.rows.every(row => row.conflict && !row.filled)).toBe(true);
});

it("builds one command from distinct safe originals and both trusted review pins", async () => {
  const before = await read(encode(sample()));
  const changed = sample();
  for (const op of changed.records[0].operations) op.readings[0].sha256 = "3".repeat(64);
  const next = { name: "after.json", report: await read(encode(changed)) };
  const files = new Map([...before.hashes].map(hash => [hash, { name: hash + ".json", bytes: new ArrayBuffer(0) }]));
  const command = () => sessionCheckCommand(before, "before.json", files, false, next);
  expect(command()).toBeUndefined();
  files.set("3".repeat(64), { name: "extra.json", bytes: new ArrayBuffer(0) });
  expect(command()?.match(/--witness/g)).toHaveLength(1);
  expect(command()?.match(/--investigation/g)).toHaveLength(2);
  for (const text of ["--compare-reports", before.pin, next.report.pin]) expect(command()).toContain(text);
  for (next.name of ["BEFORE.json", "EXTRA.json", "bad'.json", "x/after.json"]) expect(command()).toBeUndefined();
});

it("prioritizes the affected operation while retaining the other operation and both pins", async () => {
  const review = await read(encode(sample()));
  expect(review.rows.map(row => [row.operation, row.manual])).toEqual([[session + "-ops", true], [session + "-order", false]]);
  expect(review.hashes).toEqual(new Set([pin, witness]));
  await expect(read(encode(sample()), witness)).rejects.toThrow("DIGEST_MISMATCH");
});

it("rejects inconsistent projections even with locally recalculated report hashes", async () => {
  for (const problem of ["count", "manual", "paired", "fields", "operation", "gap", "duplicate", "missing"]) {
    const value = sample();
    const group = value.records[0], [order, ops] = group.operations;
    if (problem === "count") value.manual_count = 0;
    if (problem === "manual") ops.manual = false;
    if (problem === "paired") order.readings[0].sha256 = "4".repeat(64);
    if (problem === "fields") ops.readings[0].changes.push("STATE");
    if (problem === "operation") ops.operation = order.operation;
    if (problem === "gap") order.readings[0].gaps.push("MISSING");
    if (problem === "duplicate") value.records.push(group);
    if (problem === "missing") Object.assign(group, { witness_sha256: null });
    await expect(read(encode(value))).rejects.toThrow("INVALID_SESSION_REVIEW");
  }
  await expect(read(encode(sample()).replace("{", '{"manual_count":0,'))).rejects.toThrow("INVALID_SESSION_REVIEW");
});

it("matches original bytes once across renamed copies and rejects mixed files", async () => {
  const original = new File(["raw"], "copy.json"), other = new File(["other"], "copy.json");
  const hash = await evidenceSha256(await original.arrayBuffer());
  const found = await locateOriginals([original, new File(["raw"], "again.json")], new Set([hash]));
  expect(found.size).toBe(1);
  expect(found.get(hash)?.bytes).toEqual(await original.arrayBuffer());
  await expect(locateOriginals([original, other], new Set([hash]))).rejects.toThrow();
  await expect(locateOriginals([new File([new Uint8Array(65537)], "large.json")], new Set([hash]))).rejects.toThrow();
});

it("copies a complete pinned command without interpolating unsafe or ambiguous filenames", async () => {
  const review = await read(encode(sample()));
  const input = (name: string) => ({ name, bytes: new ArrayBuffer(0) });
  const files = new Map([[pin, input("报告 1.json")]]);
  expect(sessionCheckCommand(review, "review.json", files, false)).toBeUndefined();
  files.set(witness, input("original (2).json"));
  const command = sessionCheckCommand(review, "review.json", files, true);
  expect(command).toContain("--summary zh-CN");
  for (const hash of [pin, witness, review.pin]) expect(command).toContain(hash);
  for (const name of ["report'.json", "report’.json", "../x.json", "X\n.json", "X$.json", "REVIEW.json"]) {
    files.set(pin, input(name));
    expect(sessionCheckCommand(review, "review.json", files, false)).toBeUndefined();
  }
});
