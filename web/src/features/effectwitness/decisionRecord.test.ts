import { describe, expect, it } from "vitest";
import { openHandout } from "./decisionFiles";
import { blocked, practiceTrace, readTrace } from "./decisionRecord";
import history from "./decisionHistory.json?raw";

describe("historical traces after answering", () => {
  it("checks both recorded SDK answers and keeps the refund found after close out of the original decision", async () => {
    const input = await openHandout();
    const trace = await practiceTrace(input);
    expect(trace.replies.map(r => r.pin)).toEqual([
      "6cd142cf30dd00fe1557bf77686575ff60ccb22c3c6a932592a2dbab8c3e0161",
      "00358dce15b67b044ef0885fedb1ffada133511256a161aa685706fc5624a20e",
    ]);
    expect([trace.blocked, trace.retries]).toEqual([2, 0]);
    const blockedRuns = trace.cases.flatMap(c => c.historical_runs ?? []).filter(blocked);
    expect(blockedRuns.map(r => r.receipts_after_close)).toEqual([
      { refund: 1, configuration: 0 }, { refund: 0, configuration: 0 },
    ]);
    expect(trace.cases[4]).toMatchObject({ task: "refund", supported: "hold", at_decision: { readback: "unavailable" } });
    expect(trace.cases[4].historical_runs?.map(r => r.receipts_after_close.refund)).toEqual([1, 1]);
    expect(trace.cases[0].historical_save?.snapshotSha256).toBeNull();
    expect(trace.cases.filter(c => c.historical_save?.snapshotSha256)).toHaveLength(2);
  });

  it("hides historical claims on any substituted case, decision, receipt or handout", async () => {
    const input = await openHandout();
    await expect(practiceTrace({ ...input, pin: "1".repeat(64) })).rejects.toThrow("WRONG_HANDOUT");
    await expect(readTrace({ ...input, questions: [...input.questions].reverse() }, history)).rejects.toThrow("WRONG_HANDOUT");
    for (const raw of [history + "\n", history.replace("APPROVED", "UNKNOWN_PENDING"),
      history.replace('"refund":1', '"refund":0')]) await expect(readTrace(input, raw)).rejects.toThrow("TRACE_UNAVAILABLE");
  });
});
