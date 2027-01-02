import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange } from "./changeReviewApi";
import FeedbackTrial, { divergence, parseTrial, TrialResults } from "./FeedbackTrial";

const hash = (text: string) => sha256Hex(new TextEncoder().encode(text));

async function sample() {
  const cases = Array.from({ length:12 }, (_, n) => ({
    request:"request-" + n, target:"item-" + n, system:"booking", id:"case-" + n,
    version:10, expected:{ seat:3 }, receipt:null, history:null,
    current:{ target:"item-" + n, version:10, values:{ seat:3 } }, proposal:"active",
  }));
  const input = { schema:"runproof.changes.v1", cases };
  let number = 0;
  const step = (action: string) => ({
    action, input_sha256:String(++number).padStart(64,"0"),
    result:action === "hold" ? { recorded:"hold", writes_authorized:false } : null,
    meter:{ wire_sha256:String(number).padStart(64,"a"), usage:{prompt_tokens:20,completion_tokens:5} },
  });
  const route = (id: string, extra: boolean) => ({
    proposal:"hold", outcome:"held", grounded:true, missing:[] as string[], steps:[...(extra ? [step("history")] : []),step("receipt"),step("hold")],
    review:{id, committed:false, recommendation:"hold", assessment:"supported", reason:"MISSING_RECEIPT", current:"same", changed:[]},
  });
  const rows = cases.map(({id}, i) => ({
    id, original:"active", challenge:"receipt", blind:route(id, i === 0), guided:route(id, false),
  }));
  const counts = { confirmed:0, held:12, unresolved:0, invalid:0, reads:12, calls:24, retries:0 };
  return { schema:"runproof.feedback-trial.v1", engine:"openjiuwen/deepseek-flash",
    input_sha256:await hash(canonicalChange(input)), input, rows, new_provider_requests:0, writes_authorized:false,
    summary:{ blind:{...counts, reads:13, calls:25}, guided:counts } };
}

afterEach(() => vi.unstubAllGlobals());

describe("paired model investigations", () => {
  it("only loads from an active tab, never on render", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    expect(renderToStaticMarkup(<FeedbackTrial zh active={false} />)).toBe("");
    expect(renderToStaticMarkup(<FeedbackTrial zh active />)).toContain("正在复算");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("preserves exact download bytes and locates the first different step despite equal dispositions", async () => {
    const raw = canonicalChange(await sample());
    const saved = await parseTrial(raw);
    expect(saved.raw).toBe(raw);
    expect(saved.sha256).toBe(await hash(raw));
    expect(divergence(saved.data.rows[0])).toBe(0);
    expect(divergence(saved.data.rows[1])).toBe(-1);
    const markup = renderToStaticMarkup(<TrialResults saved={saved} zh />);
    for (const word of ["少查 1 次","第 1 步开始不同","有据转人工","原提交未证实","缺少原回执",saved.sha256])
      expect(markup).toContain(word);
  });

  it("calls out loss of evidence instead of praising fewer reads or a matching guess", async () => {
    const data = await sample();
    const reduced = data.rows[0].guided;
    reduced.steps.shift();
    reduced.missing = ["receipt"];
    reduced.grounded = false;
    reduced.outcome = "unresolved";
    Object.assign(data.summary.guided, { held:11, unresolved:1, reads:11, calls:23 });
    const saved = await parseTrial(canonicalChange(data));
    const markup = renderToStaticMarkup(<TrialResults saved={saved} zh={false} />);
    for (const word of ["Regression","Unresolved","Right answer, missing proof","Still needed · Read receipt"]) expect(markup).toContain(word);
  });

  it("separates a metered invalid tool response from errors and excludes it from paired changes", async () => {
    const data = await sample();
    const route = data.rows[0].blind;
    Object.assign(route, { proposal:null, grounded:false, outcome:"invalid" });
    Object.assign(route.steps.at(-1)!, { action:"invalid", result:{error:"CALL_REQUIRED"} });
    Object.assign(data.summary.blind, { held:11, invalid:1 });
    Object.assign(data.rows[0].guided, { proposal:"retry", grounded:false, outcome:"unresolved" });
    Object.assign(data.rows[0].guided.steps.at(-1)!, { action:"retry", result:{recorded:"retry",writes_authorized:false} });
    Object.assign(data.summary.guided, { held:11, unresolved:1, retries:1 });
    const saved = await parseTrial(canonicalChange(data));
    const markup = renderToStaticMarkup(<TrialResults saved={saved} zh />);
    for (const label of ["完整配对 11 / 12","查询 11 → 11","不计入配对比较","未按要求调用工具","没有形成提议，已计量","重发提议已拦截，未执行"]) expect(markup).toContain(label);
    expect(markup).not.toContain("失去依据");
    route.proposal = "hold";
    await expect(parseTrial(canonicalChange(data))).rejects.toThrow("INVALID");
  });

  it("rejects mixed cases, reused requests, invalid summaries and unexpected effects", async () => {
    const data = await sample();
    const route = data.rows[0].blind;
    const changed = (delta: object) => ({...data, rows:[{ ...data.rows[0],blind:{...route,...delta} }, ...data.rows.slice(1)]});
    for (const record of [
      {...data, new_provider_requests:1}, {...data, writes_authorized:true}, {...data, input_sha256:"a".repeat(64)},
      {...data, rows:data.rows.slice(1)}, {...data, rows:[...data.rows].reverse()},
      {...data, summary:{...data.summary, guided:data.summary.blind}},
      changed({steps:[route.steps[0],...route.steps]}), changed({proposal:"retry"}), changed({outcome:"confirmed"}),
      changed({steps:[route.steps[0],data.rows[1].guided.steps[0],route.steps[2]]}),
      changed({missing:["history"]}),
      changed({review:{...route.review, reason:"VALUE_MISMATCH"}}),
    ]) await expect(parseTrial(canonicalChange(record))).rejects.toThrow("INVALID");
    await expect(parseTrial(canonicalChange(data) + "\n")).rejects.toThrow("INVALID");
  });
});
