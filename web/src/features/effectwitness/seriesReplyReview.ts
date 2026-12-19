import { type EvidenceFile, readPinnedJson, record } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";
import { canonicalFile } from "./seriesFiles";
import { type AgentComparison, type BriefFacts, type Source, claim, comparisonSchema,
  type SeparateOmission, explainOmission, openAgentComparison, selectedFacts } from "./seriesAgentReports";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";

export type ReplyInput = { file: EvidenceFile; pin: string };
export type Difference = "FILE" | "FORMAT" | "SOURCE" | "DUPLICATE_SOURCE" | "ORIGINALS" | "GROUP"
  | "AUTHORITY" | "REQUEST" | "FINDING" | "READBACK" | "RECEIPT" | "FIELDS";
export type Check = {
  position: number; source?: Source; claimedPending?: number; sha256?: string; differences: Difference[];
};
export type ReplyReview = {
  checks: Check[]; matched: number; failed: number; facts: BriefFacts; comparison?: AgentComparison; gap?: SeparateOmission;
};

type Fields = Record<string, unknown>;
const metadataKeys = ["engine", "mcp_version", "verified_connections", "tool", "connector_sha256"];
const digest = async (file: Blob) => evidenceSha256(await file.arrayBuffer());

async function differences(actual: Fields, facts: BriefFacts): Promise<Difference[]> {
  const issues: Difference[] = [];
  async function check(code: Difference, item: Fields, expected: Fields, names: string[]) {
    const project = (value: Fields) => canonicalFile(names.map(k => value[k])).text();
    if (names.some(k => !Object.hasOwn(item, k)) || await project(item) !== await project(expected)) issues.push(code);
  }
  await check("ORIGINALS", actual, facts, ["schema", "scope", "kit", "dossier_sha256"]);
  await check("GROUP", actual, facts, ["status", "checked", "pending"]);
  await check("AUTHORITY", actual, facts, ["write_authorized", "issuer", "provider_requests"]);
  const cases = actual.cases;
  if (Array.isArray(cases) && cases.length === 1 && record(cases[0])) {
    const selected = facts.cases[0];
    await check("REQUEST", cases[0], selected, ["request_id", "tool"]);
    await check("FINDING", cases[0], selected, ["verdict", "requires_manual_review", "action", "needed"]);
    await check("READBACK", cases[0], selected, ["last_seen", "manual_batches", "conflict_batches", "repeated_proofs", "batches"]);
    await check("RECEIPT", cases[0], selected, ["receipt", "recorded_batches"]);
  } else issues.push("REQUEST");
  if (Object.keys(actual).some(key => !Object.hasOwn(facts, key)) ||
      (!issues.length && await canonicalFile(actual).text() !== await canonicalFile(facts).text())) issues.push("FIELDS");
  return issues;
}

async function inspect(input: ReplyInput, facts: BriefFacts, position: number) {
  const check: Check = { position, differences: [] };
  const metadata: Fields = {};
  const { value, pin } = await readPinnedJson(input.file, input.pin, "REPORT", 65536);
  if (!record(value) || await digest(canonicalFile(value)) !== pin) {
    check.differences.push("FORMAT");
    return { check, metadata };
  }
  const actual: Fields = Object.fromEntries(Object.entries(value).filter(([key]) => !metadataKeys.includes(key)));
  for (const key of metadataKeys) if (Object.hasOwn(value, key)) metadata[key] = value[key];
  check.sha256 = pin;
  if (typeof actual.pending === "number" && Number.isSafeInteger(actual.pending) &&
      actual.pending >= 0 && actual.pending <= 64) check.claimedPending = actual.pending;
  try {
    check.source = claim(metadata, facts.pending).source;
  } catch {
    check.differences.push("SOURCE");
  }
  check.differences.push(...await differences(actual, facts));
  return { check, metadata, dossier: actual.dossier_sha256 };
}

export async function reviewReplies(opened: OpenSeries, row: SeriesRow, inputs: ReplyInput[]): Promise<ReplyReview> {
  if (!inputs.length || inputs.length > 5) throw new Error("AGENT_REPLY_COUNT");
  const facts = await selectedFacts(opened, row);
  const results = await Promise.all(inputs.map(async (input, i) => {
    try {
      return await inspect(input, facts, i + 1);
    } catch (error) {
      const invalid = error instanceof RangeError || (error instanceof Error && error.message === "INVALID_BATCH_REPORT");
      const check: Check = { position: i + 1, differences: [invalid ? "FORMAT" : "FILE"] };
      return { check, metadata: {} };
    }
  }));
  const checks = results.map(result => result.check);
  for (const check of checks) {
    if (check.source && checks.some(other => other !== check && check.source === other.source)) {
      check.differences.push("DUPLICATE_SOURCE");
    }
  }
  const failed = checks.filter(check => check.differences.length).length;
  const review = { facts, checks, matched: checks.length - failed, failed };
  const reports = results.map(({ check, metadata }) => ({ sha256: check.sha256, metadata }));
  if (failed) {
    const hint = results[0].dossier;
    if (typeof hint === "string" && results.every(r =>
      r.dossier === hint && r.check.differences.includes("ORIGINALS"))) {
      // A rejected or malformed alternate must not discard any full-kit differences.
      const gap = await explainOmission(opened, row, hint, reports).catch(() => undefined);
      if (gap) return { ...review, gap };
    }
    return review;
  }
  const file = canonicalFile({ schema: comparisonSchema, facts, reports });
  const comparison = await openAgentComparison(opened, row, file, await digest(file));
  return { ...review, comparison };
}

export type Scenario = "recorded" | "one" | "all" | "permission";

// Only the exercise UI supplies recorded comparisons. Alter fresh memory copies, never the saved replies.
export async function exerciseInputs(original: AgentComparison, scenario: Scenario): Promise<ReplyInput[]> {
  return Promise.all(original.reports.map(async (reply, index) => {
    const understate = scenario === "all" || (scenario === "one" && index === 0);
    const authorize = scenario === "permission" && index === 0;
    if (!understate && !authorize) return { file: reply.file, pin: reply.sha256 };
    const body = { ...original.facts, ...reply.metadata };
    const file = canonicalFile(understate ? { ...body, pending: 0, status: "SERIES_CHECKED" }
      : { ...body, write_authorized: true });
    return { file, pin: await digest(file) };
  }));
}
