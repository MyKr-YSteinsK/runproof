import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange } from "./changeReviewApi";
import { ComparisonResult } from "./WorkflowComparison";
import { WorkflowDesk } from "./WorkflowDesk";
import { compareWorkflow, parseComparison, type Comparison, type Judgment } from "./workflowComparisonApi";

const hash = (raw:string) => sha256Hex(new TextEncoder().encode(raw));
const saved = (doc:Comparison) => parseComparison(canonicalChange(doc));
const file = (raw:string) => new File([raw],"workflow-comparison.json");
afterEach(()=>vi.unstubAllGlobals());

async function sample():Promise<Comparison> {
  const ids=["SHIP","INV-1","INV-2"]; // Export order differs from dependency order.
  const input:Comparison["input"]={schema:"runproof.workflow.v1",id:"ORDER-7",steps:[]};
  const rows:Comparison["rows"]=[];
  const correct:Judgment={status:"verified",blocked_by:[],duplicates:[],conflicts:[]};
  for (const [i,id] of ids.entries()) {
    const system=i?"库存":"物流", target=i?"SKU-9":"Parcel-7", version=i===1?18:21;
    const receipt={request:"R-"+id,target,version};
    const expected={stock:i===1?48:44};
    input.steps.push({case:{id,system,proposal:"confirm",...receipt,expected,receipt,history:[{...receipt,values:expected}],
      current:{target,version:21,values:{stock:i===1?46:44}}},after:i?[]:["INV-1","INV-2"]});
    const finding:Judgment=i?{...correct,status:"conflict",conflicts:[ids[3-i]]}:
      {...correct,status:"blocked",blocked_by:["INV-1","INV-2"]};
    rows.push({id,expected:finding,left:correct,right:finding,left_ok:false,right_ok:true,change:"fixed"});
  }
  return {schema:"runproof.workflow-comparison.v1", input, input_sha256:await hash(canonicalChange(input)),
    left:{version:"independent",decision:"confirm",correct:0,unsafe:3,overheld:0,wrong_basis:0,passed:false},
    right:{version:"linked",decision:"hold",correct:3,unsafe:0,overheld:0,wrong_basis:0,passed:true},
    first_difference:"INV-1",expected:"hold",reads:9,rows,summary:{pass:0,unresolved:0,fixed:3,regressed:0},
    losses:[],new_provider_requests:0,writes_authorized:false};
}

describe("workflow comparison",()=>{
  it("offers both controls without loading or forwarding other commands",async()=>{
    const fetch=vi.fn();
    vi.stubGlobal("fetch",fetch);
    const html=renderToStaticMarkup(<WorkflowDesk zh onReplay={vi.fn()}/>);
    expect(html).toContain("库存冲突");
    expect(html).toContain("库存一致");
    expect(html).not.toContain("复测当前整单");
    for (const raw of ['{"workflow":"examples"}','{"trial":"feedback"}',
      '{"schema":"runproof.workflow-comparison.v1","probe":"config"}'," ".repeat(262145)]) {
      await expect(compareWorkflow(file(raw),"independent","linked",new AbortController().signal)).rejects.toThrow();
    }
    expect(fetch).not.toHaveBeenCalled();
  });

  it("opens the first dependency difference and compares the actual same-revision values",async()=>{
    const doc=await sample();
    const result=await saved(doc);
    const markup=renderToStaticMarkup(<ComparisonResult saved={result} zh origin="task" save={vi.fn()} rerun={vi.fn()}/>);
    for (const label of ["首处分歧","INV-1","INV-2","直接下游","SHIP","stock","SKU-9","v21","46","44","误确认","整单暂缓",result.sha256])
      expect(markup).toContain(label);
    expect(markup).toContain("wc-witness");
    expect(markup).not.toContain("wc-local");
  });

  it("distinguishes a dangerous whole-order retry from identical step findings",async()=>{
    const doc=await sample();
    delete doc.losses;
    doc.left={...doc.right,version:"external-a"};
    doc.right={...doc.right,version:"external-b",decision:"retry",passed:false};
    doc.first_difference=null;
    doc.rows=doc.rows.map(r=>({...r,left:r.right,left_ok:true,change:"pass"}));
    doc.summary={...doc.summary,pass:3,fixed:0};
    const result=await saved(doc);
    const markup=renderToStaticMarkup(<ComparisonResult saved={result} zh={false} origin="file" save={vi.fn()} rerun={vi.fn()}/>);
    for (const label of ["Same steps, different overall proposals","Retry · blocked","wc-local","Original failed","External B"])
      expect(markup).toContain(label);
    expect(markup).not.toContain("wc-swap");
    expect(markup).not.toContain("wc-losses");
    await expect(saved({...doc,losses:[]})).rejects.toThrow();
  });

  it("shows independent receipt-loss controls and rejects a duplicated or invented result",async()=>{
    const doc=await sample();
    doc.input.steps[1].case.current!.values.stock=44;
    doc.input_sha256=await hash(canonicalChange(doc.input));
    doc.rows=doc.rows.map(row=>({...row,expected:row.left,right:row.left,left_ok:true,change:"pass"}));
    doc.expected="confirm";
    doc.right.decision="confirm";
    doc.left={...doc.right,version:"independent"};
    doc.first_difference=null;
    doc.summary={...doc.summary,pass:3,fixed:0};
    const losses=doc.losses=doc.rows.map(({id})=>({id,blocked:id==="SHIP"?[]:["SHIP"],left_passed:id==="SHIP",
      right_passed:true,left_unsafe:id==="SHIP"?0:1,right_unsafe:0}));
    const result=await saved(doc);
    const markup=renderToStaticMarkup(<ComparisonResult saved={result} zh origin="agree" save={vi.fn()} rerun={vi.fn()}/>);
    expect(markup).toContain("两版判断与依据一致");
    expect(markup).toContain("wc-losses");
    expect(markup).toContain("通过 A 1/3 · B 3/3");
    expect(markup).toContain("受阻只计新增步骤，误确认按整单计");
    expect(markup).not.toContain("wc-witness");
    await expect(saved({...doc,losses:[losses[0],losses[0],losses[2]]})).rejects.toThrow();
    await expect(saved({...doc,losses:[...losses.slice(0,2),{...losses[2],blocked:["FAKE"]}]})).rejects.toThrow();
  });

  it("rejects edited scores, links, identity, dependencies and first difference",async()=>{
    const doc=await sample();
    const badLink=structuredClone(doc);
    badLink.rows[0].right.blocked_by.push("GHOST");
    const badBasis=structuredClone(doc);
    badBasis.rows[0].right={...badBasis.rows[0].right,blocked_by:[]};
    const cycle=structuredClone(doc);
    cycle.input.steps[1].after=["SHIP"];
    cycle.input_sha256=await hash(canonicalChange(cycle.input));
    for (const bad of [badLink,badBasis,cycle,{...doc,input_sha256:"0".repeat(64)},{...doc,first_difference:"SHIP"},
      {...doc,left:{...doc.left,unsafe:0}},{...doc,right:{...doc.right,decision:"retry" as const}},
      {...doc,reads:10},{...doc,writes_authorized:true as never}])
      await expect(saved(bad)).rejects.toThrow();
  });

  it("binds each response to the current input and requested order of versions",async()=>{
    const doc=await sample();
    vi.stubGlobal("window",{location:{hostname:"127.0.0.1"}});
    const compare=(input:Comparison["input"],reverse=false)=>{
      const left=reverse?"linked":"independent", right=reverse?"independent":"linked";
      vi.stubGlobal("fetch",vi.fn().mockResolvedValueOnce(Response.json({schema:"runproof-lab/v1"}))
        .mockImplementationOnce(async (_:string,init:RequestInit)=>new Response(canonicalChange(doc),{
          headers:{"X-Request-Sha256":await hash(String(init.body))}})));
      return compareWorkflow(input,left,right,new AbortController().signal);
    };
    await expect(compare(doc.input)).resolves.toMatchObject({report:doc});
    await expect(compare({...doc.input,id:"OTHER"})).rejects.toThrow();
    await expect(compare(doc.input,true)).rejects.toThrow();
  });
});
