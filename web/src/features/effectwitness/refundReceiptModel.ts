import { isHash, record } from "./batchReportModel";
import { readPinnedJson } from "./decisionFiles";
import type { PinnedFile } from "./DecisionInput";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";
import { refundFollowup } from "./refundFollowupModel";
import { checkRefundAdvice, type RefundInput } from "./refundInboxModel";

// Until the whole list has been rebuilt, only use its pinned header to locate files.
export async function openReceipt(input: RefundInput, source: PinnedFile) {
  if (!input.index || !source.file) throw new Error("RECEIPT_BATCH");
  const { data, pin } = await readPinnedJson(source.file, source.pin);
  if (!record(data)) throw new Error("RECEIPT_FORMAT");
  const versions = data.schema === "runproof-refund-retry-versions/v1";
  const pins = data.reply_sha256;
  if ((!versions && data.schema !== "runproof-refund-followup/v1") || !Array.isArray(pins)
      || pins.length < (versions ? 2 : 1) || pins.length > 3 || !pins.every(isHash)) throw new Error("RECEIPT_FORMAT");
  if (data.index_sha256 !== input.pin || data.manifest_sha256 !== input.index.manifest_sha256
      || data.questions_sha256 !== input.index.questions_sha256 || data.run_id !== input.index.run_id) {
    throw new Error("RECEIPT_BATCH");
  }
  return { versions, pins, pin };
}

export type Receipt = Awaited<ReturnType<typeof openReceipt>>;

export async function receiveReplies(input: RefundInput, receipt: Receipt, files: readonly File[]) {
  if (files.length > 3) throw new Error("ADVICE_COUNT");
  const byDigest = new Map<string, File>();
  const unexpected: number[] = [];
  const left = [...receipt.pins];
  for (const [i, file] of files.entries()) {
    if (!file.size || file.size > maxEvidenceBytes) throw new Error("FILE_SIZE");
    const raw = await file.arrayBuffer();
    if (raw.byteLength !== file.size) throw new Error("FILE_SIZE");
    const pin = await evidenceSha256(raw);
    const slot = left.indexOf(pin);
    if (slot === -1) {
      unexpected.push(i + 1);
      continue;
    }
    left.splice(slot, 1);
    byDigest.set(pin, new File([raw], "reply.json"));
  }
  const matched = receipt.pins.map(pin => byDigest.has(pin));
  if (unexpected.length || matched.includes(false)) return { unexpected, matched, result: null };
  const ordered = receipt.pins.map(pin => ({ pin, file: byDigest.get(pin) }));
  const review = await checkRefundAdvice(input, ordered);
  const followup = await refundFollowup(input, review, receipt.versions);
  if (!followup || followup.record.pin !== receipt.pin) throw new Error("RECEIPT_MISMATCH");
  return { unexpected, matched, result: { ...review, followup } };
}
