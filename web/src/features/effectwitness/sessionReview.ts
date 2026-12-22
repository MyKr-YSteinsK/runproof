import { isHash, readPinnedJson, record, type EvidenceFile } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";

export type Reading = { sha256: string; effect: string; gaps: string[]; changes: string[] };
export type ReviewRow = {
  session: string; record: string; operation: string; domain: "order" | "ops"; witness: string | null;
  blockers: string[]; manual: boolean; readings: Reading[];
};
export type SessionReview = { rows: ReviewRow[]; hashes: Set<string>; pin: string; pending: number };

const effects = ["COMMITTED", "NO_EFFECT_OBSERVED", "STATE_RECEIPT_MISMATCH", "UNCONFIRMED"];
const differs = "CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND";

function requireShape(ok: unknown): asserts ok {
  if (!ok) throw new Error("INVALID_SESSION_REVIEW");
}

function codes(raw: unknown): raw is string[] {
  return Array.isArray(raw) && raw.every(s => typeof s === "string" && /^[A-Z_0-9]{1,80}$/.test(s));
}

function reading(item: unknown): Reading {
  requireShape(record(item) && isHash(item.sha256) && typeof item.effect === "string" && effects.includes(item.effect)
    && codes(item.gaps) && codes(item.changes) && item.changes.every(key => key === "STATE" || key === "RECEIPTS")
    && item.gaps.includes(differs) === !!item.changes.length);
  return { sha256: item.sha256, effect: item.effect, gaps: item.gaps, changes: item.changes };
}

// Validate the saved projection. Only the offline verifier can establish the underlying evidence.
export async function openSessionReview(file: EvidenceFile, expected: string): Promise<SessionReview> {
  const { value, pin } = await readPinnedJson(file, expected, "REPORT", 128 * 1024);
  requireShape(record(value) && value.schema === "runproof.session-review/v1" && Array.isArray(value.records)
    && value.records.length > 0 && value.records.length <= 32);
  const rows: ReviewRow[] = [];
  const hashes = new Set<string>(), records = new Set<string>();
  for (const group of value.records) {
    requireShape(record(group) && typeof group.session_id === "string" && /^[0-9a-f]{32}$/.test(group.session_id)
      && isHash(group.record_sha256) && !records.has(group.record_sha256) && codes(group.blockers)
      && (group.witness_sha256 === null || isHash(group.witness_sha256))
      && Array.isArray(group.operations) && group.operations.length === 2);
    records.add(group.record_sha256);
    const witness = group.witness_sha256;
    const blocked: string[] = [];
    if (value.records.filter(r => record(r) && r.session_id === group.session_id).length > 1) blocked.push("SESSION_RECORDS_DIFFER");
    let selection: string[] | undefined;
    for (const domain of ["order", "ops"] as const) {
      const op: unknown = group.operations[domain === "order" ? 0 : 1];
      requireShape(record(op) && op.domain === domain && op.operation === group.session_id + "-" + domain
        && typeof op.operation === "string" && Array.isArray(op.readings) && op.readings.length <= 32);
      const readings = op.readings.map(reading);
      const pins = readings.map(r => r.sha256);
      if (!selection) {
        selection = pins;
        requireShape(pins.length || witness);
        if (!pins.length) blocked.push("MISSING_INVESTIGATION");
        if (!witness) blocked.push(group.blockers.includes("SESSION_NOT_COMPLETED") ? "SESSION_NOT_COMPLETED" : "MISSING_WITNESS");
        requireShape(canonicalJson(group.blockers) === canonicalJson(blocked));
        for (const hash of witness ? [...pins, witness] : pins) {
          requireShape(!hashes.has(hash));
          hashes.add(hash);
        }
      } else requireShape(canonicalJson(selection) === canonicalJson(pins));
      const manual = !!blocked.length || readings.some(r => r.effect !== "COMMITTED" || r.gaps.length > 0);
      requireShape(op.manual === manual);
      rows.push({ session: group.session_id, record: group.record_sha256, operation: op.operation,
        domain, witness, blockers: blocked, manual, readings });
    }
  }
  const pending = rows.filter(r => r.manual).length;
  requireShape(hashes.size <= 32 && value.manual_count === pending
    && value.status === (pending ? "MANUAL_REVIEW_REQUIRED" : "SAVED_REVIEWS_CHECKED"));
  // Saved reports are canonical UTF-8. Reject duplicate keys and ambiguous encodings.
  requireShape(await evidenceSha256(new TextEncoder().encode(canonicalJson(value) + "\n").buffer) === pin);
  return { rows: rows.sort((a, b) => Number(b.manual) - Number(a.manual)), hashes, pin, pending };
}

export type LocatedFile = { bytes: ArrayBuffer; name: string };
export async function locateOriginals(files: File[], hashes: Set<string>) {
  const found = new Map<string, LocatedFile>();
  requireShape(files.length > 0 && files.length <= 32);
  for (const file of files) {
    requireShape(file.size > 0 && file.size <= 65536);
    const bytes = await file.arrayBuffer();
    const hash = await evidenceSha256(bytes);
    requireShape(file.size === bytes.byteLength && hashes.has(hash));
    if (!found.has(hash)) found.set(hash, { bytes, name: file.name });
  }
  return found;
}

// Only literal, unambiguous basenames may enter a copied shell command. Pins come from
// the trusted review, never from the filenames or from a fresh hash of an unknown file.
export function sessionCheckCommand(report: SessionReview, name: string, files: Map<string, LocatedFile>, zh: boolean) {
  if (files.size !== report.hashes.size) return;
  const witness = new Set(report.rows.map(row => row.witness));
  const names = new Set<string>();
  const args: string[] = [];
  for (const pin of [...report.hashes, report.pin]) {
    const file = pin === report.pin ? name : files.get(pin)?.name;
    if (!file || !/^[\p{L}\p{N}_][\p{L}\p{N} _().-]{0,190}\.json$/u.test(file)
      || names.has(file.toLowerCase())) return;
    names.add(file.toLowerCase());
    const role = pin === report.pin ? "check-report" : witness.has(pin) ? "witness" : "investigation";
    args.push(`--${role} (Join-Path $reviewFolder '${file}') '${pin}'`);
  }
  return [
    `$reviewFolder = Read-Host '${zh ? "清单和原件所在目录" : "Folder containing the report and originals"}'`,
    "if ([string]::IsNullOrWhiteSpace($reviewFolder)) { throw 'Folder required' }",
    `& $py -E -S -B -X utf8 -m integrations.openjiuwen.review_sessions --summary ${zh ? "zh-CN" : "en-US"}`,
    ...args.map(arg => "  " + arg),
  ].map((line, i, all) => i >= 2 && i + 1 < all.length ? line + " `" : line).join("\n");
}
