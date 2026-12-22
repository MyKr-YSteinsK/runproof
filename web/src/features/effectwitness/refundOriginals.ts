import { isHash } from "./batchReportModel";
import { evidenceSha256 } from "./productLocalApi";
import type { Position } from "./refundAuditModel";

export type Originals = {
  files: Map<string, { bytes: ArrayBuffer; name: string }>;
  copies: number;
  ignored: number;
  missing: number;
};

export function witnessPins(row: Position): string[] {
  return [...new Set(Object.values(row.witnesses ?? {}).filter((v): v is string => typeof v === "string"))];
}

// A selection may span the 16 registered case folders, including their manifests.
// Keep one byte snapshot per requested digest. Names and paths never decide membership.
export async function matchOriginals(files: File[], rows: Position[], active: () => boolean): Promise<Originals> {
  if (!files.length || files.length > 16 * 35) throw Error("SELECTION");
  const expected = new Set(rows.flatMap(r => [...r.observations.map(o => o.sha256), ...witnessPins(r)]));
  const result: Originals = { files: new Map(), copies: 0, ignored: 0, missing: 0 };
  for (const file of files) {
    if (!active()) throw Error("STALE");
    if (!file.size || file.size > 65536) {
      result.ignored++;
      continue;
    }
    const bytes = await file.arrayBuffer();
    if (bytes.byteLength !== file.size || !active()) throw Error("READ");
    const pin = await evidenceSha256(bytes);
    if (!expected.has(pin)) result.ignored++;
    else if (result.files.has(pin)) result.copies++;
    else result.files.set(pin, { bytes, name: file.name });
  }
  if (!active()) throw Error("STALE");
  result.missing = expected.size - result.files.size;
  return result;
}

export function originalName(pin: string, witness: boolean) {
  return pin + (witness ? "-witness.json" : "-investigation.json");
}

export function pairCommand(row: Position, investigation: string, witness: string, files: Originals, zh: boolean) {
  if (!isHash(investigation) || !isHash(witness) || !/^[0-9a-f]{32}-(order|ops)$/.test(row.operation)
    || !witnessPins(row).includes(witness) || !row.observations.some(o => o.sha256 === investigation)
    || !files.files.has(investigation) || !files.files.has(witness)) return;
  return [
    "$pairFolder = Read-Host '" + (zh ? "两份下载原件所在目录" : "Folder with both downloaded originals") + "'",
    "if ([string]::IsNullOrWhiteSpace($pairFolder)) { throw 'Folder required' }",
    "& $py -E -S -B -X utf8 -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file"
      + " (Join-Path $pairFolder '" + originalName(investigation, false) + "') --expected-sha256 '" + investigation + "'"
      + " --witness (Join-Path $pairFolder '" + originalName(witness, true) + "') --witness-sha256 '" + witness + "'"
      + " --operation '" + row.operation + "' --summary " + (zh ? "zh-CN" : "en-US"),
  ].join("\n");
}
