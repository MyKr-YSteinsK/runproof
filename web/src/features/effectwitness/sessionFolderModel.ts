import { evidenceSha256 } from "./productLocalApi";
import { openSessionReview, simpleReviewName, type LocatedFile } from "./sessionReview";
import { openSessionScope } from "./sessionScope";

type Problem = {
  reason: "pins" | "count" | "path" | "name" | "size" | "read" | "duplicate" | "invalid" | "missing" | "extra" | "unknown";
  name?: string;
  role?: "before" | "review" | "scope" | "investigation" | "witness";
  hash?: string;
};

export async function receiveSessionFolder(files: File[], text: string) {
  const problems: Problem[] = [];
  const reject = () => ({ ok: false as const, problems });
  const pins = /^before=([\da-f]{64})\s+review=([\da-f]{64})\s+scope=([\da-f]{64})$/.exec(text.trim().toLowerCase());
  if (!pins || new Set(pins.slice(1)).size !== 3) {
    problems.push({ reason: "pins" });
    return reject();
  }
  // A supplement retains at most 32 distinct originals plus the three independently pinned files.
  if (!files.length || files.length > 35) {
    problems.push({ reason: "count" });
    return reject();
  }
  const [, previous, updated, scopePin] = pins;
  const names = new Set<string>();
  const root = files[0].webkitRelativePath?.split("/")[0];
  for (const { name, size, webkitRelativePath: path } of files) {
    if ((path || "") !== (root ? root + "/" + name : "") || root === "." || root === "..") {
      problems.push({ reason: "path", name: path || name });
    } else if (!simpleReviewName(name) || names.has(name.toLowerCase())) {
      problems.push({ reason: "name", name });
    } else if (size < 1 || size > 128 * 1024) problems.push({ reason: "size", name });
    names.add(name.toLowerCase());
  }
  if (problems.length) return reject();

  const entries = new Map<string, LocatedFile>();
  for (const file of files) {
    const name = file.name;
    try {
      const bytes = await file.arrayBuffer();
      if (bytes.byteLength !== file.size) throw new Error("FILE_CHANGED");
      const hash = await evidenceSha256(bytes);
      const existing = entries.get(hash);
      if (existing) problems.push({ reason: "duplicate", name: existing.name + " / " + name, hash });
      else entries.set(hash, { bytes, name });
    } catch {
      problems.push({ reason: "read", name });
    }
  }

  async function open<T>(hash: string, role: "before" | "review" | "scope",
    parse: (file: Blob, expected: string) => Promise<T>) {
    const match = entries.get(hash);
    if (!match) {
      problems.push({ reason: "missing", role, hash });
      return;
    }
    try {
      // Parse the same bytes we indexed, never a second read of a changing file.
      return { name: match.name, value: await parse(new Blob([match.bytes]), hash) };
    } catch {
      problems.push({ reason: "invalid", role, name: match.name, hash });
    }
  }
  const before = await open(previous, "before", openSessionReview);
  const after = await open(updated, "review", openSessionReview);
  const scope = await open(scopePin, "scope", openSessionScope);
  const sources = new Set([...(before?.value.hashes ?? []), ...(after?.value.hashes ?? [])]);
  for (const [hash, { name }] of entries) {
    if ([previous, updated, scopePin].includes(hash)) {
      if (sources.has(hash)) problems.push({ reason: "invalid", name, hash });
    } else if (!sources.has(hash)) {
      problems.push({ reason: before && after ? "extra" : "unknown", name, hash });
    }
  }
  if (!before || !after) return reject();
  const witnesses = new Set([...before.value.rows, ...after.value.rows].map(row => row.witness));
  const found = new Map<string, LocatedFile>();
  for (const hash of sources) {
    const file = entries.get(hash);
    const role = witnesses.has(hash) ? "witness" : "investigation";
    if (!file) problems.push({ reason: "missing", role, hash });
    else if (file.bytes.byteLength > 65536) problems.push({ reason: "size", name: file.name });
    else found.set(hash, file);
  }
  if (!scope || problems.length) return reject();
  return { ok: true as const, before, after, scope, found };
}
