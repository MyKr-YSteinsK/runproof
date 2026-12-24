import { sha } from "./inquiryTicket";
import { readSheet } from "./worksheetModel";
import { checkAssessment, envelope, requireMatch, type Advice, type Batch, type Check, type Proposal, type Result, type ShiftInput } from "./shiftFiles";

export type Mode = "related" | "all";
type Extra = { limited: boolean; positions: string[]; bytes: number; observation_sha256: string; suggestion: Proposal; check: Check };
type Totals = { mode: Mode; reads: number; bytes: number; positions: number; limited: number; silent_holds: string[];
  complete: number; partial: number; unsupported: number };
type Audit = Advice["audit"];
type Item = Audit["rows"][number] & { followup?: Extra };
type Trace = Omit<Audit, "rows"> & { rows: Item[]; followup: Totals };
export type FollowResult = { raw: string; pin: string; audit: Trace };

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

// The host can point the reviewer to another request without sharing it with the rule.
export function followTarget(data: Batch, check: Check, added: string[] = []) {
  const owner = data.report.cases.find(item => "Q" + item.slots[0] === check.case);
  if (!owner) return { shared: false };
  const outside = check.uncited?.filter(at => !owner.slots.includes(Number(at.split(".")[0])));
  const shared = owner.findings.find(item => item.at.some(at => outside?.includes(at)));
  const missing = owner.findings.find(item => item.at.some(at => check.uncited?.includes(at)));
  return { shared: !!shared, code: shared?.code ?? check.missed?.[0] ?? missing?.code ?? added[0] };
}

export async function checkedFollow(body: ShiftInput, payload: unknown, initial: Advice, silent: string[]): Promise<FollowResult> {
  const result = await envelope(body, payload) as Result & { record: string; record_pin: string };
  requireMatch(body.op === "shift_follow" && result.pin === body.pin && result.register_pin === body.register_pin
    && typeof result.record === "string" && await sha(result.record) === result.record_pin);
  const audit = JSON.parse(result.record) as Trace;
  const stats = audit.followup, base = initial.audit;
  const sheet = readSheet(initial.worksheet);
  requireMatch(audit.engine === "offline-rule" && ["related", "all"].includes(stats.mode) && audit.writes_authorized === false && audit.provider_requests === 0 && audit.batch_sha256 === body.pin
    && base.batch_sha256 === body.pin && audit.pending === base.pending && same(audit.missing, base.missing)
    && audit.rows.length === base.rows.length && stats.mode === body.mode && same(stats.silent_holds, silent)
    && audit.abstentions === base.abstentions && base.matched_flags === audit.matched_flags && base.partial_flags === audit.partial_flags);
  let reads = 0, positions = 0, size = 0, limited = 0, complete = 0, partial = 0, unsupported = 0;
  for (const [i, row] of audit.rows.entries()) {
    const original = base.rows[i], detail = row.followup;
    const heads: number[] = sheet.cases[i].heads;
    requireMatch(row.case === original.case && same(row.check, original.check) && same(row.suggestion, original.suggestion)
      && !!detail === (!!row.suggestion && (stats.mode === "all" || heads.length > 1))
      && same(row.tools, detail ? [...original.tools, "shift_related_facts"] : original.tools));
    if (detail) {
      const selected = Object.keys(sheet.facts).filter(at => {
        const [n, rev, field] = at.split(".");
        return heads.includes(+n) && (/^(request|state|row\d+|receipts)$/.test(field)
          || (["original", "pin"].includes(field) && sheet.facts[n + "." + rev + ".pin"] !== null));
      }).sort();
      const facts = Object.fromEntries(selected.map(p => [p, sheet.facts[p]]));
      const full = new TextEncoder().encode(JSON.stringify(facts)).length;
      const capped = selected.length > 96 || full > 12000;
      const observation = JSON.stringify({ facts: capped ? {} : facts, limited: capped });
      requireMatch(detail.suggestion.status === "manual_review" && detail.suggestion.case === row.case
        && detail.suggestion.citations.every(p => selected.includes(p) || original.suggestion!.citations.includes(p))
        && detail.suggestion.findings.every(key => sheet.allowed_findings.includes(key))
        && detail.limited === capped && same(detail.positions, capped ? [] : selected)
        && await sha(observation) === detail.observation_sha256 && detail.bytes === new TextEncoder().encode(observation).length);
      checkAssessment(detail.check, row.case);
      requireMatch(detail.check.uncited?.every(p => Object.hasOwn(sheet.facts, p))
        && detail.check.missed?.every(k => sheet.allowed_findings.includes(k)));
      if (detail.limited) {
        requireMatch(!detail.positions.length && same(detail.suggestion, row.suggestion) && same(detail.check, row.check));
        limited++;
      }
      reads++;
      positions += detail.positions.length;
      size += detail.bytes;
    }
    const checked = detail?.check ?? row.check;
    if (checked) {
      if (checked.matched) complete++;
      else partial++;
      if (checked.errors.some(e => e.startsWith("UNSUPPORTED_"))) unsupported++;
    }
  }
  requireMatch(stats.reads === reads && stats.positions === positions && stats.bytes === size && stats.limited === limited
    && stats.complete === complete && stats.partial === partial && stats.unsupported === unsupported);
  return { audit, raw: result.record, pin: result.record_pin };
}
