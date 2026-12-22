import { isHash } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { indexSessionFiles, type RequestFile } from "./sessionFolderModel";

export type Contribution = { pin: string; originals: string[] };
export const maxBatches = 32;

function manifestPin(request: string, originals: string[]) {
  const text = canonicalJson({ schema: "runproof.session-contribution/v1", request_sha256: request, originals });
  return evidenceSha256(new TextEncoder().encode(text + "\n").buffer);
}

export async function previewContribution(files: File[], expected: string, request: RequestFile) {
  const pin = expected.trim().toLowerCase();
  if (!isHash(pin)) return { error: "pin" } as const;
  const { entries, problems } = await indexSessionFiles(files);
  if (problems.length) return { error: "files" } as const;
  if (!entries.delete(pin)) return { error: "pin" } as const;
  const originals = [...entries.keys()].sort();
  const wanted = new Set(request.missing.map(item => item.sha256));
  if (!originals.length || originals.some(hash => !wanted.has(hash) || entries.get(hash)!.bytes.byteLength > 65536)) {
    return { error: "unexpected" } as const;
  }
  // Only match the batch manifest and bytes here. Verification of the artifacts runs offline.
  if (await manifestPin(request.hash, originals) !== pin) {
    return { error: "mismatch" } as const;
  }
  return { batch: { pin, originals } };
}

export function batchProgress(request: RequestFile, batches: Contribution[]) {
  const seen = new Set<string>();
  const rows = batches.map(({ pin, originals }) => {
    const added = originals.filter(hash => !seen.has(hash));
    const duplicates = originals.filter(hash => seen.has(hash));
    added.forEach(hash => seen.add(hash));
    return { pin, added, duplicates };
  });
  return { rows, count: seen.size, remaining: request.missing.filter(item => !seen.has(item.sha256)) };
}

export type Previous = { pin: string; batches: Contribution[] };

export async function openProgress(file: Blob, expected: string, request: RequestFile): Promise<Previous> {
  const pin = expected.trim().toLowerCase();
  if (!isHash(pin) || !file.size || file.size > 128 * 1024) throw new Error("INVALID_PROGRESS");
  const bytes = await file.arrayBuffer();
  if (bytes.byteLength !== file.size || await evidenceSha256(bytes) !== pin) throw new Error("PROGRESS_PIN");
  const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  const raw = JSON.parse(text);
  if (!Array.isArray(raw?.batches) || raw.batches.length > maxBatches) throw new Error("INVALID_PROGRESS");
  const wanted = new Set(request.missing.map(item => item.sha256));
  const batches: Contribution[] = [];
  for (const row of raw.batches) {
    if (!Array.isArray(row?.added) || !Array.isArray(row.duplicates)) throw new Error("INVALID_ROW");
    const originals: string[] = [...row.added, ...row.duplicates].sort();
    if (!originals.length || new Set(originals).size !== originals.length || originals.some(h => !wanted.has(h))) {
      throw new Error("INVALID_ORIGINALS");
    }
    batches.push({ originals, pin: await manifestPin(request.hash, originals) });
  }
  // Derive all display fields. Exact encoding also rejects duplicate keys and extra fields.
  const { rows, remaining, count } = batchProgress(request, batches);
  const rebuilt = { schema: "runproof.session-collection/v1", request_sha256: request.hash,
    status: remaining.length ? "COLLECTING" : "READY_TO_REBUILD", requested: wanted.size, received: count,
    batches: rows.map(({ pin, added, duplicates }) => ({ batch_sha256: pin, added, duplicates })), remaining };
  if (canonicalJson(rebuilt) + "\n" !== text) throw new Error("PROGRESS_MISMATCH");
  return { pin, batches };
}

export function compareProgress(request: RequestFile, before: Contribution[], current: Contribution[]) {
  const old = new Set(before.flatMap(row => row.originals)), now = new Set(current.flatMap(row => row.originals));
  const priorPins = new Set(before.map(row => row.pin)), pins = new Set(current.map(row => row.pin));
  return {
    absent: request.missing.filter(item => old.has(item.sha256) && !now.has(item.sha256)),
    missing: request.missing.filter(item => !old.has(item.sha256) && !now.has(item.sha256)),
    added: request.missing.filter(item => !old.has(item.sha256) && now.has(item.sha256)),
    retained: request.missing.filter(item => old.has(item.sha256) && now.has(item.sha256)),
    absentBatches: [...priorPins].filter(pin => !pins.has(pin)).sort(),
    newBatches: [...pins].filter(pin => !priorPins.has(pin)).sort(),
  };
}

export function batchCommand(request: RequestFile, batches: Contribution[], zh: boolean, restore: boolean,
  previous?: string, save = false) {
  if ((!batches.length && !previous) || batches.length > maxBatches || !isHash(request.hash)
    || (previous !== undefined && !isHash(previous)) || (restore && (previous !== undefined || save))
    || !/^before=[a-f0-9]{64} review=[a-f0-9]{64} scope=[a-f0-9]{64}$/.test(request.pins)
    || batches.some(batch => !isHash(batch.pin)) || (restore && batchProgress(request, batches).remaining.length)) return;
  const prompts = [zh ? "原收件目录" : "Original folder", zh ? "缺件单路径" : "Request file",
    ...batches.map(({ pin }, i) => (zh ? "批次目录 " : "Batch folder ") + (i + 1) + " (" + pin.slice(0, 12) + ")")];
  const variables = ["$received", "$requestFile", ...batches.map((_, i) => "$batch" + (i + 1))];
  if (previous) {
    variables.push("$previousFile");
    prompts.push(zh ? "上次进度记录路径" : "Previous receipt file");
  }
  if (save) {
    variables.push("$currentFile");
    prompts.push(zh ? "新进度记录路径（例如 .local/shift.json）" : "New receipt (e.g. .local/shift.json)");
  }
  if (restore) {
    variables.push("$newFolder");
    prompts.push(zh ? "新目录路径（例如 .local/restored）" : "New directory (e.g. .local/restored)");
  }
  return [
    ...variables.flatMap((v, i) => [v + " = Read-Host '" + prompts[i] + "'",
      "if ([string]::IsNullOrWhiteSpace(" + v + ")) { throw 'Path required' }"]),
    "& $py -E -S -B -X utf8 -m integrations.openjiuwen.session_batches " + (restore ? "restore" : "progress")
      + " $received '" + request.pins + "' --request $requestFile '" + request.hash + "' "
      + batches.map(({ pin }, i) => "--batch $batch" + (i + 1) + " '" + pin + "'").join(" ")
      + (previous ? " --previous $previousFile '" + previous + "'" : "")
      + (save ? " --output $currentFile" : "")
      + (restore ? " --output $newFolder" : "") + " --summary " + (zh ? "zh-CN" : "en-US"),
  ].join("\n");
}
