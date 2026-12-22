import { isHash, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareSessions, holdActions, type SessionReview } from "./sessionReview";
import { previewCoverage, type Scope } from "./sessionScope";

export const maxAnswers = 12;
export const groupReasons = ["OPERATION_HOLDS", "OMITTED_ORIGINALS", "SCOPE_INCOMPLETE"];
export const actionReasons = ["SEPARATE_RECORDS", "RESTORE_OMITTED", "MISSING_WITNESS", "MISSING_INVESTIGATION",
  "SESSION_NOT_COMPLETED", "CHECK_TARGET", "RECONCILE_READINGS"];

export function sessionDecisions(before: SessionReview, after: SessionReview, scope: Scope) {
  const diff = compareSessions(before, after);
  const reasons = [];
  if (diff.pending) reasons.push("OPERATION_HOLDS");
  if (diff.removed) reasons.push("OMITTED_ORIGINALS");
  if (previewCoverage(scope, before, after).needsReview) reasons.push("SCOPE_INCOMPLETE");
  const operations = [...diff.rows].sort((a, b) => a.key < b.key ? -1 : a.key > b.key ? 1 : 0)
    .map(entry => ({ record_sha256: entry.row.record, operation: entry.row.operation,
      manual: entry.manual, reasons: holdActions(entry).sort() }));
  return { schema: "runproof.session-decisions/v1", before: before.pin, review: after.pin, scope: scope.pin,
    group: { manual: reasons.length > 0, reasons: reasons.sort() }, operations };
}

export type Sheet = ReturnType<typeof sessionDecisions>;
type Decision = Sheet["group"];
export type Issue = { operation: string; record: string; code: "MISSED_HOLD" | "EXTRA_HOLD" | "MISSING_REASON" | "EXTRA_REASON"; reason: string };
export type Answer = { hash: string; name: string; count: number; issues: Issue[] };

export function blankSheet(sheet: Sheet) {
  const empty = { manual: null, reasons: [] };
  const data = { ...sheet, group: empty, operations: sheet.operations.map(row => ({ ...row, ...empty })) };
  return new TextEncoder().encode(canonicalJson(data) + "\n").buffer;
}

function validDecision(value: unknown, group: boolean): value is Decision {
  const allowed = group ? groupReasons : actionReasons;
  return record(value) && Object.keys(value).length === (group ? 2 : 4) && typeof value.manual === "boolean"
    && Array.isArray(value.reasons) && new Set(value.reasons).size === value.reasons.length
    && value.reasons.every(r => allowed.includes(r));
}

export async function previewAnswer(file: File, expected: Sheet): Promise<Answer> {
  if (!file.size || file.size > 128 * 1024) throw Error("ANSWER_SIZE");
  const bytes = await file.arrayBuffer();
  if (bytes.byteLength !== file.size) throw Error("FILE_CHANGED");
  const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  const data: unknown = JSON.parse(text);
  // Every permitted key and string is colon-free. Count separators to catch duplicate JSON keys.
  if (!record(data) || Object.keys(data).length !== 6 || data.schema !== expected.schema
    || data.before !== expected.before || data.review !== expected.review || data.scope !== expected.scope
    || !validDecision(data.group, true) || !Array.isArray(data.operations)
    || data.operations.length !== expected.operations.length || text.split(":").length !== 9 + 4 * data.operations.length) {
    throw Error("INVALID_ANSWER");
  }
  const issues: Issue[] = [];
  function inspect(operation: string, record: string, ref: Decision, reply: Decision) {
    if (ref.manual !== reply.manual) issues.push({ operation, record, code: ref.manual ? "MISSED_HOLD" : "EXTRA_HOLD", reason: "" });
    for (const reason of ref.reasons) if (!reply.reasons.includes(reason)) issues.push({ operation, record, code: "MISSING_REASON", reason });
    for (const reason of reply.reasons) if (!ref.reasons.includes(reason)) issues.push({ operation, record, code: "EXTRA_REASON", reason });
  }
  const pending = new Map(expected.operations.map(row => [row.record_sha256 + row.operation, row]));
  let count = 0;
  for (const item of data.operations as unknown[]) {
    if (!record(item) || !isHash(item.record_sha256) || typeof item.operation !== "string") {
      throw Error("INVALID_ROW");
    }
    const key = item.record_sha256 + item.operation;
    const ref = pending.get(key);
    if (!ref || !validDecision(item, false)) throw Error("INVALID_OPERATION");
    pending.delete(key);
    inspect(ref.operation, ref.record_sha256, ref, item);
    if (item.manual) count++;
  }
  inspect("GROUP", "", expected.group, data.group);
  return { name: file.name, hash: await evidenceSha256(bytes), count, issues };
}

export function changes(previous: Answer, current: Answer) {
  const delta = (a: Answer, b: Answer) => {
    const known = new Set(b.issues.map(canonicalJson));
    return a.issues.filter(issue => !known.has(canonicalJson(issue)));
  };
  return { introduced: delta(current, previous), resolved: delta(previous, current) };
}

export function regressionCommand(sheet: Sheet, answers: Answer[], zh: boolean) {
  if (![sheet.before, sheet.review, sheet.scope, ...answers.map(a => a.hash)].every(isHash)
      || answers.length > maxAnswers) return;
  const pins = "before=" + sheet.before + " review=" + sheet.review + " scope=" + sheet.scope;
  const prompts = [zh ? "原件目录" : "Evidence folder", ...answers.map((item, index) =>
    (zh ? "答卷 " : "Answer ") + (index + 1) + " (" + item.hash.slice(0, 12) + ")")];
  if (!answers.length) prompts.push(zh ? "新文件路径（例如 .local/expected.json）" : "New file (e.g. .local/expected.json)");
  const command = "& $py -E -S -B -X utf8 -m integrations.openjiuwen.session_regression $file0 '" + pins + "'";
  return [...prompts.flatMap((prompt, i) => ["$file" + i + " = Read-Host '" + prompt + "'",
    "if ([string]::IsNullOrWhiteSpace($file" + i + ")) { throw 'Path required' }"]),
    command + (answers.length ? answers.map((a, i) => " --answer $file" + (i + 1) + " '" + a.hash + "'").join("")
      + " --summary " + (zh ? "zh-CN" : "en-US") : " --record $file1")].join("\n");
}
