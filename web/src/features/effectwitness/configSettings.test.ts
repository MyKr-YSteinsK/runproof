import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { configVerifierOrigin, verifyConfigSettings } from "./configVerifier";
import { checkVersion } from "./ConfigVersionPractice";
import { evidenceSha256 } from "./productLocalApi";
import sample from "./bannerPractice.json";

const saved = {
  status: "CONFIRMED_COMMITTED", reason: "ORIGINAL_RECEIPT_AND_HISTORY_MATCH",
  requestNumber: sample.intent.operation.number, beforeVersion: "1", originalVersion: "2", currentVersion: "3",
};
const missing = { ...saved, status: "NEEDS_REVIEW", reason: "ORIGINAL_RECEIPT_MISSING", originalVersion: null };
const sha = (text: string) => evidenceSha256(new TextEncoder().encode(text).buffer);
const body = '{"requestNumber":"order-v3"}';

function serve(reply: unknown, settings: unknown[], previous?: string) {
  const post = vi.fn(async (_endpoint: string, options: RequestInit) => {
    const requestSha256 = await sha(previous ?? String(options.body));
    return Response.json({ reply, settings, requestSha256 });
  });
  vi.stubGlobal("fetch", post);
  return post;
}

describe("Configuration settings at capture", () => {
  let abort: AbortController;
  beforeEach(() => {
    vi.stubGlobal("window", { location: { origin: configVerifierOrigin } });
    abort = new AbortController();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("checks the exact submitted bytes and keeps the reply unchanged", async () => {
    const post = serve(saved, ["BEFORE"]);
    expect(await verifyConfigSettings(body, abort.signal)).toEqual({ reply: saved, settings: ["BEFORE"] });
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0]).toMatchObject(["/effectwitness-product-api/config-save/verify",
      { method: "POST", body, headers: { "X-RunProof-Settings": "v1" }, credentials: "omit", redirect: "error" }]);
    serve(saved, ["BEFORE"], body);
    await expect(verifyConfigSettings(body + " ", abort.signal)).rejects.toThrow("INVALID_VERIFICATION_REPLY");
  });

  it("never sends files off the local verifier or after cancellation", async () => {
    const post = serve(saved, ["BEFORE"]);
    abort.abort();
    await expect(verifyConfigSettings(body, abort.signal)).rejects.toThrow();
    vi.stubGlobal("window", { location: { origin: "http://127.0.0.1:4188" } });
    await expect(verifyConfigSettings(body, new AbortController().signal)).rejects.toThrow("VERIFIER_UNAVAILABLE");
    expect(post).not.toHaveBeenCalled();
  });

  it("discards a reply that arrives after the selection changed", async () => {
    const post = serve(saved, ["TARGET"]);
    const pending = verifyConfigSettings(body, abort.signal);
    expect(post).toHaveBeenCalledTimes(1);
    abort.abort();
    await expect(pending).rejects.toThrow();
  });

  it("rejects unbound rows, unknown comparisons, mismatched versions and stale receipt claims", async () => {
    for (const [row, settings] of [
      [saved, []], [saved, [null]], [saved, ["BEFORE", "TARGET"]], [saved, ["MAYBE"]],
      [{ ...saved, currentVersion: "2" }, ["NEITHER"]], [{ ...saved, currentVersion: "1" }, ["TARGET"]],
      [{ ...saved, currentVersion: "9223372036854775808" }, ["TARGET"]], [{ ...saved, currentVersion: 3 }, ["BEFORE"]],
      [{ ...missing, reason: "TARGET_MISMATCH" }, ["TARGET"]], [{ ...missing, originalVersion: "2" }, ["TARGET"]],
      [{ ...missing, currentVersion: "1" }, ["TARGET"]], [{ status: "REJECTED" }, ["TARGET"]],
      [{ ...saved, recordAction: "INCOMPLETE" }, ["TARGET"]], [{ ...saved, issues: [{}] }, ["TARGET"]],
    ] as const) {
      serve(row, [...settings]);
      await expect(verifyConfigSettings(body, abort.signal)).rejects.toThrow("INVALID_VERIFICATION_REPLY");
    }
  });

  it("handles adjacent versions beyond JS number precision and observations with no comparison", async () => {
    const large = { ...saved, beforeVersion: "9007199254740991", originalVersion: "9007199254740992",
      currentVersion: "9007199254740993" };
    serve(large, ["BEFORE"]);
    expect((await verifyConfigSettings(body, abort.signal)).reply).toEqual(large);
    serve(missing, [null]);
    expect((await verifyConfigSettings(body, abort.signal)).settings).toEqual([null]);
    serve({ ...saved, issues: [{ reason: "VERSION_CONTENT_CONFLICT" }] }, []);
    expect((await verifyConfigSettings(body, abort.signal)).settings).toEqual([]);
  });

  it("checks every position in an extended record and disallows different matches on identical originals", async () => {
    const record = { ...saved, rows: [missing, saved, { ...saved, duplicateOf: 1 }] };
    const extended = { status: saved.status, recordAction: "EXTENDED", record };
    serve(extended, [null, "BOTH", "BOTH"]);
    expect((await verifyConfigSettings(body, abort.signal)).settings).toEqual([null, "BOTH", "BOTH"]);
    serve(extended, [null, "BOTH", "NEITHER"]);
    await expect(verifyConfigSettings(body, abort.signal)).rejects.toThrow("INVALID_VERIFICATION_REPLY");
  });

  it("changes the pinned capture for each edit without sending the exercise labels", async () => {
    const pins = new Set<string>();
    for (const [edit, match] of [["keep", "TARGET"], ["note", "NEITHER"], ["value", "NEITHER"], ["restore", "BEFORE"]] as const) {
      const post = serve(saved, [match]);
      const result = await checkVersion(edit, true, abort.signal);
      expect(result.match).toBe(match);
      expect(result.archive.name).toBe("config-practice-" + result.pin.slice(0, 16) + ".zip");
      expect(post).toHaveBeenCalledTimes(1);
      const sent = JSON.parse(String(post.mock.calls[0][1].body));
      expect(JSON.parse(atob(sent.intent.bytes))).toEqual(sample.intent);
      const capture = atob(sent.snapshot.bytes);
      expect(capture).not.toMatch(/green|blue|sale|extended|regular/);
      expect(JSON.parse(capture).current.settingsSha256).toBe(await sha(JSON.stringify(sample.later[edit])));
      expect(sent.snapshot.sha256).toBe(await sha(capture));
      pins.add(result.pin);
    }
    expect(pins.size).toBe(4);
  });

  it("keeps the hold for matching contents if the original receipt was withheld", async () => {
    serve(missing, ["TARGET"]);
    const hold = await checkVersion("keep", false, abort.signal);
    expect(hold.result.status).toBe("NEEDS_REVIEW");
    serve(saved, ["TARGET"]);
    await expect(checkVersion("keep", false, abort.signal)).rejects.toThrow("UNEXPECTED_EXERCISE_RESPONSE");
    expect((await checkVersion("keep", true, abort.signal)).pin).not.toBe(hold.pin);
  });
});
