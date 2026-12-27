import { pinPattern, verifiedResult, type Entry, type Verified } from "./inquiryTicket";

export type Capture = {
  revision: number;
  reason: string;
  status: "CONFIRMED_COMMITTED" | "CONFIRMED_ROLLED_BACK" | "NEEDS_REVIEW";
  settings: "TARGET" | "BEFORE" | "BOTH" | "NEITHER" | null;
  current_version: string | null;
};

export function registered(entries: Entry[]) {
  return entries.flatMap(({ origin }, index) => origin?.kind === "config" && origin.snapshot_sha256
    ? [{ revision: index + 1, pin: origin.snapshot_sha256 }] : []);
}

export function pending(data: Verified) {
  return registered(data.entries).length > 1 && !data.observations;
}

export function comparison(data: Verified, filename: string) {
  const latest = data.entries.at(-1)?.origin;
  if (latest?.kind !== "config" || !pinPattern.test(latest.intent_sha256)) return "";
  const sources = registered(data.entries);
  if (sources.some(row => !pinPattern.test(row.pin))) return "";
  const cmd = ["python -E -S -B -X utf8 -m demo.investigate config --intent intent.json", latest.intent_sha256];
  for (const row of sources) {
    const file = "snapshot-" + row.revision + ".json";
    if (row.revision === data.entries.length) cmd.push("--snapshot", file, row.pin);
    else cmd.push("--prior-snapshot", file);
  }
  return [...cmd, "--compare", '"' + filename + '"', data.pin].join(" ");
}

async function original(file: File) {
  if (file.size < 1 || file.size > 32768) throw Error("FILE_SIZE");
  const raw = new Uint8Array(await file.arrayBuffer());
  if (raw.byteLength !== file.size) throw Error("FILE_SIZE");
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", raw));
  const pin = Array.from(digest, b => b.toString(16).padStart(2, "0")).join("");
  return { pin, content: btoa(String.fromCharCode(...raw)) };
}

export async function configInput(data: Verified, files: File[], extra?: { file: File; pin: string }) {
  const latest = data.entries.at(-1)?.origin;
  if (latest?.kind !== "config") throw Error("CONFIG_TICKET_REQUIRED");
  const pins = new Set([latest.intent_sha256, ...registered(data.entries).map(row => row.pin)]);
  if (files.length !== pins.size || files.length > 7) throw Error("PRIOR_SNAPSHOT_REQUIRED");
  const originals = [];
  for (const file of files) {
    const item = await original(file);
    if (!pins.delete(item.pin)) throw Error("PRIOR_SNAPSHOT_MISMATCH");
    originals.push(item.content);
  }
  const reply = extra ? await original(extra.file) : null;
  if (reply && reply.pin !== extra?.pin) throw Error("WRONG_FILE");
  const request = { op: reply ? "config_append" : "config_recheck", ticket: data.ticket, ticket_pin: data.pin,
    originals, reply: reply?.content ?? null, reply_pin: reply?.pin ?? null };
  if (new TextEncoder().encode(JSON.stringify(request)).length > 540000) throw Error("FILE_SIZE");
  return request;
}

export class ConfigConflict extends Error {
  constructor(reason: string, readonly slot: number, readonly against?: number, readonly version?: string) { super(reason); }
}

export async function configResult(payload: unknown, request: Record<string, unknown>, prior: Verified) {
  const value = payload as { status?: string; reason?: string; writes_authorized?: boolean; slot?: number; against?: number;
    ticket_pin?: string; reply_pin?: string | null; observations?: Capture[]; version?: string } | undefined;
  const append = request.op === "config_append";
  const count = prior.entries.length + Number(append);
  if (request.ticket_pin !== prior.pin || request.ticket !== prior.ticket
      || (!append && request.op !== "config_recheck")) throw Error("UNRELATED_RESPONSE");
  if (value?.status === "NEEDS_REVIEW") {
    if (value.writes_authorized !== false || value.ticket_pin !== prior.pin || value.reply_pin !== request.reply_pin
        || !Number.isInteger(value.slot) || value.slot! < 1 || value.slot! > count
        || (value.against !== undefined && (!Number.isInteger(value.against) || value.against < 1 || value.against >= value.slot!)))
      throw Error("UNRELATED_RESPONSE");
    if (value.version !== undefined && (typeof value.version !== "string" || !/^[1-9][0-9]{0,18}$/.test(value.version)))
      throw Error("INVALID_RESPONSE");
    throw new ConfigConflict(value.reason ?? "", value.slot!, value.against, value.version);
  }
  const data = await verifiedResult(payload, append ? undefined : prior.pin);
  const origin = data.entries.at(-1)?.origin;
  const previous = prior.entries.at(-1)?.origin;
  if (data.study || data.entries.length !== count || previous?.kind !== "config" || origin?.kind !== "config"
      || origin.intent_sha256 !== previous.intent_sha256 || (append && origin.snapshot_sha256 !== request.reply_pin)
      || JSON.stringify(data.entries.at(-1)?.source.request) !== JSON.stringify(prior.entries.at(-1)?.source.request)
      || JSON.stringify(data.entries.slice(0, prior.entries.length)) !== JSON.stringify(prior.entries))
    throw Error("UNRELATED_RESPONSE");
  const observations = value?.observations;
  if (!Array.isArray(observations) || observations.length !== count) throw Error("INVALID_RESPONSE");
  for (const [index, row] of observations.entries()) {
    const item = data.entries[index];
    const version = item.source.state?.current;
    const ref = item.origin;
    if (ref?.kind !== "config" || row?.revision !== index + 1 || row.reason !== ref.reason
        || row.status !== (ref.reason === "ORIGINAL_RECEIPT_AND_HISTORY_MATCH" ? "CONFIRMED_COMMITTED"
          : ref.reason === "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE" ? "CONFIRMED_ROLLED_BACK" : "NEEDS_REVIEW")
        || ![null, "BOTH", "BEFORE", "TARGET", "NEITHER"].includes(row.settings)
        || (row.current_version !== null && (typeof row.current_version !== "string"
            || !/^[1-9][0-9]{0,18}$/.test(row.current_version)))
        || (version !== undefined && String(version) !== row.current_version)
        || (!ref.snapshot_sha256 && (row.settings !== null || row.current_version !== null))) throw Error("INVALID_RESPONSE");
  }
  return { ...data, observations };
}
