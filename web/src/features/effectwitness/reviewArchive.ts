import type { PinnedFile } from "./configReceipt";
import { reviewSelection, type ReviewPins } from "./reviewSelection";

type Member = { path: string; bytes: ArrayBuffer };
export type ReviewArchive = { name: string; zip: Blob; count: number; pair: boolean };

// Only used with the small, fixed ASCII paths below. ZIP STORE preserves the
// exact bytes, with a fixed DOS date of 1980-01-01 and no source metadata.
function storedZip(members: Member[]) {
  const bodies: BlobPart[] = [];
  const directory: Uint8Array<ArrayBuffer>[] = [];
  let offset = 0;
  for (const { path, bytes } of members) {
    const name = new TextEncoder().encode(path);
    let crc = 0xffffffff;
    for (const byte of new Uint8Array(bytes)) {
      crc ^= byte;
      for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
    }
    const local = new Uint8Array(30 + name.length);
    const header = new DataView(local.buffer);
    header.setUint32(0, 0x04034b50, true);
    header.setUint16(4, 20, true);
    header.setUint16(12, 33, true);
    header.setUint32(14, ~crc, true);
    header.setUint32(18, bytes.byteLength, true);
    header.setUint32(22, bytes.byteLength, true);
    header.setUint16(26, name.length, true);
    local.set(name, 30);
    bodies.push(local, bytes);

    const entry = new Uint8Array(46 + name.length);
    const central = new DataView(entry.buffer);
    central.setUint32(0, 0x02014b50, true);
    central.setUint16(4, 20, true);
    entry.set(local.subarray(4, 30), 6);
    central.setUint32(42, offset, true);
    entry.set(name, 46);
    directory.push(entry);
    offset += local.length + bytes.byteLength;
  }
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, members.length, true);
  end.setUint16(10, members.length, true);
  end.setUint32(12, directory.reduce((sum, entry) => sum + entry.length, 0), true);
  end.setUint32(16, offset, true);
  return new Blob([...bodies, ...directory, end.buffer], { type: "application/zip" });
}

export function practiceArchive(intent: ArrayBuffer, snapshot: ArrayBuffer, handoff: PinnedFile) {
  const members = [{ path: "intent.json", bytes: intent }, { path: "snapshot.json", bytes: snapshot },
    { path: "handoff.txt", bytes: handoff.bytes }];
  return { zip: storedZip(members), name: "config-practice-" + handoff.sha256.slice(0, 16) + ".zip" };
}

// The verifier has already checked these buffers. Rebuild the inventory from
// its inputs, never the preview, file names or another read of the disk.
function originals(files: PinnedFile[], pins: ReviewPins, prefix = "") {
  const selection = reviewSelection(files.map(file => ({ ...file, name: file.sha256 })), pins);
  if (selection.state !== "indexed" || selection.missing.length || selection.items.some(item => item.extra)) {
    throw new Error("INCOMPLETE_ARCHIVE");
  }
  selection.items.forEach(({ duplicate }, index) => {
    if (duplicate === undefined) return;
    const first = new Uint8Array(files[duplicate].bytes);
    const copy = new Uint8Array(files[index].bytes);
    if (first.length !== copy.length || !copy.every((byte, i) => byte === first[i])) {
      throw new Error("INCOMPLETE_ARCHIVE");
    }
  });
  const seen = new Set<string>();
  const members: (Member & { sha256: string })[] = [];
  for (const { role, slot, sha256 } of selection.wanted) {
    if (seen.has(sha256)) continue;
    seen.add(sha256);
    const filename = role === "handoff" ? "handoff.txt"
      : role === "followUp" ? `follow-up-${slot}.json` : role + ".json";
    members.push({ sha256, path: prefix + filename, bytes: files.find(file => file.sha256 === sha256)!.bytes });
  }
  return members;
}

export function reviewArchive(files: PinnedFile[], pins: ReviewPins,
  update?: { record: PinnedFile; snapshot: PinnedFile }): ReviewArchive {
  if (update) {
    // Validate the old selection before a new slot can make an extra copy look valid.
    files = originals(files, pins).filter(file => file.sha256 !== pins.record);
    if (!files.some(file => file.sha256 === update.snapshot.sha256)) files.push(update.snapshot);
    files.push(update.record);
    pins = { ...pins, record: update.record.sha256 };
  }
  const members = originals(files, pins);
  return { name: "config-originals-" + pins.record.slice(0, 16) + ".zip",
    zip: storedZip(members), count: members.length, pair: false };
}

export function comparisonArchive(before: PinnedFile[], after: PinnedFile[], pins: ReviewPins,
  otherRecord: string, report: PinnedFile) {
  const a = originals(before, pins, "A/");
  const b = originals(after, { record: otherRecord, handoff: pins.handoff }, "B/");
  const members = [...a, ...b, { path: "difference.json", bytes: report.bytes }];
  const names = (files: typeof a) => new Map(files.map(file => [file.sha256, [file.path]]));
  return { name: "config-comparison-" + report.sha256.slice(0, 16) + ".zip",
    zip: storedZip(members), count: members.length, pair: true, names: { before: names(a), after: names(b) } };
}
