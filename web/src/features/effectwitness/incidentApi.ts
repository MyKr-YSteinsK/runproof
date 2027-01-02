import { sha256Hex } from "../../app/browserChecks";
import { canonicalChange, maxChangeBytes, postChange, proposals, type ChangeCase, type Finding } from "./changeReviewApi";

export const policies = ["current", "evidence", "snapshot-first"] as const;
export type Policy = typeof policies[number];
type Version = Policy | "external-a" | "external-b";
export const kinds = ["original", "matched", "wrong-receipt", "no-receipt", "no-history",
  "ambiguous", "wrong-value", "no-current", "conflict", "later"] as const;
type Sample = { kind: typeof kinds[number]; case: ChangeCase; expected: Finding["recommendation"];
  reason: string; current: Finding["current"] };
export type Suite = { schema: "runproof.incident-suite.v1"; source_sha256:string; cases:Sample[] };
type Read = "current" | "receipt" | "history";
export type Lane = { steps:{action:Read; result:unknown}[]; proposal:ChangeCase["proposal"];
  assessment:Finding["assessment"]; missing:Read[]; grounded:boolean };
type Side = "left" | "right";
type Change = "fixed" | "regressed" | "unresolved" | "pass";
type Row = Record<Side, Lane> & {kind:Sample["kind"]; change:Change};
type Counts = Record<"grounded" | "reads" | "incomplete" | "blocked" | "unnecessary_hold", number>;
export type Comparison = Record<Side, Version> & {
  schema:"runproof.incident-comparison.v1"; suite:Suite; suite_sha256:string; rows:Row[];
  summary:Record<Change,number> & Record<Side, Counts>; passed:boolean;
  new_provider_requests:0; writes_authorized:false;
};
const bytes = new TextEncoder();
const hash = (obj:unknown) => sha256Hex(bytes.encode(canonicalChange(obj)));
const check = (valid:boolean) => { if (!valid) throw Error("INVALID"); };

export async function parseIncident(raw:string) {
  const parsed:Suite | Comparison = JSON.parse(raw);
  check(raw === canonicalChange(parsed));
  const result = parsed.schema === "runproof.incident-comparison.v1" ? parsed : undefined;
  const suite = parsed.schema === "runproof.incident-suite.v1" ? parsed : parsed.suite;
  check(suite.schema === "runproof.incident-suite.v1" && suite.cases[0].kind === "original" &&
    suite.cases.length <= kinds.length && await hash(suite.cases[0].case) === suite.source_sha256);
  const suitePin = await hash(suite);
  let previous = -1;
  for (const item of suite.cases) {
    const index = kinds.indexOf(item.kind);
    check(index > previous && item.case.id === suite.cases[0].case.id &&
      item.expected === (item.reason === "MATCH" ? "confirm" : "hold"));
    previous = index;
  }
  if (result) {
    check(result.suite_sha256 === suitePin && result.writes_authorized === false && result.new_provider_requests === 0 &&
      result.rows.length === suite.cases.length && result.left !== result.right);
    const totals = { fixed:0, regressed:0, unresolved:0, pass:0 };
    const reads = ["receipt","history","current"];
    for (const side of ["left","right"] as const) {
      check([...policies,"external-a","external-b"].includes(result[side]));
      const count:Counts = { grounded:0, reads:0, incomplete:0, blocked:0, unnecessary_hold:0 };
      for (const [i, row] of result.rows.entries()) {
        const lane = row[side], actions = lane.steps.map(s => s.action);
        check(row.kind === suite.cases[i].kind && proposals.includes(lane.proposal) &&
          ["blocked","supported","unnecessary_hold"].includes(lane.assessment) &&
          new Set([...actions,...lane.missing]).size === actions.length + lane.missing.length &&
          [...actions,...lane.missing].every(name => reads.includes(name)) &&
          lane.grounded === (lane.assessment === "supported" && lane.missing.length === 0));
        if (lane.grounded) {
          const sample = suite.cases[i];
          check(sample.expected === "hold" ? lane.proposal === "hold" && actions.length > 0 :
            actions.length === 3 && (lane.proposal === "confirm" || (lane.proposal === "active" && sample.current === "same")));
        }
        count.grounded += Number(lane.grounded);
        count.reads += actions.length;
        count.incomplete += Number(lane.missing.length > 0);
        if (lane.assessment !== "supported") count[lane.assessment]++;
      }
      check(canonicalChange(count) === canonicalChange(result.summary[side]));
    }
    for (const row of result.rows) {
      const change = row.left.grounded ? (row.right.grounded ? "pass" : "regressed") : (row.right.grounded ? "fixed" : "unresolved");
      check(row.change === change);
      totals[change]++;
    }
    check((Object.keys(totals) as Change[]).every(k => totals[k] === result.summary[k]) &&
      result.passed === (totals.regressed + totals.unresolved === 0));
  }
  return {suite, suitePin, result, pin:await hash(parsed)};
}

export type Saved = Awaited<ReturnType<typeof parseIncident>>;

export async function loadIncident(source:File | ChangeCase | {saved:Saved; left:Policy; right:Policy}, signal:AbortSignal) {
  const file = source instanceof File;
  if (file && source.size > maxChangeBytes) throw Error("SIZE");
  const body = file ? new TextDecoder("utf-8", {fatal:true,ignoreBOM:true}).decode(await source.arrayBuffer())
    : "saved" in source ? canonicalChange({regression:"compare", suite:source.saved.suite,
      accepted_sha256:source.saved.suitePin, left:source.left, right:source.right})
    : canonicalChange({regression:"prepare",case:source});
  if (file) await parseIncident(body); // Never forward an arbitrary lab command.
  const raw = await postChange(body,signal);
  const saved = await parseIncident(raw);
  if (file) check(raw === body);
  else if ("saved" in source) check(saved.suitePin === source.saved.suitePin &&
    saved.result?.left === source.left && saved.result.right === source.right);
  else check(!saved.result && saved.suite.source_sha256 === await hash(source));
  signal.throwIfAborted();
  return saved;
}
