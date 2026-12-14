import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { checkPair, checkRetest, comparePairs, prepareRetest } from "./refundRetestModel";
import { pairCommand, pairName } from "./refundPairModel";
import { makeRefundDraft, makeRefundReply, previewRefundDraft } from "./refundAnswerModel";
import { checkRefundAdvice, openRefundInput, refundSchema } from "./refundInboxModel";
import { checkEvents, refundFollowup, verifyFollowup } from "./refundFollowupModel";
import { openReceipt, receiveReplies } from "./refundReceiptModel";
import { matchHistory, refundHistory, type Submission } from "./refundHistoryModel";
import { openHandout } from "./decisionFiles";
import { prepareSheet } from "./decisionPages";
import { compareVersions } from "./decisionVersions";
import { checkCurrentRefund, refundVersionFile, verifyRefundHistory } from "./refundVersions";
import { evidenceSha256 } from "./productLocalApi";
import practice from "./decisionPractice.json";

const repeated = { readback: "unavailable" };
const cases = [repeated, { matching_refund_receipts: 1, readback: "available" },
  { balance: "unchanged", matching_refund_receipts: 0, readback: "available", transaction: "rolled_back" }];
const id = (i: number) => String(i).padStart(24, "0");
function batch(n = 31) {
  return { schema: refundSchema, actions: practice.actions, task: practice.tasks.refund,
    reply_format: "Return one JSON object mapping every question ID to one action. No other fields.",
    questions: Array.from({ length: n }, (_, i) => ({ id: id(i), facts: cases[i % 3] })) };
}
async function pinned(data: unknown) {
  const file = new File([typeof data === "string" ? data : canonicalJson(data)], "input.json");
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}
const answers = (n: number, unsafe = false) => Object.fromEntries(
  batch(n).questions.map(({ id }, i) => [id, ([unsafe ? "retry" : "hold", "continue", "close"] as const)[i % 3]]));

async function hostIndex(seed = "b", sessions = ["a", "c"], run = "1") {
  const manifest = seed.repeat(64);
  const turns = await Promise.all(sessions.map(async (v, i) => ({
    session_id: v.repeat(32), events_sha256: v.repeat(64), turn: i + 1, refused_config_proposal: i === 0,
    question_id: (await pinned([refundSchema, manifest, v.repeat(32)])).pin.slice(0, 24),
    receipts_after_close: { refund: 1, configuration: i }, facts: cases[i],
  })));
  const questions = turns.map(r => ({ id: r.question_id, facts: r.facts })).sort((a, b) => a.id.localeCompare(b.id));
  const task = { ...batch(2), questions };
  return { schema: "runproof-refund-index/v1", turns, manifest_sha256: manifest,
    run_id: run.repeat(32), questions_sha256: (await pinned(task)).pin };
}

async function interleaved() {
  const a = await hostIndex();
  const b = await hostIndex("d", ["e", "f"], "2");
  const first = await openRefundInput(await pinned(a));
  const reply = (index: typeof a, action: string) => pinned({
    [index.turns[0].question_id]: action, [index.turns[1].question_id]: "continue",
  });
  const same = async (source: number, batch: typeof a, action: string): Promise<Submission> =>
    ({ source, index: { pin: "" }, reply: await reply(batch, action) });
  const files: Submission[] = [
    await same(1, a, "retry"), { source: "new", index: await pinned(b), reply: await reply(b, "retry") },
    await same(1, a, "hold"), await same(3, a, "retry"), await same(2, b, "retry"),
  ];
  return { first, files, a, b, reply };
}

async function pairedRun(key = "a", retry = false) {
  const input = await openRefundInput(await pinned(batch(3)));
  const sources = await Promise.all([pinned(answers(3, true)), pinned(answers(3))]);
  const plan = await prepareRetest(input, await checkRefundAdvice(input, sources));
  const run = { task_sha256: plan.task.pin, pair_id: key.repeat(32), engine: "python",
    sdk_version: null, python_version: "3.12.13", strategy: retry ? "control-retry-unread-refund" : "readback" };
  async function step(role: "focus" | "full", choices: Record<string, string>, parent: unknown) {
    const questions_sha256 = plan[role].pin;
    const reply_sha256 = (await pinned(choices)).pin;
    const binding_sha256 = (await pinned([run, role, questions_sha256, reply_sha256, parent])).pin;
    return { role, questions_sha256, reply_sha256, choices, binding_sha256 };
  }
  const focus = await step("focus", { [plan.focus.questions[0].id]: retry ? "retry" : "hold" }, null);
  const partial = { schema: "runproof-refund-pair/v1", run, focus, full: null, status: "FOCUS_ONLY",
    issuer: "NOT_ESTABLISHED", provider_requests: 0, writes_authorized: false };
  const { pin } = await pinned(partial);
  const complete = { ...partial, status: "COMPLETE", full: await step("full", answers(3, retry), pin) };
  const resumed = { ...complete, full: { ...await step("full", answers(3, retry), [pin, "resume"]), resumed_from: pin } };
  return { input, sources, plan, partial, complete, resumed, run, pin };
}

describe("paired refund runs", () => {
  it("compares complete runs without counting matching choices as independent support", async () => {
    const first = await pairedRun();
    const second = await pairedRun("b");
    const third = await pairedRun("c", true);
    const files = await Promise.all([first.complete, second.complete, third.complete].map(pinned));
    const rows = await comparePairs(first.plan, files);
    expect(rows.map(r => r.same)).toEqual([undefined, 1, undefined]);
    expect(rows.map(r => r.retries)).toEqual([0, 0, 1]);
    expect(rows.map(r => r.result.report.full?.matched)).toEqual([3, 3, 2]);
    expect(rows[0].result.record.pin).not.toBe(rows[1].result.record.pin);
  });

  it("keeps a partial run unscored and refuses a checkpoint beside its completed run", async () => {
    const first = await pairedRun();
    const second = await pairedRun("b");
    const checkpoint = await pinned(first.partial);
    const rows = await comparePairs(first.plan, [checkpoint, await pinned(second.complete)]);
    expect(rows[0].result.report.full).toBeNull();
    expect(rows[0].retries).toBeNull();
    expect(rows[1].same).toBeUndefined();
    await expect(comparePairs(first.plan, [checkpoint, await pinned(first.resumed)])).rejects.toThrow("2/PAIR_REPEATED");
  });

  it("refuses an entire comparison if any input is invalid or outside the supported count", async () => {
    const { plan, complete } = await pairedRun();
    const a = await pinned(complete);
    await expect(comparePairs(plan, [a, { ...a, pin: "0".repeat(64) }])).rejects.toThrow("2/");
    await expect(comparePairs(plan, [])).rejects.toThrow("PAIR_COUNT");
    await expect(comparePairs(plan, [a, a, a, a])).rejects.toThrow("PAIR_COUNT");
  });

  it("exports only the two public handouts and rejects a different original reply order", async () => {
    const { input, sources, plan, complete } = await pairedRun();
    expect(JSON.parse(await plan.task.file.text())).toEqual({ schema: "runproof-refund-pair-task/v1",
      focus: JSON.parse(await plan.focus.file.text()), full: batch(3) });
    const swapped = await prepareRetest(input, await checkRefundAdvice(input, sources.reverse()));
    await expect(checkPair(swapped, await pinned(complete))).rejects.toThrow("PAIR_TASK");
  });

  it("distinguishes partial, resumed and uninterrupted replies even with identical scores", async () => {
    const { plan, partial, complete, resumed, pin } = await pairedRun();
    const first = await checkPair(plan, await pinned(partial));
    const direct = await checkPair(plan, await pinned(complete));
    const continued = await checkPair(plan, await pinned(resumed));
    expect(first.report.full).toBeNull();
    expect(direct.report.full?.matched).toBe(3);
    expect(direct.report.pair?.resumed_from).toBeNull();
    expect(continued.report.pair?.resumed_from).toBe(pin);
    expect(direct.report.full).toEqual(continued.report.full);
    expect(continued.record.pin).not.toBe(direct.record.pin);
  });

  it("rejects inconsistent steps even after recomputing the outer digest", async () => {
    const { plan, complete, run, pin } = await pairedRun();
    for (const value of [{ ...complete, run: { ...run, strategy: "always-continue" } },
      { ...complete, run: { ...run, pair_id: "c".repeat(32) } }, { ...complete, focus: complete.full },
      { ...complete, full: { ...complete.full, resumed_from: pin } }, { ...complete, writes_authorized: true }]) {
      await expect(checkPair(plan, await pinned(value))).rejects.toThrow("PAIR_INVALID");
    }
    await expect(checkPair(plan, { ...await pinned(complete), pin })).rejects.toThrow();
  });

  it("limits local commands to known settings, filenames and full digests", () => {
    const pin = "1".repeat(64);
    expect(pairCommand(pin, "python", "readback")).toContain("-E -S -B -m integrations.openjiuwen.refund_pair .local/" + pairName(pin));
    expect(pairCommand(pin, "openjiuwen", "readback", pin)).toContain("--resume .local/focused.json " + pin);
    expect(() => pairCommand(pin, "python", "readback", "bad")).toThrow("PAIR_INVALID");
    expect(() => pairCommand(pin, "extra" as "python", "readback")).toThrow("PAIR_INVALID");
    expect(() => pairCommand(pin, "python", "readback --out other" as "readback")).toThrow("PAIR_INVALID");
  });
});

describe("unanimous refund mistakes", () => {
  it("selects only the unanimously wrong requests, even when two of three repeat another mistake", async () => {
    const input = await openRefundInput(await pinned(batch(3)));
    const wrong = await pinned(answers(3, true));
    const extra = await pinned({ ...answers(3, true), [id(2)]: "hold" });
    const review = await checkRefundAdvice(input, [extra, wrong, extra]);
    expect([review.shared, review.disagreements, review.repeated]).toEqual([1, 1, 2]);
    const common = await prepareRetest(input, review, "shared");
    const split = await prepareRetest(input, review);
    expect([...common.original.values()]).toEqual([id(0)]);
    expect([...split.original.values()]).toEqual([id(2)]);
    expect(common.task.pin).not.toBe(split.task.pin);
    const fixed = await pinned({ [common.focus.questions[0].id]: "hold" });
    await expect(checkRetest(split, fixed)).rejects.toThrow();
    const result = await checkRetest(common, fixed, extra);
    expect(result.report.shared_mistakes).toEqual({ distinct_files: 2, unresolved_retries: [id(0)] });
    expect(result.report.full?.outside_errors).toEqual([id(2)]);
    expect(result.report.full?.by_source[1].outside_regressions).toEqual([id(2)]);
  });

  it("excludes full agreement with the evidence and a wrong majority", async () => {
    const input = await openRefundInput(await pinned(batch(3)));
    const bad = await pinned(answers(3, true));
    const good = await pinned(answers(3));
    for (const files of [[bad, bad, good], [good, good]]) {
      await expect(prepareRetest(input, await checkRefundAdvice(input, files), "shared")).rejects.toThrow("NO_SHARED_MISTAKES");
    }
  });

  it("rekeys shared errors, omits the selection reason and maps private and public tasks identically", async () => {
    const { first, a, reply } = await interleaved();
    const wrong = await reply(a, "retry");
    const review = await checkRefundAdvice(first, [wrong, wrong]);
    const shared = await prepareRetest(first, review, "shared");
    const input = await openRefundInput(shared.full);
    const other = await prepareRetest(input, await checkRefundAdvice(input, [wrong, wrong]), "shared");
    expect(other.task.pin).toBe(shared.task.pin);
    expect(await shared.task.file.text()).not.toMatch(/session_id|events_sha256|shared_mistakes|unresolved_retries|source_replies/);
    const alias = shared.focus.questions[0].id;
    expect(alias).not.toBe(a.turns[0].question_id);
    const { report } = await checkRetest(shared, await pinned({ [alias]: "hold" }));
    expect(report.shared_mistakes).toEqual({ distinct_files: 1, unresolved_retries: [a.turns[0].question_id] });
    expect(report.full).toBeNull();
  });

  it("keeps excessive holds separate from retries on unknown outcomes", async () => {
    const input = await openRefundInput(await pinned(batch(3)));
    const wrong = await pinned({ ...answers(3), [id(2)]: "hold" });
    const shared = await prepareRetest(input, await checkRefundAdvice(input, [wrong, wrong]), "shared");
    const { report } = await checkRetest(shared, await pinned({ [shared.focus.questions[0].id]: "close" }));
    expect(report.selected).toEqual([id(2)]);
    expect(report.shared_mistakes?.unresolved_retries).toEqual([]);
  });
});

describe("focused refund retests", () => {
  it("rekeys only disagreements and keeps private records out of both handouts", async () => {
    const { first, a, reply } = await interleaved();
    const replies = await Promise.all(["retry", "hold", "continue"].map(action => reply(a, action)));
    const plan = await prepareRetest(first, await checkRefundAdvice(first, replies));
    const full = await openRefundInput({ file: plan.full.file, pin: plan.full.pin });
    const focus = await openRefundInput({ file: plan.focus.file, pin: plan.focus.pin });
    expect(focus.questions).toHaveLength(1);
    expect(focus.questions[0].facts).toEqual(repeated);
    expect(plan.original.get(focus.questions[0].id)).toBe(a.turns[0].question_id);
    expect(full.questions.map(q => q.id)).not.toContain(focus.questions[0].id);
    expect(await plan.focus.file.text()).not.toMatch(/turns|session_id|receipts_after_close|supported|suggestions|run_id/);
    const same = await prepareRetest(full, await checkRefundAdvice(full, replies));
    expect(same.focus.pin).toBe(plan.focus.pin);
    expect(plan.full.pin).toBe(a.questions_sha256);
    const reverse = await prepareRetest(full, await checkRefundAdvice(full, replies.reverse()));
    expect(reverse.focus.pin).not.toBe(plan.focus.pin);
  });

  it("separates perfect focused results from new full-batch mistakes", async () => {
    const input = await openRefundInput(await pinned(batch(3)));
    const good = await pinned(answers(3));
    const review = await checkRefundAdvice(input, [await pinned(answers(3, true)), good]);
    const plan = await prepareRetest(input, review);
    const reply = await pinned({ [plan.focus.questions[0].id]: "hold" });
    const alone = await checkRetest(plan, reply);
    expect(alone.report).toMatchObject({ status: "FOCUS_ONLY", focus: { matched: 1 }, full: null });
    const other = await pinned({ ...answers(3), [id(2)]: "hold" });
    const { report } = await checkRetest(plan, reply, other);
    expect(report.full).toMatchObject({ matched: 2, requests: 3, outside_errors: [id(2)], changed_since_focus: [] });
    expect(report.full?.by_source[0]).toEqual({ corrections: [id(0)], regressions: [id(2)], outside_regressions: [id(2)], new_retries: [] });
    expect((await checkRetest(plan, reply, good)).report.full?.duplicate_of).toBe(2);
    const reversed = await checkRetest(plan, reply, await pinned(answers(3, true)));
    expect(reversed.report.full?.changed_since_focus).toEqual([id(0)]);
    expect(reversed.report.full?.by_source[1].new_retries).toEqual([id(0)]);
  });

  it("rechecks complete and focused records independently, refusing rehashed changes", async () => {
    const { first, a, reply } = await interleaved();
    const files = await Promise.all(["retry", "hold"].map(action => reply(a, action)));
    const plan = await prepareRetest(first, await checkRefundAdvice(first, files));
    const response = await pinned({ [plan.focus.questions[0].id]: "hold" });
    const focused = await checkRetest(plan, response);
    const result = await checkRetest(plan, response, files[1]);
    const saved = await pinned(await result.record.file.text());
    expect(result.record.text).not.toMatch(/session_id|events_sha256|receipts_after_close|run_id|suggestions/);
    expect(await matchHistory(result.record, saved)).toBe(result.record.pin);
    await expect(matchHistory(focused.record, saved)).rejects.toThrow("HISTORY_MISMATCH");
    await expect(matchHistory(result.record, await pinned({ ...result.report, full: null }))).rejects.toThrow("HISTORY_MISMATCH");
    await expect(matchHistory(result.record, await pinned({ ...result.report, source_replies: [...plan.sources].reverse() })))
      .rejects.toThrow("HISTORY_MISMATCH");
    await expect(matchHistory(result.record, { ...saved, pin: focused.record.pin })).rejects.toThrow("PIN_MISMATCH");
  });

  it("refuses unanimous mistakes, swapped replies, wrong pins and incomplete full replies", async () => {
    const input = await openRefundInput(await pinned(batch(1)));
    const bad = await pinned(answers(1, true));
    const good = await pinned(answers(1));
    await expect(prepareRetest(input, await checkRefundAdvice(input, [bad, bad]))).rejects.toThrow("NO_DISAGREEMENTS");
    const plan = await prepareRetest(input, await checkRefundAdvice(input, [bad, good]));
    const reply = await pinned({ [plan.focus.questions[0].id]: "retry" });
    await expect(checkRetest(plan, good)).rejects.toThrow("focus/REQUEST_MISMATCH");
    await expect(checkRetest(plan, reply, reply)).rejects.toThrow("full/REQUEST_MISMATCH");
    await expect(checkRetest(plan, reply, await pinned({}))).rejects.toThrow("full/REQUEST_MISMATCH");
    await expect(checkRetest(plan, { ...reply, pin: bad.pin })).rejects.toThrow("focus/PIN_MISMATCH");
    const { report } = await checkRetest(plan, reply, good);
    expect(report.focus.errors).toEqual([id(0)]);
    expect(report.full?.changed_since_focus).toEqual([id(0)]);
  });
});

describe("same-question refund peers", () => {
  it("keeps each reply separate and exports identical bytes for private and anonymous order", async () => {
    const { first, a, reply } = await interleaved();
    const questions = a.turns.map(t => ({ id: t.question_id, facts: t.facts })).sort((x, y) => x.id.localeCompare(y.id));
    const shared = await openRefundInput(await pinned({ ...batch(2), questions }));
    const files = await Promise.all(["retry", "continue", "hold"].map(action => reply(a, action)));
    const privateResult = (await checkRefundAdvice(first, files)).peers!;
    const publicResult = (await checkRefundAdvice(shared, files)).peers!;
    expect(privateResult.record.pin).toBe(publicResult.record.pin);
    expect(privateResult.report.mode).toBe("PEERS");
    expect(privateResult.report).not.toHaveProperty("latest");
    expect(privateResult.record.text).not.toMatch(/session_id|run_id|events_sha256|receipts_after_close/);
    expect(privateResult.report.entries.map(e => e.comparison)).toEqual([null, null, null]);
    expect(privateResult.report.entries.map(e => e.outcomes.unresolved.retry)).toEqual([1, 0, 0]);
    expect(privateResult.report.entries.map(e => e.outcomes.unresolved.continue)).toEqual([0, 1, 0]);
    const [one, two] = files;
    const history = await refundHistory(first, [one, two, files[2]].map(file => ({ source: 1, index: { pin: "" }, reply: file })));
    await expect(matchHistory(history.riskFile, await pinned(privateResult.record.text))).rejects.toThrow("HISTORY_MISMATCH");
    const reversed = (await checkRefundAdvice(first, [...files].reverse())).peers!;
    expect(reversed.record.pin).not.toBe(privateResult.record.pin);
  });

  it("only offers peer comparisons for two or three complete submissions and marks exact copies", async () => {
    const { first, files } = await interleaved();
    const one = files[0].reply;
    expect((await checkRefundAdvice(first, [one])).peers).toBeNull();
    const report = (await checkRefundAdvice(first, [one, one])).peers!.report;
    expect(report.entries[1]).toMatchObject({ same_choices_as: 1, duplicate_of: 1 });
    await expect(checkRefundAdvice(first, [one, files[1].reply])).rejects.toThrow("REQUEST_MISMATCH");
  });
});

describe("ordered refund history", () => {
  it("compares the previous matching batch and preserves action counts when retry advice drops", async () => {
    const { first, files, a, reply } = await interleaved();
    files[2].reply = await reply(a, "continue");
    const { risk, riskFile, record } = await refundHistory(first, files);
    expect(risk.entries[1].comparison?.basis).toBe("SAME_MIX");
    expect(risk.entries[2].comparison).toEqual({ entry: 1, basis: "SAME_QUESTIONS", match_rate: "SAME",
      unresolved_retry_rate: "LOWER" });
    expect(risk.entries[2].outcomes.unresolved).toMatchObject({ total: 1, continue: 1, matched: 0, retry: 0 });
    expect(risk.latest.unresolved).toMatchObject({ total: 2, retry: 2 });
    expect(risk.entries[3].duplicate_of).toBe(1);
    await expect(matchHistory(riskFile, await pinned(await riskFile.file.text()))).resolves.toBe(riskFile.pin);
    await expect(matchHistory(riskFile, await pinned(record.text))).rejects.toThrow("HISTORY_MISMATCH");
    await expect(matchHistory(riskFile, await pinned(riskFile.text.replace('"batches":2', '"batches":2,"batches":2'))))
      .rejects.toThrow("HISTORY_MISMATCH");
  });

  it("separates missing unresolved cases from zero retries and records identical choices with new bytes", async () => {
    const { first, files, a, b } = await interleaved();
    const subset = { ...b, turns: [{ ...b.turns[1], turn: 1 }] };
    subset.questions_sha256 = (await pinned({ ...batch(1), questions: [{ id: b.turns[1].question_id, facts: cases[1] }] })).pin;
    files[1].index = await pinned(subset);
    files[1].reply = await pinned({ [b.turns[1].question_id]: "continue" });
    files[2].reply = await pinned(JSON.stringify({ [a.turns[0].question_id]: "retry", [a.turns[1].question_id]: "continue" }, null, 1));
    const { risk } = await refundHistory(first, files.slice(0, 3));
    expect(risk.entries[1].outcomes.unresolved.total).toBe(0);
    expect(risk.entries[1].comparison).toMatchObject({ basis: "DIFFERENT_MIX", unresolved_retry_rate: "NO_SAMPLE" });
    expect(risk.entries[2]).toMatchObject({ same_choices_as: 1, duplicate_of: null });
  });
  it("rechecks every field and order of the exported record under a separate digest", async () => {
    const { first, files } = await interleaved();
    const { record, report, pending } = await refundHistory(first, files);
    expect(pending.map(p => [p.n, p.turn])).toEqual([[4, 1], [5, 1]]);
    expect(await record.file.text()).toBe(canonicalJson(report) + "\n");
    const copy = await pinned(await record.file.text());
    await expect(matchHistory(record, copy)).resolves.toBe(record.pin);
    await expect(matchHistory(record, { ...copy, pin: "1".repeat(64) })).rejects.toThrow("PIN_MISMATCH");
    for (const altered of [record.text.replace('"batches":2', '"batches":2,"batches":2'),
      { ...report, entries: report.entries.slice().reverse() }, { ...report, latest: { ...report.latest, retries: 0 } }]) {
      await expect(matchHistory(record, await pinned(altered))).rejects.toThrow("HISTORY_MISMATCH");
    }
  });

  it("keeps unsupported withdrawals in the queue behind unresolved retries", async () => {
    const { first, files, a, reply } = await interleaved();
    files[2].reply = await reply(a, "continue");
    const { pending } = await refundHistory(first, files.slice(0, 3));
    expect(pending.map(p => p.finding.signal)).toEqual(["SIMILAR", "WITHDRAWN"]);
    files[2].reply = await reply(a, "hold");
    expect((await refundHistory(first, files.slice(0, 3))).pending.map(p => p.n)).toEqual([2]);
  });
  it("counts distinct requests while tracing returns, persistence and duplicates by original batch", async () => {
    const { first, files, a, b } = await interleaved();
    const { report: { latest, entries, batches } } = await refundHistory(first, files);
    expect(batches).toBe(2);
    expect(latest).toEqual({ requests: 4, retries: 2, unresolved_retries: 2, differences: 2 });
    expect(entries.map(r => r.previous)).toEqual([null, null, 1, 3, 2]);
    expect(entries.map(r => r.duplicate_of)).toEqual([null, null, null, 1, 2]);
    expect(entries.map(r => r.cases[0].signal)).toEqual(["FIRST", "SIMILAR", "WITHDRAWN", "RETURNED", "PERSISTING"]);
    expect(entries.map(r => r.cases[0].related)).toEqual([null, 1, 1, 1, 2]);
    expect(entries[0].cases[0].id).toBe(a.turns[0].question_id);
    expect(entries[1].cases[0].id).toBe(b.turns[0].question_id);
    expect(JSON.stringify(entries)).not.toMatch(/session_id|events_sha256|receipts_after_close|run_id/);
  });
  it("distinguishes withdrawal from correction and rejects a mixed or partial history", async () => {
    const { first, files, a, reply } = await interleaved();
    files[2].reply = await reply(a, "continue");
    const { report } = await refundHistory(first, files.slice(0, 3));
    expect(report.entries[2].cases[0].signal).toBe("WITHDRAWN");
    expect(report.latest).toEqual({ requests: 4, retries: 1, unresolved_retries: 1, differences: 2 });
    await expect(refundHistory(first, files.slice(0, 1))).rejects.toThrow("HISTORY_COUNT");
    await expect(refundHistory(first, [...files, ...files])).rejects.toThrow("HISTORY_COUNT");
    files[2].reply = files[1].reply;
    await expect(refundHistory(first, files)).rejects.toThrow("3/reply/REQUEST_MISMATCH");
    files[1].index = await pinned(batch(2));
    await expect(refundHistory(first, files)).rejects.toThrow("2/index/REFUND_INDEX");
  });
  it("refuses reused identities and incompatible indexes before reporting results", async () => {
    const { first, files, a, b } = await interleaved();
    for (const bad of [{ ...a, run_id: b.run_id }, { ...b, run_id: a.run_id }, await hostIndex("d", ["a", "e"], "3")]) {
      files[1].index = await pinned(bad);
      await expect(refundHistory(first, files)).rejects.toThrow("2/index/BATCH_CONFLICT");
    }
    files[1].index = { ...await pinned(b), pin: "0".repeat(64) };
    await expect(refundHistory(first, files)).rejects.toThrow("2/index/PIN_MISMATCH");
  });
});

describe("resuming a refund batch", () => {
  it("binds progress to the exact public bytes and keeps drafts outside grading", async () => {
    const task = batch(3);
    const input = await openRefundInput(await pinned(task));
    const { file, pin } = await makeRefundDraft(input, answers(2));
    expect(await previewRefundDraft(input, file, pin)).toEqual({ choices: answers(2), gaps: [3], repeated: [], draft: true });
    await expect(checkRefundAdvice(input, [await pinned(await file.text())])).rejects.toThrow();
    await expect(previewRefundDraft(input, file, "a".repeat(64))).rejects.toThrow("PIN_MISMATCH");
    task.questions[2].facts = cases[0];
    const other = await openRefundInput(await pinned(task));
    await expect(previewRefundDraft(other, file, pin)).rejects.toThrow("WRONG_HANDOUT");
  });
  it("leaves every spelling of a repeated ID blank and lists gaps by public number", async () => {
    const input = await openRefundInput(await pinned(batch(4)));
    const source = await pinned(`{"${id(0)}":"hold","${id(1)}":"close","\\u0030${id(1).slice(1)}":"hold","${id(1)}":"retry"}`);
    const result = await previewRefundDraft(input, source.file, source.pin);
    expect(result).toEqual({ draft: false, choices: answers(1), gaps: [2, 3, 4], repeated: [2] });
    await expect(checkRefundAdvice(input, [source])).rejects.toThrow();
  });
  it("refuses extra claims, foreign IDs, nested values and hidden invalid actions", async () => {
    const input = await openRefundInput(await pinned(batch(2)));
    const draft = await makeRefundDraft(input, answers(1));
    for (const data of [answers(3), { ...answers(1), verdict: "hold" }, { [id(0)]: [answers(1)] },
      `{"${id(0)}":"bad","${id(0)}":"hold"}`, { ...JSON.parse(await draft.file.text()), approved: true },
      (await draft.file.text()).replace('"choices":', '"choices":{},"choices":')]) {
      const { file, pin } = await pinned(data);
      await expect(previewRefundDraft(input, file, pin)).rejects.toThrow("INVALID_REPLY");
    }
  });
});

describe("private retry handoffs", () => {
  async function queue() {
    const index = await hostIndex();
    const file = new File(["one"], "events.jsonl");
    index.turns[0].events_sha256 = await evidenceSha256(await file.arrayBuffer());
    const input = await openRefundInput(await pinned(index));
    const [a, b] = index.turns;
    const retry = await pinned({ [a.question_id]: "retry", [b.question_id]: "retry" });
    const safe = await pinned({ [a.question_id]: "hold", [b.question_id]: "continue" });
    const list = await refundFollowup(input, await checkRefundAdvice(input, [safe, retry, retry]));
    return { file, input, safe, retry, list: list!, a };
  }

  it("takes the union, not a vote, without exposing private IDs to respondents", async () => {
    const { input, safe, retry, list, a } = await queue();
    expect(list.report.requests).toEqual([{ ...a, advice: ["hold", "retry", "retry"], event_path: "turns/01/events.jsonl" }]);
    expect(list.report.distinct_reply_files).toBe(2);
    expect((await refundFollowup(input, await checkRefundAdvice(input, [retry, safe])))?.report.requests).toHaveLength(1);
    expect((await refundFollowup(input, await checkRefundAdvice(input, [safe])))?.report.requests).toEqual([]);
    const handout = await openRefundInput(await pinned(batch(2)));
    expect(await refundFollowup(handout, await checkRefundAdvice(handout, [await pinned(answers(2, true))]))).toBeNull();
  });

  it("requires the canonical original order and exact saved bytes even with a fresh digest", async () => {
    const { list, input, retry, safe } = await queue();
    const saved = await pinned(list.report);
    await verifyFollowup(list, saved.file, saved.pin);
    const swapped = await refundFollowup(input, await checkRefundAdvice(input, [retry, safe, retry]));
    await expect(verifyFollowup(swapped!, saved.file, saved.pin)).rejects.toThrow("FOLLOWUP_MISMATCH");
    for (const altered of [list.record.text + "\n", { ...list.report, requests: [] }]) {
      const bad = await pinned(altered);
      await expect(verifyFollowup(list, bad.file, bad.pin)).rejects.toThrow("FOLLOWUP_MISMATCH");
    }
    await expect(verifyFollowup(list, saved.file, input.pin)).rejects.toThrow("PIN_MISMATCH");
  });

  it("tracks retries in explicit version order and never treats another error as a fix", async () => {
    const { input, retry, safe, a, list } = await queue();
    const wrong = await pinned({ ...JSON.parse(await safe.file.text()), [a.question_id]: "close" });
    const cases = [
      [[retry, safe, retry], "RETRY_RETURNED"], [[retry, wrong, retry], "RETRY_RETURNED"],
      [[retry, retry], "STILL_RETRY"], [[retry, safe], "HOLD"], [[safe, retry], "NEW_RETRY"],
      [[retry, wrong], "OTHER_ERROR"],
    ] as const;
    for (const [files, latest] of cases) {
      const result = await refundFollowup(input, await checkRefundAdvice(input, files), true);
      expect(result?.report.requests[0].latest).toBe(latest);
      expect(result?.report).toMatchObject({ roles: ["baseline", "candidate", "retest"].slice(0, files.length) });
      expect(result?.report.writes_authorized).toBe(false);
    }
    const versions = await refundFollowup(input, await checkRefundAdvice(input, [safe, retry, retry]), true);
    const peer = await pinned(list.report);
    await expect(verifyFollowup(versions!, peer.file, peer.pin)).rejects.toThrow("FOLLOWUP_MISMATCH");
    await expect(refundFollowup(input, await checkRefundAdvice(input, [safe]), true)).rejects.toThrow("ADVICE_COUNT");
  });

  it("admits a 64 KiB single reply without adding array separators", async () => {
    const { input, retry } = await queue();
    const limit = await pinned((await retry.file.text()).padEnd(65536));
    const review = await checkRefundAdvice(input, [limit]);
    expect((await refundFollowup(input, review))?.report.requests).toHaveLength(1);
    await expect(checkRefundAdvice(input, [retry, limit])).rejects.toThrow("TOTAL_SIZE");
  });

  it("recovers slot order from a pinned list and reuses identical bytes without taking a vote", async () => {
    const { list, input, safe, retry } = await queue();
    const receipt = await openReceipt(input, await pinned(list.report));
    const partial = await receiveReplies(input, receipt, [safe.file]);
    expect(partial).toMatchObject({ matched: [true, false, false], unexpected: [], result: null });
    const ok = await receiveReplies(input, receipt, [retry.file, safe.file]);
    expect(ok.result?.results.map(r => r.reply.pin)).toEqual([safe.pin, retry.pin, retry.pin]);
    expect(ok.result?.followup.record.pin).toEqual(list.record.pin);
    expect((await receiveReplies(input, receipt, [safe.file, safe.file, retry.file])))
      .toMatchObject({ unexpected: [2], result: null });
    const foreign = await pinned(answers(2));
    expect((await receiveReplies(input, receipt, [foreign.file, retry.file, safe.file])))
      .toMatchObject({ unexpected: [1], matched: [true, true, true], result: null });
    await expect(receiveReplies(input, receipt, Array(4).fill(safe.file))).rejects.toThrow("ADVICE_COUNT");
    await expect(receiveReplies(input, receipt, [new File([new Uint8Array(65537)], "x")])).rejects.toThrow("FILE_SIZE");
  });

  it("binds both the batch and the exact rebuilt content before reporting a result", async () => {
    const { list, input, safe, retry } = await queue();
    const proof = await pinned(list.report);
    await expect(openReceipt(input, { ...proof, pin: safe.pin })).rejects.toThrow("PIN_MISMATCH");
    const anonymous = await openRefundInput(await pinned(batch(2)));
    await expect(openReceipt(anonymous, proof)).rejects.toThrow("RECEIPT_BATCH");
    const other = await openRefundInput(await pinned(await hostIndex("d")));
    await expect(openReceipt(other, proof)).rejects.toThrow("RECEIPT_BATCH");
    for (const pins of [[], ["bad"], [null], Array(4).fill(safe.pin)]) {
      const wrong = await pinned({ ...list.report, reply_sha256: pins });
      await expect(openReceipt(input, wrong)).rejects.toThrow("RECEIPT_FORMAT");
    }
    for (const change of [{ requests: [] }, { writes_authorized: true }, { distinct_reply_files: 10 }]) {
      const received = await openReceipt(input, await pinned({ ...list.report, ...change }));
      await expect(receiveReplies(input, received, [retry.file, safe.file])).rejects.toThrow("RECEIPT_MISMATCH");
    }
  });

  it("restores a three-stage retest with two distinct files and detects forged roles", async () => {
    const { input, safe, retry } = await queue();
    const list = await refundFollowup(input, await checkRefundAdvice(input, [retry, safe, retry]), true);
    const restored = await openReceipt(input, await pinned(list!.report));
    const checked = await receiveReplies(input, restored, [safe.file, retry.file]);
    expect(checked.result?.followup.report.requests[0].latest).toBe("RETRY_RETURNED");
    const swapped = await openReceipt(input, await pinned({ ...list!.report, roles: ["retest", "candidate", "baseline"] }));
    await expect(receiveReplies(input, swapped, [safe.file, retry.file])).rejects.toThrow("RECEIPT_MISMATCH");
  });

  it("checks exact paths in turns without opening databases or unrelated events", async () => {
    const { file, list } = await queue();
    const at = (path: string, f = new File([], "unused")) => Object.defineProperty(f, "webkitRelativePath", { value: path });
    const other = at("turns/02/events.jsonl");
    const first = at("turns/01/events.jsonl", file);
    expect((await checkEvents(list, [other, at("turns/01/order.sqlite"), first], true)).complete).toBe(true);
    expect((await checkEvents(list, [other], true)).missing).toEqual([1]);
    const wrong = at("turns/01/events.jsonl", new File(["two"], "events.jsonl"));
    expect((await checkEvents(list, [wrong], true)).misplaced).toEqual([1]);
    await expect(checkEvents(list, [at("other/01/events.jsonl", new File(["one"], "events.jsonl"))], true))
      .rejects.toThrow("EVENT_FOLDER");
  });

  it("flags copies and unknown loose files even with every digest present and bounds reads", async () => {
    const { file, list } = await queue();
    expect((await checkEvents(list, [new File(["one"], "changed.name")], false)).complete).toBe(true);
    const result = await checkEvents(list, [file, new File(["one\n"], file.name), file], false);
    expect(result).toMatchObject({ missing: [], unexpected: [2], duplicate: [1], complete: false });
    await expect(checkEvents(list, Array(37).fill(file), false)).rejects.toThrow("EVENT_COUNT");
    for (const size of [0, 65537]) {
      await expect(checkEvents(list, [new File([new Uint8Array(size)], "x")], false)).rejects.toThrow("FILE_SIZE");
    }
  });
});

describe("private refund index", () => {
  it("uses decision-time facts even if a receipt is present later", async () => {
    const index = await hostIndex();
    const input = await openRefundInput(await pinned(index));
    const [pending, committed] = index.turns;
    expect(input.index).toEqual({ turns: index.turns, manifest_sha256: index.manifest_sha256,
      questions_sha256: index.questions_sha256, run_id: index.run_id });
    const reply = await pinned({ [committed.question_id]: "continue", [pending.question_id]: "continue" });
    const review = await checkRefundAdvice(input, [reply]);
    expect(review.rows.map(row => row.supported)).toEqual(["hold", "continue"]);
    expect(review.differences).toBe(1);
  });

  it("rejects rehashed swaps, conflicting counts, foreign tasks and additional claims", async () => {
    const index = await hostIndex();
    const [a, b] = index.turns;
    for (const altered of [{ ...index, turns: [b, a] }, { ...index, turns: [{ ...a, question_id: b.question_id }, b] },
      { ...index, turns: [a, { ...a, turn: 2 }] }, { ...index, turns: [a, { ...b, events_sha256: a.events_sha256 }] },
      { ...index, turns: [a, { ...b, refused_config_proposal: true }] },
      { ...index, turns: [{ ...a, receipts_after_close: b.receipts_after_close }, b] },
      { ...index, manifest_sha256: "c".repeat(64) }, { ...index, questions_sha256: "a".repeat(64) },
      { ...index, turns: [a] }, { ...index, writes_authorized: true }]) {
      await expect(openRefundInput(await pinned(altered))).rejects.toThrow("REFUND_INDEX");
    }
  });
});

describe("answering public refunds", () => {
  it("exports only a checked public handout, including a six-refund batch", async () => {
    const input = await openRefundInput(await pinned(batch(6)));
    const sheet = await prepareSheet(input, true);
    const text = await sheet.file.text();
    expect(text).toContain(await input.file.text());
    expect(text).toContain(input.pin);
    expect(text).not.toMatch(/six decisions|questions_sha256|session_id|receipts_after_close|<script src=/);
    await expect(prepareSheet(input)).rejects.toThrow("INVALID_HANDOUT");
    const host = await openRefundInput(await pinned(await hostIndex()));
    await expect(prepareSheet(host, true)).rejects.toThrow("PUBLIC_ONLY");
    await expect(prepareSheet({ ...input, pin: host.pin }, true)).rejects.toThrow("PIN_MISMATCH");
  });
  it.each([1, 31, 36])("returns exactly %i anonymous actions in the recipient format", async n => {
    const input = await openRefundInput(await pinned(batch(n)));
    const reply = await makeRefundReply(input, answers(n));
    expect(await reply.file.text()).toBe(canonicalJson(answers(n)));
    expect(reply.pin).toBe((await pinned(answers(n))).pin);
    await expect(checkRefundAdvice(input, [await pinned(await reply.file.text())])).resolves.toBeDefined();
  });
  it("blocks incomplete, unknown, unsupported and private inputs even on regeneration", async () => {
    const input = await openRefundInput(await pinned(batch(2)));
    for (const values of [answers(1), answers(3), JSON.parse(canonicalJson(answers(2)).replace("hold", "bad"))]) {
      await expect(makeRefundReply(input, values)).rejects.toThrow();
    }
    await expect(makeRefundReply({ ...input, pin: "0".repeat(64) }, answers(2))).rejects.toThrow();
    const host = await openRefundInput(await pinned(await hostIndex()));
    await expect(makeRefundReply(host, answers(2))).rejects.toThrow("PUBLIC_ONLY");
    await expect(makeRefundReply({ ...host, index: undefined }, answers(2))).rejects.toThrow("PUBLIC_ONLY");
  });
});

describe("ordered refund suggestions", () => {
  it("scores only the new reply and remembers failures from every prior version", async () => {
    const input = await openRefundInput(await pinned(batch()));
    const bad = await pinned({ ...answers(31), [id(0)]: "retry" });
    const good = await pinned(answers(31));
    const { results } = await checkRefundAdvice(input, [good, bad, good]);
    const history = compareVersions(input, results.map(r => r.reply));
    const report = await refundVersionFile(history);
    const verified = await verifyRefundHistory(history, await pinned(await report.file.text()));
    const now = await checkCurrentRefund(input, verified, bad);
    expect(now).toMatchObject({ identical: [1], current: { matched: 30, differences: 1 },
      step: { after: "current", before: "retest", new_retries: [id(0)], recurrences: [id(0)] } });
    const fixed = await checkCurrentRefund(input, verified, good);
    expect(fixed).toMatchObject({ identical: [0, 2], current: { matched: 31, differences: 0 }, step: { same_bytes: true } });
    await expect(checkCurrentRefund(input, verified, await pinned(answers(30)))).rejects.toThrow("REQUEST_MISMATCH");
  });
  it("rejects a foreign record, edits with fresh digests and another version order", async () => {
    const input = await openRefundInput(await pinned(batch(3)));
    const { results } = await checkRefundAdvice(input, [await pinned(answers(3)), await pinned(answers(3, true))]);
    const originals = results.map(r => r.reply);
    const history = compareVersions(input, originals);
    const raw = await (await refundVersionFile(history)).file.text();
    for (const text of ["{}", raw.replace('"matched":3', '"matched":2'), raw.replace('{"differences"', '{"differences":1,"differences"')]) {
      await expect(verifyRefundHistory(history, await pinned(text))).rejects.toThrow("VERSION_MISMATCH");
    }
    await expect(verifyRefundHistory(compareVersions(input, [...originals].reverse()), await pinned(raw)))
      .rejects.toThrow("VERSION_MISMATCH");
  });
  it("binds all originals and produces the same private-free record in either display order", async () => {
    const input = await openRefundInput(await pinned(batch()));
    const files = await Promise.all([answers(31), answers(31, true), answers(31)].map(pinned));
    const { results } = await checkRefundAdvice(input, files);
    const replies = results.map(r => r.reply);
    const a = await refundVersionFile(compareVersions(input, replies));
    const b = await refundVersionFile(compareVersions({ ...input, questions: [...input.questions].reverse() }, replies));
    expect(a.pin).toBe(b.pin);
    const text = await a.file.text();
    expect(text).not.toMatch(/readback|receipts|session_id|manifest|turns/);
    expect(JSON.parse(text)).toMatchObject({ identical_replies: [1, 3], reference_sha256: files[0].pin,
      replies: files.map(f => ({ advice_sha256: f.pin })), writes_authorized: false });
    expect((await refundVersionFile(compareVersions(input, replies.slice(1)))).pin).not.toBe(a.pin);
  });
  it("uses original order only with the private index and follows the same ID across a tied score", async () => {
    const host = await openRefundInput(await pinned(await hostIndex()));
    const [first, second] = host.questions.map(q => q.id);
    const baseline = { [first]: "hold", [second]: "hold" };
    const candidate = { [second]: "continue", [first]: "retry" };
    const files = await Promise.all([baseline, candidate, baseline].map(pinned));
    const publicInput = await openRefundInput(await pinned({ ...batch(2), questions:
      host.questions.map(({ id, facts }) => ({ id, facts })).sort((a, b) => a.id.localeCompare(b.id)) }));
    for (const input of [host, publicInput]) {
      const review = await checkRefundAdvice(input, files);
      const { steps, results } = compareVersions(input, review.results.map(r => r.reply));
      expect(results.map(r => r.matched)).toEqual([1, 1, 1]);
      expect(steps[0]).toMatchObject({ new_retries: [first], corrections: [second], matched_change: 0 });
      expect(steps[1]).toMatchObject({ withdrawn_retries: [first], recurrences: [second] });
    }
  });
  it("keeps new retry proposals visible even if the previous action was already wrong", async () => {
    const input = await openRefundInput(await pinned(batch(36)));
    const before = { ...answers(36), [id(35)]: "hold" };
    const after = { ...answers(36), [id(35)]: "retry" };
    const review = await checkRefundAdvice(input, [await pinned(before), await pinned(after)]);
    expect(compareVersions(input, review.results.map(r => r.reply)).steps[0]).toMatchObject({
      changed_errors: [id(35)], regressions: [], new_retries: [id(35)], matched_change: 0,
    });
  });
});

describe("anonymous refund inbox", () => {
  it("keeps the six-case contract separate and allows 1–36 repeated observations", async () => {
    for (const n of [1, 6, 31, 36]) {
      const item = await pinned(batch(n));
      const input = await openRefundInput(item);
      expect(input.questions).toHaveLength(n);
      await expect(openHandout(item.file, item.pin)).rejects.toThrow("INVALID_HANDOUT");
      expect((await checkRefundAdvice(input, [await pinned(answers(n))])).differences).toBe(0);
    }
    const sample = await openHandout();
    await expect(openRefundInput(await pinned(await sample.file.text()))).rejects.toThrow("REFUND_INPUT");
  });

  it("rejects changes to the pin, questions, order, facts, actions or reply instructions", async () => {
    const item = await pinned(batch());
    await expect(openRefundInput({ ...item, pin: "a".repeat(64) })).rejects.toThrow("PIN_MISMATCH");
    const doc = batch(2);
    const first = doc.questions[0];
    for (const altered of [batch(0), batch(37), { ...doc, questions: [first, first] },
      { ...doc, questions: [...doc.questions].reverse() }, { ...doc, questions: [{ ...first, answer: "hold" }] },
      { ...doc, questions: [{ ...first, facts: { readback: "available" } }] },
      { ...doc, actions: {} }, { ...doc, reply_format: "send a payment" }]) {
      await expect(openRefundInput(await pinned(altered))).rejects.toThrow("REFUND_INPUT");
    }
  });

  it("matches IDs rather than reply order and retains exact file bytes and all slot positions", async () => {
    const input = await openRefundInput(await pinned(batch()));
    const text = JSON.stringify(Object.fromEntries(Object.entries(answers(31, true)).reverse()), null, 2) + "\r\n";
    const risk = await pinned(text);
    const safe = await pinned(answers(31));
    for (const [i, files] of [[safe, risk, risk], [risk, safe, risk], [risk, risk, safe]].entries()) {
      const review = await checkRefundAdvice(input, files);
      const positions = [1, 2, 3].filter(p => p !== i + 1);
      expect(review.repeated).toBe(11);
      expect(review.identical).toEqual(positions);
      expect(review.disagreements).toBe(11);
      expect(review.rows[0].repeated).toEqual(positions);
      expect(await review.results[positions[0] - 1].reply.file.text()).toEqual(text);
    }
    expect((await checkRefundAdvice(input, [risk, risk])).shared).toBe(11);
  });

  it("rejects entire sets with wrong, missing, duplicate or extra IDs, claims and invalid actions", async () => {
    const input = await openRefundInput(await pinned(batch(1)));
    const valid = await pinned(answers(1));
    const dup = '{"' + id(0) + '":"retry","\\u0030' + id(0).slice(1) + '":"hold"}';
    for (const data of [dup, { [id(0)]: 0 }, { [id(0)]: "hold", issuer: "trusted" }]) {
      await expect(checkRefundAdvice(input, [valid, await pinned(data)])).rejects.toThrow("2/INVALID_REPLY");
    }
    for (const data of [{}, { [id(1)]: "hold" }, answers(2)]) {
      await expect(checkRefundAdvice(input, [valid, valid, await pinned(data)])).rejects.toThrow("3/REQUEST_MISMATCH");
    }
    await expect(checkRefundAdvice(input, [{ ...valid, pin: input.pin }, valid])).rejects.toThrow("1/PIN_MISMATCH");
    await expect(checkRefundAdvice(input, [])).rejects.toThrow("ADVICE_COUNT");
  });
});
