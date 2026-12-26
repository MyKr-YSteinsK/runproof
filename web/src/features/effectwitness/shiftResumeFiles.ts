import { pinPattern, sha } from "./inquiryTicket";
import { maxBatch, maxFiles, readText } from "./shiftFiles";

export const maxSplitRecord = 512 * 1024;
export const splitRecordFormat = "runproof-shift-split-supplement/v1";

type Scope = { batch: string; register: string; request: string };
type Located = { file: File; copies: number };
export type SavedInputs = {
  record?: Located;
  supplement?: Located;
  supplementPin?: string;
  supplementTooLarge?: boolean;
  badRecord?: "format" | "scope";
  unreadable: number;
  other: number;
};

// These matches only choose input files. The verifier recomputes the earlier record.
export async function locateSavedInputs(files: File[], recordPin: string, scope: Scope, signal: AbortSignal): Promise<SavedInputs | undefined> {
  if (!pinPattern.test(recordPin) || files.length > maxFiles) return;
  const hashes = new Map<string, Located>();
  let recordRaw: string | undefined;
  let unreadable = 0;
  for (const file of files) {
    if (signal.aborted) return;
    try {
      const raw = await readText(file, maxSplitRecord);
      const pin = await sha(raw);
      const match = hashes.get(pin);
      if (match) match.copies++;
      else {
        hashes.set(pin, { file, copies: 1 });
        if (pin === recordPin) recordRaw = raw;
      }
    } catch {
      unreadable++;
    }
  }
  if (signal.aborted) return;
  const record = hashes.get(recordPin);
  const result: SavedInputs = { record, unreadable, other: files.length - unreadable - (record?.copies ?? 0) };
  if (recordRaw === undefined) return result;

  let saved: { format?: unknown; request_sha256?: unknown; batches?: unknown } | null;
  try {
    saved = JSON.parse(recordRaw);
  } catch {
    return { ...result, badRecord: "format" };
  }
  const groups = saved?.batches;
  if (saved?.format !== splitRecordFormat || !Array.isArray(groups) || groups.length !== 2
      || typeof groups[1]?.batch !== "string" || !pinPattern.test(groups[1].batch) || groups[1].batch === recordPin
      || typeof saved.request_sha256 !== "string" || !pinPattern.test(saved.request_sha256))
    return { ...result, badRecord: "format" };
  if (groups[0]?.batch !== scope.batch || groups[0]?.register !== scope.register
      || (pinPattern.test(scope.request) && saved.request_sha256 !== scope.request))
    return { ...result, badRecord: "scope" };

  const supplementPin = groups[1].batch;
  const match = hashes.get(supplementPin);
  const supplementTooLarge = !!match && match.file.size > maxBatch;
  const supplement = supplementTooLarge ? undefined : match;
  return { ...result, supplementPin, supplement, supplementTooLarge, other: result.other - (match?.copies ?? 0) };
}
