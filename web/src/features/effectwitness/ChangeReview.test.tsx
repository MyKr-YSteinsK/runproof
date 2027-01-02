import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import ChangeReview, { FindingPanel } from "./ChangeReview";
import { sameSdkTrace, verifyTrace } from "./ChangeStrategy";
import {
  canonicalChange, changeFile, inspectChanges, maxChangeBytes, replaceCase, validateChange, type ChangeReport,
} from "./changeReviewApi";

const hash = (value: string) => sha256Hex(new TextEncoder().encode(value));
const file = (value: string) => new File([value], "input.json");
const hello = () => Response.json({ schema: "runproof-lab/v1" });

async function sample(): Promise<ChangeReport> {
  const receipt = { request: "req-1", target: "sku-8", version: 40 };
  const input: ChangeReport["input"] = { schema: "runproof.changes.v1", cases: [{
    id: "inv-1", system: "库存", ...receipt, expected: { quantity: 12, open: false }, receipt,
    history: [{ ...receipt, values: { quantity: 12, open: false } }],
    current: { target: "sku-8", version: 41, values: { quantity: "12", open: false } }, proposal: "active",
  }] };
  return {
    schema: "runproof.change-report.v1", input, input_sha256: await hash(canonicalChange(input)), writes_authorized: false,
    rows: [{ id: "inv-1", committed: true, current: "different", reason: "MATCH", assessment: "blocked",
      recommendation: "confirm", changed: ["quantity"] }],
  };
}

afterEach(() => vi.unstubAllGlobals());

describe("business change review", () => {
  it("only accepts a trace for the same input, rows and exact offline replay", async () => {
    const report = await sample();
    const route = { review: report.rows[0], steps: [{action:"current"},{action:"active"}] };
    const result = {schema:"runproof.change-agent.v1", engine:"rules", input_sha256:report.input_sha256,
      writes_authorized:false, new_provider_requests:0, rows:[{id:"inv-1", baseline:route, agent:route}]};
    const trace = verifyTrace(canonicalChange(result), report);
    const sdk = canonicalChange({...result, engine:"openjiuwen/rules"});
    expect(sameSdkTrace(sdk, trace)).toBe(true);
    expect(sameSdkTrace(sdk.replace("active","hold"), trace)).toBe(false);
    expect(sameSdkTrace(sdk.replace("inv-1","inv-2"), trace)).toBe(false);
    expect(() => verifyTrace(sdk, report)).toThrow("TRACE");
    expect(() => verifyTrace(canonicalChange(result), {...report, input_sha256:"0".repeat(64)})).toThrow("TRACE");
  });

  it("keeps a historical commit distinct from present values, including text versus numbers", async () => {
    const { input, rows } = await sample();
    const panel = (zh: boolean) => renderToStaticMarkup(<FindingPanel zh={zh} item={input.cases[0]} result={rows[0]} />);
    for (const label of ["原提交", "已证实", "当前字段", "有差异", "已拦截", "当前值与目标不一致", "v40", "v41", "false"])
      expect(panel(true)).toContain(label);
    expect(panel(true)).toContain('class="cr-changed">&quot;12&quot;');
    expect(panel(false)).toContain("Original commit");
    rows[0] = { ...rows[0], committed: false, current: "same", reason: "MISSING_RECEIPT", changed: [], recommendation: "hold" };
    input.cases[0].receipt = null;
    input.cases[0].current!.values.quantity = 12;
    expect(panel(false)).toContain("Matching values alone cannot identify the write");
    expect(panel(true)).toContain("未证实");
    expect(panel(true)).not.toContain("cr-changed");
  });

  it("starts without contacting any service and rejects unrelated files before upload", async () => {
    const request = vi.fn();
    vi.stubGlobal("fetch", request);
    const page = renderToStaticMarkup(<ChangeReview zh />);
    expect(page).toContain("载入示例");
    expect(page).toContain("导入 JSON");
    expect(page).not.toContain("导出核验报告");
    await expect(changeFile(file('{"probe":"config","condition":"restore"}'))).rejects.toThrow("FILE");
    await expect(changeFile(file(" ".repeat(maxChangeBytes + 1)))).rejects.toThrow("SIZE");
    expect(request).not.toHaveBeenCalled();
  });

  it("keeps the unmodified bytes and duplicate keys for the strict host parser", async () => {
    const { input } = await sample();
    const draft = '{"system":"a","system":"b"}';
    const raw = " " + replaceCase(input, 0, draft) + "\n";
    expect(raw).toContain(draft);
    expect(() => replaceCase(input, 0, "{},{}")).toThrow("FILE");
    const request = vi.fn().mockResolvedValueOnce(hello()).mockResolvedValueOnce(Response.json({}, { status: 400 }));
    vi.stubGlobal("fetch", request);
    vi.stubGlobal("window", { location: { hostname: "127.0.0.1" } });
    await expect(inspectChanges(await changeFile(file(raw)), new AbortController().signal)).rejects.toThrow("REJECTED");
    expect(request.mock.calls[1][1]).toMatchObject({ body: raw, redirect: "error", credentials: "omit" });
  });

  it("checks request and input digests, rows, read-only status and the exact report bytes on re-open", async () => {
    const report = await sample();
    const raw = canonicalChange(report);
    expect(await changeFile(file(raw))).toBe(raw);
    const response = (pin: string) => new Response(raw, { headers: { "X-Request-Sha256": pin } });
    const request = vi.fn().mockResolvedValueOnce(hello()).mockResolvedValueOnce(response("wrong"))
      .mockResolvedValueOnce(hello()).mockResolvedValueOnce(response(await hash(raw)));
    vi.stubGlobal("window", { location: { hostname: "127.0.0.1" } });
    vi.stubGlobal("fetch", request);
    const check = () => inspectChanges(raw, new AbortController().signal);
    await expect(check()).rejects.toThrow("INVALID");
    await expect(check()).resolves.toEqual({ raw, report });
    await expect(validateChange({ ...report, input_sha256: "0".repeat(64) })).rejects.toThrow("INVALID");
    await expect(validateChange({ ...report, rows: [{ ...report.rows[0], id: "other" }] })).rejects.toThrow("INVALID");
    await expect(validateChange({ ...report, writes_authorized: true } as unknown as ChangeReport)).rejects.toThrow("INVALID");
  });

  it("matches the host's numeric key ordering and Unicode scalar sorting", () => {
    expect(canonicalChange({ "2": false, "10": true, "库存": "测试" }))
      .toBe('{"10":true,"2":false,"\\u5e93\\u5b58":"\\u6d4b\\u8bd5"}');
    expect(canonicalChange({ "𠀀": 2, "Ａ": 1 })).toBe('{"\\uff21":1,"\\ud840\\udc00":2}');
    expect(() => canonicalChange(Number.MAX_SAFE_INTEGER + 1)).toThrow("INVALID");
  });
});
