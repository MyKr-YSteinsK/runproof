import { createHash } from "node:crypto";

const limit = 4 * 1024 * 1024;

// Address every path at the recorded checkout. Read by object ID after checking
// the sizes so even a set of large blobs never needs a single unbounded pipe.
export function committedFiles(commit, names, run) {
  const paths = [...new Set(names)];
  if (!paths.length) return new Map();
  if (!/^[a-f0-9]{40}$/.test(commit) || paths.some(name =>
    !name || /[\0\r\n:\\]/.test(name) || name.split("/").some(part => !part || part === "." || part === "..")
  )) throw Error("INVALID_SOURCE_PATH");
  const input = paths.map(name => commit + ":" + name + "\n").join("");
  const lines = run("git", ["cat-file", "--batch-check"], { input }).toString("latin1").split("\n");
  if (lines.pop() !== "" || lines.length !== paths.length) throw Error("INCOMPLETE_SOURCE_LIST");
  const result = new Map();
  let pending = [], bytes = 0;
  function flush() {
    const ids = pending.map(item => item.id + "\n").join("");
    const data = run("git", ["cat-file", "--batch"], { input: ids, maxBuffer: bytes });
    if (data.length !== bytes) throw Error("INCOMPLETE_SOURCE_BATCH");
    let offset = 0;
    for (const { name, id, header, size } of pending) {
      const start = offset + header.length;
      const end = start + size;
      if (data.toString("latin1", offset, start) !== header || data[end] !== 10) throw Error("SOURCE_BATCH_ORDER");
      const blob = data.subarray(start, end);
      const hash = createHash("sha1").update("blob " + size + "\0").update(blob).digest("hex");
      if (hash !== id) throw Error("SOURCE_OBJECT_MISMATCH");
      result.set(name, blob);
      offset = end + 1;
    }
    pending = [];
    bytes = 0;
  }
  for (const [index, line] of lines.entries()) {
    const match = /^([a-f0-9]{40}) blob (0|[1-9][0-9]*)$/.exec(line);
    if (!match) throw Error("MISSING_SOURCE_BLOB: " + paths[index]);
    const size = Number(match[2]);
    if (size > limit) throw Error("SOURCE_FILE_TOO_LARGE");
    const length = line.length + 1 + size + 1;
    if (bytes && bytes + length > limit) flush();
    pending.push({ name: paths[index], id: match[1], header: line + "\n", size });
    bytes += length;
  }
  flush();
  return result;
}
