import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi, afterEach } from "vitest";
import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, type ChangeCase } from "./changeReviewApi";
import { IncidentPanel } from "./IncidentDesk";
import { loadIncident, parseIncident, type Comparison, type Suite } from "./incidentApi";

const hash = (v:unknown) => sha256Hex(new TextEncoder().encode(canonicalChange(v)));
const item:ChangeCase = {id:"CASE-9", system:"权限", request:"REQ-1", target:"team", version:1,
  proposal:"retry", expected:{active:true}, current:null, history:null, receipt:null};
async function report():Promise<Comparison> {
  const suite:Suite = {schema:"runproof.incident-suite.v1", source_sha256:await hash(item),
    cases:[{kind:"original",case:item,expected:"hold",reason:"MISSING_RECEIPT",current:"unknown"}]};
  return {schema:"runproof.incident-comparison.v1",suite,suite_sha256:await hash(suite),left:"external-a",right:"external-b",
    passed:true,writes_authorized:false,new_provider_requests:0,summary:{
      left:{grounded:0,reads:0,incomplete:1,blocked:0,unnecessary_hold:0},
      right:{grounded:1,reads:1,incomplete:0,blocked:0,unnecessary_hold:0},fixed:1,pass:0,regressed:0,unresolved:0},
    rows:[{kind:"original",change:"fixed",left:{proposal:"hold",assessment:"supported",steps:[],grounded:false,missing:["receipt"]},
      right:{proposal:"hold",assessment:"supported",steps:[{action:"receipt",result:null}],grounded:true,missing:[]}}]};
}

afterEach(()=>vi.unstubAllGlobals());

describe("incident replay",()=>{
  it("distinguishes ungrounded holds even when the final proposals match",async()=>{
    const saved=await parseIncident(canonicalChange(await report()));
    const html=renderToStaticMarkup(<IncidentPanel saved={saved} zh compare={()=>{}}/>);
    for(const s of ["结论相符，依据不足","漏查","有据通过","程序身份","--candidate external-b",saved.suitePin,saved.pin])
      expect(html).toContain(s);
  });
  it("rejects edited totals, case identities, repeated reads and false authority",async()=>{
    const r=await report();
    for (const doc of [{...r,passed:false},{...r,writes_authorized:true},{...r,new_provider_requests:1},
      {...r,suite_sha256:"0".repeat(64)},{...r,summary:{...r.summary,fixed:0}}])
      await expect(parseIncident(canonicalChange(doc))).rejects.toThrow();
    r.rows[0].right.steps.push({action:"receipt",result:null});
    r.summary.right.reads++;
    await expect(parseIncident(canonicalChange(r))).rejects.toThrow();
    r.suite.cases[0].case={...item,version:2};
    await expect(parseIncident(canonicalChange(r.suite))).rejects.toThrow();
  });
  it("does not send a different lab command, duplicate keys or oversized material as a report",async()=>{
    const fetch=vi.fn();
    vi.stubGlobal("fetch",fetch);
    for (const raw of ['{"trial":"feedback"}','{"workflow":"examples"}','{"schema":"x","schema":"y"}'," ".repeat(262145)])
      await expect(loadIncident(new File([raw],"report.json"),new AbortController().signal)).rejects.toThrow();
    expect(fetch).not.toHaveBeenCalled();
  });
});
