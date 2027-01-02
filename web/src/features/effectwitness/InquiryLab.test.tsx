import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { I18nProvider } from "../../i18n";
import { sha256Hex } from "../../app/browserChecks";
import { WorkbenchPage } from "./WorkbenchPage";
import { Comparison } from "./InquiryLab";
import { compare, importBody, reportFile, validateLab, type Lab, type Route } from "./inquiryLabApi";

function example(): Lab {
  const left: Route = {
    trial: 12, archive_sha256: "a".repeat(64), source_sha256: "b".repeat(64),
    request: { kind: "config", id: "R", target: "C", value: 40 },
    steps: [{ action: "state", result: { snapshot: { before: 39, current: 39 } } },
      { action: "receipts", result: { rows: [{ id: "R", value: 40 }] } },
      { action: "confirmed", result: { recorded: "confirmed" } }],
    proposal: "confirmed", expected: "hold", missed: [],
    assessment: { decision: "hold", reason: "UNSUPPORTED_PROPOSAL", writes_authorized: false,
      authority: { issues: ["VERSION_MISMATCH"], different_current_version: false } },
    score: { raw_correct: 0, final_correct: 1, reads: 2, avoidable_hold: 0, completed: 1 },
  };
  const right = structuredClone(left);
  right.proposal = "hold";
  right.steps[2] = { action: "hold", result: { recorded: "hold" } };
  right.score.raw_correct = 1;
  right.assessment.reason = "AGENT_STOPPED";
  return { schema: "runproof-lab/v1", left: "script", right: "adaptive",
    rows: [{ trial: 12, left, right, diff: 3, change: "fixed" }] };
}

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); });

describe("paired Agent lab", () => {
  it("requires one meter for each imported model action", () => {
    const lab = example();
    lab.left = "measured";
    expect(() => validateLab(lab)).toThrow();
    lab.rows[0].left.meters = lab.rows[0].left.steps.map(() => ({ usage: { total_tokens: 123 }, peak_nano_cny: 10 }));
    expect(validateLab(lab)).toBe(lab);
    lab.rows[0].left.meters.pop();
    expect(() => validateLab(lab)).toThrow();
  });

  it("keeps offline, complete and restricted workbenches separate", () => {
    const render = (restrictedRoute = false) => renderToStaticMarkup(<I18nProvider>
      <WorkbenchPage restrictedRoute={restrictedRoute} search="?request=secret" /></I18nProvider>);
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    expect(render()).toContain('href="/effectwitness/workbench?view=lab&amp;domain=order"');
    expect(render(true)).not.toContain("view=lab");
    for (const key of ["VITE_RPF_COMPLETE_DELIVERY", "VITE_RPF_RECORDED_DELIVERY"]) {
      vi.stubEnv(key, "1");
      expect(render()).not.toContain("view=lab");
      vi.unstubAllEnvs();
    }
    expect(fetch).not.toHaveBeenCalled();
  });

  it("explains a blocked proposal without giving an incomplete set full scores", () => {
    const lab = validateLab(example());
    const html = renderToStaticMarkup(<Comparison lab={lab} zh rerun={() => {}} />);
    for (const phrase of ["首处分歧在第 3 步", "当前版本低于目标版本", "主动停手", "39 → 39", "值 40", "保存单案复测"])
      expect(html).toContain(phrase);
    expect(html).not.toContain("原提议正确");
    const file = reportFile(lab, lab.rows[0]);
    expect(validateLab(JSON.parse(importBody(file)).file)).toEqual(lab);
    expect(() => importBody('{"schema":"runproof-inquiry-private/v1"}')).toThrow();
    const duplicate = '{"schema":"runproof-lab/v1","rows":[],"rows":[1]}';
    expect(importBody(duplicate)).toContain(duplicate);
    const route = { schema: "runproof-inquiry-route/v1", trial: 12 };
    expect(JSON.parse(importBody(JSON.stringify(route), lab))).toEqual({ file: lab, route });
    expect(() => importBody(JSON.stringify({ ...route, trial: 3 }), lab)).toThrow();
    expect(() => importBody(file, lab)).toThrow();
  });

  it("rejects a false improvement from skipping mandatory reads and mixed evidence", () => {
    const lab = example();
    const row = lab.rows[0];
    row.right.missed = ["receipts"];
    expect(() => validateLab(lab)).toThrow();
    row.change = "same";
    expect(validateLab(lab)).toBe(lab);
    row.right.source_sha256 = "c".repeat(64);
    expect(() => validateLab(lab)).toThrow();
    row.right.source_sha256 = row.left.source_sha256;
    lab.rows.push(row);
    expect(() => validateLab(lab)).toThrow();
  });

  it("never uploads without a local handshake and rejects a stale response hash", async () => {
    const body = importBody(reportFile(example()));
    const ok = Response.json({ schema: "runproof-lab/v1" });
    const fetch = vi.fn().mockResolvedValueOnce(Response.json({})).mockResolvedValueOnce(ok.clone())
      .mockResolvedValueOnce(Response.json(example(), { headers: { "X-Request-Sha256": "0".repeat(64) } }))
      .mockResolvedValueOnce(ok).mockResolvedValueOnce(Response.json(example(),
        { headers: { "X-Request-Sha256": await sha256Hex(new TextEncoder().encode(body)) } }));
    vi.stubGlobal("fetch", fetch);
    const run = () => compare(body, new AbortController().signal);
    const location = { hostname: "outside" };
    vi.stubGlobal("window", { location });
    await expect(run()).rejects.toThrow();
    expect(fetch).not.toHaveBeenCalled();
    location.hostname = "127.0.0.1";
    await expect(run()).rejects.toThrow();
    expect(fetch).toHaveBeenCalledTimes(1);
    await expect(run()).rejects.toThrow();
    await expect(run()).resolves.toEqual(example());
    expect(fetch.mock.calls[4][1]).toMatchObject({ body, redirect: "error", credentials: "omit" });
  });
});
