import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, maxChangeBytes, postChange } from "./changeReviewApi";
import type { Workflow } from "./workflowApi";

export type Sample = "agree" | "conflict" | "hidden_agree" | "hidden_conflict";
export type ProbeInput = Workflow["input"];
export type Trace = {
  calls:number;
  stop:"conflict" | "limit" | "blind" | "missing" | "complete" | "handoff" | "invalid" | "unsupported";
  reads:{id:string; matched:string[]; available:boolean}[];
  pair:string[];
};
export type Probe = {
  schema:"runproof.workflow-probe.v1";
  input:ProbeInput;
  input_sha256:string;
  limit:number;
  setup_calls:number;
  fixed:Trace;
  linked:Trace;
  model:null | {name:"deepseek-flash"; calls:number; trace:Trace};
  host:{decision:"confirm" | "hold"; conflicts:string[]; pending:string[]; hidden_pairs:string[][]; current_conflicts:string[][]};
  writes_authorized:false;
  new_provider_requests:0;
};
export type ProbeFile = {raw:string; report:Probe; sha256:string};

const hash = (text:string) => sha256Hex(new TextEncoder().encode(text));
const check = (ok:boolean) => { if (!ok) throw Error("INVALID"); };
export const validLimit = (n:number) => Number.isInteger(n) && n >= 1 && n <= 32;

function reportOnly(raw:string):Probe {
  const doc = JSON.parse(raw);
  check(doc?.schema === "runproof.workflow-probe.v1" && raw === canonicalChange(doc) &&
    Object.keys(doc).sort().join(",") === "fixed,host,input,input_sha256,limit,linked,model,new_provider_requests,schema,setup_calls,writes_authorized");
  return doc;
}

function checkSample(input:ProbeInput, sample:Sample) {
  const first = input.steps[1].case.current?.values;
  const next = input.steps[2].case;
  const hidden = sample.startsWith("hidden_");
  check(input.id === "ORDER-743" && input.steps.length === 5 && first?.stock === (sample === "conflict" ? 46 : 44) &&
    next.current?.values.stock === 44 && first.reserved === (hidden ? (sample === "hidden_conflict" ? 3 : 2) : undefined) &&
    next.expected.reserved === (hidden ? 2 : undefined));
}

export async function parseProbe(raw:string):Promise<ProbeFile> {
  const report = reportOnly(raw);
  const {input, host, setup_calls, limit, model} = report;
  const ids = input.steps.map(s => s.case.id);
  check(input.schema === "runproof.workflow.v1" && report.input_sha256 === await hash(canonicalChange(input)) &&
    report.writes_authorized === false && report.new_provider_requests === 0 && validLimit(limit) &&
    ids.length > 0 && ids.length <= 32 && setup_calls === ids.length + 1 && new Set(ids).size === ids.length &&
    ids.every(id=>typeof id === "string" && !!id));
  const refs = (list:string[], scope = ids) => Array.isArray(list) && list.every(k => scope.includes(k)) &&
    new Set(list).size === list.length;
  check(refs(host.pending) && refs(host.conflicts, host.pending) && host.decision === (host.pending.length ? "hold" : "confirm"));
  for (const pairs of [host.current_conflicts, host.hidden_pairs]) {
    check(Array.isArray(pairs) && pairs.every(pair => refs(pair) && pair.length === 2));
  }
  check(host.current_conflicts.every(pair => refs(pair,host.conflicts)));
  function trace(t:Trace, recorded = false) {
    const stops = recorded ? ["conflict","handoff","invalid","unsupported"] : ["conflict","limit","blind","missing","complete"];
    check(Array.isArray(t.reads) && t.reads.length <= limit && t.calls === setup_calls + t.reads.length && stops.includes(t.stop));
    const seen:string[] = [];
    for (const read of t.reads) {
      const i = ids.indexOf(read.id);
      check(i >= 0 && !seen.includes(read.id) && read.available === (input.steps[i].case.current !== null) &&
        refs(read.matched,seen) && (read.available || !read.matched.length));
      seen.push(read.id);
    }
    check(refs(t.pair,seen) && (t.stop === "conflict" ?
      t.pair.length === 2 && host.current_conflicts.some(pair => refs(t.pair,pair)) &&
      t.reads.some(r => r.id === t.pair[1] && r.matched.includes(t.pair[0])) : !t.pair.length));
    if (!recorded && t.stop !== "conflict") check(seen.length === Math.min(ids.length,limit));
    if (t.stop === "complete") check(seen.length === ids.length);
    if (t.stop === "blind") check(host.hidden_pairs.some(pair => refs(pair,seen)));
    if (t.stop === "limit") check(seen.length === limit);
  }
  trace(report.fixed);
  trace(report.linked);
  check(report.fixed.reads.every(({id},i) => id === ids[i]));
  if (model !== null) {
    check(model.name === "deepseek-flash" && limit === 2 && model.calls === 1 + model.trace.reads.length);
    trace(model.trace,true);
  }
  return {report,raw,sha256:await hash(raw)};
}

export async function probeWorkflow(source:Sample | ProbeInput | File, limit:number, signal:AbortSignal) {
  let body:string;
  if (source instanceof File) {
    if (source.size > maxChangeBytes) throw Error("SIZE");
    body = new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await source.arrayBuffer());
    // Never pass commands to another lab through the report opener.
    reportOnly(body);
  } else {
    check(validLimit(limit));
    body = canonicalChange({workflow_probe:source,limit});
  }
  signal.throwIfAborted();
  const raw = await postChange(body,signal,true);
  const result = await parseProbe(raw);
  if (source instanceof File) check(raw === body);
  else {
    check(result.report.limit === limit);
    if (typeof source === "string") checkSample(result.report.input,source);
    else check(canonicalChange(result.report.input) === canonicalChange(source));
  }
  signal.throwIfAborted();
  return result;
}
