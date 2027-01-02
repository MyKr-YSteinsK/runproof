import { sha256Hex } from "../../app/browserChecks";

export const maxChangeBytes = 256 * 1024;
export const exampleRequest = '{"changes":"examples"}';
export const proposals = ["confirm", "active", "hold", "retry"] as const;
type Values = Record<string, number | boolean | string>;
type Receipt = { request: string; target: string; version: number };
export type ChangeCase = Receipt & {
  system: string; id: string; expected: Values; proposal: typeof proposals[number];
  receipt: Receipt | null;
  history: (Receipt & { values: Values })[] | null;
  current: { target: string; version: number; values: Values } | null;
};
export type ChangeInput = { schema: "runproof.changes.v1"; cases: ChangeCase[] };
export type Finding = {
  id: string; committed: boolean; current: "same" | "different" | "unknown";
  reason: string; assessment: "supported" | "blocked" | "unnecessary_hold";
  recommendation: "hold" | "confirm"; changed: string[];
};
export type ChangeReport = {
  schema: "runproof.change-report.v1"; input: ChangeInput; input_sha256: string;
  rows: Finding[]; writes_authorized: false;
};

const utf8 = new TextEncoder();
const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
const fail = (message: string): never => { throw Error(message); };

// Python sorts by scalar value, whereas JS sorts UTF-16 code units by default.
function keyOrder(a: string, b: string) {
  const right = [...b];
  let i = 0;
  for (const letter of a) {
    if (i === right.length) return 1;
    const delta = letter.codePointAt(0)! - right[i++].codePointAt(0)!;
    if (delta) return delta;
  }
  return i - right.length;
}

// Match the host's canonical JSON. Business keys may be numeric-looking strings.
export function canonicalChange(value: unknown): string {
  if (Array.isArray(value)) return "[" + value.map(canonicalChange).join(",") + "]";
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return "{" + Object.keys(record).sort(keyOrder).map(key => canonicalChange(key) + ":" + canonicalChange(record[key])).join(",") + "}";
  }
  if (typeof value === "number" && !Number.isSafeInteger(value)) fail("INVALID");
  return JSON.stringify(value).replace(/[\x7f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
}

export function replaceCase(input: ChangeInput, index: number, draft: string) {
  // Only splice in one JSON object. Preserve duplicate keys for the strict parser.
  if (utf8.encode(draft).length > maxChangeBytes) fail("SIZE");
  try {
    const item = JSON.parse(draft);
    if (!item || typeof item !== "object" || Array.isArray(item) || !input.cases[index]) fail("FILE");
  } catch { fail("FILE"); }
  const items = input.cases.map((c, i) => i === index ? draft : JSON.stringify(c));
  return '{"schema":"runproof.changes.v1","cases":[' + items.join(",") + "]}";
}

export async function changeFile(file: File) {
  if (file.size > maxChangeBytes) fail("SIZE");
  try {
    const raw = decoder.decode(await file.arrayBuffer());
    const doc = JSON.parse(raw);
    // Never forward other lab commands from a file.
    const keys = Object.keys(doc).sort().join(",");
    if (doc.schema === "runproof.changes.v1" && keys === "cases,schema") return raw;
    if (doc.schema === "runproof.change-report.v1" && keys === "input,input_sha256,rows,schema,writes_authorized") return raw;
  } catch { fail("FILE"); }
  return fail("FILE");
}

export async function validateChange(report: ChangeReport) {
  const cases = report?.input?.cases;
  if (report?.schema !== "runproof.change-report.v1" || report.writes_authorized !== false ||
      report.input?.schema !== "runproof.changes.v1" || !Array.isArray(cases) || !cases.length ||
      cases.length > 32 || !Array.isArray(report.rows) || cases.length !== report.rows.length ||
      report.input_sha256 !== await sha256Hex(utf8.encode(canonicalChange(report.input)))) fail("INVALID");
  const seen = new Set<string>();
  for (const [i, c] of cases.entries()) {
    const row = report.rows[i];
    if (!c?.id || c.id !== row?.id || seen.has(c.id) || !proposals.includes(c.proposal) ||
        typeof row.committed !== "boolean" || typeof row.reason !== "string" ||
        !["supported", "blocked", "unnecessary_hold"].includes(row.assessment) ||
        !["same", "different", "unknown"].includes(row.current) ||
        row.recommendation !== (row.committed ? "confirm" : "hold") ||
        !Array.isArray(row.changed) || row.changed.some(k => !Object.hasOwn(c.expected, k))) fail("INVALID");
    seen.add(c.id);
  }
}

export async function postChange(body: string, signal: AbortSignal, native = false) {
  const bytes = utf8.encode(body);
  if (bytes.length > maxChangeBytes) fail("SIZE");
  if (window.location.hostname !== "127.0.0.1") fail("OFFLINE");
  const endpoint = "/api/inquiry-lab";
  const opts = { signal, cache: "no-store", credentials: "omit", redirect: "error" } as const;
  const hello = await fetch(endpoint, opts);
  if (!hello.ok || (await hello.json())?.schema !== "runproof-lab/v1") fail("OFFLINE");
  const result = await fetch(endpoint, { ...opts, method: "POST", headers: { "Content-Type": "application/json" }, body });
  if (result.status === 413) fail("SIZE");
  if (result.status === 400) {
    const detail = await result.json().catch(() => null);
    if (native && typeof detail?.error === "string" && /^[A-Z_]{2,64}$/.test(detail.error)) fail(detail.error);
    fail(detail?.error === "REPORT_SIZE" ? "SIZE" : "REJECTED");
  }
  if (!result.ok) fail("OFFLINE");
  if (result.headers.get("X-Request-Sha256") !== await sha256Hex(bytes)) fail("INVALID");
  const raw = decoder.decode(await result.arrayBuffer());
  if (utf8.encode(raw).length > maxChangeBytes) fail("SIZE");
  return raw;
}

export async function inspectChanges(body: string, signal: AbortSignal) {
  const raw = await postChange(body, signal);
  const report: ChangeReport = JSON.parse(raw);
  await validateChange(report);
  if (body !== exampleRequest) {
    const request = JSON.parse(body);
    const imported = request.schema === "runproof.changes.v1";
    if (canonicalChange(request) !== canonicalChange(imported ? report.input : report)) fail("INVALID");
  }
  signal.throwIfAborted();
  return { raw, report };
}
