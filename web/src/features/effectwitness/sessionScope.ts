import { isHash, readPinnedJson, record, type EvidenceFile } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import type { SessionReview } from "./sessionReview";

type Entry = { session: string; owner: string; record: string };
export type Scope = { entries: Entry[]; pin: string };
const id = /^[a-f0-9]{32}$/;

export async function openSessionScope(file: EvidenceFile, expected: string): Promise<Scope> {
  const { value, pin } = await readPinnedJson(file, expected, "REPORT", 16 * 1024);
  if (!record(value) || value.schema !== "runproof.session-scope/v1" || !Array.isArray(value.records)
      || !value.records.length || value.records.length > 32) throw new Error("INVALID_SESSION_SCOPE");
  const entries: Entry[] = [];
  for (const row of value.records) {
    if (!record(row) || typeof row.session_id !== "string" || !id.test(row.session_id)
        || typeof row.owner_id !== "string" || !id.test(row.owner_id) || !isHash(row.record_sha256)) {
      throw new Error("INVALID_SESSION_SCOPE");
    }
    const entry = { session: row.session_id, owner: row.owner_id, record: row.record_sha256 };
    if (entries.some(e => e.session >= entry.session || e.owner === entry.owner || e.record === entry.record)) {
      throw new Error("INVALID_SESSION_SCOPE");
    }
    entries.push(entry);
  }
  const records = entries.map(e => ({ owner_id: e.owner, session_id: e.session, record_sha256: e.record }));
  const canonical = canonicalJson({ schema: value.schema, records }) + "\n";
  if (await evidenceSha256(new TextEncoder().encode(canonical).buffer) !== pin) throw new Error("INVALID_SESSION_SCOPE");
  return { entries, pin };
}

// The saved list has no owner field. The offline command checks that binding in the original.
export function previewCoverage(scope: Scope, before: SessionReview, after: SessionReview) {
  function inspect(entry: Entry, review: SessionReview): "ABSENT" | "RECORD_DIFFERS" | "INVESTIGATED" | "WITNESS_ONLY" {
    const rows = review.rows.filter(r => r.session === entry.session);
    if (!rows.length) return "ABSENT";
    if (rows.some(r => r.record !== entry.record)) return "RECORD_DIFFERS";
    return rows[0].readings.length ? "INVESTIGATED" : "WITNESS_ONLY";
  }
  const rows = scope.entries.map(entry => ({ ...entry, before: inspect(entry, before), after: inspect(entry, after) }));
  const outside = [before, after].flatMap((list, index) =>
    list.rows.filter(r => r.domain === "order" && !rows.some(e => r.session === e.session))
      .map(r => ({ session: r.session, record: r.record, index })));
  const count = rows.filter(r => r.after === "INVESTIGATED").length;
  const conflict = outside.length > 0 || rows.some(r => r.before === "RECORD_DIFFERS" || r.after === "RECORD_DIFFERS");
  return { rows, outside, count, conflict, missing: rows.filter(r => r.before === "ABSENT" && r.after === "ABSENT").length,
    missingLatest: rows.filter(r => r.after === "ABSENT" || r.after === "WITNESS_ONLY").length,
    needsReview: count !== rows.length || conflict,
    missingInvestigations: conflict ? [] : rows.filter(r => r.before !== "INVESTIGATED" && r.after !== "INVESTIGATED") };
}

export function groupPreview(diff: { pending: number; removed: number }, coverage?: ReturnType<typeof previewCoverage>) {
  if (diff.pending || diff.removed || coverage?.needsReview) return "review";
  return coverage ? "recompute" : "unknown";
}
