import { canonicalJson } from "./canonicalJson";
import { compareCurrent, type VersionComparison } from "./decisionVersions";
import { readPinnedJson, type Handout } from "./decisionFiles";
import type { PinnedFile } from "./DecisionInput";
import { readActionReplies } from "./peerAdvice";
import { evidenceSha256 } from "./productLocalApi";

// The private viewer orders rows by original turn. The portable verifier orders
// identifiers lexically. No turn, later receipt, or private index goes into the file.
export async function refundVersionFile({ results, rows, steps, differences }: VersionComparison) {
  const reference = Object.fromEntries(rows.map(row => [row.question.id, row.supported]));
  const pins = results.map(r => r.reply.pin);
  const report = {
    schema: "runproof-action-versions/v1", status: "ADVICE_VERSIONS_COMPARED",
    reference_sha256: await evidenceSha256(new TextEncoder().encode(canonicalJson(reference)).buffer),
    replies: results.map(({ role, reply, matched, differences }) =>
      ({ role, advice_sha256: reply.pin, matched, differences })),
    steps: steps.map(step => Object.fromEntries(Object.entries(step)
      .map(([key, value]) => [key, Array.isArray(value) ? [...value].sort() : value]))),
    identical_replies: pins.flatMap((pin, i) => pins.indexOf(pin) !== pins.lastIndexOf(pin) ? [i + 1] : []),
    differences, issuer: "NOT_ESTABLISHED", writes_authorized: false,
  };
  const file = new Blob([canonicalJson(report) + "\n"], { type: "application/json" });
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

export async function verifyRefundHistory(history: VersionComparison, { file, pin }: PinnedFile) {
  if (!file) throw new Error("VERSION_MISMATCH");
  const saved = await readPinnedJson(file, pin);
  const expected = await refundVersionFile(history);
  // Accept both command-line line endings and the exact compact browser record.
  // Comparing the text also rejects duplicate keys, even if the last value looks correct.
  if (saved.text.replace(/\r?\n$/, "") !== (await expected.file.text()).trimEnd()) throw new Error("VERSION_MISMATCH");
  return { history, pin: saved.pin };
}

export async function checkCurrentRefund(input: Handout, checked: Awaited<ReturnType<typeof verifyRefundHistory>>,
                                         file: PinnedFile) {
  const [reply] = await readActionReplies(input, [file]);
  return compareCurrent(input, checked.history, reply);
}
