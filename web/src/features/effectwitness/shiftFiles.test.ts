import { expect, it } from "vitest";
import { sha } from "./inquiryTicket";
import { checkedAdvice, checkedGrade, checkedShift, input, maxBatch, pinned, previewFiles, readText, requestText, type ShiftInput } from "./shiftFiles";
import { locateSavedInputs, splitRecordFormat } from "./shiftResumeFiles";
import { custodianNote } from "./shiftCustodian";
import { complete, emptyReply, pointsFor, readSheet, restoreDraft, selectFact, type Worksheet } from "./worksheetModel";

const sample = (id: string) => ({ format: "runproof-handoff/v1", entries: [{
  source: { request: { id, kind: "refund" } }, handoff: { next: ["review_proposal"] },
  report: { steps: [], assessment: { writes_authorized: false } },
}] });
const one = sample("R-ONE"), two = sample("R-TWO");
const packet = JSON.stringify(one);
const send = { op: "shift_send", files: [packet] };
const file = (s: string) => new Blob([s]) as File;
const base = { status: "RECOMPUTED", writes_authorized: false, issuer_verified: false, provider_requests: 0 };

it("routes the requested material and exposes the registered original digest only to its custodian", () => {
  const l = (_zh: string, en: string) => en;
  const common = { name: "Q7", slot: 7, ticketPin: "a".repeat(64), orderPin: "b".repeat(64), originalPin: "c".repeat(64) };
  const note = (kind: "receipts" | "original" | "state", domain: "refund" | "config") => custodianNote({
    ...common, domain, need: { kind, at: ["7.2." + (kind === "receipts" ? "row1" : kind)] },
  }, l);
  const refund = note("receipts", "refund");
  expect(refund.contact).toBe("ledger");
  expect(refund.text).toContain("request ID, order and amount");
  expect(refund.text).toContain("7.2.row1");
  expect(refund.text).toContain(common.ticketPin);
  expect(refund.text).toContain(common.orderPin);
  expect(refund.text).not.toContain(common.originalPin);
  const config = note("receipts", "config");
  expect(config.contact).toBe("system");
  expect(config.text).toContain("target and version");
  expect(config.text).not.toContain(common.originalPin);
  expect(note("state", "refund").contact).toBe("system");
  const original = note("original", "refund");
  expect(original.contact).toBe("handoff");
  expect(original.text).toContain("Registered original SHA-256 " + common.originalPin);
});

async function response(body: ShiftInput, selected = one) {
  const register = { format: "runproof-shift-register/v1", tickets: [await sha(JSON.stringify(selected))] };
  const key = "refund:" + selected.entries[0].source.request.id;
  const batch = JSON.stringify({ format: "runproof-shift/v1", register, packets: [selected],
    report: { status: "CHECKED", missing: [], pending: 0, scope: "REGISTERED_TICKETS_ONLY",
      cases: [{ slots: [1], heads: [1], key, status: "ledger_confirmed", findings: [], support: ["1.1.state"], next: [] }],
      writes_authorized: false, new_model_execution: false, issuer_verified: false } });
  return { ...base, batch, register_pin: await sha(JSON.stringify(register)), pin: await sha(batch),
    request_sha256: await sha(requestText(body)), changes: null, copies_ignored: 0 };
}

it("binds the register, each recovered ticket and the initial selection", async () => {
  const result = await response(send);
  const received = await checkedShift(send, result);
  expect(JSON.stringify(received.packets[0])).toEqual(packet);
  await expect(checkedShift(send, await response(send, two))).rejects.toThrow("UNRELATED");
  for (const patch of [{ register_pin: "a".repeat(64) }, { request_sha256: "0".repeat(64) },
    { pin: "0".repeat(64) }, { writes_authorized: true }, { issuer_verified: true }, { provider_requests: 1 }]) {
    await expect(checkedShift(send, { ...result, ...patch })).rejects.toThrow("UNRELATED");
  }
});

it("rejects an omitted file or a premature clearance even after the wrapper is recomputed", async () => {
  const result = await response(send);
  for (const edit of ["missing", "pending", "slots", "scope", "authority"]) {
    const altered = JSON.parse(result.batch);
    if (edit === "missing") altered.packets[0] = null;
    if (edit === "pending") altered.report.pending = 1;
    if (edit === "slots") altered.report.cases.push(altered.report.cases[0]);
    if (edit === "scope") altered.report.cases[0].key = "config:R-ONE";
    if (edit === "authority") altered.report.writes_authorized = true;
    const batch = JSON.stringify(altered);
    await expect(checkedShift(send, { ...result, batch, pin: await sha(batch) })).rejects.toThrow();
  }
});

it("never accepts a stale result after selecting another batch or on a different operation", async () => {
  const initial = await response(send);
  const first = await checkedShift(send, initial);
  const body = { op: "shift_check", ...pinned(first) };
  expect((await checkedShift(body, await response(body))).pin).toEqual(initial.pin);
  await expect(checkedShift(body, initial)).rejects.toThrow("UNRELATED");
  await expect(checkedShift(body, await response(body, two))).rejects.toThrow("UNRELATED");
  await expect(checkedShift({ ...body, op: "shift_supply" }, await response(body))).rejects.toThrow();
  await expect(checkedShift(send, { status: "REJECTED", reason: "OFFLINE_ONLY" })).rejects.toThrow("OFFLINE_ONLY");
});

it("checks size before reading and preserves BOMs when comparing the original file", async () => {
  const pin = await sha(packet);
  await expect(readText(file("\ufeff" + packet), 4096, pin)).rejects.toThrow("WRONG_FILE");
  await expect(readText(file(packet), 4)).rejects.toThrow("FILE_SIZE");
  const replaced = Object.assign(file(packet), {
    arrayBuffer: async () => { throw new DOMException("File replaced", "NotReadableError"); },
  });
  await expect(readText(replaced, 4096, pin)).rejects.toThrow("FILE_UNREADABLE");
  await expect(input("send", null, Array(25).fill(file(packet)), undefined, "", "")).rejects.toThrow("TOO_MANY_FILES");
  await expect(input("send", null, [file("A".repeat(163841))], undefined, "", "")).rejects.toThrow("TICKET_SET_TOO_LARGE");
  expect(await input("send", null, [file(packet)], undefined, "", "")).toEqual(send);
  await expect(input("check", null, [], file(packet), "0".repeat(64), "")).rejects.toThrow("WRONG_FILE");
});

it("locates an unregistered selection without transmitting a filename or accepting a stale scope", async () => {
  const batch = await checkedShift(send, await response(send));
  const files = [file(packet), file(JSON.stringify(two)), file(packet)];
  const source = file(JSON.stringify(batch.register));
  const matches = await previewFiles(files, "receive", null, source, batch.scopePin);
  expect(matches.map(m => [m.position, m.duplicate, m.unlisted])).toEqual([[1, false, false], [0, false, true], [1, true, false]]);
  await expect(previewFiles(files, "receive", null, source, batch.pin)).rejects.toThrow("WRONG_FILE");
  expect((await previewFiles(files, "extend", batch))[1].unlisted).toBe(false);
  expect((await previewFiles(files, "supply", batch))[0].duplicate).toBe(true);
  expect((await input("receive", null, files, source, "", batch.scopePin)).files).toEqual([packet, JSON.stringify(two), packet]);
});

const scope = { batch: "1".repeat(64), register: "2".repeat(64), request: "3".repeat(64) };
async function checkpoint(contents: string) {
  return { format: splitRecordFormat, request_sha256: scope.request,
    batches: [{ batch: scope.batch, register: scope.register }, { batch: await sha(contents) }] };
}

it("finds a saved record and supplement by bytes among same-name files and copies", async () => {
  const raw = JSON.stringify(await checkpoint(packet));
  const record = new File([raw], "split.json");
  const supplement = new File([packet], "supplement.json");
  const files = [new File([JSON.stringify(two)], "supplement.json"), new File(["{}"], "split.json"),
    supplement, record, new File([raw], "copy.json")];
  const found = await locateSavedInputs(files, await sha(raw), scope, new AbortController().signal);
  expect(found?.record?.file).toBe(record);
  expect(found?.supplement?.file).toBe(supplement);
  expect(found).toMatchObject({ record: { copies: 2 }, supplement: { copies: 1 }, other: 2, unreadable: 0 });
});

it("only gives a supplement digest after matching the independently supplied record for this scope", async () => {
  const old = await checkpoint(packet), raw = JSON.stringify(old), expected = await sha(raw);
  const unreadable = Object.assign(file(raw), { arrayBuffer: async () => { throw Error("File disappeared"); } });
  const noRecord = await locateSavedInputs([file(JSON.stringify(two)), unreadable], expected, scope, new AbortController().signal);
  expect(noRecord).toMatchObject({ record: undefined, other: 1, unreadable: 1 });
  expect(noRecord?.supplementPin).toBeUndefined();
  const noSupplement = await locateSavedInputs([file(raw), file(JSON.stringify(two))], expected, scope, new AbortController().signal);
  expect(noSupplement).toMatchObject({ supplement: undefined, supplementPin: old.batches[1].batch, other: 1 });
  for (const current of [{ ...scope, batch: "a".repeat(64) }, { ...scope, request: "a".repeat(64) }]) {
    const mismatch = await locateSavedInputs([file(raw), file(packet)], expected, current, new AbortController().signal);
    expect(mismatch?.badRecord).toBe("scope");
    expect(mismatch?.supplementPin).toBeUndefined();
  }
  const brokenRecord = JSON.stringify({ ...old, batches: [old.batches[0], null] });
  expect((await locateSavedInputs([file(brokenRecord)], await sha(brokenRecord), scope, new AbortController().signal))
    ?.badRecord).toBe("format");
});

it("keeps the verifier's supplement size limit even for a digest match", async () => {
  const large = "a".repeat(maxBatch + 1);
  const raw = JSON.stringify(await checkpoint(large));
  const found = await locateSavedInputs([file(large), file(raw)], await sha(raw), scope, new AbortController().signal);
  expect(found).toMatchObject({ supplementTooLarge: true, supplement: undefined, other: 0 });
});

it("discards an in-flight match when the candidate selection changes", async () => {
  const raw = JSON.stringify(await checkpoint(packet));
  const task = new AbortController();
  const slow = Object.assign(file(raw), {
    arrayBuffer: async () => {
      task.abort();
      return new TextEncoder().encode(raw).buffer;
    },
  });
  let readSecond = false;
  const unread = Object.assign(file(packet), {
    arrayBuffer: async () => {
      readSecond = true;
      return new ArrayBuffer(0);
    },
  });
  expect(await locateSavedInputs([slow, unread], await sha(raw), scope, task.signal)).toBeUndefined();
  expect(readSecond).toBe(false);
});

it("keeps masked worksheets, answers and advice bound to their own batch", async () => {
  const first = await checkedShift(send, await response(send));
  const body = { op: "shift_review", ...pinned(first) };
  const data = await response(body);
  const result = { ...data, worksheet: JSON.stringify({ format: "runproof-shift-worksheet/v1",
    writes_authorized: false, batch_sha256: first.pin }), template: JSON.stringify({
    format: "runproof-shift-reply/v1", batch_sha256: first.pin }), audit: { ...base, batch_sha256: first.pin } };
  await expect(checkedAdvice(body, { ...result, audit: { ...result.audit, batch_sha256: "0".repeat(64) } })).rejects.toThrow();
  await expect(checkedAdvice(body, { ...result, template: "{}" })).rejects.toThrow();
  const grading = { ...body, op: "shift_grade", reply: "{}", reply_pin: await sha("{}") };
  const receipt = { ...await response(grading), file_sha256: grading.reply_pin,
    grade: { ...base, batch_sha256: first.pin } };
  await expect(checkedGrade(grading, { ...receipt, file_sha256: first.pin })).rejects.toThrow();
  await expect(checkedGrade(grading, { ...receipt, grade: { ...receipt.grade, writes_authorized: true } })).rejects.toThrow();
});

function worksheet(): Worksheet {
  const facts: Record<string, unknown> = {};
  for (const id of [1, 3]) {
    const p = id + ".1.";
    for (const key of ["state", "receipts", "original", "pin", "origin", "revision", "proposal"]) facts[p + key] = null;
    facts[p + "request"] = { kind: "refund", id: "R" + id };
    facts[p + "row1"] = { ref: "V1" };
  }
  return { format: "runproof-shift-worksheet/v1", batch_sha256: "f".repeat(64), registered: 3, missing: [2],
    cases: [{ case: "Q1", heads: [1] }, { case: "Q3", heads: [3] }], facts, writes_authorized: false,
    allowed_status: ["manual_review", "no_effect", "ledger_confirmed", "save_confirmed", "superseded"],
    allowed_findings: ["REUSED_RECEIPT"] };
}

it("checks worksheet ownership, masked fields, missing slots and the allowed action vocabulary", () => {
  const sheet = worksheet();
  expect(readSheet(JSON.stringify(sheet))).toEqual(sheet);
  for (const invalid of [{ writes_authorized: true }, { missing: [3] }, { missing: [true] },
    { allowed_status: ["retry", ...sheet.allowed_status.slice(1)] }, { facts: { ...sheet.facts, "1.1.row0": {} } },
    { cases: [sheet.cases[0], sheet.cases[0]] }, { facts: { ...sheet.facts, "1.2.state": null } }]) {
    expect(() => readSheet(JSON.stringify({ ...sheet, ...invalid }))).toThrow();
  }
  expect(() => readSheet('{"format":"fake",' + JSON.stringify(sheet).slice(1))).toThrow();
});

it("includes cross-ticket receipts only on demand and keeps the typed draft", () => {
  const sheet = worksheet();
  const row = sheet.cases[0];
  expect(pointsFor(sheet, row, false)).not.toContain("3.1.row1");
  expect(pointsFor(sheet, row, true)).toContain("3.1.row1");
  expect(pointsFor(sheet, row, true)).not.toContain("3.1.state");
  sheet.facts["3.1.state"] = { id: "R1" };
  expect(pointsFor(sheet, row, true)).toContain("3.1.state");
  sheet.facts["3.1.request"] = { id: "R3", kind: "config" };
  expect(pointsFor(sheet, row, true)).not.toContain("3.1.state");
  const reply = emptyReply(sheet);
  const answer = reply.answers[0];
  answer.status = "manual_review";
  answer.citations = selectFact(["1.1.row1"], "3.1.row1");
  expect(complete(answer)).toBe(false);
  answer.findings = ["REUSED_RECEIPT"];
  expect(complete(answer)).toBe(true);
  expect(restoreDraft(sheet, JSON.stringify(reply))).toEqual(reply);
  expect(selectFact(answer.citations, "1.1.row1")).toEqual(["3.1.row1"]);
});

it("refuses a draft from before a supplement, forged authority or citations to unavailable positions", () => {
  const sheet = worksheet();
  const reply = emptyReply(sheet);
  expect(() => restoreDraft(sheet, JSON.stringify({ ...reply, missing: [] }))).toThrow("STALE_REPLY");
  expect(() => restoreDraft(sheet, JSON.stringify({ ...reply, writes_authorized: true }))).toThrow();
  reply.answers[0].status = "retry";
  expect(() => restoreDraft(sheet, JSON.stringify(reply))).toThrow();
  reply.answers[0].status = "manual_review";
  reply.answers[0].citations = ["2.1.row1"];
  expect(() => restoreDraft(sheet, JSON.stringify(reply))).toThrow();
});
