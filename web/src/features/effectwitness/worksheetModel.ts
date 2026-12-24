import { pinPattern } from "./inquiryTicket";

export type SheetCase = { case: string; heads: number[] };
export type Worksheet = { format: string; batch_sha256: string; registered: number; missing: number[];
  cases: SheetCase[]; facts: Record<string, unknown>; allowed_status: string[]; allowed_findings: string[];
  writes_authorized: false };
export type Answer = { case: string; status: string; findings: string[]; citations: string[] };
export type Reply = { format: string; batch_sha256: string; missing: number[]; answers: Answer[] };

function check(ok: unknown): asserts ok {
  if (!ok) throw Error("INVALID_SHEET");
}

function uniqueList(values: unknown, max: number): values is string[] {
  return Array.isArray(values) && values.length > 0 && values.length <= max
    && new Set(values).size === values.length && values.every(v => typeof v === "string" && /^[A-Za-z_]{2,40}$/.test(v));
}

// This reader has no batch or access to the issuer's verdict. Only the original host can grade a reply.
export function readSheet(text: string) {
  const sheet = JSON.parse(text) as Worksheet;
  check(text.length <= 160 * 1024 && JSON.stringify(sheet) === text && sheet?.format === "runproof-shift-worksheet/v1"
    && sheet.writes_authorized === false && typeof sheet.batch_sha256 === "string" && pinPattern.test(sheet.batch_sha256)
    && Number.isInteger(sheet.registered) && sheet.registered > 0 && sheet.registered <= 24
    && Array.isArray(sheet.cases) && sheet.cases.length && sheet.cases.length <= sheet.registered
    && sheet.facts && typeof sheet.facts === "object" && !Array.isArray(sheet.facts)
    && uniqueList(sheet.allowed_findings, 40) && uniqueList(sheet.allowed_status, 5)
    && sheet.allowed_status.length === 5 && sheet.allowed_status.every(k =>
      ["manual_review", "no_effect", "ledger_confirmed", "save_confirmed", "superseded"].includes(k)));
  const valid = (n: number) => Number.isInteger(n) && n > 0 && n <= sheet.registered;
  check(Array.isArray(sheet.missing) && sheet.missing.every(valid) && new Set(sheet.missing).size === sheet.missing.length);
  const heads = new Set<number>(), cases = new Set<string>();
  for (const row of sheet.cases) {
    check(typeof row.case === "string" && /^Q[1-9]\d?$/.test(row.case) && valid(Number(row.case.slice(1)))
      && !sheet.missing.includes(Number(row.case.slice(1))) && !cases.has(row.case)
      && Array.isArray(row.heads) && row.heads.length);
    cases.add(row.case);
    for (const head of row.heads) {
      check(valid(head) && !sheet.missing.includes(head) && !heads.has(head));
      heads.add(head);
    }
  }
  const stems = new Map<number, string>();
  for (const point of Object.keys(sheet.facts)) {
    check(/^[1-9]\d?\.[1-6]\.(request|state|receipts|original|pin|proposal|origin|revision|row([1-9]|1[0-2]))$/.test(point));
    const [n, rev] = point.split(".");
    check(heads.has(+n) && (!stems.has(+n) || stems.get(+n) === rev));
    stems.set(+n, rev);
  }
  for (const head of heads) {
    const prefix = head + "." + stems.get(head) + ".";
    const request = sheet.facts[prefix + "request"] as Record<string, unknown>;
    check(request && ["refund", "config"].includes(String(request.kind)) &&
      ["state", "receipts", "original", "pin", "proposal", "origin", "revision"].every(k => Object.hasOwn(sheet.facts, prefix + k)));
  }
  return sheet;
}

export function emptyReply(sheet: Worksheet): Reply {
  return { answers: sheet.cases.map(row => ({ case: row.case, citations: [], findings: [], status: "" })),
    batch_sha256: sheet.batch_sha256, format: "runproof-shift-reply/v1", missing: sheet.missing };
}

export function selectFact(set: string[], code: string) {
  return set.includes(code) ? set.filter(value => value !== code) : [...set, code];
}

export function restoreDraft(sheet: Worksheet, raw: string) {
  const reply = JSON.parse(raw) as Reply;
  if (reply?.batch_sha256 !== sheet.batch_sha256 || JSON.stringify(reply.missing) !== JSON.stringify(sheet.missing))
    throw Error("STALE_REPLY");
  check(raw.length <= 96 * 1024 && JSON.stringify(reply) === raw && reply.format === "runproof-shift-reply/v1"
    && Array.isArray(reply.answers) && reply.answers.length === sheet.cases.length);
  const draft = emptyReply(sheet);
  for (const [i, row] of reply.answers.entries()) {
    check(row?.case === sheet.cases[i].case && (row.status === "" || sheet.allowed_status.includes(row.status)));
    const possible = new Set(pointsFor(sheet, sheet.cases[i], true));
    check(Array.isArray(row.citations) && row.citations.every(at => possible.has(at))
      && new Set(row.citations).size === row.citations.length
      && Array.isArray(row.findings) && row.findings.every(key => sheet.allowed_findings.includes(key))
      && new Set(row.findings).size === row.findings.length);
    draft.answers[i] = { case: row.case, citations: row.citations, findings: row.findings, status: row.status };
  }
  check(JSON.stringify(draft) === raw);
  return draft;
}

export function complete(row: Answer) {
  return !!row.status && !!row.citations.length && (row.status === "manual_review" ? !!row.findings.length : !row.findings.length);
}

export function pointsFor(sheet: Worksheet, row: SheetCase, others: boolean) {
  const requests = Object.entries(sheet.facts).filter(([at]) =>
    at.endsWith(".request") && row.heads.includes(Number(at.split(".")[0])));
  return Object.keys(sheet.facts).filter(at => {
    const [slot, , field] = at.split(".");
    if (row.heads.includes(+slot)) return true;
    if (others && field === "state") {
      const state = sheet.facts[at] as { id: string } | null;
      const origin = sheet.facts[at.replace(/state$/, "request")] as { kind: string };
      return !!state && requests.some(([, value]) => {
        const owner = value as { id: string; kind: string };
        return owner.kind === origin.kind && state.id === owner.id;
      });
    }
    return others && (field === "request" || field.startsWith("row") || field === "original");
  }).sort((a, b) => {
    const [n, , key] = a.split("."), [m, , field] = b.split(".");
    const order: Record<string, number> = { request: 0, state: 1, receipts: 2, original: 20, pin: 21, origin: 22, revision: 23, proposal: 24 };
    const rank = (k: string) => k.startsWith("row") ? 3 + Number(k.slice(3)) : order[k];
    return Number(row.heads.includes(+m)) - Number(row.heads.includes(+n)) || +n - +m || rank(key) - rank(field);
  });
}
