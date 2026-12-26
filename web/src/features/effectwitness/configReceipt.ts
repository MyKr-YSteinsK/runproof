import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { matchesFollowUps, type FollowUpResult } from "./ConfigFollowUps";
import { configSaveFingerprint as fingerprint, parseConfigSaveHandoff } from "./configSaveHandoff";
import { renderConfigCommand, type ConfigTerminal } from "./configTerminal";

type Entry = { role: "handoff" | "record" | "intent" | "snapshot" | "followUp"; sha256: string; slot?: number };
type Match = Entry & { position: number };
type Problem = { position: number; reason: string };
export type Receipt = {
  matched: Match[]; missing: Entry[]; unexpected: Problem[]; review?: FollowUpResult;
  extension?: FollowUpResult;
};
export type PinnedFile = { bytes: ArrayBuffer; sha256: string };

export async function readPinnedFile(file: File): Promise<PinnedFile> {
  const bytes = await file.arrayBuffer();
  return { bytes, sha256: await evidenceSha256(bytes) };
}

export async function readFile(file: File) {
  const { bytes, sha256 } = await readPinnedFile(file);
  let binary = "";
  for (const byte of new Uint8Array(bytes)) binary += String.fromCharCode(byte);
  return { bytes, sha256, encoded: btoa(binary) };
}

export function folderCommand(recordPin: string, handoffPin: string, zh: boolean, shell: ConfigTerminal = "powershell") {
  if (!fingerprint.test(recordPin) || !fingerprint.test(handoffPin) || recordPin === handoffPin) return null;
  const prompt = zh ? "接收目录" : "Received folder";
  const folder = shell === "posix" ? '"$rpFolder"' : "$rpFolder";
  return renderConfigCommand(shell, [["rpFolder", prompt]],
    `-E -S -B -X utf8 -m integrations.config_center.save_followup --receive '${recordPin}' '${handoffPin}' ` +
    `--folder ${folder} --summary ${zh ? "zh-CN" : "en-US"}`, zh);
}

function invalid(): never { throw new Error("INVALID_RECEIVE_REPLY"); }

export function readReceipt(reply: unknown, files: PinnedFile[], recordPin: string, handoffPin: string): Receipt {
  if (!reply || typeof reply !== "object") invalid();
  const { matched, missing, unexpected, recordAction, recordSha256, handoffSha256, ...record } = reply as
    Receipt & { recordAction: string; recordSha256?: string; handoffSha256?: string; status: string; reason: string };
  const valid = (entry: Entry) => entry && typeof entry.sha256 === "string" && fingerprint.test(entry.sha256) && (
    entry.role === "record" ? entry.sha256 === recordPin :
    entry.role === "handoff" ? entry.sha256 === handoffPin :
    entry.role === "snapshot" ? entry.slot === 0 :
    entry.role === "followUp" ? Number.isInteger(entry.slot) && Number(entry.slot) >= 1 && Number(entry.slot) <= 8 :
    entry.role === "intent");
  if (!Array.isArray(matched) || !Array.isArray(missing) || !Array.isArray(unexpected)
      || !matched.every(m => valid(m) && Number.isInteger(m.position) && files[m.position - 1]?.sha256 === m.sha256)
      || !missing.every(valid) || !unexpected.every(p => p && Number.isInteger(p.position)
        && files[p.position - 1] && typeof p.reason === "string")) invalid();
  if (recordAction === "INCOMPLETE" && record.status === "NEEDS_REVIEW" && (missing.length || unexpected.length)) {
    return { matched, missing, unexpected };
  }
  if (recordAction !== "MATCHED" || missing.length || unexpected.length
      || recordSha256 !== recordPin || handoffSha256 !== handoffPin
      || new Set(matched.map(m => m.position)).size !== files.length) invalid();

  const file = files.find(f => f.sha256 === recordPin);
  const handoff = files.find(f => f.sha256 === handoffPin);
  if (!file || !handoff) invalid();
  const decode = (f: PinnedFile) => new TextDecoder("utf-8", { fatal: true }).decode(f.bytes);
  const note = parseConfigSaveHandoff(decode(handoff));
  const extras = matched.filter(m => m.role === "followUp");
  if (!note || extras.length < 1 || extras.length > 8 || extras.some((e, i) => e.slot !== i + 1)
      || !matched.some(m => m.role === "intent" && m.sha256 === note.intentSha256)
      || (note.snapshotSha256 && !matched.some(m => m.role === "snapshot" && m.sha256 === note.snapshotSha256))
      || !matchesFollowUps(record, note, extras.map(m => m.sha256))
      || canonicalJson(JSON.parse(decode(file))) !== canonicalJson(record)) invalid();
  return { matched, missing, unexpected, review: { kind: "series", record, file } };
}

export async function readExtension(reply: unknown, files: PinnedFile[], recordPin: string, handoffPin: string,
  appendPin: string): Promise<Receipt> {
  if (!reply || typeof reply !== "object" || !fingerprint.test(appendPin)) invalid();
  const data = reply as Record<string, unknown>;
  const receipt = readReceipt(data.previous, files, recordPin, handoffPin);
  const before = receipt.review?.record;
  const after = data.record;
  const handoff = files.find(f => f.sha256 === handoffPin);
  if (data.recordAction !== "EXTENDED" || !before || !handoff || before.rows.length > 8) invalid();
  const note = parseConfigSaveHandoff(new TextDecoder().decode(handoff.bytes));
  const pins = receipt.matched.filter(m => m.role === "followUp").map(m => m.sha256);
  if (!note || !matchesFollowUps(after, note, [...pins, appendPin])
      || after.rows.at(-1)?.snapshotSha256 !== appendPin
      || canonicalJson(after.rows.slice(0, -1)) !== canonicalJson(before.rows)
      || canonicalJson(after.issues.filter(i => i.slot < before.rows.length)) !== canonicalJson(before.issues)
      || after.status !== data.status || after.reason !== data.reason
      || after.reason !== (after.issues[0]?.reason ?? after.rows.at(-1)?.reason)) invalid();
  const bytes = new TextEncoder().encode(canonicalJson(after) + "\n").buffer;
  const sha256 = await evidenceSha256(bytes);
  if (sha256 !== data.recordSha256) invalid();
  return { ...receipt, extension: { kind: "series", record: after, file: { bytes, sha256 } } };
}
