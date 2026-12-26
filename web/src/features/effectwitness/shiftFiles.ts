import { endpoint, pinPattern, sha, verifiedResult, type Entry } from "./inquiryTicket";
import { emptyReply, readSheet } from "./worksheetModel";

export type ShiftCase = { key: string; slots: number[]; heads: number[]; status: string; next: string[];
  findings: { code: string; at: string[] }[]; support: string[] };
export type Change = { key: string; change: string; from: string | null; to: string; new: string[]; cleared: string[] };
type Delta = { before_sha256: string; after_sha256: string; added: number[]; extended: boolean; cases: Change[] };
type Report = { cases: ShiftCase[]; missing: number[]; pending: number; status: "INCOMPLETE" | "REVIEW" | "CHECKED";
  writes_authorized: false; issuer_verified: false; new_model_execution: false; scope: string };
export type Batch = { format: string; register: { format: string; tickets: string[] };
  packets: ({ entries: Entry[] } | null)[]; report: Report };
export type Shift = Batch & { pin: string; scopePin: string; raw: string; changes: Delta | null; copies: number };
export type Mode = "send" | "receive" | "check" | "supply" | "extend" | "compare";
export type ShiftInput = { op: string; raw?: string; pin?: string; register?: string; register_pin?: string;
  roster?: string; roster_pin?: string; pins?: string[]; registers?: string[]; mode?: "related" | "all";
  files?: string[]; prior?: string; prior_pin?: string; prior_register_pin?: string; reply?: string; reply_pin?: string;
  order?: string; order_pin?: string; selections?: string[]; current?: string; current_pin?: string; reports?: string[];
  prior_record?: string; prior_record_pin?: string };
export type Result = { status: string; reason?: string; request_sha256: string; pin: string; register_pin: string;
  writes_authorized: boolean; issuer_verified: boolean; provider_requests: number; batch: string;
  copies_ignored: number; changes: Delta | null };
export type Check = { case: string; errors: string[]; matched: boolean; missed?: string[]; uncited?: string[] };
export type Advice = { worksheet: string; template: string; audit: { matched_flags: number; partial_flags: number; abstentions: number;
  batch_sha256: string; writes_authorized: boolean; provider_requests: number; pending: number; missing: number[]; engine: string;
  rows: { case: string; tools: string[]; check: Check | null; suggestion: Proposal | null }[] } };
export type Proposal = { case: string; status: "manual_review"; citations: string[]; findings: string[] };
export type Grade = { batch_sha256: string; reply_sha256: string; writes_authorized: boolean; provider_requests: number;
  matched: boolean; results: Check[]; missing: number[]; pending: number; inventory_status: string };

export const firstExample = "0756dda19510b7b2854876f2246385f436eceb2a61c980fd22f575adcd7608e1";
export const fullExample = "3ac08a29338a09a6110ee72f2effc623df069ef53f922938e38fcb7680029a17";
export const reviewExample = "280752750139697978b673b0aa4ef2dc069e1739725ef93310709de39ec1925b";
export const maxFiles = 24, maxInputs = 160 * 1024, maxBatch = 240 * 1024;
const same = (x: unknown, y: unknown) => JSON.stringify(x) === JSON.stringify(y);
export function requireMatch(ok: unknown): asserts ok {
  if (!ok) throw Error("UNRELATED_RESPONSE");
}

export async function readText(file: File | undefined, limit: number, pin?: string) {
  if (!file || !file.size || file.size > limit) throw Error("FILE_SIZE");
  let bytes: ArrayBuffer;
  try {
    bytes = await file.arrayBuffer();
  } catch (error) {
    throw new Error("FILE_UNREADABLE", { cause: error });
  }
  const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  if (pin !== undefined && (!pinPattern.test(pin) || await sha(raw) !== pin)) throw Error("WRONG_FILE");
  if (/[^\x00-\x7f]/.test(raw)) throw Error("FILE_SIZE_OR_ENCODING");
  return raw;
}

export function pinned(value: Shift) {
  return { raw: value.raw, pin: value.pin, register_pin: value.scopePin };
}

export type Preview = { pin: string; position: number; duplicate: boolean; unlisted: boolean };

function bound(files: File[]) {
  if (files.length > maxFiles) throw Error("TOO_MANY_FILES");
  if (files.reduce((size, file) => size + file.size, 0) > maxInputs) throw Error("TICKET_SET_TOO_LARGE");
}

// Preliminary byte matches only. The Python host still verifies every ticket before creating a batch.
export async function previewFiles(files: File[], mode: Mode, batch: Shift | null, source?: File, scope = "") {
  bound(files);
  let order = mode === "supply" || mode === "extend" ? batch?.register.tickets : undefined;
  if (mode === "receive" && source && pinPattern.test(scope)) {
    const manifest = JSON.parse(await readText(source, 2048, scope));
    if (manifest?.format !== "runproof-shift-register/v1" || !Array.isArray(manifest.tickets)
        || manifest.tickets.length > maxFiles || !manifest.tickets.every((p: unknown) => typeof p === "string" && pinPattern.test(p)))
      throw Error("INVALID_REGISTER");
    order = manifest.tickets;
  }
  const hashes = await Promise.all(files.map(async f => {
    try { return await sha(await readText(f, maxInputs)); } catch { return ""; }
  }));
  return hashes.map((pin, index) => {
    const position = order ? order.indexOf(pin) + 1 : 0;
    const already = (mode === "supply" || mode === "extend") && position > 0 && !!batch?.packets[position - 1];
    return { pin, position, duplicate: already || hashes.indexOf(pin) < index,
      unlisted: !!order && !position && mode !== "extend" };
  });
}

export async function input(mode: Mode, batch: Shift | null, files: File[], source: File | undefined,
  pin: string, scope: string): Promise<ShiftInput> {
  const op = "shift_" + mode;
  if (mode === "check" || mode === "compare") {
    const raw = await readText(source, maxBatch, pin);
    if (mode === "check") return { op, raw, pin, register_pin: scope };
    if (!batch) throw Error("NO_BATCH");
    return { op, ...pinned(batch), prior: raw, prior_pin: pin, prior_register_pin: scope };
  }
  bound(files);
  const selected = await Promise.all(files.map(file => readText(file, maxInputs)));
  if (mode === "send") return { op, files: selected };
  if (mode === "receive")
    return { op, files: selected, register: await readText(source, 2048, scope), register_pin: scope };
  if (!batch) throw Error("NO_BATCH");
  return { op, ...pinned(batch), files: selected };
}

// The wire contract has ASCII strings and arrays of strings, no nested request objects.
export function requestText(body: ShiftInput) {
  return JSON.stringify(body, Object.keys(body).sort());
}

export async function envelope(body: ShiftInput, payload: unknown) {
  const data = payload as Result;
  if (data?.status === "REJECTED") throw Error(data.reason || "REJECTED");
  requireMatch(data?.status === "RECOMPUTED" && data.writes_authorized === false && data.issuer_verified === false
    && data.provider_requests === 0 && pinPattern.test(data.pin) && pinPattern.test(data.register_pin)
    && await sha(requestText(body)) === data.request_sha256);
  return data;
}

export async function request(body: ShiftInput, signal: AbortSignal) {
  const text = requestText(body);
  if (text.length > 540000) throw Error("REQUEST_TOO_LARGE");
  const response = await fetch(endpoint, { method: "POST", signal, cache: "no-store", credentials: "omit",
    redirect: "error", headers: { "Content-Type": "application/json" }, body: text });
  if (!response.ok) throw Error("UNAVAILABLE");
  return await response.json() as unknown;
}

function confirmScope(batch: Batch, body: ShiftInput, result: Result) {
  const { packets, register } = batch;
  const files = body.files ?? [];
  const old: Batch | null = body.raw ? JSON.parse(body.raw) : null;
  const uploaded = [...new Set(files)];
  const present = packets.filter(Boolean).map(p => JSON.stringify(p));
  const extending = ["shift_extend", "shift_accept_evidence"].includes(body.op);
  const updated = extending || ["shift_finish", "shift_supply", "shift_compare"].includes(body.op);
  if (body.op === "shift_example") requireMatch(result.pin === firstExample);
  else if (body.op === "shift_review_example") requireMatch(result.pin === reviewExample);
  else if (body.op === "shift_finish") requireMatch(result.pin === fullExample && body.pin === firstExample);
  else if (body.op === "shift_check" || body.op === "shift_compare") requireMatch(result.batch === body.raw);
  else if (body.op === "shift_receive") {
    requireMatch(JSON.stringify(register) === body.register && same(present.sort(), [...uploaded].sort()));
  } else if (body.op === "shift_send") requireMatch(same(present, uploaded));
  else {
    requireMatch(old && (body.op === "shift_supply" || extending));
    const original = old.packets.filter(Boolean).map(p => JSON.stringify(p));
    const combined = [...new Set([...original, ...uploaded])];
    requireMatch(same(register.tickets.slice(0, old.register.tickets.length), old.register.tickets)
      && same([...present].sort(), [...combined].sort()));
    if (body.op === "shift_extend") requireMatch(same(present, combined));
    else if (extending) requireMatch(same([...present].sort(), [...combined].sort()) && present.length === combined.length);
    else requireMatch(same(register, old.register));
  }
  if (body.register_pin && !extending) requireMatch(body.register_pin === result.register_pin);
  if (updated) {
    const change = result.changes;
    requireMatch(change && change.before_sha256 === (body.prior_pin ?? body.pin) && change.after_sha256 === result.pin
      && same(change.cases.map(c => [c.key, c.to]), batch.report.cases.map(c => [c.key, c.status])));
  } else requireMatch(result.changes === null);
}

export async function checkedShift(body: ShiftInput, payload: unknown): Promise<Shift> {
  const result = await envelope(body, payload);
  requireMatch(typeof result.batch === "string" && result.batch.length <= maxBatch && await sha(result.batch) === result.pin);
  const batch = JSON.parse(result.batch) as Batch;
  const { register, packets, report } = batch;
  requireMatch(batch.format === "runproof-shift/v1" && register?.format === "runproof-shift-register/v1"
    && Array.isArray(register.tickets) && register.tickets.every(pin => typeof pin === "string" && pinPattern.test(pin))
    && await sha(JSON.stringify(register)) === result.register_pin && Array.isArray(packets) && packets.length >= 1
    && packets.length <= maxFiles && packets.length === register.tickets.length && packets.length === new Set(register.tickets).size
    && report?.writes_authorized === false && report.issuer_verified === false && report.new_model_execution === false
    && report.scope === "REGISTERED_TICKETS_ONLY" && Array.isArray(report.cases)
    && same(report.missing, packets.flatMap((p, i) => p === null ? [i + 1] : []))
    && report.pending === report.cases.filter(c => c.status === "manual_review").length
    && report.status === (report.missing.length ? "INCOMPLETE" : report.pending ? "REVIEW" : "CHECKED"));
  const checked = new Set<number>();
  for (const row of report.cases) {
    requireMatch(row.heads.length && row.heads.every(slot => row.slots.includes(slot)));
    for (const slot of row.slots) {
      const packet = packets[slot - 1];
      requireMatch(packet && !checked.has(slot));
      const ticket = await verifiedResult({ ...result, ticket: JSON.stringify(packet), pin: register.tickets[slot - 1] });
      const req = ticket.entries.at(-1)!.source.request;
      requireMatch(row.key === req.kind + ":" + req.id);
      checked.add(slot);
    }
  }
  requireMatch(checked.size + report.missing.length === packets.length);
  confirmScope(batch, body, result);
  return { ...batch, pin: result.pin, raw: result.batch, scopePin: result.register_pin,
    changes: result.changes, copies: result.copies_ignored };
}

export function checkAssessment(result: Check, name: string) {
  requireMatch(result.case === name && Array.isArray(result.errors) && result.errors.every(e => typeof e === "string")
    && result.matched === (result.errors.length === 0) && [result.missed, result.uncited].every(items =>
      !items || (Array.isArray(items) && items.every(k => typeof k === "string") && (!result.matched || !items.length))));
}

export async function checkedAdvice(body: ShiftInput, payload: unknown): Promise<Advice> {
  const data = await envelope(body, payload) as Result & Advice;
  const sheet = readSheet(data.worksheet), audit = data.audit;
  const batch = JSON.parse(body.raw!) as Batch;
  const cases = [...batch.report.cases].sort((a, b) => a.slots[0] - b.slots[0]);
  requireMatch(body.op === "shift_review" && data.pin === body.pin && data.register_pin === body.register_pin
    && audit?.batch_sha256 === data.pin && audit.writes_authorized === false && audit.provider_requests === 0
    && sheet.batch_sha256 === data.pin && sheet.registered === batch.packets.length && audit.engine === "offline-rule"
    && same(sheet.missing, batch.report.missing) && same(audit.missing, sheet.missing) && audit.pending === batch.report.pending
    && data.template === JSON.stringify(emptyReply(sheet)) && cases.length === sheet.cases.length && audit.rows.length === cases.length);
  for (const [i, item] of cases.entries()) {
    const row = audit.rows[i], name = "Q" + item.slots[0];
    requireMatch(sheet.cases[i].case === name && same(sheet.cases[i].heads, item.heads) && row.case === name
      && (!!row.suggestion === !!row.check) && !("followup" in row)
      && (same(row.tools, ["shift_transactions", "shift_receipt_positions"]) || (!row.suggestion && same(row.tools, ["shift_transactions"]))));
    if (row.suggestion) {
      requireMatch(row.suggestion.case === name && row.suggestion.status === "manual_review"
        && row.suggestion.citations.every(at => Object.hasOwn(sheet.facts, at))
        && row.suggestion.findings.every(f => sheet.allowed_findings.includes(f)));
      checkAssessment(row.check!, name);
    }
  }
  requireMatch(audit.abstentions === audit.rows.filter(r => !r.check).length
    && audit.matched_flags === audit.rows.filter(r => r.check?.matched).length
    && audit.partial_flags === cases.length - audit.matched_flags - audit.abstentions);
  return { audit: data.audit, worksheet: data.worksheet, template: data.template };
}

export async function checkedGrade(body: ShiftInput, payload: unknown): Promise<Grade> {
  const data = await envelope(body, payload) as Result & { grade: Grade; file_sha256: string };
  const grade = data.grade, report = (JSON.parse(body.raw!) as Batch).report;
  requireMatch(body.op === "shift_grade" && data.pin === body.pin && data.register_pin === body.register_pin
    && data.file_sha256 === body.reply_pin && grade?.batch_sha256 === data.pin && pinPattern.test(grade.reply_sha256)
    && grade.writes_authorized === false && grade.provider_requests === 0 && grade.pending === report.pending
    && same(grade.missing, report.missing) && grade.inventory_status === report.status && grade.results.length === report.cases.length
    && grade.matched === grade.results.every(row => row.matched));
  grade.results.forEach((row, i) => checkAssessment(row, "Q" + report.cases[i].slots[0]));
  return grade;
}

export function entryAt(data: Batch, point: string): [Entry, string] {
  const [slot, rev, field] = point.split(".");
  return [data.packets[Number(slot) - 1]!.entries[Number(rev) - 1], field];
}
