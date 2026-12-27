import { evidenceSha256, requestLocalProduct } from "./productLocalApi";

export const configVerifierOrigin = "http://127.0.0.1:4187";

export function comparisonBody(handoff: string, a: string, b: string,
  before: { encoded: string }[], after: { encoded: string }[]) {
  return JSON.stringify({ compare: {
    handoffSha256: handoff,
    before: { recordSha256: a, files: before.map(file => file.encoded) },
    after: { recordSha256: b, files: after.map(file => file.encoded) },
  } });
}

export async function verifyConfigBody(body: string, signal: AbortSignal, explain = false) {
  if (window.location.origin !== configVerifierOrigin) throw new Error("VERIFIER_UNAVAILABLE");
  signal.throwIfAborted();
  const response = await requestLocalProduct("/config-save/verify", {
    method: "POST", headers: { "Content-Type": "application/json", ...(explain && { "X-RunProof-Settings": "v1" }) },
    body, signal, redirect: "error", credentials: "omit",
  });
  const reply = await response.json();
  signal.throwIfAborted();
  return reply;
}

const matches = ["TARGET", "BEFORE", "BOTH", "NEITHER"] as const;
export type SettingsMatch = typeof matches[number] | null;

function version(value: unknown): bigint | null {
  if (typeof value !== "string" || !/^[1-9][0-9]{0,18}$/.test(value)) return null;
  const number = BigInt(value);
  return number <= 9223372036854775807n ? number : null;
}

function fitsRow(row: Record<string, unknown>, item: unknown, before: bigint | null) {
  if (!row || !before) return false;
  const current = version(row.currentVersion);
  const original = version(row.originalVersion);
  const known = matches.some(match => item === match);
  if (row.status === "CONFIRMED_COMMITTED") {
    if (row.reason !== "ORIGINAL_RECEIPT_AND_HISTORY_MATCH" || original !== before + 1n
        || !current || current < original) return false;
    return current === original ? item === "TARGET" || item === "BOTH" : known;
  }
  if (row.status === "CONFIRMED_ROLLED_BACK") {
    return row.reason === "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE" && row.originalVersion === null
      && current === before && (item === "BEFORE" || item === "BOTH");
  }
  if (row.status !== "NEEDS_REVIEW" || row.originalVersion !== null) return false;
  if (item === null) return true;
  if (row.reason !== "ORIGINAL_RECEIPT_MISSING" || !current || current < before) return false;
  return current === before ? item === "BEFORE" || item === "BOTH" : known;
}

// Only render observations provided alongside a checked reply. Neither the header
// nor the observations change the posted evidence or the v1 record saved to disk.
export async function verifyConfigSettings(body: string, signal: AbortSignal) {
  const response = await verifyConfigBody(body, signal, true);
  const digest = await evidenceSha256(new TextEncoder().encode(body).buffer);
  signal.throwIfAborted();
  const { requestSha256, reply, settings } = response ?? {};
  const record = reply?.recordAction === "EXTENDED" ? reply.record : reply;
  const hidden = !record || record.status === "REJECTED" || record.recordAction === "INCOMPLETE" || record.issues?.length;
  const rows = hidden ? [] : record.rows ?? [record];
  if (!reply || !record || requestSha256 !== digest || !Array.isArray(rows) || !Array.isArray(settings)
      || rows.length !== settings.length || settings.length > 9
      || !settings.every((item, index) => {
        const row = rows[index];
        return fitsRow(row, item, version(record.beforeVersion))
          && (row.duplicateOf === undefined || settings[row.duplicateOf] === item);
      })) throw new Error("INVALID_VERIFICATION_REPLY");
  return { reply, settings: settings as SettingsMatch[] };
}
