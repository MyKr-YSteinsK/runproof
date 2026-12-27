import { pinPattern, sha, verifiedResult, type Entry } from "./inquiryTicket";

// This pin belongs only to the three built-in illustrations. Imported directories require a separate pin.
export const illustration = "39a2c52d239c9249c5556c452adb1f5eabfc9fe3b1350764def1183bcc9471e7";
const requestPattern = /^R-(?:[A-F0-9]{8}|[A-F0-9]{20})$/;
const otherPattern = /^(?:events|ticket):[0-9a-f]{64}$/;
const issues = ["REQUEST", "OTHER_RECEIPT", "UNKNOWN_RECEIPT", "AMOUNT", "PROPOSAL"] as const;
export type Difference = typeof issues[number];
type Match = {
  turn: number; request: string; ticket_sha256: string; decision: "confirmed" | "rolled_back" | "hold";
  minor: number; currency: string; after_close: boolean; discrepancies: Difference[];
};
type Check = {
  schema: string; directory_sha256: string; manifest_sha256: string | null; input_sha256: string;
  batch_size: number; cny_minor: number | null; amount_matches: number | null; unclear_amount: boolean;
  request_mentions: number; receipt_mentions: number; original_count: number; repeated_claim_only: boolean;
  status: "LOCATED" | "ASK_INITIATOR" | "RECHECK_SCOPE" | "CONFLICT"; selected: Match | null;
  question?: [string, string]; review: boolean; issuer_verified: false; writes_authorized: false; provider_requests: 0;
};
export type Reply = {
  check: Check; pin: string; answer: string; ticket: string | null; entry: Entry | null;
};

type Pinned = { file: File | null; pin: string };
async function pinned({ file, pin }: Pinned, kind: string) {
  if (!file?.size || file.size > 128 * 1024 || !pinPattern.test(pin)) throw Error(kind);
  const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
  if (await sha(raw) !== pin) throw Error("WRONG_FILE");
  return raw;
}

export async function checkSaved(saved: Pinned) {
  const raw = await pinned(saved, "SAVED_CHECK");
  const result = JSON.parse(raw);
  if (result?.check?.schema !== "runproof-refund-question/v1" || result.agent !== null) throw Error("SAVED_CHECK");
  return raw;
}

export async function questionInput(note: string, references: string, directory: Pinned | null, ticket?: Pinned) {
  const originals = references.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
  if (ticket) {
    // Keep the sender's complete file here. The verifier regenerates the exact ticket from the directory.
    const content = JSON.parse(await pinned(ticket, "ORIGINAL_TICKET"));
    if (content?.format !== "runproof-handoff/v1" || content.entries?.length !== 1
      || content.entries[0]?.source?.request?.kind !== "refund") throw Error("ORIGINAL_TICKET");
    originals.push("ticket:" + ticket.pin);
  }
  if (originals.length > 3 || new Set(originals).size !== originals.length
      || originals.some(x => !requestPattern.test(x) && !otherPattern.test(x))) throw Error("ORIGINAL_REFERENCE");
  if (!note.trim() || note.length > 500) throw Error("NOTE");
  const base = { op: "refund_question", note, originals, suggestion: null };
  if (!directory) return { ...base, raw: null, pin: null };
  return { ...base, raw: await pinned(directory, "DIRECTORY"), pin: directory.pin };
}

type Input = Awaited<ReturnType<typeof questionInput>>;
function ensure(value: unknown): asserts value {
  if (!value) throw Error("UNRELATED_RESPONSE");
}
function within(v: number, max: number, min = 0) {
  return Number.isSafeInteger(v) && v >= min && v <= max;
}

export async function readReply(input: Input, payload: unknown, saved?: string): Promise<Reply> {
  const data = payload as { status?: string; reason?: string; pin?: string; answer?: string;
    issuer_verified?: boolean; provider_requests?: number; writes_authorized?: boolean };
  if (data?.status === "REJECTED") throw Error(data.reason ?? "REJECTED");
  ensure(data?.status === "RECOMPUTED" && data.issuer_verified === false && data.provider_requests === 0
    && data.writes_authorized === false && typeof data.answer === "string" && data.answer.length <= 131072
    && typeof data.pin === "string" && await sha(data.answer) === data.pin);
  if (saved !== undefined && saved !== data.answer) throw Error("CHANGED_CHECK");
  const { check, ticket, agent } = JSON.parse(data.answer) as { check: Check; ticket: string | null; agent: unknown };
  const pin = input.pin ?? illustration;
  const batch = input.raw === null ? null : JSON.parse(input.raw);
  const binding = await sha(JSON.stringify([pin, await sha(input.note), input.originals, input.suggestion]));
  ensure(agent === null && check?.schema === "runproof-refund-question/v1"
    && check.issuer_verified === false && check.writes_authorized === false && check.provider_requests === 0
    && check.input_sha256 === binding && check.directory_sha256 === pin
    && check.manifest_sha256 === (batch ? batch.manifest_sha256 : null)
    && check.batch_size === (batch ? batch.rows.length : 3) && within(check.batch_size, 36, 1)
    && check.original_count === input.originals.length && typeof check.unclear_amount === "boolean"
    && typeof check.repeated_claim_only === "boolean"
    && within(check.request_mentions, 50) && within(check.receipt_mentions, 50)
    && (check.cny_minor === null ? check.amount_matches === null : within(check.cny_minor, 99999999, 1)
      && check.amount_matches !== null && within(check.amount_matches, check.batch_size)));
  const result = { answer: data.answer, pin: data.pin, check, ticket };
  const row = check.selected;
  if (!row) {
    ensure(row === null && ticket === null && check.review === true
      && ["ASK_INITIATOR", "RECHECK_SCOPE", "CONFLICT"].includes(check.status)
      && Array.isArray(check.question) && check.question.length === 2
      && check.question.every(q => typeof q === "string" && q.length > 0 && q.length <= 300));
    return { ...result, entry: null };
  }
  ensure(check.status === "LOCATED" && input.originals.length > 0 && ticket !== null
    && within(row.turn, check.batch_size, 1) && requestPattern.test(row.request)
    && typeof row.after_close === "boolean" && Array.isArray(row.discrepancies)
    && row.discrepancies.every(v => issues.includes(v)) && typeof row.ticket_sha256 === "string");
  const verified = await verifiedResult({ ...data, ticket, pin: row.ticket_sha256 });
  const [entry] = verified.entries;
  const { origin, source, report } = entry;
  const identity = [row.request, "ticket:" + verified.pin];
  if (batch) {
    const registered = batch.rows[row.turn - 1];
    ensure(origin?.kind === "refund" && origin.turn === row.turn && origin.manifest_sha256 === check.manifest_sha256
      && JSON.stringify(source) === JSON.stringify(registered.source) && JSON.stringify(origin) === JSON.stringify(registered.origin)
      && row.currency === registered.currency && row.after_close === (registered.closed_receipt !== null));
    identity.push("events:" + origin.events_sha256);
  } else ensure(origin === null && row.currency === "CNY");
  ensure(verified.entries.length === 1 && input.originals.every(ref => identity.includes(ref))
    && (!check.repeated_claim_only || input.originals.length === 1 && input.originals[0] === row.request)
    && source.request.kind === "refund" && row.request === source.request.id && row.minor === source.request.value
    && report.engine === "short-circuit" && row.decision === report.assessment.decision
    && ["confirmed", "rolled_back", "hold"].includes(row.decision)
    && check.review === (row.discrepancies.length > 0 || row.decision === "hold"));
  return { ...result, entry };
}
