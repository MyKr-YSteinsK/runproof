import { downloadEvidence } from "./evidenceDownload";
import { evidenceSha256 } from "./productLocalApi";
import { ConfigSettings } from "./ConfigSettings";
import type { SettingsMatch } from "./configVerifier";
import { configSaveFingerprint as fingerprint, configSaveRequestNumber, readConfigSaveVerdict,
  type ConfigSaveHandoff, type ConfigSaveVerdict } from "./configSaveHandoff";

type Label = (zh: string, en: string) => string;
type Status = ConfigSaveVerdict["status"];
type Row = {
  slot: number; status: Status | "REJECTED"; reason: string;
  snapshotSha256?: string | null; originalVersion?: string | null; currentVersion?: string | null;
  duplicateOf?: number; comparedTo?: number; change?: "HIGHER" | "EQUAL" | "LOWER";
};
type Issue = { slot: number; reason: string; against?: number };
type Review = {
  schema: string; intentSha256: string; requestNumber: string; beforeVersion: string;
  status: Status; reason: string; rows: Row[]; issues: Issue[];
};
export type FollowUpResult = {
  kind: "series"; record: Review; file?: { bytes: ArrayBuffer; sha256: string };
  settings?: SettingsMatch[];
};

export const statusNames = new Map<string, [string, string]>([
  ["CONFIRMED_COMMITTED", ["已确认保存", "Save confirmed"]],
  ["CONFIRMED_ROLLED_BACK", ["已确认回滚", "Rollback confirmed"]],
  ["NEEDS_REVIEW", ["待人工核对", "Manual review needed"]],
  ["REJECTED", ["文件核验未通过", "File verification rejected"]],
]);

function hasReviewRows(data: Review, pins: string[]) {
  if (!data || data.schema !== "rpf-config-save-followup-v1" || !Array.isArray(data.rows)
      || data.rows.length !== pins.length + 1 || !Array.isArray(data.issues)) return false;

  const earlier = (index: number | undefined, slot: number) =>
    index === undefined || (Number.isInteger(index) && index >= 0 && index < slot);
  const version = (v: unknown) => v === null || (typeof v === "string" && /^[1-9][0-9]{0,18}$/.test(v));
  if (!data.issues.every(i => i && Number.isInteger(i.slot) && i.slot >= 0 && i.slot < data.rows.length
      && typeof i.reason === "string" && earlier(i.against, i.slot))) return false;
  if (!data.rows.every((row, slot) => {
    if (row?.slot !== slot || typeof row.reason !== "string" || !statusNames.has(row.status)
        || !earlier(row.duplicateOf, slot) || !earlier(row.comparedTo, slot)) return false;
    if (row.snapshotSha256 === undefined) {
      return (row.status === "REJECTED" || row.status === "NEEDS_REVIEW")
        && data.issues.some(item => item.slot === slot && item.reason === row.reason);
    }
    return row.status !== "REJECTED" && (!slot || row.snapshotSha256 === pins[slot - 1])
      && version(row.currentVersion) && version(row.originalVersion);
  })) return false;
  return data.status === (data.issues.length ? "NEEDS_REVIEW" : data.rows.at(-1)?.status);
}

export function matchesFollowUps(value: unknown, note: ConfigSaveHandoff, pins: string[]): value is Review {
  const data = value as Review;
  if (!hasReviewRows(data, pins) || data.intentSha256 !== note.intentSha256
      || data.requestNumber !== note.requestNumber || data.beforeVersion !== note.beforeVersion) return false;
  const first = data.rows[0];
  return first.status === note.status && first.reason === note.reason && first.snapshotSha256 === note.snapshotSha256
    && first.currentVersion === note.currentVersion && first.originalVersion === note.originalVersion;
}

// A single file can be recognized by its layout. Never infer a verified verdict
// or a match with an absent handoff from its own claims.
export function reviewFilePins(value: unknown): string[] | null {
  const data = value as Review;
  if (!Array.isArray(data?.rows) || data.rows.length < 2 || data.rows.length > 9
      || typeof data.requestNumber !== "string" || !configSaveRequestNumber.test(data.requestNumber)
      || typeof data.intentSha256 !== "string" || !fingerprint.test(data.intentSha256)
      || typeof data.reason !== "string") return null;
  const first = data.rows[0];
  if (!first || (first.snapshotSha256 !== null && (typeof first.snapshotSha256 !== "string"
      || !fingerprint.test(first.snapshotSha256) || first.snapshotSha256 === data.intentSha256))
      || !readConfigSaveVerdict({ ...first, beforeVersion: data.beforeVersion, requestNumber: data.requestNumber },
        data.requestNumber)) return null;
  const pins = data.rows.slice(1).map(row => row?.snapshotSha256);
  return pins.every((pin): pin is string => typeof pin === "string" && fingerprint.test(pin) && pin !== data.intentSha256)
    && hasReviewRows(data, pins) ? pins : null;
}

export async function prepareFollowUps(value: unknown, note: ConfigSaveHandoff, pins: string[]): Promise<FollowUpResult> {
  if (!matchesFollowUps(value, note, pins)) throw new Error("INVALID_VERIFICATION_REPLY");
  const result: FollowUpResult = { kind: "series", record: value };
  if (value.rows.every(row => row.snapshotSha256 !== undefined)) {
    const bytes = new TextEncoder().encode(JSON.stringify(value) + "\n").buffer;
    result.file = { bytes, sha256: await evidenceSha256(bytes) };
  }
  return result;
}

export function FollowUpResults({ result: { record, file, settings }, label, explain, previous }: {
  result: FollowUpResult; label: Label; explain: (reason: string) => string; previous?: FollowUpResult;
}) {
  const status = (value: string) => label(...statusNames.get(value)!);
  return <section className="ca-config-series" aria-label={label("连续读回", "Readback history")}>
    {previous && <p><strong>{label("追加前", "Before")} · {status(previous.record.status)} → {" "}
      {label("追加后", "After")} · {status(record.status)}</strong></p>}
    <h3>{status(record.status)} · <code>{record.requestNumber}</code></h3>
    <p>{label("保存前版本", "Version before save")} {record.beforeVersion} · {label(
      "按补交顺序排列，采集时版本可能包含后续操作。", "In supplied order. Observed versions may include later changes.")}</p>
    {record.status === "NEEDS_REVIEW"
      ? <p><strong>{label("整笔仍需人工核对。保留原请求，暂停写入。", "Review this request manually. Pause writes.")}</strong></p>
      : <p>{record.status === "CONFIRMED_COMMITTED"
        ? label("保留成功回执，避免重复保存。", "Keep the receipt. Do not repeat the save.")
        : label("这笔保存已回滚。再次写入需要单独批准。", "This save rolled back. Any new write needs separate approval.")}</p>}
    {record.issues.length > 0 && <ul>{record.issues.map((issue, index) =>
      <li key={index}><strong>#{issue.slot}{issue.against !== undefined && ` ↔ #${issue.against}`}</strong> · {explain(issue.reason)}</li>)}</ul>}
    {record.rows.map(row => <div className="ca-effect" key={row.slot}>
      <strong>#{row.slot} {row.slot ? label("补件", "Follow-up") : label("原交接", "Handoff")} · {status(row.status)}</strong>
      <p>{explain(row.reason)}</p>
      {row.snapshotSha256 !== undefined && <p>
        {label("原请求保存版本", "Saved by this request")} {row.originalVersion ?? "—"} · {label("采集时版本", "Observed")} {row.currentVersion ?? "—"}
        {row.change && <> · {row.change === "EQUAL" ? label("版本相同", "Same version")
          : row.change === "HIGHER" ? label("版本更高", "Higher version") : label("版本更低", "Lower version")}
          {label("，对照", " vs ")}#{row.comparedTo}</>}
      </p>}
      {row.duplicateOf !== undefined ? <p>{label("文件逐字节相同，见", "Identical file to ")}#{row.duplicateOf}</p>
        : <ConfigSettings match={settings?.[row.slot]} result={row} label={label} />}
    </div>)}
    {file ? <div className="ca-handoff-file"><ReviewDownload file={file} label={label} /></div>
      : <p>{label("先更换未通过核验的补件，再下载记录。", "Replace the rejected files before downloading the record.")}</p>}
  </section>;
}

export function ReviewDownload({ file, label }: { file: NonNullable<FollowUpResult["file"]>; label: Label }) {
  return <>
      <button type="button" onClick={() => downloadEvidence(file.bytes, `config-review-${file.sha256.slice(0, 16)}.json`,
        "application/json")}>{label("下载连续调查记录", "Download review record")}</button>
      <p>SHA-256 <code>{file.sha256}</code></p>
      <p>{label("另行传递指纹，连同交接说明和各次原件在终端重算。", "Share the digest separately. Recheck with the handoff and all original files.")}</p>
  </>;
}
