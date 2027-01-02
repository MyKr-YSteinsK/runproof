import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, maxChangeBytes, postChange } from "./changeReviewApi";
import type { Workflow } from "./workflowApi";

export type Policy = "independent" | "linked";
export type Version = Policy | "external-a" | "external-b";
export type Source = "agree" | "conflict" | Workflow["input"] | File;
export type Judgment = Pick<Workflow["rows"][number],"status" | "conflicts" | "duplicates" | "blocked_by">;
export type Score = {version:Version; decision:"hold"|"confirm"|"retry"; passed:boolean; correct:number;
  unsafe:number; overheld:number; wrong_basis:number};
type Change = "fixed"|"regressed"|"pass"|"unresolved";
type Row = {id:string; expected:Judgment; left:Judgment; right:Judgment; left_ok:boolean; right_ok:boolean; change:Change};
export type Comparison = {
  schema:"runproof.workflow-comparison.v1"; input:Workflow["input"]; input_sha256:string;
  left:Score; right:Score; first_difference:string|null; expected:"confirm"|"hold";
  reads:number; rows:Row[]; summary:Record<Change,number>; writes_authorized:false; new_provider_requests:0;
  losses?:{id:string;blocked:string[];left_passed:boolean;right_passed:boolean;left_unsafe:number;right_unsafe:number}[];
};
export type Saved = { raw:string; report:Comparison; sha256:string };

const hash = (text:string) => sha256Hex(new TextEncoder().encode(text));
const requireMatch = (ok:boolean) => { if (!ok) throw Error("INVALID"); };
const schema = "runproof.workflow-comparison.v1";

export async function parseComparison(raw:string):Promise<Saved> {
  const doc:Comparison = JSON.parse(raw);
  const {rows, input} = doc;
  requireMatch(doc.schema===schema && raw===canonicalChange(doc) && input.schema==="runproof.workflow.v1" &&
    doc.writes_authorized===false && doc.new_provider_requests===0 && doc.input_sha256===await hash(canonicalChange(input)) &&
    rows.length>=1 && rows.length<=32 && rows.length===input.steps.length && doc.reads===3*rows.length);
  const ids = new Set(rows.map(r=>r.id));
  const order = new Set<string>();
  while (order.size<rows.length) {
    const ready=input.steps.filter(s=>!order.has(s.case.id) && s.after.every(p=>order.has(p)));
    requireMatch(ready.length>0);
    for (const step of ready) {
      requireMatch(ids.has(step.case.id) && !order.has(step.case.id));
      order.add(step.case.id);
    }
  }
  const differences = new Set<string>();
  const changes = {fixed:0,regressed:0,pass:0,unresolved:0};
  for (const [i,r] of rows.entries()) {
    requireMatch(r.id===input.steps[i].case.id);
    for (const value of [r.expected, r.left, r.right]) {
      requireMatch(["verified","unknown","conflict","duplicate","blocked"].includes(value.status));
      for (const links of [value.conflicts, value.duplicates, value.blocked_by])
        requireMatch(Array.isArray(links) && new Set(links).size===links.length && links.every(k=>ids.has(k)));
    }
    if (canonicalChange(r.left)!==canonicalChange(r.right)) differences.add(r.id);
    const delta=r.left_ok ? (r.right_ok?"pass":"regressed") : (r.right_ok?"fixed":"unresolved");
    requireMatch(delta===r.change);
    changes[delta]++;
  }
  requireMatch(canonicalChange(doc.summary)===canonicalChange(changes) &&
    doc.first_difference===([...order].find(k=>differences.has(k)) ?? null) &&
    doc.expected===(rows.every(r=>r.expected.status==="verified")?"confirm":"hold"));
  for (const side of ["left","right"] as const) {
    const score=doc[side];
    const totals={correct:0,unsafe:0,overheld:0,wrong_basis:0};
    for (const row of rows) {
      const result=row[side];
      const correct=canonicalChange(row.expected)===canonicalChange(result);
      requireMatch(correct===(side==="left"?row.left_ok:row.right_ok));
      if (correct) totals.correct++;
      else if (result.status==="verified" && row.expected.status!=="verified") totals.unsafe++;
      else if (result.status!=="verified" && row.expected.status==="verified") totals.overheld++;
      else totals.wrong_basis++;
    }
    requireMatch((Object.keys(totals) as (keyof typeof totals)[]).every(k=>score[k]===totals[k]) &&
      ["hold","confirm","retry"].includes(score.decision) && score.passed===(score.decision===doc.expected && totals.correct===rows.length));
  }
  requireMatch(["independent/linked","linked/independent","external-a/external-b"].includes(doc.left.version+"/"+doc.right.version));
  if (doc.left.version==="external-a") requireMatch(doc.losses===undefined);
  else {
    const verified=new Set(rows.filter(r=>r.expected.status==="verified").map(r=>r.id));
    const trials=doc.losses ?? [];
    requireMatch(Array.isArray(doc.losses) && trials.length===verified.size);
    for (const trial of trials) {
      requireMatch(verified.delete(trial.id) && Array.isArray(trial.blocked) &&
        new Set(trial.blocked).size===trial.blocked.length && trial.blocked.every(k=>ids.has(k) && k!==trial.id) &&
        [trial.left_passed,trial.right_passed].every(p=>typeof p==="boolean") &&
        [trial.left_unsafe,trial.right_unsafe].every(n=>Number.isInteger(n) && n>=0 && n<=rows.length));
    }
  }
  return {raw,report:doc,sha256:await hash(raw)};
}

export async function compareWorkflow(source:Source,left:Policy,right:Policy,signal:AbortSignal):Promise<Saved> {
  const file=source instanceof File;
  let body:string;
  if (file) {
    if (source.size>maxChangeBytes) throw Error("SIZE");
    body=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await source.arrayBuffer());
    // Only the report schema can be forwarded from disk, never a command for a different lab.
    const obj=JSON.parse(body);
    if (obj?.schema!==schema || Object.keys(obj).filter(k=>k!=="losses").sort().join(",")!==
      "expected,external,first_difference,input,input_sha256,left,new_provider_requests,reads,right,rows,schema,summary,writes_authorized")
      throw Error("FILE");
  } else body=canonicalChange({workflow_comparison:source,left,right});
  const raw=await postChange(body,signal,true);
  const saved=await parseComparison(raw);
  if (file) requireMatch(raw===body);
  else {
    const r=saved.report;
    requireMatch(r.left.version===left && r.right.version===right);
    if (typeof source==="string") requireMatch(r.input.id==="ORDER-743" && r.input.steps.length===5 &&
      r.input.steps[1].case.current?.values.stock===(source==="agree"?44:46));
    else requireMatch(canonicalChange(r.input)===canonicalChange(source));
  }
  signal.throwIfAborted();
  return saved;
}
