import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, maxChangeBytes } from "./changeReviewApi";
import { WorkflowDesk, WorkflowResult } from "./WorkflowDesk";
import { appendEvidence, defaultColumns, inspectWorkflow, workflowExample, workflowFile, workflowTemplate, type Workflow } from "./workflowApi";

const hash = (value: string) => sha256Hex(new TextEncoder().encode(value));
const file = (value: string) => new File([value], "input.json");
afterEach(() => vi.unstubAllGlobals());

async function sample(): Promise<Workflow> {
  const input: Workflow["input"] = {schema:"runproof.workflow.v1",id:"TASK-9",steps:[]};
  const rows: Workflow["rows"] = [];
  for (const id of ["SHIP","MSG"]) {
    const after = id === "MSG" ? ["SHIP"] : [];
    const request = {id:"C-" + (rows.length + 1), request:"str:1", target:"str:1", version:1, expected:["bool:1"]};
    input.steps.push({after, case:{id, system:id, proposal:"retry", version:1, request:"R-" + id, target:"T",
      expected:{done:true}, receipt:null, history:null, current:null}});
    const review = {id, committed:false, current:"unknown", changed:[], reason:"MISSING_RECEIPT",
      assessment:"blocked", recommendation:"hold"} as const;
    rows.push({id, review:{...review, changed:[]}, blocked_by:after, conflicts:[], duplicates:[],
      status:after.length ? "blocked" : "unknown", next:after.length ? "upstream" : "receipt",
      agent:{request, proposal:"hold", review:{...review, changed:[], assessment:"supported"}, steps:[
        {action:"receipt", result:null, input_sha256:await hash(canonicalChange({request,observations:{}}))},
        {action:"hold", result:{recorded:"hold", writes_authorized:false},
          input_sha256:await hash(canonicalChange({request,observations:{receipt:null}}))},
      ]}});
  }
  return {input, rows, input_sha256:await hash(canonicalChange(input)), priority:["SHIP","MSG"],
    summary:{verified:0,blocked:1,conflict:0,duplicate:0,unknown:1,reads:2}, status:"hold",
    writes_authorized:false, new_provider_requests:0, schema:"runproof.workflow-report.v1"};
}

async function inspect(report: Workflow, body = workflowExample, pin?: string) {
  vi.stubGlobal("window", { location:{hostname:"127.0.0.1"} });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json({ schema:"runproof-lab/v1" }))
    .mockResolvedValueOnce(new Response(canonicalChange(report), {headers:{"X-Request-Sha256":pin ?? await hash(body)}})));
  return inspectWorkflow(body, new AbortController().signal);
}

describe("workflow investigation", () => {
  it("waits for an explicit action and never forwards unrelated commands", async () => {
    const request = vi.fn();
    vi.stubGlobal("fetch", request);
    const page = renderToStaticMarkup(<WorkflowDesk zh onReplay={vi.fn()} />);
    expect(page).toContain("核对订单示例");
    expect(page).toContain("自定义列名");
    expect(page).not.toContain("复测这一步");
    await expect(workflowFile(file(workflowExample))).rejects.toThrow("FILE");
    await expect(workflowFile(file('{"schema":"runproof.workflow.v1","id":"A","steps":[],"probe":"config"}'))).rejects.toThrow("FILE");
    await expect(workflowFile(file(" ".repeat(maxChangeBytes + 1)))).rejects.toThrow("SIZE");
    expect(request).not.toHaveBeenCalled();
  });

  it("preserves JSON duplicate keys for the strict parser and binds CSV headers to the supplied task", async () => {
    const raw = ' {"schema":"runproof.workflow.v1","steps":[],"id":"A","id":"B"} ';
    expect(await workflowFile(file(raw))).toBe(raw);
    const csv = workflowTemplate().replace(/^id,/, "步骤,");
    const mapping = {id:"TASK-9", columns:{...defaultColumns, id:"步骤"}};
    const packet = await workflowFile(file(csv), mapping);
    expect(JSON.parse(packet)).toEqual({schema:"runproof.workflow-csv.v1", csv, ...mapping});
    expect(csv).toContain('"[""INV""]"');
    await expect(workflowFile(file(csv), {...mapping, id:"!"})).rejects.toThrow("WORKFLOW_ID");
    await expect(inspect(await sample(), packet.replace("TASK-9", "TASK-8"))).rejects.toThrow("INVALID");
  });

  it("opens the earliest unresolved step, keeps downstream holds visible and offers step-only retesting", async () => {
    const report = await sample();
    const body = canonicalChange(report);
    expect(await workflowFile(file(body))).toBe(body);
    await expect(inspect(report, body)).resolves.toEqual({raw:body, report});
    await expect(inspect(report, canonicalChange(report.input))).resolves.toEqual({raw:body, report});
    const page = (zh: boolean) => renderToStaticMarkup(<WorkflowResult report={report} zh={zh} onReplay={vi.fn()} />);
    for (const label of ["整单暂缓","上游未清","SHIP · SHIP","回执","停手","复测这一步","请勿整单重试"])
      expect(page(true)).toContain(label);
    expect(page(false)).toContain("Retest step");
    expect(page(false)).toContain("Do not retry the workflow");
  });

  it("only fills missing evidence, retaining unmodified originals and dependency edges", async () => {
    const {input} = await sample();
    const original = structuredClone(input);
    const receipt = {request:"R-MSG",target:"T",version:1};
    const updated = {...input.steps[1].case, receipt};
    const apply = (value: unknown) => appendEvidence(input, 1, file(canonicalChange(value)));
    const checked = JSON.parse(await apply(updated));
    expect(checked.steps[1]).toEqual({after:["SHIP"],case:updated});
    expect(checked.steps[0]).toEqual(input.steps[0]);
    expect(input).toEqual(original);
    for (const wrong of [
      input.steps[1].case, {...updated, proposal:"confirm"}, {...updated, id:"OTHER"}, {...updated, extra:"wrong"},
      {...updated, receipt:{...receipt,request:"R-SHIP"}}, {...updated, current:{target:"OTHER",version:1,values:{}}},
      {...updated, history:[{...receipt,version:2,values:{}}]},
    ]) await expect(apply(wrong)).rejects.toThrow("SUPPLEMENT");
    const duplicate = canonicalChange(updated).replace('"id":"MSG"', '"id":"other","id":"MSG"');
    expect(await appendEvidence(input, 1, file(duplicate))).toContain(duplicate);
    await expect(appendEvidence(checked, 1, file(canonicalChange({...updated,receipt:null})))).rejects.toThrow("SUPPLEMENT");
  });

  it("rejects an altered report, request, action trail, out-of-order priority or hidden dependency", async () => {
    const report = await sample();
    await expect(inspect(report, workflowExample, "wrong")).rejects.toThrow("INVALID");
    await expect(inspect(report, canonicalChange({...report,status:"verified"}))).rejects.toThrow("INVALID");
    await expect(inspect(report, canonicalChange({...report.input,id:"X"}))).rejects.toThrow("INVALID");
    await expect(inspect({...report, input_sha256:"0".repeat(64)})).rejects.toThrow("INVALID");
    await expect(inspect({...report, priority:["MSG","SHIP"]})).rejects.toThrow("INVALID");
    await expect(inspect({...report, summary:{...report.summary,reads:1}})).rejects.toThrow("INVALID");
    await expect(inspect({...report, writes_authorized:true} as unknown as Workflow)).rejects.toThrow("INVALID");
    const stale = structuredClone(report);
    stale.rows[0].agent.steps[0].result = {};
    await expect(inspect(stale)).rejects.toThrow("INVALID");
    report.rows[1].blocked_by = [];
    await expect(inspect(report)).rejects.toThrow("INVALID");
  });
});
