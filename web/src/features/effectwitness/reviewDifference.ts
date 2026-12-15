import { canonicalJson } from "./canonicalJson";
import { matchesFollowUps, type FollowUpResult } from "./ConfigFollowUps";
import { configSaveFingerprint as fingerprint, parseConfigSaveHandoff } from "./configSaveHandoff";
import type { PinnedFile } from "./configReceipt";
import { evidenceSha256 } from "./productLocalApi";

const relations = {
  SAME: ["补件内容与顺序一致", "Same snapshots in the same order"],
  APPENDED: ["B 只在最后增加了补件", "B only adds snapshots at the end"],
  TRUNCATED: ["B 少了末尾的补件", "B omits the end of A"],
  REMOVED: ["B 缺少部分补件", "B omits some snapshots from A"],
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
export type Difference = { report: Report; title: typeof relations[keyof typeof relations]; file: PinnedFile };

function invalid(): never { throw new Error("INVALID_REVIEW_DIFF"); }

function checkSide(report: Report, side: Side, pin: string, files: PinnedFile[]) {
  const read = (sha: string) => {
    const file = files.find(f => f.sha256 === sha);
    if (!file) invalid();
    return new TextDecoder("utf-8", { fatal: true }).decode(file.bytes);
  };
  const note = parseConfigSaveHandoff(read(report.handoffSha256));
  if (!note || note.requestNumber !== report.requestNumber || note.intentSha256 !== report.intentSha256
      || side?.recordSha256 !== pin || !Array.isArray(side.rows) || side.rows.length < 2 || side.rows.length > 9) invalid();
  const pins = side.rows.slice(1).map(row => {
    if (!row?.snapshotSha256 || !fingerprint.test(row.snapshotSha256)) invalid();
    return row.snapshotSha256;
  });
  const selected = new Set(files.map(f => f.sha256));
  if (![...pins, note.intentSha256, ...(note.snapshotSha256 ? [note.snapshotSha256] : [])].every(p => selected.has(p))) invalid();
  const record = JSON.parse(read(pin));
  if (!matchesFollowUps(record, note, pins)
      || canonicalJson(side) !== canonicalJson({ recordSha256: pin, status: record.status, reason: record.reason,
        issues: record.issues, rows: record.rows })) invalid();
  return pins;
}

export async function readDifference(reply: unknown, handoff: string, a: string, b: string,
  before: PinnedFile[], after: PinnedFile[]): Promise<Difference> {
  const data = reply as { report: Report; status: string; reportSha256: string };
  const report = data?.report;
  if (!report || report.schema !== "rpf-config-review-diff-v1" || report.handoffSha256 !== handoff
      || !Object.hasOwn(relations, report.relation) || data.status !== report.status) invalid();
  const left = checkSide(report, report.before, a, before);
  const right = checkSide(report, report.after, b, after);
  const slots = Array.from({ length: Math.max(left.length, right.length) }, (_, i) => i + 1)
    .filter(slot => left[slot - 1] !== right[slot - 1]);
  const appended = right.length > left.length && slots[0] === left.length + 1;
  const hold = (slots.length && !appended) || [report.before, report.after].some(s => s.status === "NEEDS_REVIEW");
  if (canonicalJson(report.differentSlots) !== canonicalJson(slots) || report.firstDifference !== (slots[0] ?? null)
      || (report.relation === "SAME") !== !slots.length || (report.relation === "APPENDED") !== appended
      || report.status !== (hold ? "NEEDS_REVIEW" : "CONSISTENT")) invalid();
  const bytes = new TextEncoder().encode(canonicalJson(report) + "\n").buffer;
  const sha256 = await evidenceSha256(bytes);
  if (data.reportSha256 !== sha256) invalid();
  return { report, title: relations[report.relation], file: { bytes, sha256 } };
}

export function comparisonCommand({ report, file }: Difference, zh: boolean) {
  const pins = [report.handoffSha256, report.before.recordSha256, report.after.recordSha256, file.sha256];
  if (!pins.every(p => typeof p === "string" && fingerprint.test(p))) invalid();
  return `$rpA = (Read-Host '${zh ? "目录 A" : "Folder A"}').Trim().Trim('"')\n` +
    `$rpB = (Read-Host '${zh ? "目录 B" : "Folder B"}').Trim().Trim('"')\n` +
    `$rpReport = (Read-Host '${zh ? "差异报告文件" : "Difference report file"}').Trim().Trim('"')\n` +
    `& $py -E -S -B -X utf8 -m integrations.config_center.review_diff --handoff-sha256 '${pins[0]}' ` +
    `--before '${pins[1]}' $rpA --after '${pins[2]}' $rpB --check-report $rpReport '${pins[3]}' --summary ${zh ? "zh-CN" : "en-US"}`;
}
