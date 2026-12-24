import { expect, it } from "vitest";
import type { Position } from "./refundAuditModel";
import { indexHandover } from "./handoverIndex";

const pin = "a".repeat(64);
const other = "b".repeat(64);
const row: Position = {
  case: "group", id: "q1", record_sha256: other, operation: "refund-order",
  outcomes: ["MATCH"], decision: { manual: false, reasons: [] },
  witnesses: { before: pin, review: null }, observations: [],
};
const held = (hash: string) => ({ files: new Map([[hash, {
  bytes: new ArrayBuffer(0), name: "private/real-file.json",
}]]), copies: 0, ignored: 0, missing: 1 });

it("distinguishes an unchecked inventory, a missing file and an omission in the review", () => {
  const unknown = indexHandover([row]);
  expect(unknown.scoped[0].available).toBeUndefined();
  expect(unknown.tables).toBeNull();
  expect(unknown.missing).toEqual([]);
  const onHand = indexHandover([row], held(pin));
  expect(onHand.omitted).toHaveLength(1);
  expect(onHand.missing).toHaveLength(0);
  expect(onHand.tables?.observed).toBe(JSON.stringify({ available: [pin] }));
  expect(onHand.tables?.observed).not.toContain("private");
  expect(indexHandover([row], held(other)).missing[0].pin).toBe(pin);
});

it("requests one file for four links and points back to every position", () => {
  const rows = [1, 2, 3, 4].map(i => ({ ...row, id: "q" + i }));
  const index = indexHandover(rows, held(other));
  expect(index.missing).toHaveLength(1);
  expect(index.scoped[0].sites.map(s => s.slot)).toEqual(["q1", "q2", "q3", "q4"]);
  expect(JSON.parse(index.tables!.expected).references).toEqual(rows.map(r => [r.id, "unknown", [pin], []]));
});

it("keeps witness and investigation memberships separate, and blocks incomplete exports", () => {
  const full: Position = { ...row, witnesses: { before: pin, review: pin }, observations: [
    { sha256: other, selections: ["before"], effect: "COMMITTED", changes: [], gaps: [],
      execution: "25.00", order: "25.00", receipts: [] },
  ] };
  const index = indexHandover([full], held(pin));
  expect(index.scoped[0].sites[0]).toMatchObject({ slot: "q1", omitted: true, witness: false });
  expect(index.tables?.expected).toBe(JSON.stringify({ references: [["q1", "unknown", [pin, other], [pin]]] }));
  const invalid = indexHandover([{ ...row, witnesses: {} }], held(other));
  expect(invalid.unlisted).toEqual(["q1"]);
  expect(invalid.tables).toBeNull();
});
