import { pinPattern, sha } from "./inquiryTicket";
import { envelope, maxBatch, readText, requireMatch, type Batch, type Result, type Shift, type ShiftCase, type ShiftInput } from "./shiftFiles";

type Expected = { key: string; turn: number | null; kind: "events" | "intent" | "snapshot";
  evidence: string; origin: string; ticket: string };
type Roster = { items: Expected[]; turns: number; manifest: string | null; format: string; writes_authorized: false };
type Finding = { key: string; item: number; match: "PRESENT" | "IN_HISTORY" | "IN_REGISTER_MISSING" | "UNLOCATED" | "NOT_REGISTERED"; at: string[] };
type Record = { batch: string; register: string; registered: number; pending: number };
export type CrossBatchCase = Pick<ShiftCase, "key" | "findings" | "status" | "next"> & { new_hold: boolean; files: string[] };
type Coverage = { format: string; roster_sha256: string; batches: Record[]; items: Finding[];
  other: { key: string; reason: "OUTSIDE_SCOPE" | "DIFFERENT_SOURCE" | "UNBOUND"; where: string }[];
  missing: string[]; cases: CrossBatchCase[]; copies: { first: string; copy: string }[]; received: number; covered: boolean;
  pending: number; new_holds: number; status: string; writes_authorized: boolean; provider_requests: number; issuer_verified: boolean };
export type Crosscheck = { raw: string; pin: string; result: Coverage; roster: Roster; groups: Batch[]; body: ShiftInput };
export type Attachment = { file?: File; pin: string; scope: string };
export type Example = "saved" | "missing" | "other" | "rollback";

const sampleRoster = "af52d636d96ed2d69b92e0aedb966a98066d72d92338cdd5f4b80973330f5830";
const samplePins = "eddaaa741a5a2c4430a0f8d26592a5b0cffb113cc34dde5d71dfafc06ad06dc4";
const present = new Set(["PRESENT", "IN_HISTORY"]);

export async function coverageInput(data: Shift, file: File, expected: string, extra: Attachment[]): Promise<ShiftInput> {
  requireMatch(extra.length <= 3 && extra.every(item => pinPattern.test(item.pin) && pinPattern.test(item.scope)));
  const roster = await readText(file, 32768, expected);
  const files = await Promise.all(extra.map(item => readText(item.file, maxBatch, item.pin)));
  return { op: "shift_roster", raw: data.raw, pin: data.pin, register_pin: data.scopePin,
    roster, roster_pin: expected, files, pins: extra.map(x => x.pin), registers: extra.map(x => x.scope) };
}

export async function exampleInputs(payload: unknown) {
  const source = await envelope({ op: "shift_roster_example" }, payload) as Result & {
    roster: string; samples: { [K in Example]: string }
  };
  requireMatch(await sha(source.roster) === sampleRoster);
  const keys: Example[] = ["missing", "other", "rollback", "saved"];
  const pins = Object.fromEntries(await Promise.all(keys.map(async k => [k, await sha(source.samples[k])])));
  requireMatch(await sha(JSON.stringify(pins)) === samplePins && source.pin === pins.saved
    && source.register_pin === await sha(JSON.stringify(JSON.parse(source.samples.saved).register)));
  return async (key: Example): Promise<ShiftInput> => ({
    op: "shift_roster", roster: source.roster, roster_pin: sampleRoster,
    raw: source.samples.saved, pin: pins.saved, register_pin: source.register_pin,
    files: key === "saved" ? [] : [source.samples[key]], pins: key === "saved" ? [] : [pins[key]],
    registers: key === "saved" ? [] : [await sha(JSON.stringify(JSON.parse(source.samples[key]).register))],
  });
}

export function pointAt(groups: Batch[], value: string) {
  requireMatch(/^[1-4]\.[1-9]\d?\.[1-6]\.[a-z]+\d*$/.test(value));
  const [group, slot, rev, field] = value.split(".");
  const batch = groups[Number(group) - 1];
  const item = batch?.packets[Number(slot) - 1]?.entries[Number(rev) - 1];
  requireMatch(item && /^(request|state|row[1-9][0-9]*|origin|receipts|revision|pin|proposal|original)$/.test(field)
    && (!field.startsWith("row") || item.source.receipts?.[Number(field.slice(3)) - 1]));
  return { group: Number(group), point: [slot, rev, field].join("."), batch };
}

export function checkGroupedCases(rows: CrossBatchCase[], groups: Batch[], owners: Map<string, string>, held: Set<string>) {
  const keys = new Set(owners.values()), remaining = new Set(owners.keys());
  for (const row of rows) {
    requireMatch(keys.delete(row.key) && row.files.length > 0 && row.files.every(f => owners.get(f) === row.key && remaining.delete(f))
      && ["manual_review", "ledger_confirmed", "save_confirmed", "no_effect", "superseded"].includes(row.status)
      && (row.status === "manual_review") === !!row.findings.length && row.next.every(code => typeof code === "string")
      && row.new_hold === (row.status === "manual_review" && !held.has(row.key)));
    for (const issue of row.findings) {
      requireMatch(typeof issue.code === "string" && issue.at.length);
      for (const at of issue.at) pointAt(groups, at);
    }
  }
  requireMatch(!keys.size && !remaining.size);
}

export async function checkedCoverage(body: ShiftInput, payload: unknown): Promise<Crosscheck> {
  const value = await envelope(body, payload) as Result & { coverage: string; coverage_pin: string };
  requireMatch(body.op === "shift_roster" && value.pin === body.pin && value.register_pin === body.register_pin
    && body.roster && await sha(body.roster) === body.roster_pin && typeof value.coverage === "string"
    && await sha(value.coverage) === value.coverage_pin);
  const roster = JSON.parse(body.roster) as Roster;
  const result = JSON.parse(value.coverage) as Coverage;
  const inputs = [body.raw!, ...body.files!], groups = inputs.map(raw => JSON.parse(raw) as Batch);
  const pins = [body.pin, ...body.pins!], registers = [body.register_pin, ...body.registers!];
  requireMatch(roster.format === "runproof-shift-roster/v1" && roster.writes_authorized === false
    && inputs.length <= 4 && inputs.length === pins.length && inputs.length === registers.length
    && new Set(registers).size === inputs.length && roster.items.length > 0 && roster.items.length <= 60
    && new Set(roster.items.map(item => item.origin)).size === roster.items.length
    && result.format === "runproof-shift-coverage/v1" && result.roster_sha256 === body.roster_pin
    && result.writes_authorized === false && result.provider_requests === 0 && result.issuer_verified === false
    && result.batches.length === inputs.length && result.items.length === roster.items.length);
  const absent: string[] = [], owners = new Map<string, string>();
  const held = new Set<string>(), files = new Map<string, string>(), copies: Coverage["copies"] = [];
  const sources = new Map<string, string[]>(), expectedOrigins = new Set(roster.items.map(item => item.origin));
  const prefixes = new Set<string>(), tails = new Map<string, string>();
  for (const [i, g] of groups.entries()) {
    const r = result.batches[i];
    requireMatch(r.batch === pins[i] && r.register === registers[i] && r.batch === await sha(inputs[i])
      && r.register === await sha(JSON.stringify(g.register)) && r.registered === g.packets.length
      && g.format === "runproof-shift/v1" && g.register.format === "runproof-shift-register/v1"
      && r.registered > 0 && r.registered <= 24 && g.register.tickets.length === r.registered
      && r.pending === g.report.pending && g.report.writes_authorized === false && g.report.new_model_execution === false
      && g.report.issuer_verified === false && g.report.scope === "REGISTERED_TICKETS_ONLY");
    for (const row of g.report.cases) if (row.status === "manual_review") held.add(row.key);
    for (const [j, packet] of g.packets.entries()) {
      const file = [i + 1, j + 1].join(".");
      if (!packet) { absent.push(file); continue; }
      const ticket = g.register.tickets[j];
      requireMatch(await sha(JSON.stringify(packet)) === ticket);
      const first = files.get(ticket);
      if (first) { copies.push({ first, copy: file }); continue; }
      files.set(ticket, file);
      const req = packet.entries.at(-1)!.source.request;
      owners.set(file, req.kind + ":" + req.id);
      for (const [k, entry] of packet.entries.entries()) {
        const where = file + "." + (k + 1), origin = entry.origin ? await sha(JSON.stringify(entry.origin)) : null;
        if (origin && expectedOrigins.has(origin)) sources.set(origin, [...(sources.get(origin) ?? []), where]);
        // Only a byte-identical prefix has been replaced by a longer revision history.
        if (k + 1 < packet.entries.length) prefixes.add(JSON.stringify(packet.entries.slice(0, k + 1)));
        else tails.set(where, JSON.stringify(packet.entries));
      }
    }
  }
  requireMatch(absent.length === result.missing.length && absent.every(p => result.missing.includes(p))
    && copies.length === result.copies.length && copies.every((p, i) =>
      result.copies[i].first === p.first && result.copies[i].copy === p.copy));
  const gaps = absent.map(p => {
    const [g, s] = p.split(".").map(Number);
    return { at: p, ticket: groups[g - 1].register.tickets[s - 1] };
  });
  const unknown = gaps.some(gap => !files.has(gap.ticket) && !roster.items.some(e => e.ticket === gap.ticket));
  const current = new Map([...tails].filter(([, tail]) => !prefixes.has(tail)));
  for (const [i, row] of result.items.entries()) {
    const expected = roster.items[i];
    const places = sources.get(expected.origin) ?? [];
    requireMatch(row.item === i + 1 && row.key === expected.key && Array.isArray(row.at)
      && [expected.evidence, expected.origin, expected.ticket].every(p => pinPattern.test(p)));
    if (present.has(row.match)) {
      requireMatch(row.at.length > 0 && places.length === row.at.length && places.every(p => row.at.includes(p))
        && (row.match === "PRESENT") === places.some(p => current.has(p)));
      for (const where of row.at) {
        current.delete(where);
        const [g, s, rev] = where.split(".").map(Number);
        const entry = groups[g - 1]?.packets[s - 1]?.entries[rev - 1];
        const src = entry?.origin;
        requireMatch(src && owners.get(g + "." + s) === row.key);
        if (src.kind === "refund") requireMatch(expected.kind === "events" && src.turn === expected.turn
          && src.events_sha256 === expected.evidence && src.manifest_sha256 === roster.manifest);
        else requireMatch(expected.turn === null && expected.kind === (src.snapshot_sha256 ? "snapshot" : "intent")
          && (src.snapshot_sha256 ?? src.intent_sha256) === expected.evidence);
      }
    } else {
      const missing = gaps.filter(gap => gap.ticket === expected.ticket);
      requireMatch(!places.length && missing.length === row.at.length && missing.every(p => row.at.includes(p.at))
        && row.match === (missing.length ? "IN_REGISTER_MISSING" : unknown ? "UNLOCATED" : "NOT_REGISTERED"));
    }
  }
  for (const item of result.other) {
    requireMatch(/^[1-4]\.[1-9]\d?\.[1-6]$/.test(item.where));
    const [g, s, rev] = item.where.split(".").map(Number);
    const entries = groups[g - 1]?.packets[s - 1]?.entries;
    const known = roster.items.some(e => e.key === item.key);
    requireMatch(entries && rev === entries.length && owners.get(g + "." + s) === item.key && current.delete(item.where)
      && item.reason === (!known ? "OUTSIDE_SCOPE" : entries[rev - 1].origin ? "DIFFERENT_SOURCE" : "UNBOUND"));
  }
  requireMatch(!current.size);
  checkGroupedCases(result.cases, groups, owners, held);
  requireMatch(result.pending === result.cases.filter(c => c.status === "manual_review").length
    && result.new_holds === result.cases.filter(c => c.new_hold).length
    && result.received === result.items.filter(c => present.has(c.match)).length
    && result.covered === (result.received === roster.items.length && !absent.length && !result.other.length)
    && result.status === (!result.covered ? "INCOMPLETE" : result.pending ? "REVIEW" : "CHECKED"));
  return { roster, groups, result, raw: value.coverage, pin: value.coverage_pin, body };
}
