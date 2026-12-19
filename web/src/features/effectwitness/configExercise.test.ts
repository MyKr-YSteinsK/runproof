import { afterEach, describe, expect, it, vi } from "vitest";
import { loadConfigExercise } from "./configExercise";
import { configVerifierOrigin } from "./configVerifier";
import * as exercises from "./seriesPractice";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function setup(origin = configVerifierOrigin) {
  const send = vi.fn().mockResolvedValue(new Response("{}"));
  vi.stubGlobal("window", { location: { origin } });
  vi.stubGlobal("fetch", send);
  return send;
}

describe("ConfigCenter practice", () => {
  it("cannot send files from a preview or another host", async () => {
    const send = setup("http://127.0.0.1:4173");
    const exercise = await loadConfigExercise();
    await expect(exercise.verify(new AbortController().signal)).rejects.toThrow("VERIFIER_UNAVAILABLE");
    expect(send).not.toHaveBeenCalled();
  });

  it("does not start either review after cancellation", async () => {
    const send = setup();
    const exercise = await loadConfigExercise();
    await expect(exercise.verify(AbortSignal.abort())).rejects.toMatchObject({ name: "AbortError" });
    expect(send).not.toHaveBeenCalled();
  });

  it("checks each embedded member before sending evidence", async () => {
    const send = setup();
    const kit = await exercises.loadExercise();
    const copy = JSON.parse(await kit.file.text());
    const row = kit.series.rows.find(item => item.request === "CHECKOUT-71")!;
    const pin = row.batches[0]?.evidence.snapshotSha256;
    if (typeof pin !== "string") throw new Error("Missing success snapshot");
    copy.files[pin] = btoa("changed");
    vi.spyOn(exercises, "loadExercise").mockResolvedValue({ ...kit, file: new Blob([JSON.stringify(copy)]) });
    await expect(loadConfigExercise()).rejects.toThrow("CHANGED_MEMBER");
    expect(send).not.toHaveBeenCalled();
  });

  it("starts with fixed originals and stops on an invalid first reply", async () => {
    const send = setup();
    const exercise = await loadConfigExercise();
    expect(send).not.toHaveBeenCalled();
    await expect(exercise.verify(new AbortController().signal)).rejects.toThrow("INVALID_VERIFICATION_REPLY");
    expect(send).toHaveBeenCalledTimes(1);
    const [url, init] = send.mock.calls[0];
    expect(url).toBe("/effectwitness-product-api/config-save/verify");
    expect(init).toMatchObject({ method: "POST", redirect: "error", credentials: "omit", cache: "no-store" });
    const body = JSON.parse(init.body);
    expect(Object.keys(body).sort()).toEqual(["followUps", "handoff", "intent"]);
    expect(body.followUps.map((f: { sha256: string }) => f.sha256.slice(0, 12))).toEqual(["a772dc7fe1b6", "c4db542ed4fa"]);
  });
});
