import { evidenceSha256 } from "./productLocalApi";
import { canonicalJson } from "./canonicalJson";
import { openSessionReview, simpleReviewName, type LocatedFile } from "./sessionReview";
import { openSessionScope } from "./sessionScope";

type Problem = {
  reason: "pins" | "count" | "path" | "name" | "size" | "read" | "duplicate" | "invalid" | "missing" | "extra" | "unknown";
  name?: string;
  role?: "before" | "review" | "scope" | "investigation" | "witness";
  hash?: string;
};

type Requested = { sha256: string; role: "investigation" | "witness"; version: "before" | "review" | "both" };
export type RequestFile = { bytes: ArrayBuffer; hash: string; pins: string; missing: Requested[] };

export function restoreCommand(request: RequestFile, zh: boolean) {
  const prompts = zh
    ? ["原收件目录", "下载的缺件单路径", "只含补发原件的目录", "新目录路径（例如 .local/restored）"]
    : ["Original folder", "Downloaded request file", "Reply folder", "New directory (e.g. .local/restored)"];
  const variables = ["$received", "$requestFile", "$reply", "$newFolder"];
  return [
    ...variables.map((v, i) => v + " = Read-Host '" + prompts[i] + "'"),
    "if (" + variables.map(v => "[string]::IsNullOrWhiteSpace(" + v + ")").join(" -or ") + ") { throw 'All paths required' }",
    "& $py -E -S -B -X utf8 -m integrations.openjiuwen.session_resend restore $received '" + request.pins
      + "' --request $requestFile '" + request.hash + "' --replies $reply --output $newFolder --summary "
      + (zh ? "zh-CN" : "en-US"),
  ].join("\n");
}

export async function indexSessionFiles(files: File[]) {
  const problems: Problem[] = [];
  const entries = new Map<string, LocatedFile>();
  // A supplement retains at most 32 distinct originals plus the three independently pinned files.
  if (!files.length || files.length > 35) {
    problems.push({ reason: "count" });
    return { problems, entries };
  }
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
  if (problems.length) return { problems, entries };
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

  return { problems, entries };
}

export async function receiveSessionFolder(files: File[], text: string) {
  const pins = /^before=([\da-f]{64})\s+review=([\da-f]{64})\s+scope=([\da-f]{64})$/.exec(text.trim().toLowerCase());
  if (!pins || new Set(pins.slice(1)).size !== 3) {
    return { ok: false as const, problems: [{ reason: "pins" } as Problem], request: undefined };
  }
  const [, previous, updated, scopePin] = pins;
  const { problems, entries } = await indexSessionFiles(files);
  const reject = (request?: RequestFile) => ({ ok: false as const, problems, request });
  if (problems.length) return reject();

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
  const oldProofs = new Set(before.value.rows.map(row => row.witness));
  const newProofs = new Set(after.value.rows.map(row => row.witness));
  if (sources.size > 32 || [...sources].some(hash => before.value.hashes.has(hash) && after.value.hashes.has(hash)
    && oldProofs.has(hash) !== newProofs.has(hash))) {
    problems.push({ reason: "invalid" });
    return reject();
  }
  const missing: Requested[] = [];
  const found = new Map<string, LocatedFile>();
  for (const hash of [...sources].sort()) {
    const file = entries.get(hash);
    const role = oldProofs.has(hash) || newProofs.has(hash) ? "witness" : "investigation";
    if (!file) {
      problems.push({ reason: "missing", role, hash });
      missing.push({ sha256: hash, role, version: !before.value.hashes.has(hash) ? "review"
        : after.value.hashes.has(hash) ? "both" : "before" });
    }
    else if (file.bytes.byteLength > 65536) problems.push({ reason: "size", name: file.name });
    else found.set(hash, file);
  }
  if (scope && missing.length && problems.every(p => p.reason === "missing" || p.reason === "extra")) {
    // Never export local names, unlisted hashes, or business fields from a rejected folder.
    const data = { schema: "runproof.session-resend/v1", before: previous, review: updated, scope: scopePin, missing };
    const bytes = new TextEncoder().encode(canonicalJson(data) + "\n").buffer;
    return reject({ bytes, hash: await evidenceSha256(bytes), missing,
      pins: "before=" + previous + " review=" + updated + " scope=" + scopePin });
  }
  if (!scope || problems.length) return reject();
  return { ok: true as const, before, after, scope, found };
}
