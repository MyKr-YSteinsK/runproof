import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../../app/browserChecks";
import { checkFeedback, FeedbackResult } from "./ChangeFeedback";
import { canonicalChange, maxChangeBytes, type ChangeReport } from "./changeReviewApi";

const input = { schema: "runproof.changes.v1", cases: [{
  id: "inv-1", system: "库存", request: "r1", target: "sku", version: 5, expected: { stock: 5 },
  receipt: null, history: null, current: { target: "sku", version: 5, values: { stock: 5 } }, proposal: "active",
}] } satisfies ChangeReport["input"];
const hash = (value: string) => sha256Hex(new TextEncoder().encode(value));
const signal = () => new AbortController().signal;
const file = (text: string) => new File([text], "feedback.json");

async function sample(guess = false) {
  const report: ChangeReport = {
    schema: "runproof.change-report.v1", input, input_sha256: await hash(canonicalChange(input)), writes_authorized: false,
    rows: [{ id: "inv-1", committed: false, current: "same", reason: "MISSING_RECEIPT", assessment: "blocked",
      recommendation: "hold", changed: [] }],
  };
  const steps = [
    { action: "receipt", input_sha256: "a".repeat(64), result: null },
    { action: "hold", input_sha256: "b".repeat(64), result: { recorded: "hold", writes_authorized: false } },
  ].slice(guess ? 1 : 0);
  const response = {
    schema: "runproof.change-feedback.v1", input_sha256: report.input_sha256, engine: guess ? "external" : "rules",
    new_provider_requests: 0, writes_authorized: false,
    rows: [{ id: "inv-1", original: "active", proposal: "hold", challenge: "receipt", steps,
      grounded: !guess, outcome: guess ? "unresolved" : "held", review: { ...report.rows[0], assessment: "supported" } }],
    summary: { supported_before: 0, confirmed: 0, held: +!guess, unresolved: +guess, reads: +!guess },
  };
  return { report, response, raw: canonicalChange(response) };
}

function host(raw: string) {
  const request = vi.fn().mockResolvedValueOnce(Response.json({ schema: "runproof-lab/v1" }))
    .mockImplementationOnce(async (_, options) => new Response(raw, { headers: { "X-Request-Sha256": await hash(options.body) } }));
  vi.stubGlobal("fetch", request);
  vi.stubGlobal("window", { location: { hostname: "127.0.0.1" } });
  return request;
}

afterEach(() => vi.unstubAllGlobals());

describe("bounded proposal revision", () => {
  it("keeps the original proposal visible and separates escalation from confirmation", async () => {
    const { raw, report } = await sample();
    const request = host(raw);
    const outcome = await checkFeedback(report, signal());
    expect(request.mock.calls[1][1].body).toBe(JSON.stringify({ feedback: input }));
    expect(outcome.raw).toBe(raw);
    const markup = renderToStaticMarkup(<FeedbackResult {...outcome} index={0} zh onJump={vi.fn()}
      proposal={{ confirm:"确认", hold:"停手", retry:"重试", active:"现值一致" }} />);
    for (const label of ["本机规则", "有据转人工", "原提议", "现值一致", "回执", "新提议", "停手"]) expect(markup).toContain(label);
  });

  it("replays external actions on the host and leaves a lucky guess unresolved", async () => {
    const { raw, report, response } = await sample(true);
    const request = host(raw);
    const outcome = await checkFeedback(report, signal(), file(raw));
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ feedback: input, trace: response });
    const markup = renderToStaticMarkup(<FeedbackResult {...outcome} index={0} zh={false} onJump={vi.fn()}
      proposal={{ confirm:"Confirm", hold:"Hold", retry:"Retry", active:"Active" }} />);
    for (const label of ["File replay matched", "Unresolved", "reads do not establish", "Authorship is unverified"])
      expect(markup).toContain(label);
  });

  it("rejects unrelated files, changed rows, duplicate fields and altered counts before upload", async () => {
    const { response, raw, report } = await sample(true);
    const request = host(raw);
    for (const invalid of [
      " ".repeat(maxChangeBytes + 1), raw + "\n", '{"probe":"config"}', raw.replace('"reads":0', '"reads":0,"reads":0'),
      canonicalChange({ ...response, input_sha256: "a".repeat(64) }),
      canonicalChange({ ...response, writes_authorized: true }),
      canonicalChange({ ...response, summary: { ...response.summary, confirmed: 1 } }),
      ...[{ id: "other" }, { original: "retry" }, { outcome: "held" }, { proposal: "retry" }].map(delta =>
        canonicalChange({ ...response, rows: [{ ...response.rows[0], ...delta }] })),
    ]) await expect(checkFeedback(report, signal(), file(invalid))).rejects.toThrow();
    expect(request).not.toHaveBeenCalled();
  });

  it("does not replace imported observations with different response bytes or accept a stale request", async () => {
    const { raw, report } = await sample();
    const request = host(raw);
    await expect(checkFeedback(report, signal(), file(raw.replace('"result":null', '"result":{}')))).rejects.toThrow("INVALID");
    expect(request).toHaveBeenCalledTimes(2);
    const controller = new AbortController();
    controller.abort();
    await expect(checkFeedback(report, controller.signal, file(raw))).rejects.toThrow();
    expect(request).toHaveBeenCalledTimes(2);
  });
});
