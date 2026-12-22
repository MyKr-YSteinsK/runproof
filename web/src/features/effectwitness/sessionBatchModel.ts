import { isHash } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { indexSessionFiles, type RequestFile } from "./sessionFolderModel";

export type Contribution = { pin: string; originals: string[] };
export const maxBatches = 32;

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
  const text = canonicalJson({ schema: "runproof.session-contribution/v1", request_sha256: request.hash, originals });
  if (await evidenceSha256(new TextEncoder().encode(text + "\n").buffer) !== pin) {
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

export function batchCommand(request: RequestFile, batches: Contribution[], zh: boolean, restore: boolean) {
  if (!batches.length || batches.length > maxBatches || !isHash(request.hash)
    || !/^before=[a-f0-9]{64} review=[a-f0-9]{64} scope=[a-f0-9]{64}$/.test(request.pins)
    || batches.some(batch => !isHash(batch.pin)) || (restore && batchProgress(request, batches).remaining.length)) return;
  const prompts = [zh ? "原收件目录" : "Original folder", zh ? "缺件单路径" : "Request file",
    ...batches.map(({ pin }, i) => (zh ? "批次目录 " : "Batch folder ") + (i + 1) + " (" + pin.slice(0, 12) + ")")];
  const variables = ["$received", "$requestFile", ...batches.map((_, i) => "$batch" + (i + 1))];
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
      + (restore ? " --output $newFolder" : "") + " --summary " + (zh ? "zh-CN" : "en-US"),
  ].join("\n");
}
