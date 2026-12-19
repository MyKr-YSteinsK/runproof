import { type EvidenceFile, isHash, readPinnedJson, record } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";
import { canonicalFile } from "./seriesFiles";
import { type OpenSeries, savedRow, selectedDossier } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";
import type { traceOmission } from "./seriesOmission";

export type Source = "direct" | "openjiuwen" | "pydantic-ai" | "langgraph" | "mcp";
type Fields = Record<string, unknown>;
type Claim = {
  source: Source; version?: string; paused?: boolean; acknowledged?: boolean; connections?: number;
};
export type RestoredReply = Claim & { sha256: string; file: Blob; metadata: Fields };
export const comparisonSchema = "runproof.investigation-comparison/v1";
const invalid = () => new Error("INVALID_AGENT_RECORD");
const hash = async (blob: Blob) => evidenceSha256(await blob.arrayBuffer());

function reading(item: unknown): Fields {
  if (!record(item)) throw invalid();
  const fields = ["status", "reason", "beforeVersion", "originalVersion", "currentVersion", "pair", "task_completion"];
  const result: Fields = Object.fromEntries(fields.filter(k => Object.hasOwn(item, k)).map(k => [k, item[k]]));
  if ("saved_readback" in item) {
    if (!Array.isArray(item.saved_readback)) throw invalid();
    result.saved_readback = item.saved_readback.map(fact => {
      if (!record(fact)) throw invalid();
      return { domain: fact.domain, effect: fact.effect };
    });
  }
  return result;
}

function briefReading(item: Fields) {
  const result = reading(item);
  if ("additional" in item) {
    result.comparable = item.comparable === true;
    result.original = reading(item.original);
    if (result.comparable) result.additional = reading(item.additional);
  }
  return { evidence: result };
}

// Project the checked browser rows. Terminal verification separately replays the business evidence.
export async function selectedFacts(opened: OpenSeries, row: SeriesRow) {
  const { series } = opened;
  if (!opened.inventory || !series.rows.includes(row)) throw new Error("AGENT_KIT_REQUIRED");
  const dossier = await selectedDossier(series, row.key);
  const { records, batches, ...selected } = savedRow(row);
  return {
    schema: "runproof.investigation-brief/v1", scope: "ONE", checked: series.checked, pending: series.pending,
    status: series.pending ? "MANUAL_REVIEW_REQUIRED" : "SERIES_CHECKED", provider_requests: 0,
    kit: { status: "VERIFIED_BY_RECOMPUTATION", sha256: opened.sha256 }, dossier_sha256: dossier.sha256,
    issuer: "NOT_ESTABLISHED", write_authorized: false,
    cases: [{ ...selected, batches: batches.map(batch => batch && briefReading(batch.evidence)),
      recorded_batches: [...new Set(records.map(r => r.batch))].sort((a, b) => a - b) }],
  };
}

export type BriefFacts = Awaited<ReturnType<typeof selectedFacts>>;

const exact = (item: Fields, fields: string[]) =>
  Object.keys(item).length === fields.length && fields.every(key => Object.hasOwn(item, key));
function version(value: unknown) {
  if (typeof value !== "string" || !/^[0-9][0-9A-Za-z._+-]{0,47}$/.test(value)) throw invalid();
  return value;
}

export function claim(meta: Fields, pending: number): Claim {
  if (!Object.keys(meta).length) return { source: "direct" };
  if (exact(meta, ["engine"]) && record(meta.engine)) {
    const data = meta.engine;
    const sdk = version(data.sdk_version);
    if ((data.name === "openjiuwen" || data.name === "pydantic-ai") && data.tool_calls === 1 &&
        exact(data, ["name", "sdk_version", "tool_calls"])) return { source: data.name, version: sdk };
    if (data.name === "langgraph" && data.verified_briefs === 1 && data.manual_interrupt === !!pending &&
        typeof data.handoff_acknowledged === "boolean" && (pending || !data.handoff_acknowledged) &&
        exact(data, ["name", "sdk_version", "manual_interrupt", "handoff_acknowledged", "verified_briefs"])) {
      return { source: "langgraph", version: sdk, paused: data.manual_interrupt, acknowledged: data.handoff_acknowledged };
    }
  }
  const connections = meta.verified_connections;
  const fields = ["mcp_version", "tool", "verified_connections"];
  if (isHash(meta.connector_sha256)) fields.push("connector_sha256");
  if (meta.tool === "inspect_handoff_request" && exact(meta, fields) &&
      (connections === 1 || (connections === 2 && isHash(meta.connector_sha256)))) {
    return { source: "mcp", version: version(meta.mcp_version), connections };
  }
  throw invalid();
}

async function restore(facts: BriefFacts, entry: unknown): Promise<RestoredReply> {
  if (!record(entry) || !exact(entry, ["metadata", "sha256"]) || !isHash(entry.sha256) || !record(entry.metadata)) throw invalid();
  const info = claim(entry.metadata, facts.pending);
  const file = canonicalFile({ ...facts, ...entry.metadata });
  if (file.size > 65536 || await hash(file) !== entry.sha256) throw new Error("AGENT_REPLY_CHANGED");
  return { ...info, sha256: entry.sha256, file, metadata: entry.metadata };
}

async function verifyFacts(expected: BriefFacts, received: unknown) {
  if (!record(received)) throw invalid();
  if (received.write_authorized !== false || received.issuer !== "NOT_ESTABLISHED" || received.provider_requests !== 0) {
    throw new Error("AGENT_AUTHORITY_CHANGED");
  }
  if (received.dossier_sha256 !== expected.dossier_sha256 || !record(received.kit) ||
      received.kit.sha256 !== expected.kit.sha256) throw new Error("AGENT_WRONG_REQUEST");
  if (received.pending !== expected.pending || received.checked !== expected.checked || received.status !== expected.status) {
    throw new Error("AGENT_GROUP_CHANGED");
  }
  if (await hash(canonicalFile(received)) !== await hash(canonicalFile(expected))) throw new Error("AGENT_FINDING_CHANGED");
}

export type ReplyPin = Pick<RestoredReply, "source" | "sha256">;
type Gap = NonNullable<Awaited<ReturnType<typeof traceOmission>>>["gap"] & { replies: number };
export type Omission = Gap & { sha256: string };
export type SeparateOmission = Gap & { inputs: ReplyPin[] };

export class OmissionMismatch extends Error {
  constructor(readonly gap: Omission) {
    super("AGENT_WRONG_REQUEST");
  }
}

async function restoreAll(facts: BriefFacts, entries: unknown[]) {
  const reports = await Promise.all(entries.map(entry => restore(facts, entry)));
  if (new Set(reports.map(item => item.source)).size !== reports.length) throw new Error("AGENT_DUPLICATE_SOURCE");
  return reports;
}

// A hint can narrow the search. Rebuild every pinned reply, including its source-specific
// metadata, against the same smaller kit. Keep only the minimal details for a second check.
export async function explainOmission(opened: OpenSeries, row: SeriesRow, dossier: unknown,
  entries: unknown[], claimed?: unknown): Promise<SeparateOmission | undefined> {
  if (!entries.length || entries.length > 5) return;
  const { traceOmission } = await import("./seriesOmission");
  const found = await traceOmission(opened, row, dossier);
  if (!found) return;
  const partial = await selectedFacts(found.opened, found.row);
  if (claimed !== undefined) await verifyFacts(partial, claimed);
  const reports = await restoreAll(partial, entries);
  const inputs = reports.map(({ sha256, source }) => ({ sha256, source }));
  return { ...found.gap, replies: inputs.length, inputs };
}

export async function openAgentComparison(opened: OpenSeries, row: SeriesRow, input: EvidenceFile, expected: string) {
  const { value, pin } = await readPinnedJson(input, expected, "COMPARISON", 96 * 1024);
  if (!record(value) || !exact(value, ["schema", "facts", "reports"]) || value.schema !== comparisonSchema ||
      !Array.isArray(value.reports) || !value.reports.length || value.reports.length > 5) throw invalid();
  const file = canonicalFile(value);
  if (await hash(file) !== pin) throw invalid();
  const facts = await selectedFacts(opened, row);
  try {
    await verifyFacts(facts, value.facts);
  } catch (issue) {
    if (issue instanceof Error && issue.message === "AGENT_WRONG_REQUEST" && record(value.facts)) {
      const gap = await explainOmission(opened, row, value.facts.dossier_sha256, value.reports, value.facts);
      if (gap) {
        const { inputs: _, ...details } = gap;
        throw new OmissionMismatch({ ...details, sha256: pin });
      }
    }
    throw issue;
  }
  const reports = await restoreAll(facts, value.reports);
  return { sha256: pin, file, facts, reports };
}

export type AgentComparison = Awaited<ReturnType<typeof openAgentComparison>>;
