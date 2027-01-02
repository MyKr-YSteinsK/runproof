import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, maxChangeBytes } from "./changeReviewApi";
import { ProbeResult } from "./WorkflowProbe";
import { WorkflowDesk } from "./WorkflowDesk";
import { parseProbe, probeWorkflow, type Probe, type Sample } from "./workflowProbeApi";

const hash = (raw:string)=>sha256Hex(new TextEncoder().encode(raw));
const file = (text:string)=>new File([text],"workflow-probe.json");
const signal = ()=>new AbortController().signal;
const parse = (report:Probe)=>parseProbe(canonicalChange(report));
afterEach(()=>vi.unstubAllGlobals());

async function sample(name:Sample = "hidden_conflict"):Promise<Probe> {
  const hidden = name.startsWith("hidden_"), mismatch = name.endsWith("conflict");
  const input:Probe["input"] = {schema:"runproof.workflow.v1",id:"ORDER-743",steps:[]};
  const ids=["CFG-01","INV-02","INV-03","SHIP-04","MSG-05"];
  for (const [i,id] of ids.entries()) {
    const target = i===1 || i===2 ? "SKU" : id;
    const receipt = {target,version:i+1,request:"R-"+id};
    const expected:Record<string,number> = i===2 && hidden ? {stock:44,reserved:2} : {stock:44};
    const values:Record<string,number> = i===1 && hidden ? {stock:44,reserved:mismatch?3:2} : i===1 && mismatch ? {stock:46} : expected;
    input.steps.push({after:i ? [ids[i-1]] : [], case:{id,system:"S",proposal:"confirm",...receipt,receipt,expected,
      history:[{...receipt,values:expected}],current:{target,version:i===1?3:i+1,values}}});
  }
  const pair=ids.slice(1,3);
  const reads=pair.map((id,i)=>({id,available:true,matched:pair.slice(0,i)}));
  return {schema:"runproof.workflow-probe.v1",input,input_sha256:await hash(canonicalChange(input)),limit:2,setup_calls:6,
    host:{decision:mismatch ? "hold" : "confirm",pending:mismatch ? ids.slice(1) : [],conflicts:mismatch ? pair : [],
      current_conflicts:mismatch ? [pair] : [],hidden_pairs:hidden ? [pair] : []},
    fixed:{reads:ids.slice(0,2).map(id=>({id,available:true,matched:[]})),pair:[],stop:"limit",calls:8},
    linked:{reads,stop:hidden?"blind":mismatch?"conflict":"limit",calls:8,pair:mismatch && !hidden ? pair : []},
    model:hidden ? {name:"deepseek-flash",calls:3,trace:{reads,stop:"handoff",calls:8,pair:[]}} : null,
    writes_authorized:false,new_provider_requests:0};
}

function respond(report:Probe) {
  vi.stubGlobal("window",{location:{hostname:"127.0.0.1"}});
  vi.stubGlobal("fetch",vi.fn().mockResolvedValueOnce(Response.json({schema:"runproof-lab/v1"}))
    .mockImplementationOnce(async (_:string,init:RequestInit)=>new Response(canonicalChange(report),{
      headers:{"X-Request-Sha256":await hash(String(init.body))}})));
}

describe("targeted workflow reads",()=>{
  it("waits for the operator and rejects non-report commands and invalid limits before posting",async()=>{
    const fetch=vi.fn();
    vi.stubGlobal("fetch",fetch);
    const html=renderToStaticMarkup(<WorkflowDesk zh onReplay={vi.fn()}/>);
    expect(html).toContain("比较取证路径");
    expect(html).toContain("盲区 · 预留量冲突");
    expect(html).not.toContain("下载取证报告");
    for (const raw of ['{"workflow_probe":"agree","limit":2}',canonicalChange({...await sample(),trial:"feedback"}),
      " ".repeat(maxChangeBytes+1)]) await expect(probeWorkflow(file(raw),2,signal())).rejects.toThrow();
    for (const limit of [0,1.5,33]) await expect(probeWorkflow("agree",limit,signal())).rejects.toThrow();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("keeps operator-only originals separate from identical traces when a hidden field changes",async()=>{
    const a=await parse(await sample("hidden_agree")), b=await parse(await sample());
    expect(a.report.linked).toEqual(b.report.linked);
    expect(a.report.model).toEqual(b.report.model);
    const render=(saved:typeof a)=>renderToStaticMarkup(<ProbeResult saved={saved} origin="测试" save={vi.fn()} t={cn=>cn}/>);
    expect(render(a)).toContain("原提交有据");
    const markup=render(b);
    for (const word of ["整单暂缓","已用完查询次数","可见字段不足","主动交回核验","相同请求复用记录","工具不可见","reserved",b.sha256])
      expect(markup).toContain(word);
    expect(markup.slice(0,markup.indexOf("wp-gaps"))).not.toContain("reserved");
  });

  it("displays the observed conflicting pair without inferring a live model trial",async()=>{
    const saved=await parse(await sample("conflict"));
    const html=renderToStaticMarkup(<ProbeResult saved={saved} origin="Task" save={vi.fn()} t={(_,en)=>en}/>);
    for (const text of ["Conflict located","INV-02 ↔ INV-03","Read limit reached","Hold workflow","No live model call"])
      expect(html).toContain(text);
    expect(html).not.toContain("DeepSeek");
  });

  it("rejects invented calls, reads, matching steps, stop reasons, decision and authority",async()=>{
    const doc=await sample();
    const {fixed,host,model}=doc;
    for (const bad of [
      {...doc,setup_calls:9},{...doc,input_sha256:"0".repeat(64)},
      {...doc,host:{...host,decision:"confirm" as const}},{...doc,host:{...host,current_conflicts:[["GHOST","INV-02"]]}},
      {...doc,model:{...model!,calls:4}},{...doc,model:{...model!,trace:{...model!.trace,stop:"complete" as const}}},
      {...doc,fixed:{...fixed,calls:7}},{...doc,fixed:{...fixed,reads:[fixed.reads[0],fixed.reads[0]]}},
      {...doc,fixed:{...fixed,stop:"conflict" as const,pair:["INV-02","INV-03"]}},
      {...doc,fixed:{...fixed,reads:[{...fixed.reads[0],matched:["INV-02"]},fixed.reads[1]]}},
      {...doc,writes_authorized:true as never},{...doc,new_provider_requests:1 as never},
    ]) await expect(parse(bad)).rejects.toThrow("INVALID");
  });

  it("binds the source and limit and compares every byte on re-open",async()=>{
    const doc=await sample();
    respond(doc);
    await expect(probeWorkflow("hidden_conflict",2,signal())).resolves.toMatchObject({report:doc});
    respond(doc);
    await expect(probeWorkflow("hidden_agree",2,signal())).rejects.toThrow("INVALID");
    respond(doc);
    await expect(probeWorkflow(doc.input,3,signal())).rejects.toThrow("INVALID");
    respond(doc);
    await expect(probeWorkflow({...doc.input,id:"OTHER"},2,signal())).rejects.toThrow("INVALID");
    respond(doc);
    const raw=canonicalChange(doc);
    await expect(probeWorkflow(file(raw),9,signal())).resolves.toMatchObject({raw});
    respond(doc);
    await expect(probeWorkflow(file(canonicalChange({...doc,limit:9})),9,signal())).rejects.toThrow("INVALID");
  });
});
