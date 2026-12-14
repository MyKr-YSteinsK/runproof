import { canonicalJson } from "./canonicalJson";
import type { VersionComparison } from "./decisionVersions";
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
