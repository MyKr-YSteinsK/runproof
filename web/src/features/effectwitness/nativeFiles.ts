import { sha256Hex } from "../../app/browserChecks";
import { maxChangeBytes } from "./changeReviewApi";

export type System = "config" | "acgn";
export type Role = "intent" | "readback" | "supplement" | "trace" | "report";
export type Original = { name: string; bytes: number; sha256: string; raw: string; example: boolean };
type Reading = { loading: true };
type Slot = Original | Reading | { issue: string };
export type Slots = Partial<Record<Role, Slot>>;
export const roles: Role[] = ["intent", "readback", "supplement", "trace", "report"];
const size = 32768;
const encoder = new TextEncoder();

export function download(name: string, raw: string) {
  const link = document.createElement("a");
  link.download = name;
  link.href = URL.createObjectURL(new Blob([raw], { type: "application/json" }));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function requireValid(ok: unknown, error = "INVALID"): asserts ok {
  if (!ok) throw Error(error);
}

export async function original(file: File, example = false): Promise<Original> {
  requireValid(file.size > 0 && file.size <= size, "FILE_SIZE");
  const bytes = await file.arrayBuffer();
  requireValid(file.size === bytes.byteLength, "FILE_SIZE");
  let raw: string;
  try { raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes); }
  catch { throw Error("UTF8"); }
  requireValid(!raw.startsWith("\uFEFF"), "UTF8");
  return { name: file.name, bytes: file.size, sha256: await sha256Hex(bytes), raw, example };
}

// Each slot owns a distinct token. Replacing or clearing it wins over a slower earlier read.
export async function selectFile(role: Role, file: File, update: (change: (previous: Slots) => Slots) => void) {
  const token: Reading = { loading: true };
  update(previous => ({ ...previous, [role]: token }));
  let value: Slot;
  try { value = await original(file); }
  catch (e) {
    value = { issue: e instanceof Error && ["FILE_SIZE", "UTF8"].includes(e.message) ? e.message : "READ" };
  }
  update(previous => previous[role] === token ? { ...previous, [role]: value } : previous);
}

export function selected(slot: Slot | undefined) {
  return slot && "raw" in slot ? slot : undefined;
}

export function ready(system: System, slots: Slots) {
  if (!slots.intent || roles.some(key => slots[key] && !selected(slots[key]))) return false;
  if (system === "acgn") return !!slots.readback && !slots.supplement && !slots.trace;
  return !slots.supplement || !!slots.readback;
}

export function reviewRequest(system: System, slots: Slots) {
  requireValid(ready(system, slots));
  // Re-encoding or parsing files would lose duplicate keys, line endings or other original bytes.
  const files = Object.fromEntries(roles.filter(k => slots[k]).map(k => [k, selected(slots[k])!.raw]));
  const body = JSON.stringify({ native: system, files });
  requireValid(encoder.encode(body).length <= maxChangeBytes, "SIZE");
  return body;
}

export async function sampleFiles(system: System, text: string) {
  const packet = JSON.parse(text);
  async function part(role: Role) {
    requireValid(typeof packet?.[role] === "string");
    return original(new File([packet[role]], system + "-" + role + ".json"), true);
  }
  const [intent, readback, supplement] = await Promise.all([
    part("intent"), part("readback"), system === "config" ? part("supplement") : undefined,
  ]);
  return { slots: { intent, readback }, supplement };
}

export type Review = {
  decision: "confirmed" | "rolled_back" | "matches" | "hold"; reason: string;
  proposal: "confirmed" | "rolled_back" | "hold" | null;
  actions: string[]; checks: { name: string; ok: boolean | null }[];
  versions: { desired: string; current: string | null; history: string | null; receipt: string | null } | null;
  current: "same" | "different" | "unknown"; attributed: boolean;
};

function checkReview(system: System, item: Review) {
  requireValid(item && typeof item.reason === "string" && Array.isArray(item.checks) &&
    item.checks.every(check => typeof check?.name === "string" && [null, true, false].includes(check.ok)) &&
    Array.isArray(item.actions) && item.actions.every(s => typeof s === "string") &&
    ["same", "different", "unknown"].includes(item.current) && item.attributed === (item.decision === "confirmed"));
  if (system === "acgn") {
    requireValid(["hold", "matches"].includes(item.decision) && item.proposal === null &&
      item.versions === null && !item.actions.length && item.current === (item.decision === "matches" ? "same" : "unknown"));
  } else {
    const decimal = (value: unknown) => typeof value === "string" && /^[0-9]+$/.test(value);
    const v = item.versions;
    requireValid(["confirmed", "rolled_back", "hold"].includes(item.decision) &&
      item.proposal !== null && ["confirmed", "rolled_back", "hold"].includes(item.proposal) &&
      v && decimal(v.desired) && [v.current, v.history, v.receipt].every(n => n === null || decimal(n)));
  }
}

export async function validateReview(system: System, slots: Slots, raw: string) {
  const packet = JSON.parse(raw);
  requireValid(ready(system, slots) && packet?.schema === "runproof.native-review.v1" &&
    packet.native === system && packet.issuer_verified === false && packet.writes_authorized === false &&
    Array.isArray(packet.reviews) && packet.reviews.length === (slots.supplement ? 2 : 1));
  const expected = roles.filter(k => k !== "report" && slots[k]);
  requireValid(packet.files && Object.keys(packet.files).length === expected.length);
  for (const key of expected) {
    const input = selected(slots[key])!;
    requireValid(packet.files[key]?.sha256 === input.sha256 && packet.files[key]?.bytes === input.bytes);
  }
  const previous = selected(slots.report);
  requireValid(!previous || previous.raw === raw, "REPORT_MISMATCH");
  const reviews: Review[] = packet.reviews;
  reviews.forEach(review => checkReview(system, review));
  requireValid(reviews.length === 1 || reviews[0].reason === "ORIGINAL_RECEIPT_MISSING");
  const bytes = encoder.encode(raw);
  requireValid(bytes.length <= size);
  const engine: unknown = packet.agent_engine;
  requireValid(slots.trace ? engine === "openjiuwen/rules" || engine === "rules" : engine === undefined);
  return { raw, reviews, sha256: await sha256Hex(bytes), reopened: !!previous, engine };
}
