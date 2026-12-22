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
export async function locateOriginals(files: File[], hashes: Set<string>, limit: 32 | 64 = 32) {
  const found = new Map<string, LocatedFile>();
  requireShape(files.length > 0 && files.length <= limit);
  for (const file of files) {
    requireShape(file.size > 0 && file.size <= 65536);
    const bytes = await file.arrayBuffer();
    const hash = await evidenceSha256(bytes);
    requireShape(file.size === bytes.byteLength && hashes.has(hash));
    if (!found.has(hash)) found.set(hash, { bytes, name: file.name });
  }
  return found;
}

function sources(row?: ReviewRow) {
  const pins = new Set(row?.readings.map(reading => reading.sha256));
  if (row?.witness) pins.add(row.witness);
  return pins;
}

// Preview only. The offline command must reconstruct both pinned lists from the originals.
export function compareSessions(before: SessionReview, after: SessionReview) {
  const index = (list: SessionReview) => new Map(list.rows.map(row => [row.record + row.operation, row]));
  const left = index(before), right = index(after);
  const keys = new Set([...left.keys(), ...right.keys()]);
  const counts = new Map<string, number>();
  for (const key of keys) {
    const { operation } = left.get(key) ?? right.get(key)!;
    counts.set(operation, (counts.get(operation) ?? 0) + 1);
  }
  const rows = [...keys].map(key => {
    const old = left.get(key), updated = right.get(key);
    const row = old ?? updated!;
    const conflict = counts.get(row.operation)! > 1;
    const a = sources(old), b = sources(updated);
    const added = [...b].filter(pin => !a.has(pin));
    const removed = [...a].filter(pin => !b.has(pin));
    const shared = [...a].filter(pin => b.has(pin));
    const filled = !!(old?.manual && updated && !updated.manual && added.length && !removed.length && !conflict
      && old.blockers.length === 1 && ["MISSING_INVESTIGATION", "MISSING_WITNESS"].includes(old.blockers[0]));
    const manual = !!(conflict || updated?.manual || (old?.manual && !filled));
    return { key, row, old, updated, conflict, added, removed, shared, manual, filled };
  }).sort((a, b) => Number(b.manual) - Number(a.manual) || b.removed.length - a.removed.length);
  const omitted = [...before.hashes].filter(pin => !after.hashes.has(pin));
  return {
    rows, hashes: new Set([...before.hashes, ...after.hashes]),
    pending: rows.filter(r => r.manual).length, filled: rows.filter(r => r.filled).length,
    removed: omitted.length, omitted,
    added: [...after.hashes].filter(pin => !before.hashes.has(pin)).length,
  };
}

type ComparisonRow = ReturnType<typeof compareSessions>["rows"][number];

// A hold can outlive the file difference that first caused it.
export function holdActions({ old, updated, conflict, removed, manual }: ComparisonRow) {
  if (!manual) return [];
  const actions: string[] = [];
  if (conflict) actions.push("SEPARATE_RECORDS");
  if (removed.length) actions.push("RESTORE_OMITTED");
  const blockers = (updated ?? old)?.blockers ?? [];
  if (blockers.includes("MISSING_WITNESS") && !old?.witness) actions.push("MISSING_WITNESS");
  if (blockers.includes("MISSING_INVESTIGATION") && !old?.readings.length) actions.push("MISSING_INVESTIGATION");
  if (blockers.includes("SESSION_NOT_COMPLETED")) actions.push("SESSION_NOT_COMPLETED");
  const readings = [...(old?.readings ?? []), ...(updated?.readings ?? [])];
  if (readings.some(r => r.gaps.some(g => ["TARGET_ABSENT", "TARGET_UNREADABLE", "SQLITE_WAL_UNSUPPORTED"].includes(g)))) {
    actions.push("CHECK_TARGET");
  }
  if (readings.some(r => r.effect !== "COMMITTED" || r.gaps.length)) actions.push("RECONCILE_READINGS");
  return actions;
}

export function simpleReviewName(file: string) {
  return /^[\p{L}\p{N}_][\p{L}\p{N} _().-]{0,190}\.json$/u.test(file)
    && !/^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]) *\./i.test(file);
}

// Only literal, unambiguous basenames may enter a copied shell command. Pins come from
// the trusted review, never from the filenames or from a fresh hash of an unknown file.
export function sessionCheckCommand(report: SessionReview, name: string, files: Map<string, LocatedFile>, zh: boolean,
  next?: { report: SessionReview; name: string; scope?: { name: string; pin: string }; supplement?: string;
    trace?: Pick<ReviewRow, "operation" | "record"> }) {
  const hashes = new Set([...report.hashes, ...(next?.report.hashes ?? [])]);
  if (files.size !== hashes.size) return;
  const witness = new Set([...report.rows, ...(next?.report.rows ?? [])].map(row => row.witness));
  const names = new Set<string>();
  const args: string[] = [];
  function argument(file: string | undefined, pin: string) {
    if (!file || !simpleReviewName(file) || names.has(file.toLowerCase())) return;
    names.add(file.toLowerCase());
    return `(Join-Path $reviewFolder '${file}') '${pin}'`;
  }
  for (const pin of hashes) {
    const value = argument(files.get(pin)?.name, pin);
    if (!value) return;
    args.push(`--${witness.has(pin) ? "witness" : "investigation"} ${value}`);
  }
  const first = argument(name, report.pin);
  if (!first) return;
  if (next) {
    const second = next.report.pin === report.pin && next.name === name ? first : argument(next.name, next.report.pin);
    if (!second) return;
    args.push(`--compare-reports ${first} ${second}`);
    if (next.scope) {
      if (!isHash(next.scope.pin)) return;
      const value = argument(next.scope.name, next.scope.pin);
      if (!value) return;
      args.push(`--scope ${value}`);
    }
  } else args.push(`--check-report ${first}`);
  const supplement = next?.supplement;
  if (next?.trace) {
    const { operation, record } = next.trace;
    if (supplement !== undefined || !isHash(record) || !/^[a-f0-9]{32}-(order|ops)$/.test(operation)) return;
    args.push(`--trace-hold '${operation}' '${record}'`);
  }
  const setup = [
    `$reviewFolder = Read-Host '${zh ? "清单和原件所在目录" : "Folder containing the report and originals"}'`,
    "if ([string]::IsNullOrWhiteSpace($reviewFolder)) { throw 'Folder required' }",
  ];
  if (supplement !== undefined) {
    if (!next?.scope || !/^[0-9a-f]{32}$/.test(supplement)) return;
    setup.push(
      `$stoppedOwner = Read-Host '${zh ? "本次会话的停写原目录" : "Stopped owner directory for this session"}'`,
      "if ([string]::IsNullOrWhiteSpace($stoppedOwner)) { throw 'Stopped owner required' }",
      "$supplementDir = Join-Path '.local' ('supplement-' + [guid]::NewGuid().ToString('N'))",
      "Write-Host $supplementDir",
    );
    args.push(`--session '${supplement}' --owner $stoppedOwner --output $supplementDir`);
  }
  const tool = supplement ? "supplement_session" : "review_sessions";
  return [...setup,
    `& $py -E -S -B -X utf8 -m integrations.openjiuwen.${tool} --summary ${zh ? "zh-CN" : "en-US"}`,
    ...args.map(arg => "  " + arg),
  ].map((line, i, all) => i >= setup.length && i + 1 < all.length ? line + " `" : line).join("\n");
}
