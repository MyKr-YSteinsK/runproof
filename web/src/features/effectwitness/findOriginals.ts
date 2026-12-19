import { readPinnedFile, type PinnedFile, type Receipt } from "./configReceipt";
import { configSaveFingerprint as fingerprint } from "./configSaveHandoff";
import { evidenceSha256 } from "./productLocalApi";
import { requestLimit, requestText, roleName, type Preview } from "./supplementRequest";

type Entry = Receipt["missing"][number];
type Request = { side: "A" | "B"; scope: string; waiting: boolean; missing: Entry[] };
type Role = Omit<Entry, "sha256">;
const anchors: Role[] = [{ role: "record" }, { role: "handoff" }];
const originals: Role[] = [{ role: "intent" }, { role: "snapshot", slot: 0 }];
for (let slot = 1; slot <= 8; slot++) originals.push({ role: "followUp", slot });

// Parse only lists emitted by RunProof. Re-render in slot order to reject split
// groups, repeated positions, reordered lines and partial or mixed translations.
export function parseRequest(raw: string): Request | null {
  if (raw.length > requestLimit) return null;
  const input = raw.trim().replace(/\r\n/g, "\n");
  const lines = input.split("\n");
  if (lines.length < 3 || lines.length > 12) return null;
  const side = lines[0].split(" · ")[1];
  const scope = lines.at(-1)!.slice(-64);
  if ((side !== "A" && side !== "B") || !fingerprint.test(scope)) return null;
  for (const chinese of [true, false]) {
    const label = (cn: string, en: string) => chinese ? cn : en;
    const roles = new Map<string, string>();
    for (const line of lines.slice(1, -1)) {
      const names = line.slice(label("待补 ", "Needed ").length).split(" · ");
      const sha = names.pop();
      if (!sha || !fingerprint.test(sha)) return null;
      for (const name of names) roles.set(name, sha);
    }
    for (const options of [anchors, originals]) {
      const missing: Entry[] = [];
      for (const entry of options) {
        const sha256 = roles.get(roleName(label, entry));
        if (sha256) missing.push({ ...entry, sha256 });
      }
      const waiting = options === anchors;
      if (!missing.length || requestText(missing, waiting, side, scope, label) !== input) continue;
      // Only snapshots can be referenced more than once.
      if (missing.some((entry, i) => (waiting || entry.role === "intent")
          && missing.some((other, j) => j !== i && other.sha256 === entry.sha256))) return null;
      return { side, scope, waiting, missing };
    }
  }
  return null;
}

export async function prepareRequestDownload(text: string) {
  // Match save_followup --save-request, including the final LF.
  const request = parseRequest(text);
  if (!request || text !== text.trim() || text.includes("\r")) return null;
  const bytes = new TextEncoder().encode(text + "\n").buffer;
  const sha256 = await evidenceSha256(bytes);
  return { bytes, sha256, name: "runproof-" + request.side + "-request-" + sha256.slice(0, 16) + ".txt" };
}

const maxRequestBytes = 3 * requestLimit + 3;
type SavedRequest = { kind: "ready"; text: string; side: "A" | "B"; sha256: string }
  | { kind: "long" | "invalid" | "unavailable" };

export async function readRequestFile(file: File): Promise<SavedRequest> {
  // Match save_followup's text limit. Decode and hash one bounded read, including
  // Windows PowerShell files with a UTF-16 byte-order mark.
  if (file.size > maxRequestBytes) return { kind: "long" };
  const loaded = await readPinnedFile(file).catch(() => null);
  if (!loaded || loaded.bytes.byteLength !== file.size) return { kind: "unavailable" };
  return decodeRequest(loaded);
}

// The picker, file preview and final submission must recognize the same bytes.
// A file name or a digest supplied in the wrong field cannot establish a role.
function decodeRequest(loaded: PinnedFile): SavedRequest {
  if (loaded.bytes.byteLength > maxRequestBytes) return { kind: "long" };
  const bytes = new Uint8Array(loaded.bytes);
  const encoding = bytes[0] === 0xff && bytes[1] === 0xfe ? "utf-16le"
    : bytes[0] === 0xfe && bytes[1] === 0xff ? "utf-16be" : "utf-8";
  let raw: string;
  try {
    raw = new TextDecoder(encoding, { fatal: true }).decode(bytes);
  } catch {
    return { kind: "invalid" };
  }
  if (raw.length > requestLimit) return { kind: "long" };
  const request = parseRequest(raw);
  if (!request) return { kind: "invalid" };
  return { kind: "ready", text: raw.trim().replace(/\r\n/g, "\n"), side: request.side, sha256: loaded.sha256 };
}

export function requestFileSide(file: PinnedFile) {
  const parsed = decodeRequest(file);
  return parsed.kind === "ready" ? parsed.side : undefined;
}

// A request is a subset of the recipient's needs, not the sender's missing files.
// Independent pins can check membership and every reference to each requested digest.
export function checkRequest(request: Request, preview: Preview) {
  if (preview.scope !== request.scope || preview.state === "invalid") return "conflict";
  if (!request.waiting && preview.state === "waiting") return "anchors";
  const requested = new Set(request.missing.map(entry => entry.sha256));
  const expected = preview.wanted.filter(entry => requested.has(entry.sha256));
  return expected.length === request.missing.length && expected.every(({ role, slot, sha256 }, i) =>
    request.missing[i].role === role && request.missing[i].slot === slot && request.missing[i].sha256 === sha256)
    ? "consistent" : "conflict";
}

function fits(entry: Entry, item: Preview["items"][number]) {
  if (item.requestSide || item.report) return false;
  return entry.role === "record" || entry.role === "handoff" ? entry.role === item.anchor : !item.anchor;
}

export function findOriginals(request: Request, items: Preview["items"]) {
  const positions = new Map<string, number[]>();
  for (const entry of request.missing) positions.set(entry.sha256, []);
  const others: number[] = [];
  items.forEach((item, i) => {
    const entry = request.missing.find(row => row.sha256 === item.sha256);
    const matches = entry && fits(entry, item) && positions.get(item.sha256);
    if (matches) matches.push(i);
    else others.push(i);
  });
  const found = [...positions.values()].filter(indices => indices.length > 0).length;
  return { positions, others, found };
}

// Recheck the selected copy itself, even if another candidate has the same digest.
// The returned bytes are exactly those hashed here, with no further disk read.
export async function readRequestedCopy(request: Request, preview: Preview, files: File[], index: number) {
  const item = preview.items[index];
  const entry = request.missing.find(row => row.sha256 === item?.sha256);
  if (!entry || !fits(entry, item) || checkRequest(request, preview) !== "consistent") return null;
  const indices = [index];
  if (!request.waiting) {
    for (const role of ["record", "handoff"]) {
      indices.push(preview.items.findIndex(file => file.entries.some(row => row.role === role)));
    }
  }
  const checked = await Promise.all(indices.map(async i => {
    const file = await readPinnedFile(files[i]);
    return file.sha256 === preview.items[i].sha256 ? file.bytes : null;
  }));
  if (!checked[0] || checked.includes(null)) return null;
  const role = entry.role === "followUp" ? "follow-up-" + entry.slot : entry.role;
  const extension = entry.role === "handoff" ? "txt" : "json";
  const name = `runproof-${request.side}-${role}-${item.sha256}.${extension}`;
  return { bytes: checked[0], name, type: extension === "txt" ? "text/plain" : "application/json" };
}
