import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, maxChangeBytes, postChange, validateChange, type ChangeCase, type Finding } from "./changeReviewApi";

export const workflowExample = '{"workflow":"examples"}';
export const csvKeys = ["id", "system", "request", "target", "version", "proposal", "expected", "receipt", "history", "current", "after"] as const;
type Columns = Record<typeof csvKeys[number], string>;
export const defaultColumns = Object.fromEntries(csvKeys.map(k => [k, k])) as Columns;

const states = ["verified", "blocked", "unknown", "conflict", "duplicate"] as const;
const reads = ["receipt", "history", "current"] as const;
type Read = typeof reads[number];
type State = typeof states[number];
type Step = { action: Read | "confirm" | "hold"; result: unknown; input_sha256: string };
type Row = {
  id: string; status: State; review: Finding;
  agent: { request: unknown; steps: Step[]; proposal: "confirm" | "hold"; review: Finding };
  blocked_by: string[]; duplicates: string[]; conflicts: string[];
  next: Read | "reconcile" | "deduplicate" | "upstream" | "none";
};
export type Workflow = {
  schema: "runproof.workflow-report.v1"; status: "verified" | "partial" | "hold";
  input: { schema: "runproof.workflow.v1"; id: string; steps: {case: ChangeCase; after: string[]}[] };
  input_sha256: string; rows: Row[]; priority: string[]; summary: Record<State | "reads", number>;
  writes_authorized: false; new_provider_requests: 0;
};

const digest = (value: unknown) => sha256Hex(new TextEncoder().encode(canonicalChange(value)));
const validId = (value: string) => typeof value === "string" && /^[A-Za-z0-9_.:-]{1,64}$/.test(value);

export async function workflowFile(file: File, mapping?: {id: string; columns: Columns}) {
  if (file.size > maxChangeBytes) throw Error("SIZE");
  if (mapping && !validId(mapping.id)) throw Error("WORKFLOW_ID");
  try {
    const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: !mapping }).decode(await file.arrayBuffer());
    if (mapping) return JSON.stringify({ schema:"runproof.workflow-csv.v1", ...mapping, csv:raw });
    const data = JSON.parse(raw);
    const keys = Object.keys(data).sort().join(",");
    // Keep the original JSON bytes so the strict host parser can detect duplicate keys.
    if (data.schema === "runproof.workflow.v1" && keys === "id,schema,steps" ||
        data.schema === "runproof.workflow-csv.v1" && keys === "columns,csv,id,schema" ||
        data.schema === "runproof.workflow-report.v1" &&
        keys === "input,input_sha256,new_provider_requests,priority,rows,schema,status,summary,writes_authorized") return raw;
  } catch { throw Error("FILE"); }
  throw Error("FILE");
}

export const gaps = (item: ChangeCase) => (["receipt", "history", "current"] as const)
  .filter(name => item[name] === null || (name === "history" && !item.history?.length));

// Preserve every original field except empty evidence slots. Send the supplied
// case verbatim so duplicate keys still reach the host's strict parser.
export async function appendEvidence(input: Workflow["input"], index: number, file: File) {
  if (file.size > maxChangeBytes) throw Error("SIZE");
  const original = input.steps[index].case;
  const matches = (row: ChangeCase["receipt"]) => row?.request === original.request &&
    row.target === original.target && row.version === original.version;
  try {
    const raw = new TextDecoder("utf-8", {fatal:true, ignoreBOM:true}).decode(await file.arrayBuffer());
    const candidate: ChangeCase = JSON.parse(raw);
    const merged = {...original};
    let added = false;
    for (const field of gaps(original)) {
      if (canonicalChange(candidate[field]) === canonicalChange(original[field])) continue;
      if (field === "receipt" && !matches(candidate.receipt) ||
          field === "history" && (!candidate.history?.length || !candidate.history.every(matches)) ||
          field === "current" && (candidate.current?.target !== original.target || candidate.current.version < original.version))
        throw Error("MISMATCH");
      Object.assign(merged, {[field]:candidate[field]});
      added = true;
    }
    if (!added || canonicalChange(merged) !== canonicalChange(candidate)) throw Error("MISMATCH");
    const steps = input.steps.map((step, i) => i === index
      ? '{"after":' + canonicalChange(step.after) + ',"case":' + raw + '}' : canonicalChange(step));
    return '{"schema":"runproof.workflow.v1","id":' + canonicalChange(input.id) + ',"steps":[' + steps.join(",") + ']}';
  } catch { throw Error("SUPPLEMENT"); }
}

// Only generate CSV for this fixed example. User-supplied fields never become spreadsheet formulas.
export function workflowTemplate() {
  const sample = (id: string, system: string, after: string[]) => {
    const key = { request:"REQ-" + id, target:"ORDER-431", version:1 };
    const expected = { recorded:true };
    return [id,system,key.request,key.target,"1","confirm",expected,after.length ? null : key,
      [{ ...key, values:expected }],{ target:key.target, version:1, values:expected },after]
      .map(value => typeof value === "string" ? value : '"' + JSON.stringify(value).replaceAll('"', '""') + '"').join(",");
  };
  return [csvKeys.join(","), sample("INV", "inventory", []), sample("SHIP", "shipping", ["INV"])].join("\r\n") + "\r\n";
}

async function checkWorkflow(data: Workflow, body: string) {
  const { input, rows, priority, summary } = data;
  const source = JSON.parse(body);
  if (data.schema !== "runproof.workflow-report.v1" || data.writes_authorized !== false ||
      data.new_provider_requests !== 0 || input.schema !== "runproof.workflow.v1" || !validId(input.id) ||
      !Array.isArray(input.steps) || !Array.isArray(rows) || rows.length !== input.steps.length ||
      !Array.isArray(priority) || data.input_sha256 !== await digest(input)) throw Error("INVALID");
  if (body !== workflowExample && (source.schema === "runproof.workflow-csv.v1"
    ? source.id !== input.id : canonicalChange(source) !== canonicalChange(source.schema === input.schema ? input : data)))
    throw Error("INVALID");

  const batch = { schema:"runproof.changes.v1" as const, cases:input.steps.map(s => s.case) };
  await validateChange({ schema:"runproof.change-report.v1", input:batch, input_sha256:await digest(batch),
    rows:rows.map(row => row.review), writes_authorized:false });
  const ids = new Set(rows.map(r => r.id));
  const open = rows.filter(row => row.status !== "verified");
  if (priority.length !== open.length || !open.every(r => priority.includes(r.id)) ||
      states.some(state => rows.filter(r => r.status === state).length !== summary[state]) ||
      summary.reads !== rows.reduce((n, row) => n + row.agent.steps.length - 1, 0) ||
      data.status !== (open.length === 0 ? "verified" : summary.verified ? "partial" : "hold")) throw Error("INVALID");
  for (const [i,row] of rows.entries()) {
    const { steps, proposal, review, request } = row.agent;
    const parents = input.steps[i].after;
    const upstream = parents.filter(id => priority.includes(id));
    const status = row.conflicts.length ? "conflict" : row.duplicates.length ? "duplicate" :
      upstream.length ? "blocked" : row.review.committed ? "verified" : "unknown";
    if (row.id !== row.review.id || row.id !== review.id || !states.includes(row.status) ||
        row.status !== status || canonicalChange(row.blocked_by) !== canonicalChange(upstream) ||
        parents.includes(row.id) || upstream.some(id => priority.indexOf(id) >= priority.indexOf(row.id)) ||
        (status === "unknown" ? !reads.includes(row.next as Read) :
          row.next !== {verified:"none", blocked:"upstream", conflict:"reconcile", duplicate:"deduplicate"}[status]) ||
        [parents, row.conflicts, row.duplicates, row.blocked_by].some(list =>
          !Array.isArray(list) || list.some(id => !ids.has(id)) || new Set(list).size !== list.length) ||
        !["confirm","hold"].includes(proposal) || !Array.isArray(steps) || steps.length < 2 || steps.length > 4 ||
        steps.at(-1)?.action !== proposal || !steps.slice(0,-1).every(step => reads.includes(step.action as Read)) ||
        new Set(steps.map(step => step.action)).size !== steps.length ||
        canonicalChange(steps.at(-1)?.result) !== canonicalChange({ recorded:proposal === "confirm" ? "confirmed" : "hold",
          writes_authorized:false })) throw Error("INVALID");
    const observations: Record<string, unknown> = {};
    for (const step of steps) {
      if (step.input_sha256 !== await digest({request, observations})) throw Error("INVALID");
      observations[step.action] = step.result;
    }
  }
}

export async function inspectWorkflow(body: string, signal: AbortSignal) {
  const raw = await postChange(body, signal, true);
  try {
    const report: Workflow = JSON.parse(raw);
    if (raw !== canonicalChange(report)) throw Error("INVALID");
    await checkWorkflow(report, body);
    signal.throwIfAborted();
    return {raw, report};
  } catch { throw Error("INVALID"); }
}
