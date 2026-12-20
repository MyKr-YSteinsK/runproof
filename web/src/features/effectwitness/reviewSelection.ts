import { requestFileSide } from "./findOriginals";
import { reviewFilePins, matchesFollowUps } from "./ConfigFollowUps";
import type { PinnedFile, Receipt } from "./configReceipt";
import { parseConfigSaveHandoff } from "./configSaveHandoff";

type Entry = Receipt["missing"][number];
export type ReviewInput = PinnedFile & { name: string };
export type ReviewPins = { record: string; handoff: string };

function decode(file: PinnedFile) {
  return new TextDecoder("utf-8", { fatal: true }).decode(file.bytes);
}

function readJson(file: PinnedFile) {
  try { return JSON.parse(decode(file)); } catch { return null; }
}

const differenceSchema = "rpf-config-review-diff-v1";

// A schema tag can keep a report out of the originals. It cannot establish a match.
export function isDifferenceReport(file: PinnedFile) {
  return readJson(file)?.schema === differenceSchema;
}

function readHandoff(file: PinnedFile) {
  try { return parseConfigSaveHandoff(decode(file)); } catch { return null; }
}

function inspectFile(file: PinnedFile) {
  const data = readJson(file);
  const pins = reviewFilePins(data);
  const note = data ? null : readHandoff(file);
  const anchor: "record" | "handoff" | undefined = pins ? "record" : note ? "handoff" : undefined;
  return { data, pins, note, anchor, report: data?.schema === differenceSchema };
}

function indexEntries(record: ReturnType<typeof inspectFile>, handoff: ReturnType<typeof inspectFile>): Entry[] | null {
  const { note } = handoff;
  const { data, pins } = record;
  if (!note || !pins || !matchesFollowUps(data, note, pins)) return null;

  const entries: Entry[] = [{ role: "intent", sha256: note.intentSha256 }];
  if (note.snapshotSha256) entries.push({ role: "snapshot", slot: 0, sha256: note.snapshotSha256 });
  pins.forEach((sha256, i) => entries.push({ role: "followUp", slot: i + 1, sha256 }));
  return entries;
}

// Only the two independently supplied pins can unlock the list of expected files.
// Keep every referenced slot even when one file serves several positions.
export function reviewSelection(inputs: ReviewInput[], pins: ReviewPins) {
  const wanted: Entry[] = [{ role: "record", sha256: pins.record }, { role: "handoff", sha256: pins.handoff }];
  const formats = inputs.map(inspectFile);
  const record = formats[inputs.findIndex(f => f.sha256 === pins.record)];
  const handoff = formats[inputs.findIndex(f => f.sha256 === pins.handoff)];
  let state: "waiting" | "invalid" | "indexed" = "waiting";
  if (record && handoff) {
    const entries = indexEntries(record, handoff);
    state = entries ? "indexed" : "invalid";
    if (entries) wanted.push(...entries);
  }
  const copies = new Map<string, { first: number; count: number }>();
  const keep: number[] = [];
  const items = inputs.map((file, index) => {
    const { name, sha256 } = file;
    const entries = wanted.filter(entry => entry.sha256 === sha256);
    const seen = copies.get(sha256);
    const duplicate = seen?.first;
    const count = (seen?.count ?? 0) + 1;
    copies.set(sha256, { first: duplicate ?? index, count });
    // Match the verifier: one file can serve several slots, up to one copy per slot.
    const extra = state === "indexed" && count > entries.length;
    const collision = inputs.some(f => f.name === name && f.sha256 !== sha256);
    const { anchor, report } = formats[index];
    const wrongAnchor = entries.find(entry => (entry.role === "handoff" || entry.role === "record")
      && entry.role !== anchor)?.role;
    const requestSide = requestFileSide(file);
    if (state === "indexed" && entries.length && duplicate === undefined && !report && !requestSide) keep.push(index);
    return { sha256, entries, duplicate, extra, collision, report, requestSide, anchor, wrongAnchor };
  });
  // A mispinned anchor cannot drive a request, including when its counterpart is absent.
  if (items.some(item => item.wrongAnchor || ((item.report || item.requestSide) && item.entries.length))) {
    return { state: "invalid" as const, items, keep: [], missing: [], wanted: [] };
  }
  const missing = wanted.filter(entry => !copies.has(entry.sha256));
  return { state, items, keep, missing, wanted };
}

// The batch boundary is a position in the current selection. Never subtract two
// progress totals: adding the handoff can identify files that arrived earlier.
export function latestAddition(preview: ReturnType<typeof reviewSelection>, start: number) {
  if (preview.state === "invalid" || start <= 0 || start >= preview.items.length) return null;
  const added: { position: number; entries: Entry[] }[] = [];
  const duplicates: { position: number; first: number }[] = [];
  const reports: number[] = [];
  const lists: number[] = [];
  const other: number[] = [];
  for (let i = start; i < preview.items.length; i++) {
    const { report, requestSide, duplicate, entries } = preview.items[i];
    const position = i + 1;
    if (requestSide) lists.push(position);
    else if (report) reports.push(position);
    else if (duplicate !== undefined) duplicates.push({ position, first: duplicate + 1 });
    else if (entries.length) added.push({ position, entries });
    else other.push(position);
  }
  return { added, duplicates, reports, lists, other };
}
