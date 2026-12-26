import { canonicalJson } from "./canonicalJson";
import { matchesFollowUps, type FollowUpResult } from "./ConfigFollowUps";
import { configSaveFingerprint as fingerprint, parseConfigSaveHandoff } from "./configSaveHandoff";
import type { PinnedFile } from "./configReceipt";
import { evidenceSha256 } from "./productLocalApi";
import { renderConfigCommand, type ConfigTerminal } from "./configTerminal";

const relations = {
  SAME: ["补件内容与顺序一致", "Same snapshots in the same order"],
  APPENDED: ["B 只在最后增加了补件", "B only adds snapshots at the end"],
  TRUNCATED: ["B 少了末尾的补件", "B omits the end of A"],
  REMOVED: ["B 少了部分补件记录", "B omits some snapshot entries from A"],
  INSERTED: ["B 在原顺序中插入了补件", "B inserts snapshots into A"],
  REORDERED: ["补件相同，顺序不同", "Same snapshots in a different order"],
  CHANGED: ["补件内容或出现次数不同", "Snapshot contents or counts differ"],
} as const;

type Side = Pick<FollowUpResult["record"], "status" | "reason" | "rows" | "issues"> & { recordSha256: string };
type Report = {
  schema: string; requestNumber: string; intentSha256: string; handoffSha256: string; before: Side; after: Side;
  relation: keyof typeof relations; status: "NEEDS_REVIEW" | "CONSISTENT"; differentSlots: number[];
  firstDifference: number | null;
};
type Positions = { sha256: string; before: number[]; after: number[] };
export type Difference = {
  report: Report; title: typeof relations[keyof typeof relations]; file: PinnedFile;
  occurrences: ReturnType<typeof compareOccurrences>;
};

function inOrder(shorter: string[], longer: string[]) {
  let next = 0;
  for (const pin of longer) if (pin === shorter[next]) next++;
  return next === shorter.length;
}

// Pins here are ordered follow-ups only. A repeated fingerprint has no unique pairing.
export function compareOccurrences(left: string[], right: string[]) {
  const positions = new Map<string, Positions>();
  function collect(pins: string[], side: "before" | "after") {
    pins.forEach((sha256, index) => {
      const group: Positions = positions.get(sha256) ?? { sha256, before: [], after: [] };
      group[side].push(index + 1);
      positions.set(sha256, group);
    });
  }
  collect(left, "before");
  collect(right, "after");
  const groups = [...positions.values()];
  let fewer = 0, more = 0;
  for (const { before, after } of groups) {
    fewer += Math.max(0, before.length - after.length);
    more += Math.max(0, after.length - before.length);
  }
  const slots = Array.from({ length: Math.max(left.length, right.length) }, (_, i) => i + 1)
    .filter(slot => left[slot - 1] !== right[slot - 1]);
  let relation: keyof typeof relations;
  if (!slots.length) relation = "SAME";
  else if (slots[0] > left.length) relation = "APPENDED";
  else if (slots[0] > right.length) relation = "TRUNCATED";
  else if (!fewer && !more) relation = "REORDERED";
  else if (inOrder(right, left)) relation = "REMOVED";
  else if (inOrder(left, right)) relation = "INSERTED";
  else relation = "CHANGED";
  return { groups, fewer, more, slots, relation };
}

function invalid(): never { throw new Error("INVALID_REVIEW_DIFF"); }

function snapshotPins(side: Side) {
  return side.rows.slice(1).map(row => {
    if (!row?.snapshotSha256 || !fingerprint.test(row.snapshotSha256)) invalid();
    return row.snapshotSha256;
  });
}

function checkSide(report: Report, side: Side, pin: string, files: PinnedFile[]) {
  const read = (sha: string) => {
    const file = files.find(f => f.sha256 === sha);
    if (!file) invalid();
    return new TextDecoder("utf-8", { fatal: true }).decode(file.bytes);
  };
  const note = parseConfigSaveHandoff(read(report.handoffSha256));
  if (!note || note.requestNumber !== report.requestNumber || note.intentSha256 !== report.intentSha256
      || side?.recordSha256 !== pin || !Array.isArray(side.rows) || side.rows.length < 2 || side.rows.length > 9) invalid();
  const pins = snapshotPins(side);
  const selected = new Set(files.map(f => f.sha256));
  if (![...pins, note.intentSha256, ...(note.snapshotSha256 ? [note.snapshotSha256] : [])].every(p => selected.has(p))) invalid();
  const record = JSON.parse(read(pin));
  if (!matchesFollowUps(record, note, pins)
      || canonicalJson(side) !== canonicalJson({ recordSha256: pin, status: record.status, reason: record.reason,
        issues: record.issues, rows: record.rows })) invalid();
  return pins;
}

function disposition(relation: Report["relation"], before: Side, after: Side): Report["status"] {
  const hold = (relation !== "SAME" && relation !== "APPENDED")
    || [before, after].some(s => s.status === "NEEDS_REVIEW");
  return hold ? "NEEDS_REVIEW" : "CONSISTENT";
}

function reportBytes(report: Report) {
  return new TextEncoder().encode(canonicalJson(report) + "\n").buffer;
}

export async function readDifference(reply: unknown, handoff: string, a: string, b: string,
  before: PinnedFile[], after: PinnedFile[]): Promise<Difference> {
  const data = reply as { report: Report; status: string; reportSha256: string };
  const report = data?.report;
  if (!report || report.schema !== "rpf-config-review-diff-v1" || report.handoffSha256 !== handoff
      || !Object.hasOwn(relations, report.relation) || data.status !== report.status) invalid();
  const left = checkSide(report, report.before, a, before);
  const right = checkSide(report, report.after, b, after);
  const occurrences = compareOccurrences(left, right);
  const { slots, relation } = occurrences;
  if (canonicalJson(report.differentSlots) !== canonicalJson(slots) || report.firstDifference !== (slots[0] ?? null)
      || report.relation !== relation || report.status !== disposition(relation, report.before, report.after)) invalid();
  const bytes = reportBytes(report);
  const sha256 = await evidenceSha256(bytes);
  if (data.reportSha256 !== sha256) invalid();
  return { report, title: relations[relation], file: { bytes, sha256 }, occurrences };
}

// Keep the received report out of the local verifier request. Only the two sets
// of originals may influence the recomputation.
export async function readReceivedReport(file: File, pin: string) {
  if (file.size > 32768) return "TOO_LARGE";
  const bytes = await file.arrayBuffer();
  if (!fingerprint.test(pin) || await evidenceSha256(bytes) !== pin) return "PIN_MISMATCH";
  return bytes;
}

export function checkReceivedReport(bytes: ArrayBuffer, { file, report }: Difference) {
  const received = new Uint8Array(bytes);
  const matches = (expected: ArrayBuffer) => expected.byteLength === received.length
    && new Uint8Array(expected).every((value, i) => value === received[i]);
  if (matches(file.bytes)) return "MATCHED";

  // Use only the verified originals. Reversing an append makes it a truncation
  // and can change the disposition even when both records are conclusive.
  const { schema, handoffSha256, requestNumber, intentSha256, after: before, before: after } = report;
  if (before.recordSha256 === after.recordSha256) return "MISMATCH";
  const { slots, relation } = compareOccurrences(snapshotPins(before), snapshotPins(after));
  const reverse = reportBytes({
    schema, handoffSha256, requestNumber, intentSha256, before, after, relation,
    status: disposition(relation, before, after), differentSlots: slots, firstDifference: slots[0] ?? null,
  });
  return matches(reverse) ? "REVERSED" : "MISMATCH";
}

export function comparisonCommand({ report, file }: Difference, zh: boolean, shell: ConfigTerminal = "powershell") {
  const pins = [report.handoffSha256, report.before.recordSha256, report.after.recordSha256, file.sha256];
  if (!pins.every(p => typeof p === "string" && fingerprint.test(p))) invalid();
  const [a, b, diff] = shell === "posix" ? ['"$rpA"', '"$rpB"', '"$rpReport"'] : ["$rpA", "$rpB", "$rpReport"];
  return renderConfigCommand(shell, [
    ["rpA", zh ? "目录 A" : "Folder A"],
    ["rpB", zh ? "目录 B" : "Folder B"],
    ["rpReport", zh ? "差异报告文件" : "Difference report file"],
  ], `-E -S -B -X utf8 -m integrations.config_center.review_diff --handoff-sha256 '${pins[0]}' ` +
    `--before '${pins[1]}' ${a} --after '${pins[2]}' ${b} --check-report ${diff} '${pins[3]}' --summary ${zh ? "zh-CN" : "en-US"}`, zh);
}
