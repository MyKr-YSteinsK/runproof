import { describe, expect, it } from "vitest";
import { latestAddition, reviewSelection } from "./reviewSelection";
import { comparisonArchive, reviewArchive } from "./reviewArchive";
import { checkRequest, findOriginals, parseRequest, prepareRequestDownload, readRequestFile, readRequestedCopy } from "./findOriginals";
import { matchesRequest, missingSummary, supplementRequest } from "./supplementRequest";
import { configSaveHandoffText, type ConfigSaveHandoff } from "./configSaveHandoff";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { folderCommand, readExtension, readReceipt } from "./configReceipt";
import { checkReceivedReport, compareOccurrences, comparisonCommand, readDifference, readReceivedReport } from "./reviewDifference";

const recordPin = "a".repeat(64);
const handoffPin = "b".repeat(64);
const intentPin = "c".repeat(64);
const snapshotPin = "d".repeat(64);
const note: ConfigSaveHandoff = {
  requestNumber: "fixture", intentSha256: intentPin, snapshotSha256: null, beforeVersion: "1",
  status: "NEEDS_REVIEW", reason: "READBACK_UNAVAILABLE", originalVersion: null, currentVersion: null,
};
const saved = {
  schema: "rpf-config-save-followup-v1", intentSha256: intentPin, beforeVersion: "1", requestNumber: "fixture",
  status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", issues: [],
  rows: [
    { slot: 0, status: note.status, reason: note.reason, currentVersion: null, originalVersion: null, snapshotSha256: null },
    { slot: 1, status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH",
      snapshotSha256: snapshotPin, originalVersion: "2", currentVersion: "9007199254740993" },
  ],
};
const matched = [
  { role: "record", position: 3, sha256: recordPin }, { role: "handoff", position: 1, sha256: handoffPin },
  { role: "intent", position: 4, sha256: intentPin }, { role: "followUp", position: 2, sha256: snapshotPin, slot: 1 },
];
const response = { ...saved, recordSha256: recordPin, handoffSha256: handoffPin,
  recordAction: "MATCHED", matched, missing: [], unexpected: [] };
const file = (sha256: string, text = "") => ({ sha256, bytes: new TextEncoder().encode(text).buffer });
const files = [file(handoffPin, configSaveHandoffText(note)), file(snapshotPin),
  file(recordPin, JSON.stringify(saved, null, 2)), file(intentPin)];

describe("archiving a verified review", () => {
  const pins = { record: recordPin, handoff: handoffPin };
  const pin = "e".repeat(64);
  const repeated = { ...saved, rows: [...saved.rows, { ...saved.rows[1], slot: 2, duplicateOf: 1 }] };
  const update = { record: file(pin, JSON.stringify(repeated)), snapshot: files[1] };

  it("writes identical bytes for the same originals selected in a different order", async () => {
    const named = files.map(f => ({ ...f, name: "../user/private.json" }));
    const first = reviewArchive(named, pins);
    const second = reviewArchive([...files].reverse(), pins);
    expect(first.count).toBe(4);
    expect(first.zip.type).toBe("application/zip");
    expect(await first.zip.arrayBuffer()).toEqual(await second.zip.arrayBuffer());
    expect(await first.zip.text()).not.toContain("private.json");
  });

  it("replaces the old record and reuses a repeated snapshot in an appended set", async () => {
    const next = reviewArchive(files, pins, update);
    expect(next.count).toBe(4);
    expect(next.name).toBe("config-originals-" + pin.slice(0, 16) + ".zip");
    const bytes = await next.zip.text();
    expect(bytes).toContain(JSON.stringify(repeated));
    expect(bytes).not.toContain(JSON.stringify(saved, null, 2));
    expect(bytes).not.toContain("follow-up-2.json");
    expect(files[2].sha256).toBe(recordPin);
  });

  it("archives identical bytes for one or two copies of a twice-referenced snapshot", async () => {
    const one = [files[0], files[1], update.record, files[3]];
    const two = [file(snapshotPin), ...one];
    const current = { ...pins, record: pin };
    const single = reviewArchive(one, current);
    expect(await reviewArchive(two, current).zip.arrayBuffer()).toEqual(await single.zip.arrayBuffer());
    expect(await reviewArchive(files, pins, update).zip.arrayBuffer()).toEqual(await single.zip.arrayBuffer());
    const report = file("f".repeat(64), "report");
    const expected = comparisonArchive(files, one, pins, pin, report);
    const actual = comparisonArchive(files, two, pins, pin, report);
    expect(actual.count).toBe(9);
    expect(await actual.zip.arrayBuffer()).toEqual(await expected.zip.arrayBuffer());
    expect(actual.names.after.get(snapshotPin)).toEqual(["B/follow-up-1.json"]);
    expect(two).toHaveLength(5);
  });

  it("rejects excess or inconsistent copies before merging, appending or borrowing slots from another side", () => {
    const two = [files[0], files[1], update.record, files[3], file(snapshotPin)];
    const current = { ...pins, record: pin };
    expect(() => reviewArchive([...two, files[1]], current)).toThrow("INCOMPLETE_ARCHIVE");
    expect(() => reviewArchive([...two.slice(0, -1), file(snapshotPin, "different")], current)).toThrow();
    expect(() => reviewArchive([...files, files[1]], pins, update)).toThrow();
    expect(() => comparisonArchive([...files, files[1]], two, pins, pin, file(pin))).toThrow();
  });

  it("rejects incomplete, unlisted, duplicate or mismatched sets instead of exporting a subset", () => {
    for (const bad of [files.slice(1), [...files, files[0]], [...files, file(pin)],
      [files[0], files[1], file(recordPin, "{}"), files[3]]]) {
      expect(() => reviewArchive(bad, pins)).toThrow("INCOMPLETE_ARCHIVE");
      expect(() => comparisonArchive(files, bad, pins, recordPin, file(pin))).toThrow();
    }
    expect(() => reviewArchive(files, { ...pins, record: pin })).toThrow();
  });

  it("keeps even identical sides separate from each other and the report", async () => {
    const pair = comparisonArchive(files, files, pins, recordPin, file(pin, "report"));
    expect(pair.count).toBe(9);
    const bytes = await pair.zip.text();
    for (const path of ["A/record.json", "B/record.json", "A/handoff.txt", "B/handoff.txt", "difference.json"]) {
      expect(bytes).toContain(path);
    }
    expect(bytes).not.toMatch(/[AB]\/difference\.json/);
  });
});

describe("sorting a mixed selection locally", () => {
  const pins = { record: recordPin, handoff: handoffPin };
  const originals = files.map((file, i) => ({ ...file, name: String(i) }));
  const record = (value: unknown) => ({ name: "review", ...file(recordPin, JSON.stringify(value)) });
  const later = { ...saved.rows[1], slot: 2, duplicateOf: 1 };
  const repeated = record({ ...saved, rows: [...saved.rows, later] });

  it("recognizes only the two pins while waiting for either anchor", () => {
    for (const role of ["record", "handoff"] as const) {
      const preview = reviewSelection(originals.filter(f => f.sha256 !== pins[role]), pins);
      expect(preview.state).toBe("waiting");
      expect(preview.keep).toEqual([]);
      expect(preview.missing).toEqual([{ role, sha256: pins[role] }]);
      expect(preview.items.flatMap(item => item.entries)).toHaveLength(1);
    }
  });

  it("waits for the index and flags only copies beyond the referenced slots", () => {
    const [handoff, snapshot, , intent] = originals;
    const copies = [snapshot, { ...snapshot, name: "second" }, { ...snapshot, name: "third" }];
    const waiting = reviewSelection([...copies, repeated], pins);
    expect(waiting.items.some(item => item.extra)).toBe(false);
    const indexed = reviewSelection([...copies, repeated, handoff, intent, intent], pins);
    expect(indexed.items.map(item => item.extra)).toEqual([false, false, true, false, false, false, true]);
    expect(indexed.keep).toEqual([0, 3, 4, 5]);
    expect(indexed.missing).toEqual([]);
  });

  it("suggests a single copy for all occurrences without inferring roles from names", () => {
    const [handoff, snapshot, , intent] = originals;
    const other = { ...file("f".repeat(64)), name: snapshot.name };
    const inputs = [other, intent, snapshot, repeated, handoff, { ...snapshot, name: "renamed" }];
    const preview = reviewSelection(inputs, pins);
    expect(preview.state).toBe("indexed");
    expect(preview.keep).toEqual([1, 2, 3, 4]);
    expect(preview.missing).toEqual([]);
    expect(preview.items[0]).toMatchObject({ collision: true, entries: [] });
    expect(preview.items[2].collision).toBe(true);
    expect(preview.items[2].entries.map(e => e.slot)).toEqual([1, 2]);
    expect(preview.items[5]).toMatchObject({ collision: false, duplicate: 2 });
    expect(JSON.stringify(preview)).not.toContain("CONFIRMED_COMMITTED");
  });

  const en = (_cn: string, english: string) => english;
  const cn = (chinese: string) => chinese;
  const scope = "9".repeat(64);
  const selected = (...inputs: typeof originals) => ({ ...reviewSelection(inputs, pins), scope });

  it("counts one new original for repeated slots and locates both earlier and same-batch copies", () => {
    const [handoff, snapshot, , intent] = originals;
    const other = { ...file("f".repeat(64)), name: snapshot.name };
    const report = { ...file("e".repeat(64), '{"schema":"rpf-config-review-diff-v1"}'), name: "report" };
    const view = selected(repeated, handoff, intent, snapshot, { ...snapshot, name: "copy" },
      other, report, intent);
    expect(latestAddition(view, 3)).toEqual({
      added: [{ position: 4, entries: [
        { role: "followUp", slot: 1, sha256: snapshotPin }, { role: "followUp", slot: 2, sha256: snapshotPin },
      ] }],
      duplicates: [{ position: 5, first: 4 }, { position: 8, first: 3 }],
      other: [6], reports: [7], lists: [],
    });
    expect(latestAddition(view, 4)?.added).toEqual([]);
    expect(view.keep).toEqual([0, 1, 2, 3]);
  });

  it("does not count earlier files newly identified when the handoff arrives", () => {
    const [handoff, snapshot, , intent] = originals;
    const waiting = selected(repeated, snapshot, intent);
    expect(waiting.state).toBe("waiting");
    expect(latestAddition(waiting, 1)).toEqual({ added: [], duplicates: [], other: [2, 3], reports: [], lists: [] });
    const paired = selected(repeated, snapshot, intent, handoff, snapshot);
    expect(paired.keep).toHaveLength(4);
    expect(latestAddition(paired, 3)).toEqual({
      added: [{ position: 4, entries: [{ role: "handoff", sha256: handoffPin }] }],
      duplicates: [{ position: 5, first: 2 }], other: [], reports: [], lists: [],
    });
  });

  it("suppresses invalid, single and empty batches without losing the remaining request", () => {
    const view = selected(repeated, originals[0], originals[1]);
    expect(latestAddition(view, 0)).toBeNull();
    expect(latestAddition(view, 3)).toBeNull();
    expect(latestAddition(selected(record({}), originals[0]), 1)).toBeNull();
    expect(latestAddition(view, 2)?.added).toHaveLength(1);
    expect(supplementRequest(view, "A", en)?.text).toContain("Needed Intent · " + intentPin);
  });

  it("asks for anchors first without claiming an inventory from an unpaired record", () => {
    const partial = selected(repeated, repeated, originals[3]);
    expect(supplementRequest(partial, "A", en)).toEqual({ selected: 1, total: 2, count: 1,
      text: `RunProof · A · Please send these files first (SHA-256)\nNeeded Handoff · ${handoffPin}\nReview ID · ${scope}` });
    expect(supplementRequest(selected(originals[1]), "B", cn)).toMatchObject({ selected: 0, total: 2, count: 2 });
    expect(supplementRequest(selected(originals[0], record({})), "A", en)).toBeNull();
  });

  it("counts original bytes once and includes every slot without names, payloads or verdicts", () => {
    const other = { name: repeated.name, ...file("1".repeat(64), "secret") };
    const partial = selected(repeated, originals[0], repeated, other);
    expect(supplementRequest(partial, "A", en)).toEqual({ selected: 2, total: 4, count: 2,
      text: [ "RunProof · A · Please send one original per digest (SHA-256)", "Needed Intent · " + intentPin,
        "Needed Follow-up #1 · Follow-up #2 · " + snapshotPin, "Review ID · " + scope ].join("\n") });
    expect(missingSummary(partial.missing, en, partial)).toBe("Intent / Follow-up #1 · Follow-up #2");
    expect(missingSummary(partial.missing, en)).toBe(`Intent · ${intentPin} / Follow-up #1 · Follow-up #2 · ${snapshotPin}`);
    expect(supplementRequest(selected(repeated, ...originals.slice(0, 2), originals[3]), "A", cn))
      .toEqual({ selected: 4, total: 4, count: 0, text: "" });
  });

  it("compares either language against the whole request and expires it after progress or a scope change", () => {
    const partial = selected(repeated, originals[0]);
    for (const language of [en, cn]) {
      const list = supplementRequest(partial, "B", language)!.text;
      expect(matchesRequest(list.replaceAll("\n", "\r\n") + "\r\n", selected(originals[0], repeated), "B")).toBe(true);
      expect(matchesRequest(list, partial, "A")).toBe(false);
      expect(matchesRequest(list, { ...partial, scope: "8".repeat(64) }, "B")).toBe(false);
      expect(matchesRequest(list, selected(repeated, originals[0], originals[1]), "B")).toBe(false);
      expect(matchesRequest(list, selected(repeated), "B")).toBe(false);
      expect(matchesRequest(list.replace("#2", "#3"), partial, "B")).toBe(false);
      expect(matchesRequest(list + "\nextra", partial, "B")).toBe(false);
      expect(matchesRequest(" ", selected(...originals), "B")).toBe(false);
    }
  });

  it("rejects overlong earlier lists before trimming and accepts the exact limit", () => {
    const preview = selected(repeated, originals[0]);
    for (const language of [en, cn]) {
      const text = supplementRequest(preview, "B", language)!.text;
      const exact = text.padEnd(2048);
      expect(matchesRequest(exact, preview, "B")).toBe(true);
      expect(parseRequest(exact)?.side).toBe("B");
      for (const old of [" " + exact, exact + "\n", exact + "changed", exact + "🎯"]) {
        expect(matchesRequest(old, preview, "B")).toBe(false);
        expect(parseRequest(old)).toBeNull();
      }
      expect(matchesRequest(text, preview, "B")).toBe(true);
    }
  });

  it("downloads exactly the active list in either language and reloads the same bytes and slots", async () => {
    const partial = selected(repeated, originals[0]);
    const anchor = selected(originals[1]);
    const seen = new Set();
    for (const preview of [anchor, partial]) for (const side of ["A", "B"] as const) for (const lang of [cn, en]) {
      const { text } = supplementRequest(preview, side, lang)!;
      const file = (await prepareRequestDownload(text))!;
      const expected = new TextEncoder().encode(text + "\n").buffer;
      const sha256 = await evidenceSha256(expected);
      expect(file).toEqual({ bytes: expected, sha256, name: "runproof-" + side + "-request-" + sha256.slice(0, 16) + ".txt" });
      seen.add(file.name);
      const loaded = await readRequestFile(new File([file.bytes], "moved.txt"));
      expect(loaded).toEqual({ kind: "ready", text, side, sha256 });
      expect(matchesRequest(text, preview, side)).toBe(true);
      expect(matchesRequest(text, preview === anchor ? partial : anchor, side)).toBe(false);
    }
    expect(seen.size).toBe(8);
  });

  it("never offers an empty or malformed list as a downloadable file", async () => {
    const valid = supplementRequest(selected(repeated), "A", en)!.text;
    for (const text of ["", " ", valid + "\n", valid.replaceAll("\n", "\r\n"), " " + valid, valid + "extra",
      valid.replace("Review ID", "Other"), valid.slice(0, -1), valid.replace(" · A · ", " · private · ")]) {
      expect(await prepareRequestDownload(text)).toBeNull();
    }
  });

  it("identifies a saved request by the original file bytes across both languages and groups", async () => {
    const preview = selected(repeated, originals[0]);
    for (const language of [en, cn]) for (const side of ["A", "B"] as const) {
      const text = supplementRequest(preview, side, language)!.text;
      const crlf = text.replaceAll("\n", "\r\n") + "\r\n";
      const wide = (little: boolean) => {
        const bytes = new ArrayBuffer(2 * (crlf.length + 1));
        const view = new DataView(bytes);
        view.setUint16(0, 0xfeff, little);
        for (let i = 0; i < crlf.length; i++) view.setUint16((i + 1) * 2, crlf.charCodeAt(i), little);
        return bytes;
      };
      const inputs = [text + "\n", "\ufeff" + crlf, wide(true), wide(false)];
      const hashes = new Set();
      for (const bytes of inputs) {
        const file = new File([bytes], "renamed");
        const sha256 = await evidenceSha256(await file.arrayBuffer());
        hashes.add(sha256);
        let reads = 0;
        const read = file.arrayBuffer.bind(file);
        file.arrayBuffer = async () => { reads++; return read(); };
        expect(await readRequestFile(file)).toEqual({ kind: "ready", side, text, sha256 });
        expect(reads).toBe(1);
      }
      expect(hashes.size).toBe(4);
    }
  });

  it("bounds the entire file before and after decoding and discards failed or partial reads", async () => {
    const text = supplementRequest(selected(repeated), "A", cn)!.text;
    const exact = text.padEnd(2048, "\u3000");
    expect((await readRequestFile(new File([exact], "edge"))).kind).toBe("ready");
    expect(await readRequestFile(new File([exact + " "], "long"))).toEqual({ kind: "long" });
    let reads = 0;
    const huge = new File([" ".repeat(3 * 2048 + 4)], "too big");
    huge.arrayBuffer = async () => { reads++; throw Error("unexpected read"); };
    expect(await readRequestFile(huge)).toEqual({ kind: "long" });
    expect(reads).toBe(0);
    const broken = new File([text], "failed");
    broken.arrayBuffer = async () => { throw Error("private failure"); };
    expect(await readRequestFile(broken)).toEqual({ kind: "unavailable" });
    const short = new File([text + "changed"], "short");
    short.arrayBuffer = () => new File([text], "partial").arrayBuffer();
    expect(await readRequestFile(short)).toEqual({ kind: "unavailable" });
  });

  it("never returns a malformed list, arbitrary document or undecodable input to the form", async () => {
    const text = supplementRequest(selected(repeated, originals[0]), "B", en)!.text;
    const changed = await readRequestFile(new File([text.replace("#2", "#7")], "changed.txt"));
    expect(changed.kind).toBe("ready"); // A valid slot in another request, but not this selection.
    if (changed.kind === "ready") expect(matchesRequest(changed.text, selected(repeated, originals[0]), "B")).toBe(false);
    for (const raw of ["", "private message", JSON.stringify({ text }), text + "\nmore", text.replace("#2", "#9"),
      new Uint8Array([0xfe, 0xff, 0x00]), new Uint8Array([0xff]), new Uint8Array([0xc0, 0x80])]) {
      expect(await readRequestFile(new File([raw], "list.txt"))).toEqual({ kind: "invalid" });
    }
  });

  it("reads either language and both sets, including requests for just one anchor", () => {
    for (const language of [en, cn]) for (const side of ["A", "B"] as const) {
      for (const partial of [selected(originals[0]), selected(repeated), selected(originals[1]),
        selected(repeated, originals[0]), selected(repeated, originals[0], originals[3])]) {
        const list = supplementRequest(partial, side, language)!.text.replaceAll("\n", "\r\n");
        const parsed = parseRequest(list + "\r\n")!;
        expect(parsed).toEqual({ side, scope, waiting: partial.state === "waiting", missing: partial.missing });
        expect(checkRequest(parsed, selected(...originals.slice(0, 2), repeated, originals[3]))).toBe("consistent");
      }
    }
  });

  it("requires complete, ordered rows without extra text, duplicate digests or invented slots", () => {
    const list = supplementRequest(selected(repeated, originals[0]), "B", en)!.text;
    const [heading, intent, copies, end] = list.split("\n");
    const malformed = [
      "", list.slice(0, -1), list + "\nmore", list + "\n" + list, list + " ".repeat(2049),
      list.replace("· B ·", "· C ·"), list.replace("#2", "#1"), list.replace("#1", "#0"),
      list.replace("Intent", "Handoff"), list.replace("Intent", "原意图"),
      list.replace(intentPin, snapshotPin), list.replace(intentPin, "A".repeat(64)),
      [heading, copies, intent, end].join("\n"), [heading, intent, intent, end].join("\n"),
      [heading, copies.replace(" · Follow-up #2", ""), copies.replace("Follow-up #1 · ", ""), end].join("\n"),
    ];
    for (const text of malformed) expect(parseRequest(text)).toBeNull();
  });

  it("matches full bytes at every position without counting reports, collisions or copies as new needs", () => {
    const list = supplementRequest(selected(repeated, originals[0]), "A", en)!.text;
    const request = parseRequest(list)!;
    const report = { ...file("e".repeat(64), '{"schema":"rpf-config-review-diff-v1"}'), name: "report" };
    const wrong = { name: originals[1].name, ...file(snapshotPin.slice(0, -1) + "0") };
    const candidates = selected(wrong, originals[1], report, { ...originals[1], name: "copy" });
    const result = findOriginals(request, candidates.items);
    expect(result.found).toBe(1);
    expect(result.positions.get(intentPin)).toEqual([]);
    expect(result.positions.get(snapshotPin)).toEqual([1, 3]);
    expect(result.others).toEqual([0, 2]);
    expect(findOriginals(parseRequest(list.replace(snapshotPin, report.sha256))!, candidates.items).found).toBe(0);
  });

  it("checks a subset against all original references including absent files and repeated positions", () => {
    const pair = selected(repeated, originals[0]);
    const list = supplementRequest(selected(repeated, originals[0], originals[3]), "A", cn)!.text;
    const request = parseRequest(list)!;
    expect(checkRequest(request, pair)).toBe("consistent");
    expect(checkRequest(request, selected(repeated))).toBe("anchors");
    expect(checkRequest(request, selected(record({}), originals[0]))).toBe("conflict");
    for (const changed of [list.replace(scope, handoffPin), list.replace(" · 补件 #2", ""),
      list.replace("#2", "#3"), list.replace(snapshotPin, intentPin), list.replace(snapshotPin, "7".repeat(64))]) {
      expect(checkRequest(parseRequest(changed)!, pair)).toBe("conflict");
    }
  });

  it("accepts interleaved snapshot references including slot zero and slot eight", () => {
    const first = { ...note, snapshotSha256: snapshotPin };
    const anchored = { ...file(handoffPin, configSaveHandoffText(first)), name: "note" };
    const rows = [{ ...saved.rows[0], snapshotSha256: snapshotPin }, ...Array.from({ length: 8 }, (_, i) => ({
      ...saved.rows[1], slot: i + 1, snapshotSha256: i % 2 ? snapshotPin : "8".repeat(64),
    }))];
    const pair = selected(anchored, record({ ...saved, rows }));
    const request = parseRequest(supplementRequest(pair, "B", cn)!.text)!;
    expect(request.missing.map(item => item.slot)).toEqual([undefined, 0, 1, 2, 3, 4, 5, 6, 7, 8]);
    expect(checkRequest(request, pair)).toBe("consistent");
  });

  async function copyFixture() {
    const bytes = [configSaveHandoffText(note), "raw\r\ncopy\n", JSON.stringify(saved), "unrelated"];
    const actual = bytes.map(text => new File([text], "same.json"));
    const digest = await evidenceSha256(await actual[1].arrayBuffer());
    const handoff = await evidenceSha256(await actual[0].arrayBuffer());
    actual[2] = new File([JSON.stringify(saved).replace(snapshotPin, digest)], "same.json");
    const record = await evidenceSha256(await actual[2].arrayBuffer());
    const candidates = [...actual, actual[1]];
    const inputs = await Promise.all(candidates.map(async f => {
      const bytes = await f.arrayBuffer();
      return { name: f.name, bytes, sha256: await evidenceSha256(bytes) };
    }));
    const view = { ...reviewSelection(inputs, { record, handoff }), scope };
    const requested = { ...reviewSelection([inputs[0], inputs[2]], { record, handoff }), scope };
    const request = parseRequest(supplementRequest(requested, "B", cn)!.text)!;
    return { request, view, candidates, digest, handoff };
  }

  it("returns the exact checked bytes with a stable name for either matching copy", async () => {
    const { request, view, candidates, digest } = await copyFixture();
    for (const index of [1, 4]) {
      const copy = await readRequestedCopy(request, view, candidates, index);
      expect(copy?.name).toBe(`runproof-B-follow-up-1-${digest}.json`);
      expect(new Uint8Array(copy!.bytes)).toEqual(new TextEncoder().encode("raw\r\ncopy\n"));
    }
    for (const index of [0, 2, 3, 6]) expect(await readRequestedCopy(request, view, candidates, index)).toBeNull();
    expect(await readRequestedCopy({ ...request, scope: intentPin }, view, candidates, 1)).toBeNull();
  });

  it("refuses a changed copy or changed anchors even with an intact duplicate", async () => {
    const { request, view, candidates } = await copyFixture();
    for (const index of [0, 1, 2]) {
      const changed = [...candidates];
      changed[index] = new File(["raw\ncopy\n"], "same.json");
      expect(await readRequestedCopy(request, view, changed, 1)).toBeNull();
    }
  });

  it("supports a pinned handoff request without reading unrelated files", async () => {
    const { view, candidates, handoff } = await copyFixture();
    const request = { side: "A" as const, scope, waiting: true, missing: [view.wanted[1]] };
    const copy = await readRequestedCopy(request, view, [candidates[0]], 0);
    expect(copy?.name).toBe(`runproof-A-handoff-${handoff}.txt`);
    expect(copy?.type).toBe("text/plain");
    expect(await evidenceSha256(copy!.bytes)).toBe(handoff);
  });

  it("verifies the type of a single requested reference before offering a named copy", async () => {
    const { candidates } = await copyFixture();
    for (const [role, index] of [["record", 2], ["handoff", 0]] as const) {
      const expected = candidates[index];
      const raw = await expected.arrayBuffer();
      const pin = await evidenceSha256(raw);
      const recordPins = { ...pins, [role]: pin };
      const input = { name: "renamed", bytes: raw, sha256: pin };
      const preview = { ...reviewSelection([input, input], recordPins), scope };
      const request = { side: "B" as const, scope, waiting: true, missing: [{ role, sha256: pin }] };
      expect(preview.state).toBe("waiting");
      expect(findOriginals(request, preview.items).positions.get(pin)).toEqual([0, 1]);
      const copy = await readRequestedCopy(request, preview, [expected, expected], 1);
      expect(copy?.name).toBe("runproof-B-" + role + "-" + pin + (role === "handoff" ? ".txt" : ".json"));
      expect(new Uint8Array(copy!.bytes)).toEqual(new Uint8Array(raw));
      expect(await readRequestedCopy(request, preview, [expected, candidates[3]], 1)).toBeNull();
    }
  });

  it("excludes incompatible anchor files before pins, after pin entry and on save", async () => {
    const cases = [
      ["record", configSaveHandoffText(note)], ["handoff", JSON.stringify(saved)],
      ["record", '{"schema":"rpf-config-save-intent-v1"}'], ["handoff", "raw snapshot"],
      ["record", JSON.stringify({ ...saved, rows: [saved.rows[0]] })],
      ["record", JSON.stringify({ ...saved, rows: [saved.rows[0], null] })],
      ["record", JSON.stringify({ ...saved, rows: [saved.rows[0], { ...saved.rows[1], slot: 4 }] })],
      ["record", JSON.stringify({ ...saved, intentSha256: "truncated" })],
      ["handoff", configSaveHandoffText(note) + "\nextra=1"],
    ] as const;
    for (const [role, text] of cases) {
      const candidate = new File([text], role === "record" ? "record.json" : "handoff.txt");
      const bytes = await candidate.arrayBuffer();
      const pin = await evidenceSha256(bytes);
      const input = { name: candidate.name, bytes, sha256: pin };
      const request = { side: "A" as const, scope, waiting: true, missing: [{ role, sha256: pin }] };
      const unpinned = reviewSelection([input], { record: "", handoff: "" });
      expect(findOriginals(request, unpinned.items).found).toBe(0);
      const view = { ...reviewSelection([input], { ...pins, [role]: pin }), scope };
      expect(view.items[0].wrongAnchor).toBe(role);
      expect(supplementRequest(view, "A", en)).toBeNull();
      expect(checkRequest(request, view)).toBe("conflict");
      expect(await readRequestedCopy(request, view, [candidate], 0)).toBeNull();
    }
  });

  it("keeps saved lists separate from renamed originals and all duplicate positions", () => {
    const handoff = { ...originals[0], name: "runproof-A-request.txt" };
    const request = supplementRequest(selected(handoff, repeated), "B", cn)!.text;
    const list = { name: "review", ...file("f".repeat(64), request + "\n") };
    const view = selected(handoff, repeated, list, originals[1], { ...list, name: "intent.json" });
    expect(view.items[2]).toMatchObject({ requestSide: "B", entries: [], collision: true });
    expect(view.items[4]).toMatchObject({ requestSide: "B", duplicate: 2 });
    expect(view.items[0].requestSide).toBeUndefined();
    expect(view.keep).toEqual([0, 1, 3]);
    expect(latestAddition(view, 2)).toMatchObject({ lists: [3, 5], duplicates: [], other: [] });
    expect(view.missing).toEqual([{ role: "intent", sha256: intentPin }]);
    expect(selected(list).state).toBe("waiting");
    expect(selected(list).items[0].requestSide).toBe("B");
    expect(selected({ ...list, bytes: file("", request + "\nextra").bytes }).items[0].requestSide).toBeUndefined();
  });

  it("cannot use a list digest to identify a record, handoff or snapshot", async () => {
    const raw = supplementRequest(selected(repeated, originals[0]), "A", en)!.text;
    const list = { ...file(snapshotPin, raw), name: "handoff.txt" };
    const wide = Uint8Array.of(0xff, 0xfe, ...Array.from(raw).flatMap(c => [c.charCodeAt(0), 0])).buffer;
    const mistaken = selected(repeated, { ...list, bytes: wide, sha256: handoffPin });
    expect(mistaken.state).toBe("invalid");
    expect(mistaken.items[1].requestSide).toBe("A");
    expect(selected(repeated, originals[0], list).state).toBe("invalid");
    for (const role of ["record", "handoff"] as const) {
      const bad = selected({ ...list, sha256: pins[role] });
      const request = { side: "A" as const, scope, waiting: true, missing: [{ role, sha256: pins[role] }] };
      expect(supplementRequest(bad, "A", en)).toBeNull();
      expect(checkRequest(request, bad)).toBe("conflict");
      expect(findOriginals(request, bad.items).found).toBe(0);
      expect(await readRequestedCopy(request, bad, [], 0)).toBeNull();
    }
  });

  it("withholds a checklist if a report is pinned as an original or anchor", () => {
    const report = { ...file(snapshotPin, '{"schema":"rpf-config-review-diff-v1"}'), name: "snapshot" };
    expect(supplementRequest(selected(repeated, originals[0], report), "B", en)).toBeNull();
    expect(supplementRequest(selected({ ...report, sha256: recordPin }), "A", en)).toBeNull();
  });

  it("lists a missing file at every recorded slot and distinguishes the original snapshot", () => {
    const first = { ...note, snapshotSha256: "e".repeat(64) };
    const anchored = { ...file(handoffPin, configSaveHandoffText(first)), name: "1" };
    const log = record({ ...saved, rows: [{ ...saved.rows[0], snapshotSha256: first.snapshotSha256 },
      saved.rows[1], later] });
    expect(reviewSelection([log, anchored], pins).missing).toEqual([
      { role: "intent", sha256: intentPin }, { role: "snapshot", slot: 0, sha256: first.snapshotSha256 },
      { role: "followUp", slot: 1, sha256: snapshotPin }, { role: "followUp", slot: 2, sha256: snapshotPin },
    ]);
  });

  it("never sorts by claims from an incompatible, malformed or oversized index", () => {
    for (const change of [
      { requestNumber: "other" }, { beforeVersion: "12" }, { intentSha256: snapshotPin },
      { rows: [saved.rows[0], null] }, { rows: [saved.rows[0], { ...later, slot: 1, snapshotSha256: "bad" }] },
      { rows: [saved.rows[0], { ...saved.rows[1], snapshotSha256: intentPin }] },
      { rows: [saved.rows[0], ...Array.from({ length: 9 }, (_, i) => ({ ...saved.rows[1], slot: i + 1 }))] },
    ]) {
      const result = reviewSelection([originals[0], record({ ...saved, ...change }), originals[1]], pins);
      expect(result).toMatchObject({ state: "invalid", keep: [], missing: [] });
      expect(result.items[2].entries).toEqual([]);
    }
  });

  it("keeps a report separate regardless of the filename and never uses it to fill gaps", () => {
    const report = { name: "1", ...file("f".repeat(64), JSON.stringify({
      schema: "rpf-config-review-diff-v1", before: saved, after: saved,
    })) };
    const preview = reviewSelection([report, ...originals.slice(0, 3)], pins);
    expect(preview.items[0]).toMatchObject({ report: true, entries: [] });
    expect(preview.keep).toEqual([1, 2, 3]);
    expect(preview.missing).toEqual([{ role: "intent", sha256: intentPin }]);
    expect(reviewSelection([{ ...originals[1], name: "config-diff.json" }], pins).items[0].report).toBe(false);
  });
});

describe("receiving a ConfigCenter review", () => {
  it("retains the selected bytes and exact version after an out-of-order match", () => {
    const { review } = readReceipt(response, files, recordPin, handoffPin);
    expect(review?.record.rows[1].currentVersion).toBe("9007199254740993");
    expect(review?.file?.bytes).toBe(files[2].bytes);
  });

  it("discards results from another selection and changed or truncated replies", () => {
    for (const value of [{ ...response, status: "NEEDS_REVIEW" }, { ...response, recordSha256: snapshotPin },
      { ...response, matched: matched.slice(1) }, { ...response, rows: saved.rows.slice(1) },
      { ...response, matched: matched.map(m => ({ ...m, position: 0 })) }]) {
      expect(() => readReceipt(value, files, recordPin, handoffPin)).toThrow();
    }
    expect(() => readReceipt(response, [...files].reverse(), recordPin, handoffPin)).toThrow();
  });

  it("never surfaces a stored verdict with a missing attachment", () => {
    const value = { ...response, recordAction: "INCOMPLETE", status: "NEEDS_REVIEW",
      matched: matched.slice(0, 3), missing: [matched[3]] };
    expect(readReceipt(value, files, recordPin, handoffPin).review).toBeUndefined();
  });

  const extraPin = "e".repeat(64);
  const next = { ...saved, rows: [...saved.rows, { ...saved.rows[1], slot: 2, snapshotSha256: extraPin }] };
  const extend = async (record: unknown, previous: unknown = response) => ({
    recordAction: "EXTENDED", status: next.status, reason: next.reason, previous, record,
    recordSha256: await evidenceSha256(file("", canonicalJson(record) + "\n").bytes),
  });

  it("checks the exact bytes of the updated review against the independently computed digest", async () => {
    const reply = await extend(next);
    const receipt = await readExtension(reply, files, recordPin, handoffPin, extraPin);
    expect(receipt.review?.file?.bytes).toBe(files[2].bytes);
    expect(new TextDecoder().decode(receipt.extension?.file?.bytes)).toBe(canonicalJson(next) + "\n");
    await expect(readExtension({ ...reply, recordSha256: recordPin }, files, recordPin, handoffPin, extraPin)).rejects.toThrow();
    await expect(readExtension(reply, files, recordPin, handoffPin, snapshotPin)).rejects.toThrow();
  });

  it("prevents a new digest from concealing a rewritten row or a dropped dispute", async () => {
    const changed = { ...next, rows: next.rows.map(r => r.slot === 1 ? { ...r, currentVersion: "4" } : r) };
    await expect(readExtension(await extend(changed), files, recordPin, handoffPin, extraPin)).rejects.toThrow();
    const held = { ...saved, issues: [{ slot: 1, reason: "LOWER_VERSION", against: 0 }],
      status: "NEEDS_REVIEW", reason: "LOWER_VERSION" };
    const originals = files.map(f => f.sha256 === recordPin ? file(recordPin, JSON.stringify(held)) : f);
    const reply = await extend(next, { ...response, ...held });
    expect(readReceipt(reply.previous, originals, recordPin, handoffPin).review).toBeDefined();
    await expect(readExtension(reply, originals, recordPin, handoffPin, extraPin)).rejects.toThrow();
  });

  const diff = {
    schema: "rpf-config-review-diff-v1", handoffSha256: handoffPin, requestNumber: note.requestNumber,
    intentSha256: intentPin, relation: "APPENDED", status: "CONSISTENT", firstDifference: 2, differentSlots: [2],
    before: { recordSha256: recordPin, status: saved.status, reason: saved.reason, rows: saved.rows, issues: [] },
    after: { recordSha256: "f".repeat(64), status: next.status, reason: next.reason, rows: next.rows, issues: [] },
  };
  const otherFiles = [file(diff.after.recordSha256, JSON.stringify(next)), files[0], files[1], files[3], file(extraPin)];
  const verifyDiff = async <T extends { status: string }>(report: T, other = otherFiles, hash?: string) => readDifference({
    report, status: report.status, reportSha256: hash ?? await evidenceSha256(file("", canonicalJson(report) + "\n").bytes),
  }, handoffPin, recordPin, diff.after.recordSha256, files, other);

  it("pins both independently selected records and the canonical difference report", async () => {
    const result = await verifyDiff(diff);
    expect(new TextDecoder().decode(result.file.bytes)).toBe(canonicalJson(diff) + "\n");
    const command = comparisonCommand(result, true);
    for (const pin of [recordPin, handoffPin, diff.after.recordSha256, result.file.sha256]) expect(command).toContain(pin);
    expect(command).toContain("--check-report $rpReport");
    expect(() => comparisonCommand({ ...result, file: file("bad'") }, false)).toThrow();
  });

  it("matches an independently pinned report and never normalizes its bytes", async () => {
    const result = await verifyDiff(diff);
    const { bytes, sha256 } = result.file;
    const received = await readReceivedReport(new File([bytes], "renamed"), sha256);
    expect(received).toEqual(bytes);
    expect(checkReceivedReport(bytes, result)).toBe("MATCHED");
    const text = new TextDecoder().decode(bytes);
    for (const edit of [text.trim(), text + " ", text.replace("\n", "\r\n"), "\ufeff" + text,
      text.replace("CONSISTENT", "NEEDS_REVIEW"), "{", "null"]) {
      const report = new File([edit], "renamed");
      await expect(readReceivedReport(report, sha256)).resolves.toBe("PIN_MISMATCH");
      const newPin = await evidenceSha256(await report.arrayBuffer());
      const repinned = await readReceivedReport(report, newPin);
      if (typeof repinned === "string") throw new Error("Unexpected digest error");
      expect(checkReceivedReport(repinned, result)).toBe("MISMATCH");
    }
    expect(checkReceivedReport(new Uint8Array([255]).buffer, result)).toBe("MISMATCH");
  });

  it("recomputes a reversed append as a truncation that requires review", async () => {
    const result = await verifyDiff(diff);
    const swapped = { ...diff, before: diff.after, after: diff.before };
    const reverse = { ...swapped, relation: "TRUNCATED", status: "NEEDS_REVIEW" };
    const match = (value: unknown) => checkReceivedReport(file("", canonicalJson(value) + "\n").bytes, result);
    expect(match(reverse)).toBe("REVERSED");
    expect(match(swapped)).toBe("MISMATCH");
    expect(match({ ...reverse, status: "CONSISTENT" })).toBe("MISMATCH");
    expect(match({ ...reverse, firstDifference: 1 })).toBe("MISMATCH");
    expect(match({ ...reverse, before: { recordSha256: diff.after.recordSha256 } })).toBe("MISMATCH");
    expect(match({ ...reverse, schema: "other" })).toBe("MISMATCH");
    expect(match({ ...reverse, handoffSha256: extraPin })).toBe("MISMATCH");
    expect(match({ ...diff, before: diff.after })).toBe("MISMATCH");
    expect(match(diff)).toBe("MATCHED");
    const text = canonicalJson(reverse);
    for (const changed of [text, text + "\n ", text + "\r\n", "\ufeff" + text + "\n"]) {
      expect(checkReceivedReport(file("", changed).bytes, result)).toBe("MISMATCH");
    }
    const reversed = await readDifference({
      report: reverse, status: reverse.status, reportSha256: await evidenceSha256(file("", text + "\n").bytes),
    }, handoffPin, diff.after.recordSha256, recordPin, otherFiles, files);
    expect(checkReceivedReport(result.file.bytes, reversed)).toBe("REVERSED");
  });

  it("never diagnoses a direction error for the same record on both sides", async () => {
    const report = { ...diff, after: diff.before, relation: "SAME", firstDifference: null, differentSlots: [] };
    const bytes = file("", canonicalJson(report) + "\n").bytes;
    const result = await readDifference({ report, status: report.status, reportSha256: await evidenceSha256(bytes) },
      handoffPin, recordPin, recordPin, files, files);
    expect(checkReceivedReport(bytes, result)).toBe("MATCHED");
    expect(checkReceivedReport(file("", canonicalJson(report)).bytes, result)).toBe("MISMATCH");
  });

  it("enforces the report size limit and requires a separate full digest", async () => {
    const bytes = new Uint8Array(32768);
    const pin = await evidenceSha256(bytes.buffer);
    const report = new File([bytes], pin);
    await expect(readReceivedReport(report, pin)).resolves.toEqual(bytes.buffer);
    await expect(readReceivedReport(report, "")).resolves.toBe("PIN_MISMATCH");
    await expect(readReceivedReport(report, pin.slice(0, 63))).resolves.toBe("PIN_MISMATCH");
    await expect(readReceivedReport(new File([bytes, " "], "large"), pin)).resolves.toBe("TOO_LARGE");
  });

  it("discards stale, incomplete or rehashed differences before offering a download", async () => {
    await expect(verifyDiff(diff, otherFiles.slice(0, -1))).rejects.toThrow();
    await expect(verifyDiff(diff, files)).rejects.toThrow();
    await expect(verifyDiff(diff, otherFiles, recordPin)).rejects.toThrow();
    for (const change of [{ differentSlots: [] }, { firstDifference: 1 }, { relation: "SAME" },
      { before: diff.after }, { after: { ...diff.after, reason: "CHANGED" } }, { requestNumber: "foreign" }]) {
      await expect(verifyDiff({ ...diff, ...change })).rejects.toThrow();
    }
  });

  it("counts fingerprint occurrences independently of changed positions and identical copies", () => {
    const a = [snapshotPin, extraPin, extraPin, intentPin, extraPin];
    const b = [snapshotPin, extraPin, intentPin, extraPin];
    const result = compareOccurrences(a, b);
    expect(result).toMatchObject({ fewer: 1, more: 0, relation: "REMOVED", slots: [3, 4, 5] });
    expect(result.groups).toEqual([
      { sha256: snapshotPin, before: [1], after: [1] },
      { sha256: extraPin, before: [2, 3, 5], after: [2, 4] },
      { sha256: intentPin, before: [4], after: [3] },
    ]);
    expect(compareOccurrences(b, a)).toMatchObject({ fewer: 0, more: 1, relation: "INSERTED" });
    expect(compareOccurrences(a, a)).toMatchObject({ fewer: 0, more: 0, slots: [], relation: "SAME" });
    expect(compareOccurrences(a, [...a, snapshotPin])).toMatchObject({ relation: "APPENDED", slots: [6] });
    expect(compareOccurrences(a, a.slice(0, 3))).toMatchObject({ relation: "TRUNCATED", fewer: 2 });
  });

  it("does not infer reorder or deletion from length or the first changed position", () => {
    const a = ["x", "y", "x", "z"];
    expect(compareOccurrences(a, ["x", "x", "y", "z"])).toMatchObject({
      relation: "REORDERED", slots: [2, 3], fewer: 0, more: 0,
    });
    expect(compareOccurrences(a, ["x", "x", "x", "z"])).toMatchObject({
      relation: "CHANGED", slots: [2], fewer: 1, more: 1,
    });
    expect(compareOccurrences(a, ["x", "z", "y"])).toMatchObject({ relation: "CHANGED", fewer: 1, more: 0 });
  });

  it("rejects a rehashed false relation even when the hold and first difference are unchanged", async () => {
    const changed = { ...saved, rows: [saved.rows[0], { ...saved.rows[1], snapshotSha256: extraPin }] };
    const other = [file(diff.after.recordSha256, JSON.stringify(changed)), files[0], files[3], file(extraPin)];
    const report = { ...diff, after: { ...diff.after, rows: changed.rows },
      differentSlots: [1], firstDifference: 1, relation: "CHANGED", status: "NEEDS_REVIEW" };
    const result = await verifyDiff(report, other);
    expect(result.occurrences).toMatchObject({ fewer: 1, more: 1, slots: [1] });
    for (const relation of ["REORDERED", "TRUNCATED", "REMOVED", "INSERTED"]) {
      await expect(verifyDiff({ ...report, relation }, other)).rejects.toThrow("INVALID_REVIEW_DIFF");
    }
  });

  it("embeds only valid, distinct hex fingerprints into a folder check", () => {
    expect(folderCommand(recordPin, handoffPin, true)).toContain("--folder $rpFolder --summary zh-CN");
    expect(folderCommand(recordPin, handoffPin, false)).toContain("--summary en-US");
    for (const invalid of [recordPin, " ", handoffPin + "'", handoffPin + "\n"]) {
      expect(folderCommand(recordPin, invalid, true)).toBeNull();
      expect(folderCommand(recordPin, invalid, false, "posix")).toBeNull();
    }
    expect(folderCommand(recordPin, handoffPin, true, "posix")).toContain("IFS= read -r rpFolder");
    expect(folderCommand(recordPin, handoffPin, false, "posix")).toContain('--folder "$rpFolder" --summary en-US');
  });
});
