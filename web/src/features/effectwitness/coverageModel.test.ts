import { expect, it } from "vitest";
import { checkedCoverage, coverageInput, pointAt } from "./coverageModel";
import { checkedFollow, followTarget } from "./followModel";
import { sha } from "./inquiryTicket";
import { checkedAdvice, checkedGrade, requestText, type Shift, type ShiftInput } from "./shiftFiles";
import { emptyReply } from "./worksheetModel";

const off = { writes_authorized: false, provider_requests: 0 };
const key = "refund:R-0123456789ABCDEF1234";
const bad = "0".repeat(64);
const file = (raw: string) => new Blob([raw]) as File;
const sum = (doc: unknown) => sha(JSON.stringify(doc));

async function wrap(body: ShiftInput) {
  return { ...off, status: "RECOMPUTED", issuer_verified: false, pin: body.pin,
    register_pin: body.register_pin, request_sha256: await sha(requestText(body)) };
}

async function fixture() {
  const origin = { kind: "refund", manifest_sha256: "b".repeat(64), turn: 1, events_sha256: "c".repeat(64) };
  const source = { request: { id: key.slice(7), kind: "refund" }, receipts: [{ value: 1501 }] };
  const ticket = { entries: [{ origin, source }] };
  const first = await sum(ticket);
  const register = { format: "runproof-shift-register/v1", tickets: [first, "d".repeat(64)] };
  const report = { ...off, status: "INCOMPLETE", missing: [2], pending: 1, new_model_execution: false,
    issuer_verified: false, scope: "REGISTERED_TICKETS_ONLY", cases: [{ slots: [1], heads: [1], key, status: "manual_review" }] };
  const raw = JSON.stringify({ format: "runproof-shift/v1", packets: [ticket, null], register, report });
  const item = { key, turn: 1, kind: "events", evidence: origin.events_sha256, origin: await sum(origin), ticket: first };
  const roster = JSON.stringify({ format: "runproof-shift-roster/v1", manifest: origin.manifest_sha256,
    items: [item], turns: 1, writes_authorized: false });
  const pin = await sha(raw), scopePin = await sum(register);
  const input = { raw, pin, scopePin } as Shift;
  const body = await coverageInput(input, file(roster), await sha(roster), []);
  const record = { ...off, format: "runproof-shift-coverage/v1", roster_sha256: body.roster_pin, issuer_verified: false,
    batches: [{ batch: pin, register: scopePin, registered: 2, pending: 1 }],
    items: [{ key, item: 1, match: "PRESENT", at: ["1.1.1"] }], copies: [], missing: ["1.2"], other: [],
    cases: [{ key, files: ["1.1"], status: "manual_review", new_hold: false, next: ["reconcile_transaction"],
      findings: [{ code: "ROLLBACK_CONFLICT", at: ["1.1.1.state", "1.1.1.row1"] }] }],
    status: "INCOMPLETE", pending: 1, received: 1, new_holds: 0, covered: false };
  const response = async (changed: object = {}) => {
    const coverage = JSON.stringify({ ...record, ...changed });
    return { ...await wrap(body), coverage, coverage_pin: await sha(coverage) };
  };
  return { raw, input, body, record, response, roster };
}

it("a matched source cannot conceal an empty slot or turn a hold into clearance", async () => {
  const { body, record, response } = await fixture();
  const result = await checkedCoverage(body, await response());
  expect(result.result).toEqual(record);
  for (const patch of [{ missing: [] }, { covered: true }, { status: "CHECKED" }, { pending: 0 }, { new_holds: 1 },
    { cases: [] }, { writes_authorized: true }, { copies: [{ first: "1.1", copy: "1.2" }] }, { roster_sha256: bad },
    { batches: [{ ...record.batches[0], register: bad }] }, { cases: [{ ...record.cases[0], new_hold: true }], new_holds: 1 }]) {
    await expect(checkedCoverage(body, await response(patch))).rejects.toThrow("UNRELATED");
  }
});

it("rejects stale wrappers, fabricated extra files, lost sources and misleading revision positions", async () => {
  const { body, record, response } = await fixture();
  const answer = await response();
  for (const patch of [{ pin: bad }, { register_pin: bad }, { request_sha256: bad }, { coverage_pin: bad }, { provider_requests: 1 }])
    await expect(checkedCoverage(body, { ...answer, ...patch })).rejects.toThrow();
  for (const patch of [{ match: "UNLOCATED", at: [] }, { match: "IN_HISTORY" }, { at: ["1.1.2"] }, { at: ["1.1.1.1"] }])
    await expect(checkedCoverage(body, await response({ items: [{ ...record.items[0], ...patch }] }))).rejects.toThrow();
  await expect(checkedCoverage(body, await response({ other: [{ key, where: "1.1.1", reason: "UNBOUND" }] }))).rejects.toThrow();
  const { groups } = await checkedCoverage(body, answer);
  for (const point of ["1.1.1.state.extra", "1.1.2.state", "01.1.1.state", "1.1.1.row2", "1.2.1.state", "1.1.1.path"])
    expect(() => pointAt(groups, point)).toThrow("UNRELATED");
});

it("bounds extra batches and verifies original bytes before sharing any selection", async () => {
  const { input, roster } = await fixture();
  const digest = await sha(roster), item = { file: file(input.raw), pin: input.pin, scope: input.scopePin };
  await expect(coverageInput(input, file(roster), digest, Array(4).fill(item))).rejects.toThrow();
  await expect(coverageInput(input, file(roster), bad, [item])).rejects.toThrow("WRONG_FILE");
  await expect(coverageInput(input, file(roster), digest, [{ ...item, pin: bad }])).rejects.toThrow("WRONG_FILE");
  const request = await coverageInput(input, file(roster), digest, [item]);
  expect(request.files).toEqual([input.raw]);
  expect(request.registers).toEqual([input.scopePin]);
});

async function review() {
  const { raw, input } = await fixture();
  const pin = input.pin, base = { raw, pin, register_pin: input.scopePin };
  const body = { ...base, op: "shift_review" };
  const visible = { "1.1.receipts": 1, "1.1.request": { kind: "refund", value: 1500 },
    "1.1.row1": { value: 1501 }, "1.1.state": { transaction: "rolled_back" } };
  const facts = { ...visible, "1.1.pin": null, "1.1.original": null, "1.1.origin": "O1", "1.1.revision": {}, "1.1.proposal": {} };
  const sheet = { format: "runproof-shift-worksheet/v1", batch_sha256: pin, registered: 2, missing: [2], facts,
    writes_authorized: false as const, cases: [{ case: "Q1", heads: [1] }],
    allowed_findings: ["ROLLBACK_CONFLICT", "RECEIPT_MISMATCH"],
    allowed_status: ["manual_review", "no_effect", "ledger_confirmed", "save_confirmed", "superseded"] };
  const empty = emptyReply(sheet);
  const suggestion = { case: "Q1", status: "manual_review", findings: ["ROLLBACK_CONFLICT"], citations: ["1.1.row1", "1.1.state"] };
  const check = { case: "Q1", matched: false, errors: ["MISSING_CITATION", "MISSING_FINDING"],
    missed: ["RECEIPT_MISMATCH"], uncited: ["1.1.request"] };
  const row = { case: "Q1", suggestion, check, tools: ["shift_transactions", "shift_receipt_positions"] };
  const audit = { ...off, batch_sha256: pin, engine: "offline-rule", pending: 1, missing: [2],
    matched_flags: 0, partial_flags: 1, abstentions: 0, rows: [row] };
  const first = { ...await wrap(body), worksheet: JSON.stringify(sheet), template: JSON.stringify(empty), audit };
  const initial = await checkedAdvice(body, first);
  const follow = { ...base, op: "shift_follow", mode: "all" as const };
  const extra = { facts: visible, limited: false }, bytes = JSON.stringify(extra).length;
  const detail = { limited: false, positions: Object.keys(visible), bytes, observation_sha256: await sum(extra),
    check: { case: "Q1", matched: true, errors: [], missed: [], uncited: [] },
    suggestion: { ...suggestion, findings: sheet.allowed_findings, citations: [...suggestion.citations, "1.1.request"] } };
  const next = { ...row, tools: [...row.tools, "shift_related_facts"], followup: detail };
  const stats = { reads: 1, bytes, mode: "all", positions: 4, silent_holds: [], limited: 0, complete: 1, partial: 0, unsupported: 0 };
  const answer = async (patch: object = {}, rowPatch: object = {}) => {
    const record = JSON.stringify({ ...audit, rows: [{ ...next, ...rowPatch }], followup: stats, ...patch });
    return { ...await wrap(follow), record, record_pin: await sha(record) };
  };
  return { body, first, follow, initial, answer, stats, detail, audit };
}

it("pins the original worksheet, first pass, holds and exact masked window in a second opinion", async () => {
  const { first, body, initial, answer, follow, audit, detail } = await review();
  const result = await checkedFollow(follow, await answer(), initial, []);
  expect(result.audit.followup.complete).toBe(1);
  expect(result.audit.rows[0].check?.matched).toBe(false);
  for (const changed of [{ pending: 0 }, { missing: [] }, { rows: [] }, { partial_flags: 0 }, { engine: "model" }])
    await expect(checkedAdvice(body, { ...first, audit: { ...audit, ...changed } })).rejects.toThrow();
  await expect(checkedAdvice(body, { ...first, template: first.template.replace("Q1", "Q2") })).rejects.toThrow();
  for (const changed of [{ observation_sha256: bad }, { positions: [...detail.positions, "1.1.proposal"] },
    { positions: detail.positions.slice(1) }, { limited: true }, { bytes: 0 }, { suggestion: { ...detail.suggestion, status: "retry" } }]) {
    await expect(checkedFollow(follow, await answer({}, { followup: { ...detail, ...changed } }), initial, [])).rejects.toThrow();
  }
});

it("will not replace first advice, conceal silent holds, mix modes or undercount reads", async () => {
  const { initial, answer, follow, stats } = await review();
  for (const changed of [{ reads: 0 }, { positions: 0 }, { mode: "related" }, { silent_holds: ["Q1"] }, { partial: 1 }])
    await expect(checkedFollow(follow, await answer({ followup: { ...stats, ...changed } }), initial, [])).rejects.toThrow();
  for (const change of [{ suggestion: null }, { check: null }, { tools: ["shift_transactions"] }, { followup: undefined }])
    await expect(checkedFollow(follow, await answer({}, change), initial, [])).rejects.toThrow();
  for (const patch of [{ pending: 0 }, { writes_authorized: true }, { missing: [] }, { provider_requests: 1 }])
    await expect(checkedFollow(follow, await answer(patch), initial, [])).rejects.toThrow();
});

it("keeps a graded reply tied to the source inventory and its actual omissions", async () => {
  const { first, body } = await review();
  const reply = first.template, reply_pin = await sha(reply);
  const grading = { ...body, op: "shift_grade", reply, reply_pin };
  const grade = { ...off, inventory_status: "INCOMPLETE", pending: 1, missing: [2], batch_sha256: body.pin,
    results: [{ case: "Q1", matched: false, errors: ["MISSING_ANSWER"] }], matched: false, reply_sha256: reply_pin };
  const answer = { ...await wrap(grading), file_sha256: reply_pin, grade };
  expect(await checkedGrade(grading, answer)).toEqual(grade);
  for (const patch of [{ pending: 0 }, { missing: [] }, { inventory_status: "CHECKED" }, { matched: true }, { results: [] }])
    await expect(checkedGrade(grading, { ...answer, grade: { ...grade, ...patch } })).rejects.toThrow();
});

it("distinguishes references to a different request from two tickets for the same one", async () => {
  const batch = JSON.parse((await fixture()).raw);
  batch.report.cases[0].slots = [1, 4];
  batch.report.cases[0].findings = [
    { code: "ROLLBACK_CONFLICT", at: ["1.1.state", "1.1.row1"] },
    { code: "REUSED_RECEIPT", at: ["4.1.row1", "3.1.row1"] },
  ];
  const check = { case: "Q1", matched: false, errors: ["MISSING_CITATION"],
    uncited: ["1.1.row1", "3.1.row1", "4.1.row1"] };
  const added = ["ROLLBACK_CONFLICT"];
  expect(followTarget(batch, check, added)).toEqual({ shared: true, code: "REUSED_RECEIPT" });
  expect(followTarget(batch, { ...check, uncited: ["4.1.row1"] })).toEqual({ shared: false, code: "REUSED_RECEIPT" });
  expect(followTarget(batch, { ...check, uncited: [] }, added)).toEqual({ shared: false, code: added[0] });
  expect(followTarget(batch, { ...check, uncited: [], missed: ["REUSED_RECEIPT"] }, added))
    .toEqual({ shared: false, code: "REUSED_RECEIPT" });
});
