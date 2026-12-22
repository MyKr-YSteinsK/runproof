import { expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareSessions, holdActions, locateOriginals, openSessionReview, sessionCheckCommand } from "./sessionReview";
import { groupPreview, openSessionScope, previewCoverage } from "./sessionScope";
import { receiveSessionFolder, restoreCommand } from "./sessionFolderModel";
import { batchCommand, batchProgress, compareProgress, openProgress, previewContribution } from "./sessionBatchModel";
import { blankSheet, changes, previewAnswer, regressionCommand, sessionDecisions } from "./sessionRegressionModel";
import { examCommand, examInputs, feedbackCommand, previewSuite, readSuite, suiteCommand, transferCommand } from "./sessionSuiteModel";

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

const registered = { session_id: session, owner_id: "1".repeat(32), record_sha256: "b".repeat(64) };

async function folderSample() {
  const hash = async (file: File) => evidenceSha256(await file.arrayBuffer());
  const raw = new File(["reading"], "读回 1.json");
  const proof = new File(["proof"], "w.json");
  const list = sample();
  for (const op of list.records[0].operations) op.readings[0].sha256 = await hash(raw);
  list.records[0].witness_sha256 = await hash(proof);
  const updated = new File([encode(list)], "before.json");
  list.records[0].blockers = ["MISSING_INVESTIGATION"];
  list.manual_count = 2;
  for (const op of list.records[0].operations) {
    op.readings = [];
    op.manual = true;
  }
  const before = new File([encode(list)], "review.json");
  const assignment = new File([encode({ schema: "runproof.session-scope/v1", records: [registered] })], "range.json");
  const pins = "before=" + await hash(before) + " review=" + await hash(updated) + " scope=" + await hash(assignment);
  return { pins, files: [raw, assignment, before, proof, updated], hash };
}

it("assigns the supplement roles by the independent digest line even when filenames are swapped", async () => {
  const { pins, files } = await folderSample();
  const result = await receiveSessionFolder(files, pins);
  if (!result.ok) throw Error(JSON.stringify(result.problems));
  expect([result.before.name, result.after.name, result.found.size]).toEqual(["review.json", "before.json", 2]);
  expect(compareSessions(result.before.value, result.after.value).pending).toBe(1);
  expect(previewCoverage(result.scope.value, result.before.value, result.after.value).count).toBe(1);
});

it("lists the missing digest alongside the unlisted or duplicate file without issuing a command", async () => {
  const { pins, files, hash } = await folderSample();
  const missing = { reason: "missing", hash: await hash(files[0]), role: "investigation" };
  const rest = files.slice(1);
  expect(await receiveSessionFolder(rest, pins)).toMatchObject({ ok: false, problems: [missing] });
  const mixed = new File(["other"], files[0].name);
  expect(await receiveSessionFolder([...rest, mixed], pins)).toMatchObject({ ok: false,
    problems: [{ reason: "extra", hash: await hash(mixed), name: mixed.name }, missing] });
  expect(await receiveSessionFolder([...files, new File([files[0]], "other.json")], pins)).toMatchObject({
    ok: false, problems: [{ reason: "duplicate" }],
  });
});

it("exports only ordered missing pins and their roles, with shared sources listed once", async () => {
  const { pins, files, hash } = await folderSample();
  const extra = new File(["unrelated customer data"], "private customer.json");
  const rest = [files[4], extra, files[1], files[2]];
  const result = await receiveSessionFolder(rest, pins.toUpperCase());
  if (result.ok || !result.request) throw Error("Request missing");
  const request = result.request;
  const missing = [
    { role: "investigation", version: "review", sha256: await hash(files[0]) },
    { role: "witness", version: "both", sha256: await hash(files[3]) },
  ].sort((a, b) => a.sha256 < b.sha256 ? -1 : 1);
  const expected = { schema: "runproof.session-resend/v1", before: await hash(files[2]),
    review: await hash(files[4]), scope: await hash(files[1]), missing };
  expect(new TextDecoder().decode(request.bytes)).toBe(encode(expected));
  expect(request.hash).toBe(await evidenceSha256(request.bytes));
  const reverse = await receiveSessionFolder([...rest].reverse(), pins);
  expect(reverse).toMatchObject({ ok: false, request: { hash: request.hash } });
  for (const zh of [true, false]) {
    const command = restoreCommand(request, zh);
    expect(command).toContain(pins);
    expect(command).toContain(request.hash);
    expect(command).not.toContain(extra.name);
    expect(command).not.toContain(await hash(extra));
  }
});

it("never offers a resend request for ambiguous files, only extras, or a wrong registration", async () => {
  const { pins, files, hash } = await folderSample();
  const extra = new File(["other"], "extra.json");
  for (const selection of [[...files, extra], files.slice(2), [...files.slice(1), new File([files[3]], "copy.json")]]) {
    const result = await receiveSessionFolder(selection, pins);
    expect(result.ok).toBe(false);
    expect(result).not.toHaveProperty("request.hash");
  }
  const result = await receiveSessionFolder(files.slice(1), pins.replace(await hash(files[1]), pin));
  expect(result).not.toHaveProperty("request.hash");
});

async function regressionFixture() {
  const { pins, files } = await folderSample();
  const result = await receiveSessionFolder(files, pins);
  if (!result.ok) throw Error("Missing folder");
  return sessionDecisions(result.before.value, result.after.value, result.scope.value);
}

async function suiteFixture() {
  const { files } = await folderSample();
  const sheet = await regressionFixture();
  const { before, review, scope } = sheet;
  const cases = [{ id: "case1", before, review, scope }];
  const registry = new File([encode({ schema: "runproof.session-suite/v1", cases })], "suite.json");
  const hash = await evidenceSha256(await registry.arrayBuffer());
  function at(file: File, dir: string) {
    return Object.defineProperty(file, "webkitRelativePath", { value: "test/" + dir + "/" + file.name });
  }
  const answer = (version: string, reply: unknown) => at(new File([encode(reply)], "case1.json"), "answers/" + version);
  return { registry, hash, cases, sheet, answer, originals: files.map(f => at(f, "evidence/case1")) };
}

it("counts absent versions and isolates missing evidence without inventing fixes", async () => {
  const { registry, hash, answer, originals, sheet } = await suiteFixture();
  const wrong = structuredClone(sheet);
  wrong.operations.forEach(row => { row.manual = !row.manual; });
  const files = [...originals, answer("a", wrong), answer("c", sheet), answer("d", {})];
  const result = await previewSuite(registry, hash, "a b c d", files);
  expect(result.rows[0].cells.map(c => c.status)).toEqual(["DIFFERENCES", "MISSING_ANSWER", "MATCH", "INVALID_ANSWER"]);
  expect(result.rows[0].hold).toBe(true);
  expect(result.totals[2].compared).toBe(0);
  expect(result.rows[0].cells[2].delta).toBeUndefined();
  const broken = await previewSuite(registry, hash, "a b c d", files.slice(1));
  expect(broken.rows[0].cells.every(c => c.status === "INVALID_EVIDENCE")).toBe(true);
  expect(broken.rows[0].hold).toBeUndefined();
});

it("pins named whole replies in version order without interpolating paths or accepting cross-version names", async () => {
  const { registry, hash } = await suiteFixture();
  const v1 = new File(["one"], "v1.json"), v2 = new File(["two"], "v2.json");
  const inputs = await examInputs(registry, hash.toUpperCase(), "v2 v1", [v1, v2]);
  const command = examCommand(inputs, true)!;
  expect(command).toContain("grade $suite '" + hash + "'");
  expect(command).toContain("--reply v2 $reply0 '" + await evidenceSha256(await v2.arrayBuffer()) + "'");
  expect(command).toContain("--reply v1 $reply1 '" + await evidenceSha256(await v1.arrayBuffer()) + "'");
  expect(examCommand({ ...inputs, replies: [{ version: "v1;exit", hash }] }, false)).toBeUndefined();
  for (const files of [[v2], [v1, v1], [v1, new File(["bad"], "v2';exit.json")],
    [v1, new File([], "v2.json")], [v1, new File([new Uint8Array(524289)], "v2.json")]]) {
    await expect(examInputs(registry, hash, "v1 v2", files)).rejects.toThrow("REPLIES");
  }
});

it("keeps the first reply and revision distinct and requires the issued feedback digest", async () => {
  const { registry, hash } = await suiteFixture();
  const a = new File(["first"], "old.json"), b = new File(["second"], "new.json");
  const first = await examInputs(registry, hash, "old", [a]);
  const feedback = feedbackCommand(first, false)!;
  expect(feedback).toContain("session_feedback issue");
  expect(feedback).toContain("--first $first '" + first.replies[0].hash + "'");
  expect(feedback).not.toContain("--revision");
  const pair = await examInputs(registry, hash, "old new", [b, a]);
  expect(feedbackCommand(pair, true)).toBeUndefined();
  const pin = "cd".repeat(32);
  const retest = feedbackCommand(pair, true, pin.toUpperCase())!;
  expect(retest).toContain("session_feedback retest");
  expect(retest).toContain("--first $first '" + first.replies[0].hash + "'");
  expect(retest).toContain("--feedback $feedback '" + pin + "' --revision $revision '" + pair.replies[1].hash + "'");
});

it("rejects unbound versions, invalid digests and extra replies in feedback commands", async () => {
  const { registry, hash } = await suiteFixture();
  const one = await examInputs(registry, hash, "first", [new File(["a"], "first.json")]);
  const row = one.replies[0];
  for (const replies of [[], [row, row], [row, row, row], [{ ...row, version: "x';exit" }], [{ ...row, hash: "bad" }]]) {
    expect(feedbackCommand({ ...one, replies }, false, hash)).toBeUndefined();
  }
  const pair = { ...one, replies: [row, { ...row, version: "new" }] };
  expect(feedbackCommand(pair, false, hash + "';exit")).toBeUndefined();
});

it("pins both exam registries and replies, keeping feedback tied to the corrected attempt", async () => {
  const { registry, hash } = await suiteFixture();
  const a = new File(["a"], "a.json"), b = new File(["b"], "b.json");
  const first = await examInputs(registry, hash, "a", [a]);
  const pair = await examInputs(registry, hash, "a b", [b, a]);
  const later = "cd".repeat(32), answer = "ef".repeat(32), notice = "aa".repeat(32);
  const direct = transferCommand(first, false, later, answer, "")!;
  expect(direct).toContain("--base $suite '" + hash + "' $evidence --first $first '" + first.replies[0].hash + "'");
  expect(direct).toContain("--later $later '" + later + "' $sources --answer $answer '" + answer + "'");
  expect(direct).not.toContain("--revision");
  expect(transferCommand(pair, true, later, answer, "")).toBeUndefined();
  expect(transferCommand(pair, true, later, answer, notice.toUpperCase())).toContain(
    "--feedback $feedback '" + notice + "' --revision $revision '" + pair.replies[1].hash + "'");
});

it("clears the comparison command when a pin or an attempt is unusable", async () => {
  const { registry, hash } = await suiteFixture();
  const exam = await examInputs(registry, hash, "a", [new File(["a"], "a.json")]);
  expect(transferCommand(exam, true, hash, hash + "';exit", "")).toBeUndefined();
  expect(transferCommand(exam, true, "", hash, "")).toBeUndefined();
  expect(transferCommand({ ...exam, replies: [] }, true, hash, hash, "")).toBeUndefined();
  expect(transferCommand({ ...exam, replies: [{ version: "x';exit", hash }] }, true, hash, hash, "")).toBeUndefined();
});

it("prepares a blank exam without collecting existing answers or original names", async () => {
  const { registry, hash } = await suiteFixture();
  const inputs = await examInputs(registry, hash, "", []);
  expect(examCommand(inputs, false)).toContain("prepare $suite '" + hash + "' $evidence --output $output");
  expect(examCommand(inputs, false)).not.toContain("--reply");
  await expect(examInputs(registry, "a".repeat(64), "", [])).rejects.toThrow("REGISTRY");
});

it("binds an ordered suite command to exact answer bytes and shows new and fixed findings", async () => {
  const { registry, hash, answer, originals, sheet } = await suiteFixture();
  const wrong = structuredClone(sheet);
  wrong.group.manual = !wrong.group.manual;
  const files = [...originals, answer("a", sheet), answer("b", wrong), answer("c", sheet)];
  const result = await previewSuite(registry, hash, "a b c", files);
  expect(result.totals[1].introduced).toBe(1);
  expect(result.totals[2].resolved).toBe(1);
  const reversed = await previewSuite(registry, hash, "b a c", files);
  expect(reversed.inventory).not.toBe(result.inventory);
  for (const zh of [true, false]) {
    expect(suiteCommand(result, zh)).toContain("--versions a b c --inventory '" + result.inventory + "'");
    expect(suiteCommand({ ...result, inventory: "';" }, zh)).toBeUndefined();
  }
});

it("rejects unregistered answers, duplicate cases and unsafe or ambiguous labels", async () => {
  const { registry, hash, answer, originals, sheet, cases } = await suiteFixture();
  await expect(previewSuite(registry, hash, "a", [...originals, answer("b", sheet)])).rejects.toThrow("LAYOUT");
  await expect(readSuite(registry, pin)).rejects.toThrow();
  for (const order of ["a a", "..", "x';", "nul", "a b c d e f g h i j k l m"]) {
    await expect(previewSuite(registry, hash, order, originals)).rejects.toThrow("VERSIONS");
  }
  for (const id of ["case1", "alias", "../x", "con"]) {
    const invalid = new Blob([encode({ schema: "runproof.session-suite/v1", cases: [...cases, { ...cases[0], id }] })]);
    await expect(readSuite(invalid, await evidenceSha256(await invalid.arrayBuffer()))).rejects.toThrow();
  }
});

it("keeps version findings tied to individual operations when hold totals stay the same", async () => {
  const sheet = await regressionFixture();
  expect(sheet.group).toEqual({ manual: true, reasons: ["OPERATION_HOLDS"] });
  const answer = structuredClone(sheet);
  answer.operations.reverse();
  for (const row of answer.operations) row.manual = !row.manual;
  const first = await previewAnswer(new File([encode(answer)], "agent.json"), sheet);
  expect(first.count).toBe(1);
  expect(first.issues.map(i => i.code).sort()).toEqual(["EXTRA_HOLD", "MISSED_HOLD"]);
  const correct = await previewAnswer(new File([JSON.stringify(sheet, null, 2)], "fixed.json"), sheet);
  expect(changes(first, correct)).toEqual({ introduced: [], resolved: first.issues });
  expect(correct.count).toBe(1);
  answer.operations = sheet.operations;
  answer.group = { manual: false, reasons: ["SCOPE_INCOMPLETE"] };
  const group = await previewAnswer(new File([encode(answer)], "group.json"), sheet);
  expect(group.issues.map(i => i.operation)).toEqual(["GROUP", "GROUP", "GROUP"]);
  expect(changes(correct, group).introduced.map(i => i.code)).toEqual(["MISSED_HOLD", "MISSING_REASON", "EXTRA_REASON"]);
});

it("withholds decisions from templates and rejects wrong cases, incomplete rows and duplicate keys", async () => {
  const sheet = await regressionFixture();
  const blank = new TextDecoder().decode(blankSheet(sheet));
  expect(blank).not.toContain("CHECK_TARGET");
  expect(JSON.parse(blank).group).toEqual({ manual: null, reasons: [] });
  const row = sheet.operations[0];
  for (const text of [blank, encode({ ...sheet, review: pin }), encode({ ...sheet, operations: [row, row] }),
    encode({ ...sheet, operations: [row] }), encode({ ...sheet, other: true }),
    encode({ ...sheet, group: { manual: true, reasons: ["OPERATION_HOLDS", "OPERATION_HOLDS"] } }),
    encode({ ...sheet, group: { manual: true, reasons: ["GRANT"] } }),
    encode(sheet).replace("{", '{"scope":"other",'), encode(sheet).replace('"manual":', '"manual":true,"manual":')]) {
    await expect(previewAnswer(new File([text], "reply.json"), sheet)).rejects.toThrow();
  }
});

it("pins answer bytes in order and never puts a supplied filename into the command", async () => {
  const sheet = await regressionFixture();
  const a = await previewAnswer(new File([encode(sheet)], "unsafe';.json"), sheet);
  const b = await previewAnswer(new File([JSON.stringify(sheet)], "new.json"), sheet);
  for (const zh of [false, true]) {
    const command = regressionCommand(sheet, [a, b], zh);
    expect(command).toContain("--answer $file1 '" + a.hash + "' --answer $file2 '" + b.hash + "'");
    expect(command).not.toContain("unsafe");
    expect(regressionCommand(sheet, [], zh)).toContain("--record $file1");
    expect(regressionCommand(sheet, Array(13).fill(a), zh)).toBeUndefined();
    expect(regressionCommand(sheet, [{ ...a, hash: "';" }], zh)).toBeUndefined();
  }
});

async function splitHandoff() {
  const { pins, files, hash } = await folderSample();
  const incoming = await receiveSessionFolder([files[1], files[2], files[4]], pins);
  if (incoming.ok || !incoming.request) throw new Error("Expected a missing-file request");
  const request = incoming.request;
  async function batch(items: File[], anchor = request.hash) {
    const originals = (await Promise.all(items.map(hash))).sort();
    const file = new File([encode({ schema: "runproof.session-contribution/v1", request_sha256: anchor, originals })], "batch.json");
    return { files: [...items, file], pin: await hash(file), originals };
  }
  return { request, batch, a: files[0], b: files[3] };
}

async function progressFixture() {
  const { request, batch, a, b } = await splitHandoff();
  const first = await batch([a]), second = await batch([b]);
  const row = { batch_sha256: first.pin, added: first.originals, duplicates: [] };
  const receipt = { schema: "runproof.session-collection/v1", request_sha256: request.hash, requested: 2, received: 1,
    status: "COLLECTING", batches: [row, { ...row, added: [], duplicates: row.added }],
    remaining: request.missing.filter(item => second.originals.includes(item.sha256)) };
  const file = new File([encode(receipt)], "prior.json");
  return { request, first, second, receipt, file, digest: await evidenceSha256(await file.arrayBuffer()) };
}

it("compares unique files across shifts even with repacking or no current batches", async () => {
  const { request, first, second, file, digest } = await progressFixture();
  const prior = await openProgress(file, digest.toUpperCase(), request);
  const zero = compareProgress(request, prior.batches, []);
  expect(zero.absent.map(item => item.sha256)).toEqual(first.originals);
  expect(zero.missing.map(item => item.sha256)).toEqual(second.originals);
  expect(zero.absentBatches).toEqual([first.pin]);
  const swapped = compareProgress(request, prior.batches, [second, second]);
  expect(swapped.added).toEqual(zero.missing);
  expect(swapped.absent).toEqual(zero.absent);
  expect(swapped.newBatches).toEqual([second.pin]);
  const regrouped = compareProgress(request, [first, second], [{ pin, originals: [...first.originals, ...second.originals] }]);
  expect(regrouped.retained).toEqual(request.missing);
  expect(regrouped.absent).toEqual([]);
  expect(regrouped.absentBatches).toHaveLength(2);
});

it("rebuilds the old receipt including counters, repeated files, request and manifest pins", async () => {
  const { request, receipt, file } = await progressFixture();
  const row = receipt.batches[0];
  await expect(openProgress(file, pin, request)).rejects.toThrow();
  for (const data of [encode({ ...receipt, status: "READY_TO_REBUILD" }), encode({ ...receipt, received: 2 }),
    encode({ ...receipt, request_sha256: pin }), encode({ ...receipt, remaining: [] }),
    encode({ ...receipt, batches: [row, row] }), encode({ ...receipt, batches: [{ ...row, batch_sha256: pin }] }),
    encode({ ...receipt, batches: Array(33).fill(row) }), encode(receipt).replace("{", '{"received":1,'),
    "\uFEFF" + encode(receipt), encode(receipt) + " ", "a".repeat(131073)]) {
    const bad = new Blob([data]);
    await expect(openProgress(bad, await evidenceSha256(await bad.arrayBuffer()), request)).rejects.toThrow();
  }
});

it("keeps previous records out of restore and prompts for new progress separately", async () => {
  const { request, first, second, digest } = await progressFixture();
  for (const zh of [true, false]) {
    const command = batchCommand(request, [], zh, false, digest, true);
    expect(command).toContain("--previous $previousFile '" + digest + "'");
    expect(command).toContain("--output $currentFile");
    expect(command).not.toContain("--batch");
    expect(batchCommand(request, [], zh, false)).toBeUndefined();
    expect(batchCommand(request, [first, second], zh, true, digest)).toBeUndefined();
    expect(batchCommand(request, [first], zh, false, "';")).toBeUndefined();
  }
});

it("matches pinned partial replies in either order without counting repeated originals twice", async () => {
  const { request, batch, a, b } = await splitHandoff();
  const one = await batch([a]), two = await batch([b]), overlap = await batch([b, a]);
  for (const part of [one, two, overlap]) {
    expect(await previewContribution([...part.files].reverse(), part.pin.toUpperCase(), request))
      .toEqual({ batch: { pin: part.pin, originals: part.originals } });
  }
  const partial = batchProgress(request, [one, one]);
  expect(partial.count).toBe(1);
  expect(partial.rows[1].duplicates).toEqual(one.originals);
  expect(partial.remaining.map(entry => entry.sha256)).toEqual(two.originals);
  expect(batchProgress(request, [one, overlap]).rows[1].added).toEqual(two.originals);
  expect(batchProgress(request, [two, one]).remaining).toHaveLength(0);
});

it("refuses wrong manifests, missing bytes, substitutions, repeated files and unrelated originals", async () => {
  const { request, batch, a, b } = await splitHandoff();
  const one = await batch([a]), stale = await batch([a], pin);
  const wrong = await batch([new File(["other"], "other.json")]);
  expect(await previewContribution(stale.files, stale.pin, request)).toEqual({ error: "mismatch" });
  expect(await previewContribution(wrong.files, wrong.pin, request)).toEqual({ error: "unexpected" });
  expect(await previewContribution([one.files[1], b], one.pin, request)).toEqual({ error: "mismatch" });
  expect(await previewContribution([one.files[1]], one.pin, request)).toEqual({ error: "unexpected" });
  expect(await previewContribution(one.files, stale.pin, request)).toEqual({ error: "pin" });
  expect(await previewContribution([...one.files, new File([a], "copy.json")], one.pin, request)).toEqual({ error: "files" });
});

it("offers a progress check first and binds the restore command to every accepted batch digest", async () => {
  const { request, batch, a, b } = await splitHandoff();
  const one = await batch([a]), two = await batch([b]);
  for (const zh of [true, false]) {
    expect(batchCommand(request, [one, one], zh, true)).toBeUndefined();
    expect(batchCommand(request, [one], zh, false)).toContain("session_batches progress");
    const script = batchCommand(request, [two, one], zh, true);
    expect(script).toContain("session_batches restore");
    expect(script).toContain("--batch $batch1 '" + two.pin + "' --batch $batch2 '" + one.pin + "'");
    expect(script).not.toContain(a.name);
    expect(batchCommand(request, [{ ...one, pin: "';" }], zh, false)).toBeUndefined();
    expect(batchCommand(request, Array(33).fill(one), zh, false)).toBeUndefined();
  }
});

it("rejects missing and modified trust inputs even if all originals are present", async () => {
  const { pins, files, hash } = await folderSample();
  for (const text of ["", pins.slice(1), pins + " " + pins, pins.replace(await hash(files[1]), await hash(files[2]))]) {
    expect(await receiveSessionFolder(files, text)).toMatchObject({ ok: false, problems: [{ reason: "pins" }] });
  }
  for (const [index, role] of [[1, "scope"], [2, "before"], [4, "review"]] as const) {
    const wrong = pins.replace(await hash(files[index]), pin);
    const result = await receiveSessionFolder(files, wrong);
    if (result.ok) throw Error("Accepted incorrect " + role);
    expect(result.problems).toContainEqual({ reason: "missing", role, hash: pin });
    expect(result.problems).toContainEqual({ reason: index === 1 ? "extra" : "unknown",
      hash: await hash(files[index]), name: files[index].name });
  }
  const bad = new File(["{}"], "x.json");
  expect(await receiveSessionFolder([bad, ...files.slice(2)], pins.replace(await hash(files[1]), await hash(bad))))
    .toMatchObject({ ok: false, problems: [{ reason: "invalid", role: "scope" }, { reason: "missing" }] });
});

it("bounds folder reads and refuses ambiguous paths, device names and unreadable inputs", async () => {
  const { pins, files } = await folderSample();
  const nested = Object.defineProperty(new File(["data"], "child.json"), "webkitRelativePath", { value: "a/b/child.json" });
  const broken = Object.assign(new File(["x"], "bad.json"), { arrayBuffer: async () => { throw Error(); } });
  for (const [items, reason] of [
    [Array(36).fill(broken), "count"], [[nested], "path"], [[broken], "read"], [[new File(["x"], "CON.json")], "name"],
    [[new File(["x"], "REVIEW.json"), ...files], "name"], [[new File([new Uint8Array(131073)], "big.json")], "size"],
  ] as const) {
    const result = await receiveSessionFolder([...items], pins);
    expect(!result.ok && result.problems[0].reason).toBe(reason);
  }
});

const another = { session_id: "c".repeat(32), owner_id: "2".repeat(32), record_sha256: "d".repeat(64) };
async function scope(records: unknown[], pin?: string) {
  const file = new Blob([encode({ schema: "runproof.session-scope/v1", records })]);
  return openSessionScope(file, pin ?? await evidenceSha256(await file.arrayBuffer()));
}

it("finds a jointly omitted session only with an independently supplied wider scope", async () => {
  const list = await read(encode(sample()));
  const exact = previewCoverage(await scope([registered]), list, list);
  const wide = previewCoverage(await scope([registered, another]), list, list);
  expect([exact.count, exact.missing, exact.needsReview]).toEqual([1, 0, false]);
  expect([wide.count, wide.missing, wide.needsReview]).toEqual([1, 1, true]);
  expect(wide.rows[1].session).toBe(another.session_id);
  expect(wide.missingInvestigations.map(row => row.session)).toEqual([another.session_id]);
  expect(previewCoverage(await scope([another]), list, list).outside.map(r => r.index)).toEqual([0, 1]);
});

it("keeps a group hold at zero operations for a lost shared file or an unlisted session", async () => {
  const data = sample();
  data.status = "SAVED_REVIEWS_CHECKED";
  data.manual_count = 0;
  const more = "4".repeat(64);
  for (const op of data.records[0].operations) {
    op.manual = false;
    op.readings = [pin, more].map(sha256 => ({ sha256, effect: "COMMITTED", changes: [], gaps: [] }));
  }
  const both = await read(encode(data));
  for (const op of data.records[0].operations) op.readings.pop();
  const one = await read(encode(data));
  const reduced = compareSessions(both, one), complete = compareSessions(one, both);
  expect([reduced.pending, complete.pending]).toEqual([0, 0]);
  expect(reduced.omitted).toEqual([more]);
  expect(reduced.rows.map(r => r.removed)).toEqual([[more], [more]]);
  const exact = previewCoverage(await scope([registered]), both, one);
  const wider = previewCoverage(await scope([registered, another]), one, both);
  expect([exact.missingLatest, wider.missingLatest]).toEqual([0, 1]);
  expect(groupPreview(reduced, exact)).toBe("review");
  expect(groupPreview(reduced)).toBe("review");
  expect(groupPreview(complete, wider)).toBe("review");
  expect(groupPreview(complete, exact)).toBe("recompute");
  expect(groupPreview(complete)).toBe("unknown");
  expect(groupPreview(complete, previewCoverage(await scope([another]), one, both))).toBe("review");
});

it("checks complete records and distinguishes a Witness from an investigation", async () => {
  const list = await read(encode(sample()));
  const record = sample().records[0];
  const proof = await read(encode({ ...sample(), manual_count: 2, records: [{ ...record, blockers: ["MISSING_INVESTIGATION"],
    operations: record.operations.map(op => ({ ...op, readings: [], manual: true })) }] }));
  const match = await scope([registered]);
  expect(previewCoverage(match, list, proof).rows[0].after).toBe("WITNESS_ONLY");
  expect(previewCoverage(match, list, proof).missingInvestigations).toEqual([]);
  expect(previewCoverage(match, proof, proof).missingInvestigations).toHaveLength(1);
  expect(previewCoverage(match, proof, list).needsReview).toBe(false);
  const changed = await scope([{ ...registered, record_sha256: another.record_sha256 }]);
  expect(previewCoverage(changed, list, list).rows[0].after).toBe("RECORD_DIFFERS");
  expect(previewCoverage(changed, list, list)).toMatchObject({ conflict: true, missingLatest: 0 });
  expect(previewCoverage(changed, list, list).missingInvestigations).toEqual([]);
});

it("offers a separate scoped readback only for gaps without an existing investigation", async () => {
  const report = await read(encode(sample()));
  const plan = await scope([registered, another]);
  const files = new Map([...report.hashes].map(hash => [hash, { name: hash + ".json", bytes: new ArrayBuffer(0) }]));
  const args = { report, name: "next.json", scope: { name: "scope.json", pin: plan.pin } };
  const offline = sessionCheckCommand(report, "first.json", files, true, args);
  expect(offline).not.toContain("--owner");
  const command = (supplement: string) => sessionCheckCommand(report, "first.json", files, true, { ...args, supplement });
  const [row] = previewCoverage(plan, report, report).missingInvestigations;
  for (const text of ["supplement_session", "--session '" + another.session_id + "'", "--owner $stoppedOwner",
    "--output $supplementDir", "--compare-reports", plan.pin]) expect(command(row.session)).toContain(text);
  expect(command("bad'")).toBeUndefined();
  expect(sessionCheckCommand(report, "first.json", files, true,
    { report, name: "next.json", supplement: row.session })).toBeUndefined();
  expect(previewCoverage(await scope([another]), report, report).missingInvestigations).toEqual([]);
  files.delete(witness);
  expect(command(row.session)).toBeUndefined();
});

it("rejects ambiguous or altered scope and never interpolates unsafe scope names", async () => {
  const trusted = await scope([registered]);
  await expect(scope([another], trusted.pin)).rejects.toThrow();
  for (const rows of [[], [registered, registered], [another, registered], [{ ...registered, raw: "private" }],
    [registered, { ...another, owner_id: registered.owner_id }], [{ ...registered, session_id: "x" }]]) {
    await expect(scope(rows)).rejects.toThrow();
  }
  const report = await read(encode(sample()));
  const files = new Map([...report.hashes].map(hash => [hash, { name: hash + ".json", bytes: new ArrayBuffer(0) }]));
  const command = (name: string) => sessionCheckCommand(report, "first.json", files, false,
    { report, name: "second.json", scope: { name, pin: trusted.pin } });
  expect(command("scope.json")).toContain("--scope (Join-Path $reviewFolder 'scope.json') '" + trusted.pin + "'");
  for (const name of ["FIRST.json", "second.json", "x'.json", "../folder.json"]) expect(command(name)).toBeUndefined();
});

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
  expect(diff.rows.map(holdActions)).toEqual([["CHECK_TARGET", "RECONCILE_READINGS"], []]);
  expect(compareSessions(after, before).rows.map(holdActions).flat()).not.toContain("MISSING_WITNESS");
  expect(compareSessions(before, before).rows.map(holdActions).flat()).toContain("MISSING_WITNESS");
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
  expect(holdActions(diff.rows[0])).toEqual(["RESTORE_OMITTED", "CHECK_TARGET", "RECONCILE_READINGS"]);
  clean.records[0].record_sha256 = "4".repeat(64);
  clean.records[0].witness_sha256 = "5".repeat(64);
  const conflict = compareSessions(before, await read(encode(clean)));
  expect(conflict.pending).toBe(4);
  expect(conflict.rows.every(row => row.conflict && !row.filled)).toBe(true);
  expect(conflict.rows.every(row => holdActions(row)[0] === "SEPARATE_RECORDS")).toBe(true);
});

it("retains a shared disputed reading alongside a new clean observation on the same operation", async () => {
  const next = sample();
  const before = await read(encode(next));
  for (const op of next.records[0].operations) {
    op.readings.push({ sha256: "3".repeat(64), effect: "COMMITTED", gaps: [], changes: [] });
  }
  for (const list of [before, await read(encode(next))]) {
    const [held, clear] = compareSessions(before, list).rows;
    expect(held.shared).toEqual([pin, witness]);
    expect(held.added).toEqual(list === before ? [] : ["3".repeat(64)]);
    expect(holdActions(held)).toEqual(["CHECK_TARGET", "RECONCILE_READINGS"]);
    expect(holdActions(clear)).toEqual([]);
  }
});

it("binds the hold check to the record, operation, complete set of originals and scope", async () => {
  const report = await read(encode(sample()));
  const plan = await scope([registered]);
  const files = new Map([...report.hashes].map(hash => [hash, { name: hash + ".json", bytes: new ArrayBuffer(0) }]));
  const trace = report.rows[0];
  const build = (operation: string, record: string, supplement?: string) =>
    sessionCheckCommand(report, "old.json", files, false, { report, name: "new.json",
      trace: { operation, record }, scope: { name: "scope.json", pin: plan.pin }, supplement });
  const command = build(trace.operation, trace.record);
  for (const part of ["--trace-hold", trace.operation, trace.record, plan.pin, pin, witness, "--compare-reports"]) {
    expect(command).toContain(part);
  }
  expect(build(trace.operation, trace.record, session)).toBeUndefined();
  expect(build("bad'", trace.record)).toBeUndefined();
  expect(build(trace.operation, "x")).toBeUndefined();
  files.delete(witness);
  expect(build(trace.operation, trace.record)).toBeUndefined();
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
