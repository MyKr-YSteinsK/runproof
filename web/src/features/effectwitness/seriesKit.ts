import { isHash, readPinnedJson, record, type EvidenceFile } from "./batchReportModel";
import { canonicalFile, invalidSeries, readSeriesFiles } from "./seriesFiles";
import { verifySeries, type SavedSeries, type SeriesRow } from "./seriesModel";
import { evidenceSha256 } from "./productLocalApi";

const maxBytes = 20 * 1024 * 1024;
const limits: Record<string, number> = {
  "entry.json": 16, "investigation.json": 64, "witness.json": 64, "intent.json": 32, "handoff.txt": 2,
  "snapshot.json": 32, "additional-snapshot.json": 32,
};

export async function checkedContent(value: unknown, pin: string, limit: number) {
  if (typeof value !== "string" || value.length > 4 * Math.ceil(limit / 3)) throw invalidSeries();
  const decoded = atob(value);
  const bytes = Uint8Array.from(decoded, ch => ch.charCodeAt(0));
  if (bytes.length > limit || btoa(decoded) !== value || await evidenceSha256(bytes.buffer) !== pin) {
    throw new Error("SERIES_KIT_MEMBER_MISMATCH");
  }
}

export function kitMembers(series: Record<string, unknown>, result: Pick<SavedSeries, "one" | "receipts">) {
  if (result.one || !Array.isArray(series.handoffs)) throw invalidSeries();
  const used = new Map<string, number>();
  let members = 0;
  function use(pin: unknown, kb: number) {
    if (!isHash(pin) || !Number.isInteger(kb)) throw invalidSeries();
    used.set(pin, Math.min(kb, used.get(pin) ?? kb));
    members++;
  }
  // readSeriesFiles already bound each raw index, report and receipt to its digest.
  for (const source of series.handoffs) {
    const index = JSON.parse(source.index_json);
    use(source.report_sha256, 128);
    for (const manifest of index.cases) for (const [role, pin] of Object.entries(manifest)) use(pin, limits[role]);
  }
  for (const receipt of result.receipts) use(receipt.sha256, 16);
  return { used, members };
}

async function checkKit(files: Record<string, unknown>, series: Record<string, unknown>, result: SavedSeries) {
  const { used, members } = kitMembers(series, result);
  if (used.size !== Object.keys(files).length) throw new Error("SERIES_KIT_MEMBERS");
  for (const [pin, kb] of used) await checkedContent(files[pin], pin, kb * 1024);
  return { members, distinct: used.size };
}

// Rebuild from the verified row. Never copy a received file's top-level metadata or other rows.
export async function selectedDossier(series: Omit<SavedSeries, "sha256">, key: string) {
  const row = series.rows.find(item => item.key === key);
  if (!row) throw invalidSeries();
  const value = {
    schema: "runproof.investigation-series/v1",
    series: {
      status: series.pending ? "MANUAL_REVIEW_REQUIRED" : "SERIES_CHECKED", scope: "ONE",
      handoffs: series.sources.map(s => ({ status: "VERIFIED_BY_RECOMPUTATION",
        index_sha256: s.indexSha256, report_sha256: s.reportSha256 })),
      checked: series.checked, pending: series.pending, provider_requests: 0,
      receipts: series.receipts, queue: series.totals, cases: [savedRow(row)],
    },
  };
  const file = canonicalFile(value);
  return { file, sha256: await evidenceSha256(await file.arrayBuffer()) };
}

// A received projection is data. Refuse unrecognized nested content in a shareable copy.
const configFields = new Set(["requestNumber", "beforeVersion", "originalVersion", "currentVersion", "status",
  "reason", "intentSha256", "snapshotSha256", "handoffSha256", "handoffVerification", "next", "operatorAction",
  "comparable", "sameSnapshot"]);
const referenceFields = new Set(["request_id", "session_id", "source_sha256", "status", "next", "issuer",
  "recorded_status", "task_completion", "pair"]);
const artifactFields = new Set(["status", "reason", "sha256"]);
function plainFields(item: unknown, keys: Set<string>) {
  if (!record(item) || Object.entries(item).some(([key, value]) => !keys.has(key) ||
      (value !== null && typeof value !== "string" && typeof value !== "boolean"))) throw invalidSeries();
}

function safeProjection(row: SeriesRow, evidence: Record<string, unknown>) {
  if (row.tool === "inspect_config_save") {
    const { original, additional, ...fields } = evidence;
    plainFields(fields, configFields);
    if (original !== undefined) plainFields(original, configFields);
    if (additional !== undefined) plainFields(additional, configFields);
  } else {
    const { investigation, witness, saved_readback, ...fields } = evidence;
    plainFields(fields, referenceFields);
    if (investigation !== undefined) plainFields(investigation, artifactFields);
    if (witness !== undefined) plainFields(witness, artifactFields);
    if (saved_readback !== undefined) {
      if (!Array.isArray(saved_readback)) throw invalidSeries();
      for (const fact of saved_readback) {
        if (!record(fact) || !Array.isArray(fact.gaps) || fact.gaps.some(x => typeof x !== "string")) throw invalidSeries();
        const { gaps, ...domain } = fact;
        plainFields(domain, new Set(["domain", "operation", "effect"]));
      }
    }
  }
  return evidence;
}

export function savedRow(row: SeriesRow) {
  return {
    tool: row.tool, request_id: row.request, verdict: row.verdict, last_seen: row.lastSeen,
    manual_batches: row.manualBatches, conflict_batches: row.conflicts, repeated_proofs: row.repeats,
    requires_manual_review: row.manual, needed: row.needed, records: row.records, receipt: row.receipt,
    action: row.manual ? "MANUAL_REVIEW_NO_REPLAY" : "REVIEW_SAVED_EVIDENCE",
    batches: row.batches.map(x => x ? { entry_sha256: x.entrySha256, evidence: safeProjection(row, x.evidence) } : null),
  };
}

export async function openSeriesFile(input: EvidenceFile, expected: string) {
  const { value, pin } = await readPinnedJson(input, expected, "DOSSIER", maxBytes);
  if (!record(value)) throw invalidSeries();
  const file = canonicalFile(value);
  const kit = value.schema === "runproof.investigation-kit/v1";
  const inner = kit ? canonicalFile(value.dossier) : file;
  if (kit && (Object.keys(value).length !== 3 || await evidenceSha256(await file.arrayBuffer()) !== pin)) {
    throw invalidSeries();
  }
  const data = await readSeriesFiles(inner, kit ? await evidenceSha256(await inner.arrayBuffer()) : pin);
  const series = verifySeries(data);
  if (kit && !record(value.files)) throw invalidSeries();
  const inventory = kit ? await checkKit(value.files as Record<string, unknown>, data.series, series) : null;
  return { series, sha256: pin, file, inventory };
}

export type OpenSeries = Awaited<ReturnType<typeof openSeriesFile>>;
